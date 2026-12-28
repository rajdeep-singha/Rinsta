"""Look at each moment's ball in the picture, the way someone checking a reel would.

The sound puts a six or a four on its bat, but a bat far from the microphone
is not heard, and a wicket is timed by a shout that can come seconds after the
ball. Someone watching the clip sees at once that the shot is not in it, or
that the bowler stands about for six seconds first. So each moment is shown to
the editor's model as a sheet of numbered frames, a quarter of a second apart,
and it is asked one thing: which frame does the ball reach the batter in?

Nothing else it says is used. A frame number is a time; the clip is cut round
that time by the same rule as every other clip. A ball found near the edge of
the sheet is looked at again with it in the middle. When no ball is bowled in
the sheet at all, a longer stretch is shown, two frames a second, back to the
bar's last change, and then the place it points at is looked at closely. A
moment whose ball still cannot be found is marked unseen and keeps the clip the
sound gave it. It stays in a reel: the model can be wrong, and a wicket missing
from a bowler's reel is worse than a clip that needs a trim.

Someone who watches a reel and says a clip is still not right gets a closer
look at it: close() shows the seconds round the ball again and asks two things,
the frame the bowler is first seen running in and the frame the ball reaches
the batter. The clip then starts just before the run-up that was seen, where
the first look starts every clip the same four seconds before the ball.

With no editor set up, nothing is looked at and the moments keep their times.
"""
import io
import json
import math
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from cricreel.highlights import framing
from cricreel.highlights.events import cut
from cricreel.run import tool_env

STEP = 0.25        # seconds between frames when a ball is being placed
WIDE_STEP = 0.5    # and when a longer stretch is searched for it
COLS = 8           # frames across a sheet
TILE = (240, 210)  # one frame on the sheet, in pixels
# A frame is cut to where the cricket is, so the players are as big on the sheet as they can be. Up and down
# that is the band of the picture things move in round the balls: a camera set low has the pitch in the bottom
# third under a lot of sky, one set high has it in the middle.
BAND = (framing.TOP, framing.BAR)  # the band when nothing can be measured
BAND_FROM, BAND_TO = 0.10, 0.92    # movement above and below these is the sky's and the score bar's
BAND_HOLDS = 0.85                  # the band is the narrowest that holds this much of the movement
BAND_PAD = 0.06                    # widened by this much of the picture each side
BAND_LEAST, BAND_MOST = 0.40, 0.70  # and it is between these shares of the picture's height
BAND_FROM_MOMENTS = 12             # measured on this many moments, spread through the match
BAND_ROUND = (3.0, 2.0)            # in the seconds before and after each one's ball
# Seconds shown before and after the time a moment has. A wicket's time is the
# shout, which can be seconds late, so more is shown before it.
SPAN = {"wicket": (8.5, 3.5), "six": (6.0, 4.0), "four": (6.0, 4.0)}
EDGE = 2.0         # a ball found this near either end of the sheet is looked at again, in the middle
AROUND = (5.0, 5.0)  # what that second look shows each side of it
# With no ball where the sound put it, the whole wait is searched: one ball is bowled between two changes of the bar.
BEFORE_NEXT = 3.0  # the wait ends this long before the bar changed for this ball. A card is not trusted to end it:
                   # the card that comes up after a wicket can be the next batter's, long before the ball
WAIT = 180.0       # and it is no longer than this, counted back from there
BEFORE_BAR = 10.0  # last of all, this long before the bar's earlier change is looked at, because a scorer can enter the
                   # ball before late. Last, because the ball before is in it and can be taken for this one
MOST = 64          # frames on the biggest sheet: the wait is searched a sheet at a time, nearest the sound's time first
JOIN = 2.0         # each of those sheets runs this far into the next
AGREE = 1.0        # a ball seen this near the bat that was heard is that ball: the bat's time, the finer of the two, is kept
WORKERS = 6        # moments looked at at once
CLOSE = (6.0, 4.0)  # a close look shows this long before and after the ball it has

WHAT = {"six": "the batter hits it for six", "four": "the batter hits it for four", "wicket": "the batter is out"}


class Unclear(ValueError):
    """The model's answer had no frame number in it and did not say there was no ball."""


def _view(view):
    """(where across, top of the band, bottom of the band) from a view, which may be only where across."""
    if isinstance(view, (tuple, list)):
        return float(view[0]), float(view[1]), float(view[2])
    return float(view), BAND[0], BAND[1]


def frames(video, start, count, step, view=0.5):
    """`count` JPEG frames from `start`, `step` seconds apart, cut to where the cricket is and shrunk to a tile.

    view is where the cricket is: how far across the picture, or (across, top, bottom) with the band it is played in.
    """
    x, top, bottom = _view(view)
    width = f"ih*{bottom - top:.3f}*{TILE[0] / TILE[1]:.4f}"
    crop = f"crop=min(iw\\,{width}):ih*{bottom - top:.3f}:(iw-min(iw\\,{width}))*{min(1.0, max(0.0, x)):.3f}:ih*{top:.3f}"
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{max(0.0, start):.3f}", "-t", f"{count * step + step:.3f}", "-i", str(video),
         "-an", "-vf", f"fps={1 / step:.4f},{crop},scale={TILE[0]}:{TILE[1]}",
         "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "3", "-"],
        capture_output=True, env=tool_env(),
    )
    data, out, at = proc.stdout, [], 0
    while len(out) < count:
        begin = data.find(b"\xff\xd8", at)
        end = data.find(b"\xff\xd9", begin + 2)
        if begin < 0 or end < 0:
            break
        out.append(data[begin:end + 2])
        at = end + 2
    return out


def _font(size):
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # an older Pillow: its one small font
        return ImageFont.load_default()


def sheet(pictures):
    """One JPEG of the frames in rows, each with its number, from 1, in its top left corner."""
    from PIL import Image, ImageDraw
    width, height = TILE
    rows = -(-len(pictures) // COLS)
    out = Image.new("RGB", (COLS * width, rows * height), "black")
    draw, font = ImageDraw.Draw(out), _font(26)
    for index, picture in enumerate(pictures):
        x, y = (index % COLS) * width, (index // COLS) * height
        out.paste(Image.open(io.BytesIO(picture)).convert("RGB").resize(TILE), (x, y))
        draw.rectangle((x, y, x + 44, y + 32), fill=(0, 0, 0))
        draw.text((x + 4, y + 1), str(index + 1), fill=(255, 255, 0), font=font)
        draw.rectangle((x, y, x + width - 1, y + height - 1), outline=(60, 60, 60))
    data = io.BytesIO()
    out.save(data, "JPEG", quality=88)
    return data.getvalue()


def brief(kind, how, count, step):
    """What the model is asked about a sheet of `count` frames."""
    what = WHAT.get(kind, WHAT["four"])
    if kind == "wicket" and how:
        what += f" ({how.replace('_', ' ')})"
    return (
        f"The picture is {count} frames of a cricket match, {step:g} seconds apart, in order left to right and top to bottom. "
        "Each frame has its number in its top left corner. The camera does not move and looks down the pitch: the bowler "
        "runs in from one end and bowls to the batter on strike at the other, who may be the near one or the far one. "
        f"A ball is being looked for on which {what}. It was put near the middle of these frames by its sound, "
        "which is sometimes wrong, so it may not be in them at all.\n\n"
        "Find the frame in which the ball reaches the batter: the bat meeting the ball, or, if the bat misses, the ball "
        "passing the batter or hitting the stumps. The bowler lets the ball go about half a second before that, with the "
        "arm coming over. People walking, a batter coming in or taking guard, a batter tapping the bat, a practice swing "
        "with no bowler running in, or a scorecard over the picture, is not the ball. "
        "If more than one ball is bowled, take the one that fits what happened.\n\n"
        'Answer with JSON only: {"released": <frame the bowler lets go of the ball>, "frame": <frame the ball reaches the batter>}. '
        'If no ball is bowled anywhere in these frames, answer {"frame": null}.'
    )


def close_brief(kind, how, count, step):
    """What the model is asked on a close look: where the run-up starts as well as where the ball is."""
    what = WHAT.get(kind, WHAT["four"])
    if kind == "wicket" and how:
        what += f" ({how.replace('_', ' ')})"
    return (
        f"The picture is {count} frames of a cricket match, {step:g} seconds apart, in order left to right and top to bottom. "
        "Each frame has its number in its top left corner. The camera does not move and looks down the pitch: the bowler "
        "runs in from one end and bowls to the batter on strike at the other, who may be the near one or the far one. "
        f"In these frames a ball is bowled and {what}. A clip of it is being cut, and it should start as the bowler sets off.\n\n"
        "Find two frames.\n"
        '"runup": the first frame in which the bowler who bowls this ball is seen running in to bowl it. Someone standing, '
        "walking back to their mark or walking across is not running in. If the bowler is already running in in frame 1, say 1.\n"
        '"frame": the frame in which the ball reaches the batter: the bat meeting the ball, or, if the bat misses, the ball '
        "passing the batter or hitting the stumps. The bowler lets the ball go about half a second before that.\n\n"
        'Answer with JSON only: {"runup": <frame>, "frame": <frame>}. '
        'If no ball is bowled anywhere in these frames, answer {"frame": null}.'
    )


def read_close(text, count):
    """(the frame the bowler sets off in or None, the frame the ball reaches the batter in or None) from a close look."""
    frame = read(text, count)
    if frame is None:
        return None, None
    answer = json.loads(re.search(r"\{[^{}]*\}", text, re.S).group(0))
    runup = answer.get("runup")
    if isinstance(runup, bool) or not isinstance(runup, (int, float)) or not 1 <= runup < frame:
        return None, frame  # no run-up it could name, or one after the ball: the ball alone is used
    return int(round(runup)), frame


def read(text, count):
    """The frame number the model gave, from 1 to count, or None when it said no ball is bowled."""
    found = re.search(r"\{[^{}]*\}", text or "", re.S)
    try:
        answer = json.loads(found.group(0)) if found else None
    except ValueError:
        answer = None
    if not isinstance(answer, dict) or "frame" not in answer:
        raise Unclear("no frame in the answer")
    frame = answer["frame"]
    if frame is None:
        return None
    if isinstance(frame, bool) or not isinstance(frame, (int, float)) or not 1 <= frame <= count:
        raise Unclear("a frame that is not on the sheet")
    return int(round(frame))


def look(video, kind, how, start, count, step, see, x=0.5):
    """The second the ball reaches the batter in the stretch from `start`, or None when no ball is bowled in it.

    see(words, jpeg) asks the model. An answer that cannot be read is asked for once more.
    """
    start = max(0.0, start)
    pictures = frames(video, start, count, step, x)
    if len(pictures) < 2:
        raise Unclear("no frames")
    words, picture = brief(kind, how, len(pictures), step), sheet(pictures)
    for last in (False, True):
        try:
            frame = read(see(words, picture), len(pictures))
            break
        except Unclear:
            if last:
                raise
    return None if frame is None else round(start + (frame - 1) * step, 2)


def _sheets(low, high):
    """[low, high] as (start, frames) sheets: as few as hold it, the same length, each running JOIN into the next."""
    if high - low < WIDE_STEP * 2:
        return []
    count = max(1, int(math.ceil((high - low) / (MOST * WIDE_STEP - JOIN))))
    each = (high - low) / count
    some = min(MOST, int(math.ceil((each + JOIN) / WIDE_STEP)))
    return [(round(low + index * each, 2), some) for index in range(count)]


def stretches(event, shown):
    """The wait this moment's ball was bowled in, as (start, frames) sheets in the order to look at them.

    From the bar's change before this moment to its change for it, the sheet nearest the sound's time first; then
    the seconds before that earlier change. shown is (start, end) of what has been looked at already: a sheet
    wholly inside it is left out.
    """
    high = max(event.t - BEFORE_NEXT, shown[1])
    low = max(0.0, high - WAIT)
    since = min(max(low, event.after), shown[0]) if event.after else min(low, shown[0])
    wait = sorted(_sheets(since, high), key=lambda sheet: abs(sheet[0] + sheet[1] * WIDE_STEP / 2 - event.ball))
    before = _sheets(max(low, event.after - BEFORE_BAR), event.after + JOIN) if event.after and event.after > low else []
    inside = lambda sheet: shown[0] <= sheet[0] and sheet[0] + sheet[1] * WIDE_STEP <= shown[1]
    return [sheet for sheet in wait + before if not inside(sheet)]


def find(video, event, see, x=0.5):
    """The second this moment's ball reaches the batter, or None when no ball could be found for it."""
    before, after = SPAN.get(event.kind, SPAN["four"])
    start, count = max(0.0, event.ball - before), int(round((before + after) / STEP))
    found = look(video, event.kind, event.how, start, count, STEP, see, x)
    if found is not None and (found - start < EDGE or start + count * STEP - found < EDGE):
        # Too near the edge to see the run-up, or what came of it. Once more, with it in the middle: a ball
        # that is not there when it can be seen whole was never there.
        found = look(video, event.kind, event.how, found - AROUND[0], int(round(sum(AROUND) / STEP)), STEP, see, x)
    if found is None:
        # No ball where the sound put it. Search the wait between the bar's two changes, a sheet at a time,
        # and look closely wherever a ball is seen. A sheet that shows one the close look cannot find is passed over.
        for low, some in stretches(event, (start, start + count * STEP)):
            wide = look(video, event.kind, event.how, low, some, WIDE_STEP, see, x)
            if wide is None:
                continue
            found = look(video, event.kind, event.how, wide - AROUND[0], int(round(sum(AROUND) / STEP)), STEP, see, x)
            if found is not None:
                return found
        return None
    return found


def _close_look(video, event, at, see, x):
    """(when the bowler sets off or None, when the ball reaches the batter or None) in the seconds round `at`."""
    start, count = max(0.0, at - CLOSE[0]), int(round(sum(CLOSE) / STEP))
    pictures = frames(video, start, count, STEP, x)
    if len(pictures) < 2:
        raise Unclear("no frames")
    words, picture = close_brief(event.kind, event.how, len(pictures), STEP), sheet(pictures)
    for last in (False, True):
        try:
            runup, frame = read_close(see(words, picture), len(pictures))
            break
        except Unclear:
            if last:
                raise
    when = lambda number: None if number is None else round(start + (number - 1) * STEP, 2)
    return when(runup), when(frame)


def close(video, event, see, x=0.5):
    """(when the bowler sets off or None, when the ball reaches the batter or None) for a moment looked at again.

    The seconds round the ball it has are shown. If no ball is bowled in them the moment was never
    right, so it is searched for as a moment nobody has looked at is, and then looked at closely.
    """
    runup, ball = _close_look(video, event, event.ball, see, x)
    if ball is None:
        found = find(video, event, see, x)
        if found is None:
            return None, None
        runup, ball = _close_look(video, event, found, see, x)
        if ball is None:
            return None, found
    return runup, ball


def place_close(event, runup, found):
    """Cut a moment from the run-up that was seen on a close look. Returns True when its clip changed."""
    was = (event.start, event.end)
    if found is None:
        return False  # nothing was seen this time: the clip is left as it was, not thrown out
    by_bat = event.heard and event.kind != "wicket"
    if abs(found - event.ball) > (AGREE if by_bat else 0.0):
        event.ball = found
    event.checked, event.runup = "close", runup
    event.start, event.end = cut(event.kind, event.ball, event.card, heard=event.heard, how=event.how, sure=True, runup=runup)
    return (event.start, event.end) != was


def rectify(video, events, see, workers=WORKERS):
    """Look closely at each of these moments again and cut it from its run-up. Returns how many clips changed.

    A moment the model cannot be asked about is left as it was.
    """
    todo = [event for event in events if event.ball is not None]
    if not todo:
        return 0
    across = where(video, todo)

    def one(pair):
        event, x = pair
        try:
            return close(video, event, see, x), True
        except Exception:
            return (None, None), False

    with ThreadPoolExecutor(max_workers=workers) as pool:
        answers = list(pool.map(one, zip(todo, across)))
    return sum(place_close(event, runup, found) for event, ((runup, found), asked) in zip(todo, answers) if asked)


def place(event, found):
    """Cut a moment round the ball that was seen. Returns True when its ball time moved."""
    event.checked = "seen" if found is not None else "unseen"
    if found is None:
        return False
    # The bat is heard to a fiftieth of a second and seen to a quarter. A wicket's shout, or a time from
    # the pitch's movement alone, is rougher than what is seen.
    by_bat = event.heard and event.kind != "wicket"
    moved = abs(found - event.ball) > (AGREE if by_bat else 0.0)
    if moved:
        event.ball = found
    event.start, event.end = cut(event.kind, event.ball, event.card, heard=event.heard, how=event.how, sure=True)
    return moved


def band(video, events):
    """(top, bottom) of the band of the picture the cricket is played in, as shares of its height.

    It is where things move in the seconds round the balls: the bowler, the bat, the keeper. Measured on a few
    moments spread through the match, because the camera stands still.
    """
    timed = [event for event in events if event.ball is not None]
    if not timed:
        return BAND
    some = [timed[int(index)] for index in np.linspace(0, len(timed) - 1, min(len(timed), BAND_FROM_MOMENTS))]

    def one(event):
        try:
            views = framing._views(video, max(0.0, event.ball - BAND_ROUND[0]), sum(BAND_ROUND))
        except Exception:
            return np.zeros(framing.H)
        if len(views) < 2:
            return np.zeros(framing.H)
        return (np.abs(np.diff(views.astype(np.int16), axis=0)) > framing.MOVED).sum(axis=(0, 2)).astype(float)

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = np.sum(list(pool.map(one, some)), axis=0)
    first, last = int(framing.H * BAND_FROM), int(framing.H * BAND_TO)
    rows = rows[first:last]
    if rows.sum() <= 0:
        return BAND
    sums = np.concatenate(([0.0], np.cumsum(rows)))
    best = (0, len(rows))
    for top in range(len(rows)):
        # the first row from `top` by which the band holds enough of the movement
        bottom = int(np.searchsorted(sums, sums[top] + BAND_HOLDS * rows.sum()))
        if bottom <= len(rows) and bottom - top < best[1] - best[0]:
            best = (top, bottom)
    top, bottom = (first + best[0]) / framing.H - BAND_PAD, (first + best[1]) / framing.H + BAND_PAD
    middle, height = (top + bottom) / 2, min(BAND_MOST, max(BAND_LEAST, bottom - top))
    top = min(max(0.0, middle - height / 2), BAND_TO - height)
    return round(top, 3), round(top + height, 3)


def where(video, events):
    """For each moment, where its cricket is in the picture: (how far across, top of the band, bottom of the band)."""
    top, bottom = band(video, events)
    share = min(1.0, (bottom - top) * TILE[0] / TILE[1] * 9 / 16)  # a frame's width, as a share of a 16:9 picture's

    def one(event):
        try:
            return framing.find(video, event.start, event.end, event.ball, share)
        except Exception:
            return framing.MIDDLE
    with ThreadPoolExecutor(max_workers=4) as pool:
        each = list(pool.map(one, events))
    moments = [(event.t, x) for event, x in zip(events, each)]
    return [(framing.steady(event.t, moments), top, bottom) for event in events]


def settle(video, events, see, workers=WORKERS):
    """Look at every moment that has a ball time and cut it round the ball that is seen.

    Returns {"seen", "moved", "unseen", "failed"}: how many balls were found, how many of
    those were not where the sound had them, how many could not be found, and how many
    the model could not be asked about. Those last keep their times and stay unchecked.
    """
    todo = [event for event in events if event.ball is not None and not event.checked]
    counts = {"seen": 0, "moved": 0, "unseen": 0, "failed": 0}
    if not todo:
        return counts
    across = where(video, todo)

    def one(pair):
        event, x = pair
        try:
            return find(video, event, see, x), True
        except Exception:
            return None, False  # the model could not be asked, or made no sense twice: this one is left as it was

    with ThreadPoolExecutor(max_workers=workers) as pool:
        answers = list(pool.map(one, zip(todo, across)))
    for event, (found, asked) in zip(todo, answers):
        if not asked:
            counts["failed"] += 1
            continue
        counts["moved"] += place(event, found)
        counts["seen" if found is not None else "unseen"] += 1
    return counts
