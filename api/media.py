"""Download, probe, and cut a vertical clip."""
import subprocess
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from cricreel import config
from cricreel.run import can_retry_with_proxy, run, ytdlp
from cricreel.video import MediaError, probe  # noqa: F401

FONTS = {
    "classic": [
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
        Path("/Library/Fonts/Arial.ttf"),
    ],
    "boxed": [
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
    ],
    "outline": [
        Path("/System/Library/Fonts/Supplemental/Impact.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial Black.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    ],
    "highlight": [
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
    ],
    "bar": [
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        Path("/System/Library/Fonts/Supplemental/Georgia Bold.ttf"),
    ],
}
# On a Linux server the Mac fonts are not there. Liberation Sans has Arial's
# widths, so captions wrap the same way.
_LINUX = [
    Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
]
for _paths in FONTS.values():
    _paths.extend(_LINUX)
STYLES = set(FONTS)


def title_for(url):
    proc = run(
        ytdlp("--skip-download",
         "--print", "title", url),
        capture_output=True, text=True, timeout=60,
    )
    title = (proc.stdout or "").strip().splitlines()
    return title[0] if proc.returncode == 0 and title else url


DOWNLOAD_SECONDS = 100 * 60


def download(url, dest):
    """The whole match, once. Tries the cheap way first: see cricreel.run.ytdlp."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tall = config.YT_MAX_HEIGHT
    formats = (f"bv*[height<={tall}][vcodec^=avc1]+ba/b[height<={tall}]/b", f"bv*[height<={tall}]+ba/b")
    # A long match is thousands of pieces. Eight at a time is several times quicker than one.
    speed = ("--concurrent-fragments", "8", "--retries", "5", "--fragment-retries", "10")
    stop = time.monotonic() + DOWNLOAD_SECONDS
    said = ""
    for proxy in ((None, True) if can_retry_with_proxy() else (None,)):
        for fmt in formats:
            left = stop - time.monotonic()
            if left < 60:
                raise MediaError("The download took too long. Open the link again to carry on.")
            try:
                proc = run(
                    ytdlp(*speed, "-f", fmt, "--merge-output-format", "mp4", "-o", str(dest), url, proxy=proxy),
                    capture_output=True, text=True, timeout=left,
                )
            except subprocess.TimeoutExpired:
                raise MediaError("The download took too long. Open the link again to carry on.")
            if proc.returncode == 0 and dest.exists():
                return dest
            tail = [line for line in (proc.stderr or "").splitlines() if line.strip()]
            said = tail[-1] if tail else said
    raise MediaError(said or "Could not download that video.")


def frame(src, dest, t, width=640):
    """One still from the video at t seconds, for a poster card."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    proc = run(
        ["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0.0, t):.2f}", "-i", str(src),
         "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "4", str(dest)],
        capture_output=True, text=True,
    )
    if proc.returncode != 0 or not dest.exists():
        raise MediaError("Could not read that frame.")
    return dest


def _font(size, style="classic"):
    for path in FONTS.get(style) or FONTS["classic"]:
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def _wrap(draw, text, font, width):
    words = (text or "").split()
    lines, current = [], ""
    for word in words:
        trial = f"{current} {word}".strip()
        if draw.textlength(trial, font=font) <= width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _block_top(position, block_h):
    if position == "top":
        return 140
    if position == "center":
        return (1920 - block_h) // 2
    return 1920 - block_h - 180


def write_caption_png(text, position, dest, style="classic", person=""):
    dest = Path(dest)
    style = style if style in STYLES else "classic"
    image = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    sizes = {"classic": 54, "boxed": 50, "outline": 64, "highlight": 54, "bar": 48}
    font = _font(sizes[style], style)
    max_width = 860 if style in {"boxed", "bar"} else 920
    lines = _wrap(draw, text, font, max_width)
    if not lines and not (style == "bar" and (person or "").strip()):
        dest.parent.mkdir(parents=True, exist_ok=True)
        image.save(dest)
        return dest

    line_h = 78 if style == "outline" else 68
    text_h = line_h * max(len(lines), 1)
    name = (person or "").strip()
    name_font = _font(28, "classic") if style == "bar" and name else None
    name_h = 40 if name_font else 0

    if style == "bar":
        pad_y = 28
        block_h = text_h + name_h + pad_y * 2
        y = _block_top(position, block_h)
        draw.rectangle((0, y, 1080, y + block_h), fill=(8, 8, 10, 210))
        cursor = y + pad_y
        if name_font:
            nw = draw.textlength(name, font=name_font)
            draw.text(((1080 - nw) / 2, cursor), name, font=name_font, fill=(232, 196, 92, 255))
            cursor += name_h
        for line in lines:
            w = draw.textlength(line, font=font)
            draw.text(((1080 - w) / 2, cursor), line, font=font, fill=(255, 255, 255, 255))
            cursor += line_h
    elif style == "boxed":
        pad_x, pad_y = 36, 22
        widths = [draw.textlength(line, font=font) for line in lines] or [0]
        block_w = min(980, max(widths) + pad_x * 2)
        block_h = text_h + pad_y * 2
        y = _block_top(position, block_h)
        x0 = (1080 - block_w) / 2
        draw.rounded_rectangle((x0, y, x0 + block_w, y + block_h), radius=22, fill=(10, 10, 12, 200))
        cursor = y + pad_y
        for line in lines:
            w = draw.textlength(line, font=font)
            draw.text(((1080 - w) / 2, cursor), line, font=font, fill=(255, 255, 255, 255))
            cursor += line_h
    else:
        y = _block_top(position, text_h)
        fill = (245, 214, 90, 255) if style == "highlight" else (255, 255, 255, 255)
        for line in lines:
            w = draw.textlength(line, font=font)
            x = (1080 - w) / 2
            if style == "outline":
                draw.text(
                    (x, y), line, font=font, fill=fill,
                    stroke_width=6, stroke_fill=(0, 0, 0, 255),
                )
            else:
                draw.text((x + 3, y + 3), line, font=font, fill=(0, 0, 0, 180))
                draw.text((x, y), line, font=font, fill=fill)
            y += line_h

    dest.parent.mkdir(parents=True, exist_ok=True)
    image.save(dest)
    return dest


def write_mark_png(text, dest):
    """The reel's watermark: one word, top right, inside the part a 4:5 feed crop keeps."""
    dest = Path(dest)
    image = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    font = _font(46, "classic")
    letters = (text or "").strip().upper()
    gap = 7  # letter spacing, so the word reads as a mark and not as a caption
    width = sum(draw.textlength(letter, font=font) for letter in letters) + gap * max(len(letters) - 1, 0)
    x, y = 1080 - 56 - width, 330
    for letter in letters:
        draw.text((x + 2, y + 2), letter, font=font, fill=(0, 0, 0, 110))
        draw.text((x, y), letter, font=font, fill=(255, 255, 255, 215))
        x += draw.textlength(letter, font=font) + gap
    dest.parent.mkdir(parents=True, exist_ok=True)
    image.save(dest)
    return dest


# A built reel ends on a card: the mark's word on a dark ground, and a voice saying "Made with Rinsta".
# The voice is a recording in the repo. Put another file in its place to change it; with no file the card is silent.
OUTRO_SECONDS = 2.5
OUTRO_VOICE = config.ROOT / "assets" / "made-with-rinsta.m4a"
OUTRO_VOICE_AT = 0.4   # the card is up for this long before the voice


def write_outro_png(text, dest):
    """The reel's last card: 'made with' over the mark's word, in the middle of a dark ground."""
    dest = Path(dest)
    image = Image.new("RGB", (1080, 1920), (11, 12, 16))
    draw = ImageDraw.Draw(image)

    def line(words, font, gap, y, fill):
        width = sum(draw.textlength(letter, font=font) for letter in words) + gap * max(len(words) - 1, 0)
        x = (1080 - width) / 2
        for letter in words:
            draw.text((x, y), letter, font=font, fill=fill)
            x += draw.textlength(letter, font=font) + gap

    line("MADE WITH", _font(44, "classic"), 10, 800, (170, 174, 184))
    line((text or "").strip().upper(), _font(150, "classic"), 22, 880, (255, 255, 255))
    dest.parent.mkdir(parents=True, exist_ok=True)
    image.save(dest)
    return dest


def export_vertical(src, dest, start, end, caption="", caption_position="bottom",
                    caption_style="classic", person="", effect="none", song=None, x=0.5):
    """x is where across the wide picture the tall cut is taken: 0 hard left, 0.5 the middle, 1 hard right."""
    src, dest = Path(src), Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if end <= start:
        raise MediaError("The clip has to end after it starts.")
    duration = end - start
    caption_png = dest.with_suffix(".caption.png")
    filters = [f"crop=ih*9/16:ih:(iw-ow)*{min(1.0, max(0.0, x)):.3f}:0", "scale=1080:1920"]
    if effect == "fade":
        fade_out = max(0, duration - 0.4)
        filters.append("fade=t=in:st=0:d=0.35")
        filters.append(f"fade=t=out:st={fade_out:.3f}:d=0.35")
    vf = ",".join(filters)

    cmd = ["ffmpeg", "-y", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(src)]
    if caption.strip():
        write_caption_png(
            caption.strip(), caption_position or "bottom", caption_png,
            style=caption_style or "classic", person=person or "",
        )
        cmd += ["-loop", "1", "-i", str(caption_png)]
    if song:
        cmd += ["-i", str(song)]

    if caption.strip() and song:
        cmd += [
            "-filter_complex",
            f"[0:v]{vf}[base];[base][1:v]overlay=0:0[v];"
            f"[2:a]volume=0.22,aloop=loop=-1:size=2000000000[song];"
            f"[0:a][song]amix=inputs=2:duration=first:dropout_transition=0[a]",
            "-map", "[v]", "-map", "[a]",
        ]
    elif caption.strip():
        cmd += [
            "-filter_complex",
            f"[0:v]{vf}[base];[base][1:v]overlay=0:0[v]",
            "-map", "[v]", "-map", "0:a?",
        ]
    elif song:
        cmd += [
            "-filter_complex",
            f"[0:v]{vf}[v];"
            f"[1:a]volume=0.22,aloop=loop=-1:size=2000000000[song];"
            f"[0:a][song]amix=inputs=2:duration=first:dropout_transition=0[a]",
            "-map", "[v]", "-map", "[a]",
        ]
    else:
        cmd += ["-vf", vf, "-map", "0:v", "-map", "0:a?"]

    cmd += [
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart", str(dest),
    ]
    proc = run(cmd, capture_output=True, text=True)
    if caption_png.exists():
        caption_png.unlink()
    if proc.returncode != 0 or not dest.exists():
        raise MediaError("Could not cut that clip.")
    return dest


def _has_audio(path):
    proc = run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=index", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True,
    )
    return proc.returncode == 0 and bool((proc.stdout or "").strip())


_STEREO = "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"


def add_music(video, song, dest, offset=0.0, volume=0.8, match_volume=1.0, tail=0.0):
    """Lay a song under a finished reel. The picture is copied, not cut again.

    offset is where in the song the reel begins. Below zero, the reel runs for
    that long before the song comes in. A song shorter than the reel goes round
    again, and it fades out under the last moment. tail is the end card's
    seconds: the song is gone by then, and the card's voice is left as it is.
    """
    video, song, dest = Path(video), Path(song), Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    whole = probe(video)["duration"]
    tail = min(max(0.0, tail), whole / 2)
    seconds = whole - tail
    cmd = ["ffmpeg", "-y", "-i", str(video), "-stream_loop", "-1"]
    if offset > 0:
        cmd += ["-ss", f"{offset:.3f}"]
    cmd += ["-i", str(song)]
    fade = min(1.5, seconds / 4)
    # A song that goes round again starts its clock again too. Counting its samples gives it one clock,
    # so it is cut and faded where the reel ends and not a lap later.
    chain = f"[1:a]{_STEREO},asetpts=N/SR/TB,volume={max(0.0, volume):.2f}"
    if offset < 0:
        chain += f",adelay={int(round(-offset * 1000))}:all=1"
    chain += f",atrim=0:{seconds:.3f},afade=t=out:st={seconds - fade:.3f}:d={fade:.3f}"
    if (match_volume > 0 or tail) and _has_audio(video):
        level = f"volume='if(lt(t,{seconds:.3f}),{match_volume:.2f},1)':eval=frame" if tail else f"volume={match_volume:.2f}"
        chain += (f"[song];[0:a]{_STEREO},{level}[game];"
                  f"[game][song]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[a]")
    else:
        chain += ",alimiter=limit=0.95[a]"
    cmd += [
        "-filter_complex", chain, "-map", "0:v", "-map", "[a]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-t", f"{whole:.3f}", "-movflags", "+faststart", str(dest),
    ]
    proc = run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not dest.exists():
        raise MediaError("Could not add the music.")
    return dest


def merge_vertical(paths, dest, mark="", outro=0.0):
    """Join the clips into one reel. mark is a word to put in its corner, on every frame.

    outro is how many seconds of end card to add after the last clip: the mark's word, and the voice.
    """
    paths = [Path(path) for path in paths]
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not paths:
        raise MediaError("Add a clip to build the reel.")
    for path in paths:
        if not path.exists():
            raise MediaError("Cut every clip in the merge list first.")

    cmd = ["ffmpeg", "-y"]
    filters = []
    concat_in = []
    silent_inputs = []
    for path in paths:
        cmd += ["-i", str(path)]
        if not _has_audio(path):
            silent_inputs.append(probe(path)["duration"])

    next_input = len(paths)
    silent_at = 0
    for i, path in enumerate(paths):
        filters.append(
            f"[{i}:v]scale=1080:1920,setsar=1,fps=30,format=yuv420p[v{i}]"
        )
        if _has_audio(path):
            filters.append(
                f"[{i}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[a{i}]"
            )
        else:
            duration = silent_inputs[silent_at]
            silent_at += 1
            cmd += [
                "-f", "lavfi", "-t", f"{duration:.3f}",
                "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            ]
            filters.append(
                f"[{next_input}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[a{i}]"
            )
            next_input += 1
        concat_in.append(f"[v{i}][a{i}]")

    mark_png, outro_png = dest.with_suffix(".mark.png"), dest.with_suffix(".outro.png")
    ends = bool((mark or "").strip()) and outro > 0
    picture, sound = ("[body]", "[bodya]") if ends else ("[v]", "[a]")
    if (mark or "").strip():
        write_mark_png(mark, mark_png)
        cmd += ["-i", str(mark_png)]
        # One still picture: the overlay holds its last frame for the whole reel.
        filters.append(f"{''.join(concat_in)}concat=n={len(paths)}:v=1:a=1[joined]{sound}")
        filters.append(f"[joined][{next_input}:v]overlay=0:0,format=yuv420p{picture}")
        next_input += 1
    else:
        filters.append(f"{''.join(concat_in)}concat=n={len(paths)}:v=1:a=1{picture}{sound}")
    if ends:
        write_outro_png(mark, outro_png)
        cmd += ["-loop", "1", "-framerate", "30", "-t", f"{outro:.3f}", "-i", str(outro_png)]
        filters.append(f"[{next_input}:v]scale=1080:1920,setsar=1,fps=30,format=yuv420p,fade=t=in:st=0:d=0.3[endv]")
        if OUTRO_VOICE.exists():
            cmd += ["-i", str(OUTRO_VOICE)]
            filters.append(f"[{next_input + 1}:a]{_STEREO},adelay={int(OUTRO_VOICE_AT * 1000)}:all=1,apad,atrim=0:{outro:.3f}[enda]")
        else:
            cmd += ["-f", "lavfi", "-t", f"{outro:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
            filters.append(f"[{next_input + 1}:a]{_STEREO}[enda]")
        filters.append("[body][bodya][endv][enda]concat=n=2:v=1:a=1[v][a]")
    cmd += [
        "-filter_complex", ";".join(filters),
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart", str(dest),
    ]
    proc = run(cmd, capture_output=True, text=True)
    mark_png.unlink(missing_ok=True)
    outro_png.unlink(missing_ok=True)
    if proc.returncode != 0 or not dest.exists():
        raise MediaError("Could not merge those clips.")
    return dest
