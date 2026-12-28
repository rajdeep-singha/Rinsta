"""See the 4 / 6 / OUT card come up.

CricHeroes plays a graphic when the scorer enters a boundary or a wicket. The
older one fills the screen. The newer one is a figure drawn over the play, too
small for the pitch movement to tell from a shot: taken for the ball, the clip
is the graphic and no cricket. So the picture round each bar change is looked
at itself. Its first seconds are the plain picture. Players walking about only
move colours that were already in it. The card brings colours that were not,
all at once, holds them, and takes them away again.

The card comes up when the scorer enters the ball, so the ball was played
before it and after the bar's previous update. settle() moves a moment that
sat on its card back into that stretch; sound.settle then listens for the bat
there.
"""
import subprocess
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from cricreel.highlights.events import before_card, cut, entered
from cricreel.run import tool_env

W, H = 64, 36
FPS = 5
BACK = 20.0     # the card comes up within this long before the bar is read changed: an over's summary can sit between
FAR_BACK = 60.0  # unless the bar itself was read late, as at the start of an innings: then this far is looked
SURE = 0.04     # that far back, only a card this full is taken for the ball's
AHEAD = 4.0     # and is gone, or nearly, this long after
CALM = 2.0      # the first seconds looked at are taken as the plain picture
BAR = 0.78      # the picture above the score bar, which changes for its own reasons
SHADES = 16     # colours are told apart this finely on each of red, green and blue
SHARE = 0.02    # the card's new colours cover at least this share of the picture
HELD = 3        # for at least this many views running
WIPE = 6        # and it takes at most this many views to wipe in
MAIN = 0.6      # the card is at least this full, next to the fullest thing that came up


def _views(video, start, seconds):
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{seconds:.3f}", "-i", str(video),
         "-an", "-vf", f"fps={FPS},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, env=tool_env(),
    )
    size = W * H * 3
    count = len(proc.stdout) // size if proc.returncode == 0 else 0
    return np.frombuffer(proc.stdout[:count * size], dtype=np.uint8).reshape(count, H, W, 3)


def fresh(views):
    """For each view, the share of the picture in a colour the first seconds did not have."""
    shade = (views[:, :int(H * BAR)] // (256 // SHADES)).astype(np.intp) + 1
    red, green, blue = shade[..., 0], shade[..., 1], shade[..., 2]
    calm = int(FPS * CALM)
    known = np.zeros((SHADES + 2,) * 3, dtype=bool)
    for r in (-1, 0, 1):  # a shade either side is the same colour in other light
        for g in (-1, 0, 1):
            for b in (-1, 0, 1):
                known[red[:calm] + r, green[:calm] + g, blue[:calm] + b] = True
    return (~known[red, green, blue]).mean(axis=(1, 2))


def onset(share):
    """How many views in the card came up, or None. share is fresh() for a run of views."""
    calm = int(FPS * CALM)
    share = np.asarray(share)
    up = share >= SHARE
    runs, first = [], None  # each stretch the new colours held, as (first view, the view after its last)
    for at in range(calm, len(up) + 1):
        if at < len(up) and up[at]:
            first = at if first is None else first
        elif first is not None:
            if at - first >= HELD:
                runs.append((first, at))
            first = None
    if not runs:
        return None
    # A player's profile or a sponsor's strip brings new colours too, but far
    # fewer. The card is the first stretch that comes near the fullest one.
    fullest = max(share[a:b].max() for a, b in runs)
    first, end = next((a, b) for a, b in runs if share[a:b].max() >= MAIN * fullest)
    if end == len(up):
        return None  # it never went away: the stream cut to something else
    back = 0
    while first > calm and back < WIPE and SHARE / 8 < share[first - 1] < share[first]:
        first, back = first - 1, back + 1  # the card wipes in: its first thin strokes are it too
    return first


def _onset(video, start, end, least=SHARE):
    share = fresh(_views(video, start, end - start))
    first = onset(share)
    if first is None or share[first:first + int(FPS * 4)].max() < least:
        return None
    return round(start + first / FPS, 2)


def shown(video, t, after=None):
    """The match second the card came up for the bar change at t, or None when there was none."""
    since = 0.0 if after is None else after + 1  # the card before this one belongs to the ball before
    start = max(0.0, t - BACK)
    if since < t - CALM - 2:
        start = max(start, since)
    at = _onset(video, start, t + AHEAD)
    if at is None and since < start - CALM - 2:
        at = _onset(video, max(since, t - FAR_BACK), start + CALM, least=SURE)
    return at


def settle(video, events, peaks):
    """Give each moment the time its card was seen to come up. Returns how many had one."""
    todo = [event for event in events if event.ball is not None]
    with ThreadPoolExecutor(max_workers=4) as pool:
        found = list(pool.map(lambda event: shown(video, event.t, event.after), todo))
    seen = 0
    for event, at in zip(todo, found):
        if at is None:
            continue
        seen += 1
        event.card, event.card_seen = at, True
        if event.ball > entered(event.kind, at, event.after)[1]:
            # What was taken for the ball was the card, or the wait before it.
            event.ball, event.motion = before_card(peaks, at, event.after, event.kind)
        event.start, event.end = cut(event.kind, event.ball, at, seen=bool(event.motion), how=event.how)
    return seen
