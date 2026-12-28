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
    # One short word in a badge: 4, 6 or OUT.
    "tag": [
        Path("/System/Library/Fonts/Supplemental/Arial Black.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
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
    if style == "tag":
        return _write_tag_png(" ".join((text or "").split()), position, dest)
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


TAG_RED = (214, 40, 48, 240)      # OUT
TAG_GOLD = (245, 200, 66, 245)    # a boundary


def _write_tag_png(text, position, dest):
    """A badge with one short word: OUT in white on red, anything else in black on gold."""
    image = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    if text:
        draw = ImageDraw.Draw(image)
        out = text.upper() == "OUT"
        font = _font(150, "tag")
        left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
        pad_x, pad_y = 64, 34
        width = min(980, max(right - left + pad_x * 2, 260))
        height = bottom - top + pad_y * 2
        x0, y0 = (1080 - width) / 2, _block_top(position, height)
        draw.rounded_rectangle((x0 + 6, y0 + 8, x0 + width + 6, y0 + height + 8), radius=40, fill=(0, 0, 0, 110))
        draw.rounded_rectangle((x0, y0, x0 + width, y0 + height), radius=40, fill=TAG_RED if out else TAG_GOLD)
        draw.text(((1080 - (right - left)) / 2 - left, y0 + pad_y - top), text, font=font,
                  fill=(255, 255, 255, 255) if out else (14, 14, 16, 255))
    dest.parent.mkdir(parents=True, exist_ok=True)
    image.save(dest)
    return dest


# A built reel ends on a card: "made with" and the logo on a dark ground. It has no sound.
OUTRO_SECONDS = 2.5
OUTRO_LOGO = config.ROOT / "assets" / "rinsta-logo.png"   # drawn for the word RINSTA; any other word is written out


def write_outro_png(text, dest):
    """The reel's last card: 'made with' over the logo, or over the word when it is not RINSTA, on a dark ground."""
    dest = Path(dest)
    image = Image.new("RGB", (1080, 1920), (11, 12, 16))
    draw = ImageDraw.Draw(image)
    word = (text or "").strip().upper()

    def line(words, font, gap, y, fill):
        width = sum(draw.textlength(letter, font=font) for letter in words) + gap * max(len(words) - 1, 0)
        x = (1080 - width) / 2
        for letter in words:
            draw.text((x, y), letter, font=font, fill=fill)
            x += draw.textlength(letter, font=font) + gap

    if word == "RINSTA" and OUTRO_LOGO.exists():
        logo = Image.open(OUTRO_LOGO).convert("RGBA").resize((460, 460), Image.LANCZOS)
        line("MADE WITH", _font(44, "classic"), 10, 650, (170, 174, 184))
        image.paste(logo, (310, 750), logo)
    else:
        line("MADE WITH", _font(44, "classic"), 10, 800, (170, 174, 184))
        line(word, _font(150, "classic"), 22, 880, (255, 255, 255))
    dest.parent.mkdir(parents=True, exist_ok=True)
    image.save(dest)
    return dest


def export_vertical(src, dest, start, end, caption="", caption_position="bottom",
                    caption_style="classic", person="", effect="none", song=None, x=0.5,
                    wide_at=None, caption_at=None):
    """x is where across the wide picture the tall cut is taken: 0 hard left, 0.5 the middle, 1 hard right.

    wide_at: seconds into the clip from which the whole wide picture is shown, over a blur of itself,
    so a fielder anywhere in the picture is in the reel. None keeps the tall cut throughout.
    caption_at: seconds into the clip at which the words come on. None has them on throughout.
    """
    src, dest = Path(src), Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if end <= start:
        raise MediaError("The clip has to end after it starts.")
    duration = end - start
    caption_png = dest.with_suffix(".caption.png")
    tall = f"crop=ih*9/16:ih:(iw-ow)*{min(1.0, max(0.0, x)):.3f}:0,scale=1080:1920,setsar=1"
    wide = wide_at is not None and 0 <= wide_at < duration

    cmd = ["ffmpeg", "-y", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(src)]
    inputs, graph = 1, []
    if wide:
        graph += [
            "[0:v]split=3[tallin][widein][blurin]",
            f"[tallin]{tall}[tall]",
            "[blurin]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=24:2,"
            "eq=brightness=-0.10,setsar=1[blur]",
            "[widein]scale=1080:-2,setsar=1[whole]",
            "[blur][whole]overlay=0:(H-h)/2[wide]",
            f"[tall][wide]overlay=0:0:enable='gte(t,{wide_at:.3f})'[pic]",
        ]
    else:
        graph.append(f"[0:v]{tall}[pic]")
    last, heard = "[pic]", "0:a?"
    if effect == "fade":
        fade_out = max(0, duration - 0.4)
        graph.append(f"{last}fade=t=in:st=0:d=0.35,fade=t=out:st={fade_out:.3f}:d=0.35[faded]")
        last = "[faded]"
    if caption.strip():
        write_caption_png(
            caption.strip(), caption_position or "bottom", caption_png,
            style=caption_style or "classic", person=person or "",
        )
        cmd += ["-loop", "1", "-t", f"{duration:.3f}", "-i", str(caption_png)]
        when = f":enable='gte(t,{caption_at:.3f})'" if caption_at is not None and 0 < caption_at < duration else ""
        graph.append(f"{last}[{inputs}:v]overlay=0:0{when}[worded]")
        last, inputs = "[worded]", inputs + 1
    if song:
        cmd += ["-i", str(song)]
        graph.append(f"[{inputs}:a]volume=0.22,aloop=loop=-1:size=2000000000[song]")
        graph.append("[0:a][song]amix=inputs=2:duration=first:dropout_transition=0[mixed]")
        heard, inputs = "[mixed]", inputs + 1

    cmd += ["-filter_complex", ";".join(graph), "-map", last, "-map", heard]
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
    seconds: the song is gone by then, and the card is silent.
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
    # Silence after the song, so the sound is as long as the picture when a card follows.
    chain += f",atrim=0:{seconds:.3f},afade=t=out:st={seconds - fade:.3f}:d={fade:.3f},apad"
    if match_volume > 0 and _has_audio(video):
        chain += (f"[song];[0:a]{_STEREO},volume={match_volume:.2f}[game];"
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


def merge_vertical(paths, dest, outro=""):
    """Join the clips into one reel. Nothing is written over the cricket.

    outro is the word for the silent end card that follows the last clip. Empty for no card.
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

    outro_png = dest.with_suffix(".outro.png")
    word = (outro or "").strip()
    if word:
        filters.append(f"{''.join(concat_in)}concat=n={len(paths)}:v=1:a=1[body][bodya]")
        write_outro_png(word, outro_png)
        cmd += ["-loop", "1", "-framerate", "30", "-t", f"{OUTRO_SECONDS:.3f}", "-i", str(outro_png)]
        filters.append(f"[{next_input}:v]scale=1080:1920,setsar=1,fps=30,format=yuv420p,fade=t=in:st=0:d=0.3[endv]")
        cmd += ["-f", "lavfi", "-t", f"{OUTRO_SECONDS:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        filters.append(f"[{next_input + 1}:a]{_STEREO}[enda]")
        filters.append("[body][bodya][endv][enda]concat=n=2:v=1:a=1[v][a]")
    else:
        filters.append(f"{''.join(concat_in)}concat=n={len(paths)}:v=1:a=1[v][a]")
    cmd += [
        "-filter_complex", ";".join(filters),
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart", str(dest),
    ]
    proc = run(cmd, capture_output=True, text=True)
    outro_png.unlink(missing_ok=True)
    if proc.returncode != 0 or not dest.exists():
        raise MediaError("Could not merge those clips.")
    return dest
