"""Cut the landing page's shots from a match: uv run python tools/landing_shots.py <match id> <moment id> ...

Each moment named becomes web/public/reel/shot-NN.mp4 and its .jpg, in the order given: four seconds round the
ball, close on the batter, with the 4, 6 or OUT a reel puts on it, and without the score bar and its names.
The match has to be on this machine with its moments found, and each moment looked at (it has `across`).
The landing page plays ten.
"""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api import media, store  # noqa: E402
from cricreel.highlights.plan import TAG_AFTER, TAGS  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "web" / "public" / "reel"
CARD = (480, 790)            # a card on the landing page, at twice its size
TAKE = 0.61                  # how much of the picture's height a shot keeps: the batter fills the card
BAR = 0.83                   # the score bar starts this far down the picture, and nothing under it is kept
BEFORE, AFTER = 1.5, 2.5     # seconds each side of the ball
REACH = 0.16                 # a batter further than this from the stumps is not the one on strike


def region(row, width, height):
    """The part of the wide picture a shot keeps, as x, y, w, h: a card's shape round the batter."""
    h = int(height * TAKE)
    w = int(h * CARD[0] / CARD[1])
    striker = row.get("striker")
    lean = 0.5 * (striker[0] - row["across"]) if striker and abs(striker[0] - row["across"]) < REACH else 0
    cx = (row["across"] + lean) * width
    cy = ((striker[1] if striker else 0.52) - 0.04) * height
    x = int(min(max(cx - w / 2, 0), width - w))
    y = int(min(max(cy - h * 0.52, 0), height * BAR - h))
    return x, y, w, h


def badge(word, scratch):
    """The word as a reel writes it, made the size of a card."""
    dest = scratch / f"tag-{word}.png"
    whole = media._write_tag_png(word, "top", scratch / f"tag-{word}-whole.png")
    Image.open(whole).resize((CARD[0], int(1920 * CARD[0] / 1080)), Image.LANCZOS).crop((0, 0, *CARD)).save(dest)
    return dest


def cut(src, size, row, number, badges):
    word = TAGS[row["kind"]]
    x, y, w, h = region(row, *size)
    video, still = OUT / f"shot-{number:02d}.mp4", OUT / f"shot-{number:02d}.jpg"
    look = (f"[0:v]crop={w}:{h}:{x}:{y},scale={CARD[0]}:{CARD[1]}:flags=lanczos,unsharp=5:5:0.6,fps=30[v];"
            f"[v][1:v]overlay=0:0:enable='gte(t,{BEFORE + TAG_AFTER})',format=yuv420p[o]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{row['ball'] - BEFORE:.3f}", "-t", str(BEFORE + AFTER), "-i", str(src),
                    "-loop", "1", "-i", str(badges[word]), "-filter_complex", look, "-map", "[o]", "-an", "-t", str(BEFORE + AFTER),
                    "-c:v", "libx264", "-preset", "slow", "-crf", "27", "-profile:v", "main", "-movflags", "+faststart", str(video)], check=True)
    # The picture shown until the clip loads: just after the ball, with the word on.
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(BEFORE + TAG_AFTER + 0.05), "-i", str(video), "-frames:v", "1", "-q:v", "5", str(still)], check=True)
    return video.name, word, f"{video.stat().st_size // 1024} KB"


def main(project_id, ids):
    rows = {row["id"]: row for row in store.load_highlights(project_id)}
    missing = [i for i in ids if i not in rows or rows[i].get("across") is None or not rows[i].get("ball")]
    if missing:
        sys.exit(f"Not found, or not looked at yet: {', '.join(missing)}")
    src = store.source_path(project_id)
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(src)],
                           capture_output=True, text=True, check=True).stdout.strip()
    size = tuple(int(n) for n in probe.split(",")[:2])
    scratch = store.folder_for(project_id) / "landing"
    scratch.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    badges = {word: badge(word, scratch) for word in {TAGS[rows[i]["kind"]] for i in ids}}
    with ThreadPoolExecutor(4) as pool:
        for line in pool.map(lambda job: cut(src, size, rows[job[1]], job[0], badges), enumerate(ids, 1)):
            print(*line)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
