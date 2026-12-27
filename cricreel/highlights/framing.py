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
"""
import subprocess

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
