"""Read the score bar on every second of a match.

The match is walked one window at a time. For each window ffmpeg writes the bar
strip once a second and pipes a small grey view of the pitch twice a second.
Every bar strip is read, not only the ones that look different, because a
wicket changes the bar several times in a row and a missed change costs the
moment. Runs of identical readings are stored as one row with a count.
"""
import shutil
import subprocess
from pathlib import Path

from cricreel.overlay.bar import parse_bar
from cricreel.overlay.lag import _peaks
from cricreel.overlay.reader import read_bars
from cricreel.run import tool_env
from cricreel.video import probe

# Goes up when the bar is read differently, so a kept scan is read again.
VERSION = 3
BAR_FPS = 1
PITCH_FPS = 2
PITCH_W, PITCH_H = 48, 32


def _window(video, folder, start, span):
    """Bar strips on disk and the pitch movement for one stretch of the match."""
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    graph = (
        f"[0:v]split=2[a][b];"
        f"[a]fps={BAR_FPS},crop=iw:ih*0.2:0:ih*0.8[bar];"
        f"[b]fps={PITCH_FPS},crop=iw*0.4:ih*0.43:iw*0.3:ih*0.35,"
        f"scale={PITCH_W}:{PITCH_H},format=gray[pitch]"
    )
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-t", f"{span:.3f}",
         "-i", str(video), "-filter_complex", graph,
         "-map", "[bar]", "-q:v", "2", str(folder / "b_%05d.jpg"),
         "-map", "[pitch]", "-f", "rawvideo", "-"],
        capture_output=True, env=tool_env(),
    )
    if proc.returncode != 0:
        raise RuntimeError("Could not read frames from the match.")
    return sorted(folder.glob("b_*.jpg")), proc.stdout


def _motion(raw, start, prev):
    """Mean change between neighbouring pitch views, one value per view."""
    size = PITCH_W * PITCH_H
    out = []
    for index in range(len(raw) // size):
        frame = raw[index * size:(index + 1) * size]
        moved = 0.0
        if prev is not None:
            moved = sum(abs(a - b) for a, b in zip(frame, prev)) / size
        out.append({"t": round(start + index / PITCH_FPS, 2), "motion": round(moved, 2)})
        prev = frame
    return out, prev


def _reading(row):
    """A bar reading with the fields the timeline uses, or None for no bar."""
    if not row:
        return None
    bar = parse_bar(row["lines"]).to_dict()
    if bar["runs"] is None or not bar["over"]:
        return None
    bar.pop("raw", None)
    return bar


def windows(duration, window=600):
    """The match cut into stretches that can each be read on their own: (start, span)."""
    out, start = [], 0.0
    while start < duration and duration - start >= 1:
        out.append((start, min(window, duration - start)))
        start += window
    return out


def scan_window(video, start, span):
    """Read one stretch. The first and last pitch views come back too, to join stretches."""
    video = Path(video)
    folder = video.parent / f"scan-frames-{int(start):06d}"
    try:
        frames, raw = _window(video, folder, start, span)
        bars = [_reading(row) for row in read_bars(frames)]
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    size = PITCH_W * PITCH_H
    moved, _ = _motion(raw, start, None)
    return {"start": start, "bars": bars, "motion": moved,
            "first": raw[:size], "last": raw[len(raw) - len(raw) % size - size:len(raw) - len(raw) % size]}


def assemble(duration, parts):
    """Join the stretches, in time order, into one scan."""
    size = PITCH_W * PITCH_H
    readings, motion = [], []
    last_pitch = None
    for part in sorted(parts, key=lambda row: row["start"]):
        moved = part["motion"]
        if moved and last_pitch and len(part["first"]) == size:
            # the movement across the join, which neither stretch could see alone
            moved[0]["motion"] = round(sum(abs(a - b) for a, b in zip(part["first"], last_pitch)) / size, 2)
        motion.extend(moved)
        if len(part["last"]) == size:
            last_pitch = part["last"]
        for index, bar in enumerate(part["bars"]):
            if bar is None:
                continue
            t = round(part["start"] + index / BAR_FPS, 2)
            last = readings[-1] if readings else None
            if last and t - last["t_last"] <= 1.5 / BAR_FPS and all(last[k] == bar[k] for k in bar):
                last["t_last"], last["n"] = t, last["n"] + 1
            else:
                readings.append({"t": t, "t_last": t, "n": 1, **bar})
    return {"version": VERSION, "duration": duration, "readings": readings, "peaks": _peaks(motion)}


def scan_source(video, window=600, progress=None):
    """Walk the local match video. Returns its bar readings and motion peaks.

    readings are rows of {t, t_last, n, team, runs, wickets, over, batters,
    bowler}: one row for each unbroken run of the same reading. peaks are the
    strongest pitch movements, one of which is usually each ball.
    """
    duration = probe(video)["duration"]
    parts = []
    todo = windows(duration, window)
    for start, span in todo:
        parts.append(scan_window(video, start, span))
        if progress:
            progress(len(parts) / len(todo))
    return assemble(duration, parts)
