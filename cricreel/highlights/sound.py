"""Hear the bat meet the ball, and the fielders shout when a wicket falls.

The pitch movement puts a ball within a second or two when it finds it, and
on a slow scorer's ball it finds the wrong one. The crack of the bat is the
ball itself. One ball is bowled between two changes of the bar, so a boundary
is listened for across that whole wait, however long the scorer took, and the
sharpest sound in it is the bat. A moment with no sound at all keeps the time
the movement gave it.

A wicket is different. The scorer can take a minute or two to enter it, the
celebrating moves the pitch more than the ball did, and one click in a minute
of sound is as likely a bat being tapped as the ball. What marks a wicket is
the fielders: they shout, all at once, and keep shouting. So a wicket is put
just before the first such shout between the bar's last update and its card.
"""
import subprocess

import numpy as np

from cricreel.highlights.events import cut
from cricreel.run import tool_env

RATE = 16000
HOP = 0.02      # the sound is weighed in steps this long
BEFORE = 0.3    # a step is compared with the stretch this long before it
SHARP = 5.0     # dB a step has to jump over that stretch to be heard at all
CLEAR = 5.0     # a boundary is entered at least this long after it was hit: nothing nearer the bar's change is the bat
WAIT = 120.0    # the longest wait between two changes of the bar that is listened to
NO_AFTER = 30.0  # and how far back to listen when the bar's last change is not known
USUAL = 12.5    # most boundaries are entered within this long of being hit
LATE = 0.6      # dB a sound gives up for each second earlier than that, so the nearer of two alike wins
LATE_MOST = 4.5  # and the most it gives up: a slow scorer's ball is still the loudest thing in the wait
# A wicket nobody shouted at is listened for the same way, but only a sound as sharp as a bat is believed.
WICKET_SHARP = 15.0
WICKET_CLEAR = 6.0  # a wicket takes at least this long to enter
# The shout at a wicket: the sound steps up and stays up.
SHOUT_HOP = 0.25    # the loudness is weighed in steps this long
SHOUT_FOR = 2.5     # the shout holds for this long
SHOUT_OVER = 5.0    # and is weighed against the stretch this long before it
SHOUT = 2.5         # dB louder than that stretch, at least
SHOUT_SHARE = 0.75  # the first rise this near the biggest is the wicket: later ones are the celebrating
SHOUT_APART = 6.0   # two rises closer than this are one shout
SHOUT_LAG = 1.0     # the fielders are heard about this long after the ball
SHOUT_CLEAR = 3.0   # the wicket fell at least this long before its card or the bar's change
SHOUT_BACK = 180.0  # and a wicket is entered within this long of falling
EARLY = 2.0         # a ball can be bowled this long before the scorer has entered the one before


def _samples(video, start, seconds):
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{seconds:.3f}", "-i", str(video),
         "-vn", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
        capture_output=True, env=tool_env(),
    )
    return np.frombuffer(proc.stdout[:len(proc.stdout) // 4 * 4], dtype=np.float32) if proc.returncode == 0 else np.zeros(0, np.float32)


def sharpest(samples, late=None):
    """(seconds in, dB) of the most sudden sound in the samples, or None if they are too short.

    late(seconds in) is the dB each moment gives up when choosing. The dB returned is the sound's own.
    """
    hop, lead = int(RATE * HOP), int(round(BEFORE / HOP))
    # The difference between neighbours drops the hum and the crowd and keeps a crack.
    edge = np.diff(samples, prepend=samples[:1])
    steps = len(edge) // hop
    if steps <= lead:
        return None
    level = 20 * np.log10(np.sqrt((edge[:steps * hop].reshape(steps, hop) ** 2).mean(axis=1)) + 1e-6)
    sums = np.concatenate(([0.0], np.cumsum(level)))
    rise = level[lead:] - (sums[lead:steps] - sums[:steps - lead]) / lead
    when = (np.arange(len(rise)) + lead) * HOP
    at = int(np.argmax(rise - late(when) if late else rise))
    return float(when[at]), float(rise[at])


def hit(video, low, high, entered=None, sharp=SHARP):
    """The second between low and high when the bat was heard, or None.

    entered is when the ball went onto the bar or its card came up. A boundary
    is seldom entered long after it was hit, so of two sounds much alike the
    one nearer that is the bat.
    """
    low = max(0.0, low)
    if high - low < HOP:
        return None
    start = max(0.0, low - BEFORE)
    late = None
    if entered is not None:
        late = lambda when: np.minimum(LATE_MOST, LATE * np.maximum(0.0, entered - USUAL - (start + when)))
    found = sharpest(_samples(video, start, high - start), late)
    if not found or found[1] < sharp:
        return None
    return round(start + found[0], 2)


def struck(video, event):
    """The second the bat was heard in the wait between the bar's last change and this one, or None."""
    end = event.card if event.card is not None and event.card_seen else event.t
    low = max(end - WAIT, event.after - EARLY) if event.after else end - NO_AFTER
    if event.kind == "wicket":
        return hit(video, low, end - WICKET_CLEAR, sharp=WICKET_SHARP)
    return hit(video, low, end - CLEAR, entered=end)


def rises(samples):
    """For each step of the sound, how many dB louder the next few seconds are than the few before."""
    hop = int(RATE * SHOUT_HOP)
    steps = len(samples) // hop
    hold, over = int(round(SHOUT_FOR / SHOUT_HOP)), int(round(SHOUT_OVER / SHOUT_HOP))
    out = np.full(steps, -np.inf)
    if steps <= hold + over:
        return out
    level = 20 * np.log10(np.sqrt((samples[:steps * hop].reshape(steps, hop) ** 2).mean(axis=1)) + 1e-6)
    sums = np.concatenate(([0.0], np.cumsum(level)))
    at = np.arange(over, steps - hold)
    out[at] = (sums[at + hold] - sums[at]) / hold - (sums[at] - sums[at - over]) / over
    return out


def first_shout(rise):
    """The step the shout begins at, or None: the first rise that comes near the biggest."""
    rise = np.array(rise, dtype=float)
    if not len(rise) or rise.max() < SHOUT:
        return None
    least, apart = SHOUT_SHARE * rise.max(), int(round(SHOUT_APART / SHOUT_HOP))
    found = []
    while rise.max() >= least:
        at = int(np.argmax(rise))
        found.append(at)
        rise[max(0, at - apart):at + apart] = -np.inf
    return min(found)


def shout(video, low, high):
    """The second between low and high when the fielders began to shout, or None when nobody did."""
    low = max(0.0, low)
    if high - low < SHOUT_FOR:
        return None
    start = max(0.0, low - SHOUT_OVER)
    rise = rises(_samples(video, start, high + SHOUT_FOR - start))
    when = start + np.arange(len(rise)) * SHOUT_HOP
    rise[(when < low) | (when > high)] = -np.inf
    at = first_shout(rise)
    return None if at is None else round(float(when[at]), 2)


def fell(video, event):
    """The second a wicket's ball was played, by the shout that followed it, or None."""
    end = event.card if event.card is not None else event.t
    low = end - SHOUT_BACK
    if event.after:
        low = max(low, event.after - EARLY)  # this ball came after the bar's last update
    at = shout(video, low, end - SHOUT_CLEAR)
    return None if at is None else max(0.0, round(at - SHOUT_LAG, 2))


def settle(video, events):
    """Move each moment onto the sound of its ball, where there is one. Returns how many moved."""
    moved = 0
    for event in events:
        if event.ball is None:
            continue
        heard = fell(video, event) if event.kind == "wicket" else None
        if heard is None:
            heard = struck(video, event)
        if heard is None:
            continue
        event.ball, event.heard = heard, True
        event.start, event.end = cut(event.kind, heard, event.card, heard=True, how=event.how)
        moved += 1
    return moved
