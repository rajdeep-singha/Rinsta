"""Hear the bat meet the ball.

The pitch movement puts a ball within a second or two; the crack of the bat is
the ball itself. A clip is only a few seconds long, so that second matters.
For each moment this listens round the time the movement gave and, when one
sharp sound stands out, moves the moment onto it. A moment with no such sound
keeps the time it had.
"""
import subprocess

import numpy as np

from cricreel.highlights.events import cut
from cricreel.run import tool_env

RATE = 16000
HOP = 0.02      # the sound is weighed in steps this long
BEFORE = 0.3    # a step is compared with the stretch this long before it
SHARP = 15.0    # dB a step has to jump over that stretch to be the bat
NEAR = 2.0      # how far each side of the movement's time to listen
FAR = 3.5       # and how far when no movement was found and the time is a guess
CARD_GAP = 1.0  # the bat is not heard this close to the card coming up
# The 4 or 6 card comes up when the scorer enters the ball, and a boundary is
# entered between these many seconds after it was hit. That stretch is listened
# to first: it finds the ball even where the movement pointed at the wrong one.
ENTERED = (12.5, 5.0)


def _samples(video, start, seconds):
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{seconds:.3f}", "-i", str(video),
         "-vn", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
        capture_output=True, env=tool_env(),
    )
    return np.frombuffer(proc.stdout[:len(proc.stdout) // 4 * 4], dtype=np.float32) if proc.returncode == 0 else np.zeros(0, np.float32)


def sharpest(samples):
    """(seconds in, dB) of the most sudden sound in the samples, or None if they are too short."""
    hop, lead = int(RATE * HOP), int(round(BEFORE / HOP))
    # The difference between neighbours drops the hum and the crowd and keeps a crack.
    edge = np.diff(samples, prepend=samples[:1])
    steps = len(edge) // hop
    if steps <= lead:
        return None
    level = 20 * np.log10(np.sqrt((edge[:steps * hop].reshape(steps, hop) ** 2).mean(axis=1)) + 1e-6)
    sums = np.concatenate(([0.0], np.cumsum(level)))
    rise = level[lead:] - (sums[lead:steps] - sums[:steps - lead]) / lead
    at = int(np.argmax(rise))
    return (at + lead) * HOP, float(rise[at])


def hit(video, low, high):
    """The second between low and high when the bat was heard, or None."""
    low = max(0.0, low)
    if high - low < HOP:
        return None
    found = sharpest(_samples(video, max(0.0, low - BEFORE), high - max(0.0, low - BEFORE)))
    if not found or found[1] < SHARP:
        return None
    return round(max(0.0, low - BEFORE) + found[0], 2)


def settle(video, events):
    """Move each moment onto the sound of its ball, where there is one. Returns how many moved."""
    moved = 0
    for event in events:
        if event.ball is None:
            continue
        heard = None
        if event.card is not None and event.kind != "wicket":
            low = event.card - ENTERED[0]
            if event.after and event.card - event.after > 4:
                low = max(low, event.after)  # this ball came after the bar's last update
            heard = hit(video, low, event.card - ENTERED[1])
        if heard is None:
            reach = NEAR if event.motion else FAR
            high = event.ball + reach
            if event.card is not None:
                high = min(high, event.card - CARD_GAP)
            heard = hit(video, event.ball - reach, high)
        if heard is None:
            continue
        event.ball, event.heard = heard, True
        event.start, event.end = cut(event.kind, heard, event.card, heard=True)
        moved += 1
    return moved
