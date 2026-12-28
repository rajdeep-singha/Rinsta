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
moment whose ball still cannot be found is marked unseen, and a reel made in
one go leaves it out: a clip with no ball in it is worse than no clip.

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

from cricreel.highlights import framing
from cricreel.highlights.events import cut
from cricreel.run import tool_env

STEP = 0.25        # seconds between frames when a ball is being placed
WIDE_STEP = 0.5    # and when a longer stretch is searched for it
COLS = 8           # frames across a sheet
TILE = (240, 210)  # one frame on the sheet, in pixels
SHARE = 0.375      # how much of the picture's width a frame takes: the pitch, the bowler's run and the keeper
# Seconds shown before and after the time a moment has. A wicket's time is the
# shout, which can be seconds late, so more is shown before it.
SPAN = {"wicket": (8.5, 3.5), "six": (6.0, 4.0), "four": (6.0, 4.0)}
EDGE = 2.0         # a ball found this near either end of the sheet is looked at again, in the middle
AROUND = (5.0, 5.0)  # what that second look shows each side of it
BACK = 28.0        # the longer stretch reaches this far before the moment's time
BEFORE_BAR = 10.0  # but not more than this before the bar's last change: that is the ball before
AHEAD = 4.0        # and this far after the moment's time
MOST = 64          # frames on the biggest sheet
AGREE = 1.0        # a ball seen this near the bat that was heard is that ball: the bat's time, the finer of the two, is kept
WORKERS = 6        # moments looked at at once
CLOSE = (6.0, 4.0)  # a close look shows this long before and after the ball it has

WHAT = {"six": "the batter hits it for six", "four": "the batter hits it for four", "wicket": "the batter is out"}


class Unclear(ValueError):
    """The model's answer had no frame number in it and did not say there was no ball."""


def frames(video, start, count, step, x=0.5):
    """`count` JPEG frames from `start`, `step` seconds apart, cut to the pitch and shrunk to a tile."""
    width = f"ih*{framing.BAR - framing.TOP:.3f}*{TILE[0] / TILE[1]:.4f}"
    crop = f"crop=min(iw\\,{width}):ih*{framing.BAR - framing.TOP:.3f}:(iw-min(iw\\,{width}))*{min(1.0, max(0.0, x)):.3f}:ih*{framing.TOP:.3f}"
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
        f"Somewhere in these frames a ball is bowled and {what}.\n\n"
        "Find the frame in which the ball reaches the batter: the bat meeting the ball, or, if the bat misses, the ball "
        "passing the batter or hitting the stumps. The bowler lets the ball go about half a second before that, with the "
        "arm coming over. People walking, a batter tapping the bat, or a practice swing with no bowler running in, is not the ball. "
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


def find(video, event, see, x=0.5):
    """The second this moment's ball reaches the batter, or None when no ball could be found for it."""
    before, after = SPAN.get(event.kind, SPAN["four"])
    start, count = max(0.0, event.ball - before), int(round((before + after) / STEP))
    found = look(video, event.kind, event.how, start, count, STEP, see, x)
    if found is None:
        # No ball where the sound put it. Search the wait since the bar last changed, then look closely where that points.
        low = event.ball - BACK
        if event.after:
            low = max(low, event.after - BEFORE_BAR)
        low = max(0.0, min(low, event.ball - before))
        some = min(MOST, int(math.ceil((event.ball + AHEAD - low) / WIDE_STEP)))
        found = look(video, event.kind, event.how, low, some, WIDE_STEP, see, x)
        if found is None:
            return None
        return look(video, event.kind, event.how, found - AROUND[0], int(round(sum(AROUND) / STEP)), STEP, see, x)
    if found - start < EDGE or start + count * STEP - found < EDGE:
        # Too near the edge to see the run-up, or what came of it. Once more, with it in the middle.
        again = look(video, event.kind, event.how, found - AROUND[0], int(round(sum(AROUND) / STEP)), STEP, see, x)
        if again is not None:
            found = again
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
        event.checked = "unseen"
        return False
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


def where(video, events):
    """{event index: where across the picture its cricket is}, each steadied by the moments round it."""
    def one(event):
        try:
            return framing.find(video, event.start, event.end, event.ball, SHARE)
        except Exception:
            return framing.MIDDLE
    with ThreadPoolExecutor(max_workers=4) as pool:
        each = list(pool.map(one, events))
    moments = [(event.t, x) for event, x in zip(events, each)]
    return [framing.steady(event.t, moments) for event in events]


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
