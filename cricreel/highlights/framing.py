"""Where across the picture a clip's cricket is, so the vertical cut holds it.

A reel is a tall strip cut out of a wide picture: about a third of its width.
Cut from the middle, it is right only while the camera points the pitch at the
middle, and a camera on a stand is nudged between overs. So each clip is looked
at for where things move: the bowler running in, the bat, the keeper. The strip
is put where it takes in the most of that movement, counted most heavily round
the ball itself and most heavily in the strip's own middle, so the cricket sits
in the middle of the reel and not at its edge. Nothing moving leaves the strip
in the middle of the picture.

One clip alone can be drawn off by a fielder walking or the bowler's run. But
the camera stands still for overs at a time, so a clip is cut where the moments
played round it agree the cricket is.

Movement is a guess, and where it guesses wrong a batter stands at the edge of
the reel for the overs the camera was turned. So when the editor's model can be
asked, it is shown one frame of each moment with numbered columns ruled on it
and says which column the stumps stand in. The cut is centred on the stumps of
that very moment, and movement is only what is used with no model to ask.
"""
import io
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from cricreel.run import tool_env

W, H = 160, 90
FPS = 6
TOP = 0.20     # above this is sky, trees and lights
BAR = 0.78     # below this is the score bar, which changes for its own reasons
MOVED = 14     # a pixel has moved when its grey changes by this much between views
NEAR = 3.0     # views this many seconds from the ball count for most; further ones fade out
QUIET = 40.0   # less movement than this in the best strip is nothing to go by
CLOSE = 0.9    # strips this near the best are as good; the cut sits in the middle of them
FULL = 0.4     # this much of the strip, in its middle, counts movement in full; the rest fades to the edges
MIDDLE = 0.5
AROUND = 9     # a clip is cut where this many moments, the nearest in time, agree


def _views(video, start, seconds):
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{seconds:.3f}", "-i", str(video),
         "-an", "-vf", f"fps={FPS},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True, env=tool_env(),
    )
    size = W * H
    count = len(proc.stdout) // size if proc.returncode == 0 else 0
    return np.frombuffer(proc.stdout[:count * size], dtype=np.uint8).reshape(count, H, W)


def movement(views, shot=None):
    """How much moved in each column of the picture. shot is the ball, in seconds from the first view."""
    if len(views) < 2:
        return np.zeros(W)
    moved = np.abs(np.diff(views.astype(np.int16), axis=0))[:, int(H * TOP):int(H * BAR)] > MOVED
    weight = np.ones(len(moved))
    if shot is not None:
        at = (np.arange(len(moved)) + 1) / FPS
        weight = np.exp(-0.5 * ((at - shot) / NEAR) ** 2)
    return (moved * weight[:, None, None]).sum(axis=(0, 1))


def place(columns, share):
    """Where to put a strip `share` of the picture wide: 0 is hard left, 1 hard right, 0.5 the middle."""
    width = max(1, min(len(columns), round(share * len(columns))))
    travel = len(columns) - width
    if travel <= 0:
        return MIDDLE
    if np.convolve(columns, np.ones(width), mode="valid").max() < QUIET:
        return MIDDLE
    off = np.abs(np.linspace(-1, 1, width))
    sums = np.convolve(columns, np.clip((1 - off) / (1 - FULL), 0, 1), mode="valid")
    best = float(sums.max())
    good = np.flatnonzero(sums >= CLOSE * best)
    return round(float(good.mean()) / travel, 3)


def find(video, start, end, shot=None, share=(9 / 16) / (16 / 9)):
    """Where across the picture the cut for this clip goes, 0 to 1. shot is the ball's time in the video, when known."""
    views = _views(video, start, max(0.5, end - start))
    return place(movement(views, None if shot is None else shot - start), share)


def steady(at, moments):
    """Where to cut a clip played at `at`, given (time, where) for the match's moments: the middle one of the nearest."""
    nearest = sorted(moments, key=lambda moment: abs(moment[0] - at))[:AROUND]
    if not nearest:
        return MIDDLE
    return round(float(np.median([where for _, where in nearest])), 3)


# ---------- where the stumps are, as the editor's model sees them ----------

COLS, ROWS = 20, 12   # the columns and rows ruled on the frame it is shown
RULE = 40             # the margin the numbers and letters are written in, in pixels
STILL = 1280          # the frame's width
LETTERS = "ABCDEFGHIJKLMNOP"
LEAN = 0.35           # the cut goes this share of the way from the stumps towards the batter on strike
REACH = 0.16          # and a batter further than this from the stumps is someone else
ODD = 0.07            # stumps this far from where the moments before and after have them are looked at again
SAME = 0.04           # two places this near are the same place
EARLIER = 1.5         # the second look is this long before the first
WORKERS = 6


def still(video, t, width=STILL):
    """The whole picture at t seconds, as a JPEG."""
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(video), "-frames:v", "1",
         "-vf", f"scale={width}:-2", "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "3", "-"],
        capture_output=True, env=tool_env(),
    )
    return proc.stdout if proc.returncode == 0 else b""


def ruled(picture):
    """The frame with thin lines splitting it into numbered columns and lettered rows, the marks in a margin round it."""
    from PIL import Image, ImageDraw, ImageFont
    frame = Image.open(io.BytesIO(picture)).convert("RGB")
    width, height = frame.size
    out = Image.new("RGB", (width + 2 * RULE, height + 2 * RULE), "black")
    out.paste(frame, (RULE, RULE))
    draw = ImageDraw.Draw(out, "RGBA")
    try:
        font = ImageFont.load_default(size=24)
    except TypeError:  # an older Pillow: its one small font
        font = ImageFont.load_default()
    for col in range(COLS + 1):
        x = RULE + round(col * width / COLS)
        draw.line((x, RULE, x, RULE + height), fill=(255, 255, 0, 110))
    for row in range(ROWS + 1):
        y = RULE + round(row * height / ROWS)
        draw.line((RULE, y, RULE + width, y), fill=(255, 255, 0, 70))
    for col in range(COLS):
        x = RULE + (col + 0.5) * width / COLS
        for y in (RULE / 2, RULE + height + RULE / 2):
            draw.text((x, y), str(col + 1), fill=(255, 255, 0), font=font, anchor="mm")
    for row in range(ROWS):
        y = RULE + (row + 0.5) * height / ROWS
        for x in (RULE / 2, RULE + width + RULE / 2):
            draw.text((x, y), LETTERS[row], fill=(255, 255, 0), font=font, anchor="mm")
    data = io.BytesIO()
    out.save(data, "JPEG", quality=88)
    return data.getvalue()


def brief():
    """What the model is asked about a ruled frame."""
    return (
        "The picture is one frame of a cricket match, from a camera that stands still and looks down the pitch. "
        f"Thin yellow lines split it into {COLS} columns, numbered along the top and the bottom, and {ROWS} rows, "
        "lettered down each side. A score bar may lie over the bottom of it. Say where three things are.\n"
        '"near": the column the stumps nearest the camera stand in.\n'
        '"far": the column the stumps at the far end of the pitch stand in.\n'
        '"striker": the column and the row of the batter the ball is being bowled to, at the middle of their body. '
        "That batter stands at the stumps the bowler is running towards or bowling at.\n\n"
        'Answer with JSON only: {"near": <column>, "far": <column>, "striker": [<column>, "<row letter>"]}. '
        "A column may be a half, as 7.5, for something on a line. Use null for anything that cannot be seen."
    )


def _column(value):
    """A column number as a share of the picture's width, or None when it is not one of the columns."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0.5 <= value <= COLS + 0.5:
        return None
    return min(1.0, max(0.0, (float(value) - 0.5) / COLS))


def read(text):
    """(where across the picture the stumps are, where the batter on strike is as (across, down)) from an answer.

    Each is a share of the picture, and None when the model could not see it. The stumps are the middle of the
    two ends' when both are seen. An answer that is not the JSON asked for is a ValueError.
    """
    found = re.search(r"\{.*\}", text or "", re.S)
    try:
        answer = json.loads(found.group(0)) if found else None
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise ValueError("no answer about the frame")
    ends = [x for x in (_column(answer.get("near")), _column(answer.get("far"))) if x is not None]
    stumps = round(sum(ends) / len(ends), 3) if ends else None
    striker, said = None, answer.get("striker")
    if isinstance(said, (list, tuple)) and len(said) == 2:
        x, letter = _column(said[0]), str(said[1]).strip().upper()
        if x is not None and len(letter) == 1 and letter in LETTERS[:ROWS]:
            striker = (round(x, 3), round((LETTERS.index(letter) + 0.5) / ROWS, 3))
    return stumps, striker


def sight(video, t, see):
    """(stumps, striker) in the picture at t, as read() gives them. see(words, jpeg) asks the model; an answer
    that cannot be read is asked for once more."""
    picture = still(video, t)
    if not picture:
        raise ValueError("no frame")
    picture = ruled(picture)
    for last in (False, True):
        try:
            return read(see(brief(), picture))
        except ValueError:
            if last:
                raise


def centre(stumps, striker=None):
    """Where across the picture a cut is centred: on the stumps, leaning towards the batter on strike."""
    if striker is None or abs(striker[0] - stumps) > REACH:
        return stumps
    return round(stumps + LEAN * (striker[0] - stumps), 3)


def strip_x(middle, share):
    """The crop's x, 0 hard left to 1 hard right, that puts a strip `share` of the picture wide with its middle at `middle`."""
    if share >= 1:
        return MIDDLE
    return round(min(1.0, max(0.0, (middle - share / 2) / (1 - share))), 3)


def settle(video, events, see, workers=WORKERS):
    """Look at each moment that has a ball time and has not been looked at, and note where its stumps and batter are.

    Sets event.across, where the tall cut is centred, and event.striker. One whose stumps are not where the moments
    before and after it have theirs is looked at again a little earlier: the camera is turned between overs, not
    between balls, so a lone odd answer is more often a mistake than a turn. Agreeing with itself it stands;
    otherwise it takes its neighbours' place. Returns how many were placed. A moment the model cannot be asked
    about, or cannot see the stumps of, is left for the movement to place.
    """
    todo = sorted((event for event in events if event.ball is not None and event.across is None), key=lambda event: event.t)
    if not todo:
        return 0

    def one(pair):
        event, back = pair
        try:
            return sight(video, max(0.0, event.ball - back), see)
        except Exception:
            return None, None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        first = list(pool.map(one, [(event, 0.0) for event in todo]))
    seen = sorted(((event, stumps, striker) for event, (stumps, striker) in zip(todo, first) if stumps is not None),
                  key=lambda row: row[0].t)
    odd = []
    for index, (event, stumps, _) in enumerate(seen):
        beside = [seen[i][1] for i in (index - 1, index + 1) if 0 <= i < len(seen)]
        if len(beside) == 2 and abs(beside[0] - beside[1]) <= SAME and min(abs(stumps - x) for x in beside) > ODD:
            odd.append((index, sum(beside) / 2))
    if odd:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            again = list(pool.map(one, [(seen[index][0], EARLIER) for index, _ in odd]))
        for (index, beside), (stumps, _) in zip(odd, again):
            event, was, striker = seen[index]
            if stumps is None or abs(stumps - was) > SAME:
                seen[index] = (event, round(beside, 3), None)
    for event, stumps, striker in seen:
        event.across = centre(stumps, striker)
        event.striker = list(striker) if striker is not None else None
    return len(seen)
