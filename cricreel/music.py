"""Listen to a song once: how long it is, its shape, and where its hooks are.

A hook here is the place a song kicks in: the drop, or the first bar of a
chorus. It shows as a step up in loudness that stays up, usually with the bass
arriving at the same moment. Laid under a reel so that step lands on the shot,
the song seems to answer the bat. A song that stays level all the way through
has no such step, and none is reported for it.
"""
import numpy as np

from cricreel.run import run
from cricreel.video import MediaError

RATE = 11025      # plenty for loudness and bass, and quick to read
WINDOW = 1024
HOP = 256         # 23 ms: finer than anyone can place a shot by ear
SIDE = 3.0        # seconds compared on each side of a step
MIN_STEP = 3.0    # dB the song has to rise by for the place to count
APART = 8.0       # two hooks closer than this are the same one
SNAP = 0.4        # the step is moved to the hardest hit within this many seconds
MOST = 6
SHAPE = 600       # bars in the picture of the song


def _samples(path):
    proc = run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
        capture_output=True,
    )
    if proc.returncode != 0 or len(proc.stdout) < 4 * RATE:
        raise MediaError("Could not read that song.")
    return np.frombuffer(proc.stdout[:len(proc.stdout) // 4 * 4], dtype="<f4")


def _db(power):
    return 10 * np.log10(power + 1e-9)


def _step(level, side):
    """For each frame, how much louder the next `side` frames are than the last `side`."""
    total = np.concatenate([[0.0], np.cumsum(level)])
    at = np.arange(side, len(level) - side)
    out = np.zeros(len(level))
    out[at] = (total[at + side] - total[at]) / side - (total[at] - total[at - side]) / side
    return out


def analyse(path):
    """{"duration", "hooks": [{"t", "strength"}], "shape": [0..1]} for a song file."""
    wave = _samples(path)
    count = 1 + (len(wave) - WINDOW) // HOP
    frames = np.lib.stride_tricks.sliding_window_view(wave, WINDOW)[::HOP][:count]
    spectrum = np.abs(np.fft.rfft(frames * np.hanning(WINDOW), axis=1))
    power = spectrum ** 2
    bass_bins = max(2, int(150 * WINDOW / RATE))
    loud, bass = _db(power.sum(axis=1)), _db(power[:, :bass_bins].sum(axis=1))
    # How hard each instant hits: the spectrum getting brighter all at once.
    hit = np.concatenate([[0.0], np.maximum(0, np.diff(np.log1p(spectrum), axis=0)).sum(axis=1)])

    per_second = RATE / HOP
    side = int(SIDE * per_second)
    hooks = []
    if count > 2 * side + 1:
        rise = _step(loud, side) + 0.5 * np.maximum(0, _step(bass, side))
        # Stepping up out of near silence into something still quiet is not a hook.
        total = np.concatenate([[0.0], np.cumsum(loud)])
        after = np.zeros(count)
        at = np.arange(0, count - side)
        after[at] = (total[at + side] - total[at]) / side
        rise[after < np.median(loud) - 3] = 0
        reach = int(SNAP * per_second)
        gap = int(APART * per_second)
        left = rise.copy()
        while len(hooks) < MOST:
            best = int(np.argmax(left))
            if left[best] < MIN_STEP:
                break
            low, high = max(0, best - reach), min(count, best + reach + 1)
            exact = low + int(np.argmax(hit[low:high]))
            hooks.append({"t": round(exact / per_second, 2), "strength": float(left[best])})
            left[max(0, best - gap):best + gap] = 0
    top = max((row["strength"] for row in hooks), default=1.0)
    for row in hooks:
        row["strength"] = round(row["strength"] / top, 2)

    # The picture of the song: its loudness in a few hundred bars.
    amplitude = np.sqrt(power.sum(axis=1))
    edges = np.linspace(0, count, SHAPE + 1).astype(int)
    shape = np.array([amplitude[a:max(b, a + 1)].mean() for a, b in zip(edges[:-1], edges[1:])])
    shape = shape / (shape.max() or 1.0)
    return {
        "duration": round(len(wave) / RATE, 2),
        "hooks": hooks,   # strongest first
        "shape": [round(float(value), 3) for value in shape],
    }
