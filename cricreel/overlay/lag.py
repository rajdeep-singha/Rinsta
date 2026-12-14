"""Watch a short stretch of a match and record when the score bar changes.

The bar is updated by a person, so it moves after the ball. This measures
that gap: a jump in movement on the pitch, then the next change in the bar.
"""
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

from cricreel.overlay.bar import parse_bar
from cricreel.overlay.vision import read_frames
from cricreel.run import run, ytdlp


def clock(text):
    parts = str(text).split(":")
    nums = [float(p) for p in parts]
    if len(nums) == 3:
        return nums[0] * 3600 + nums[1] * 60 + nums[2]
    if len(nums) == 2:
        return nums[0] * 60 + nums[1]
    return nums[0]


def download_section(url, start, end, dest):
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    proc = run(
        ytdlp("--download-sections", f"*{start:.3f}-{end:.3f}", "--force-keyframes-at-cuts",
         "-f", "bv*[height<=720][vcodec^=avc1]+ba/b", "--merge-output-format", "mp4",
         "-o", str(dest), url),
        capture_output=True, text=True, timeout=600,
    )
    if proc.returncode != 0 or not dest.exists():
        tail = [line for line in (proc.stderr or "").splitlines() if line.strip() and "frame=" not in line]
        raise RuntimeError(tail[-1] if tail else "Could not download that stretch.")
    return dest


def _frames(video, folder, fps):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    pattern = str(folder / "f_%04d.jpg")
    proc = run(
        ["ffmpeg", "-y", "-i", str(video), "-vf", f"fps={fps}", "-q:v", "3", pattern],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError("Could not read frames from that stretch.")
    return sorted(folder.glob("f_*.jpg"))


def _changed(prev, crop, threshold):
    if prev is None:
        return True
    diff = ImageChops.difference(prev, crop)
    return ImageStat.Stat(diff).mean[0] > threshold


def _crop(path):
    image = Image.open(path).convert("RGB")
    w, h = image.size
    bar = image.crop((0, int(h * 0.82), w, h)).resize((96, 18))
    pitch = image.crop((int(w * 0.30), int(h * 0.35), int(w * 0.70), int(h * 0.78))).resize((48, 32))
    return bar, pitch


def _key(row):
    if row.get("runs") is None or not row.get("batters"):
        return None
    batters = tuple((b["name"], b["runs"], b["balls"]) for b in row["batters"])
    bowler = row.get("bowler") or {}
    bowl = (bowler.get("name"), bowler.get("wickets"), bowler.get("runs"), bowler.get("overs"))
    return (row["runs"], row["wickets"], row["over"], batters, bowl)


def settled(readings):
    """Keep a reading only once the same score has been read twice running.

    A single odd reading, usually a 0 read as the letter O, does not count.
    """
    states, pending, current = [], None, None
    for row in readings:
        key = _key(row)
        if key is None:
            pending = None
            continue
        if key == pending and key != current:
            current = key
            states.append(row)
        pending = key
    return states


def sample_frames(frames, start, fps, prev_bar=None, prev_pitch=None):
    """Read one run of frames into bar readings and per-frame pitch movement.

    start is the match time, in seconds, of the first frame. prev_bar and
    prev_pitch carry the last frame of an earlier run, so a scan that walks a
    match window by window stays continuous across the seams. The returned
    pair of crops lets the next run pick up where this one left off.
    """
    changed, motion = [], []
    for index, path in enumerate(frames):
        bar, pitch = _crop(path)
        t = round(start + index / fps, 2)
        moved = 0.0 if prev_pitch is None else ImageStat.Stat(ImageChops.difference(prev_pitch, pitch)).mean[0]
        motion.append({"t": t, "motion": round(moved, 2)})
        if _changed(prev_bar, bar, 4):
            changed.append((t, path))
        prev_bar, prev_pitch = bar, pitch
    readings = []
    if changed:
        seen = read_frames([path for _, path in changed])
        by_file = {str(Path(row["file"])): row for row in seen}
        for t, path in changed:
            row = by_file.get(str(path))
            if not row:
                continue
            bar = parse_bar(row["lines"])
            item = bar.to_dict()
            item["t"] = t
            readings.append(item)
    return readings, motion, prev_bar, prev_pitch


def sample(video, start, fps=2):
    """Bar readings at each change, and the pitch movement of every frame.

    start is the match time, in seconds, where the downloaded stretch begins.
    """
    video = Path(video)
    frames = _frames(video, video.parent / "lag-frames", fps)
    readings, motion, _, _ = sample_frames(frames, start, fps)
    peaks = _peaks(motion)
    return {"states": settled(readings), "readings": readings, "peaks": peaks, "frames": len(frames)}


def _peaks(motion, min_gap=1.5):
    """The strongest movement in each short stretch. A ball is usually one of these."""
    if len(motion) < 3:
        return []
    kept = []
    for i in range(1, len(motion) - 1):
        value = motion[i]["motion"]
        if value < 8:
            continue
        if value >= motion[i - 1]["motion"] and value >= motion[i + 1]["motion"]:
            if kept and motion[i]["t"] - kept[-1]["t"] < min_gap:
                if value > kept[-1]["motion"]:
                    kept[-1] = motion[i]
                continue
            kept.append(motion[i])
    return kept
