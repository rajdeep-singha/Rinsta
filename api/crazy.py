"""The crazy edit: a reel cut loud, for someone scrolling.

A plain reel is the cricket with 4, 6 or OUT on it. A crazy one opens on a
frozen frame of the best shot under a huge 6 and STOP SCROLLING, then the
player's name. Each clip is short and carries a line across the top (WATCH
THIS..., AGAIN?!). As the bat meets the ball the picture flashes white and
punches in, a ring and sparks burst from the batter, and a word lands: SIX!,
BOOM!, WICKET!. After the last clip the best balls come round again, fast, under
REPLAY THE CARNAGE, and a card asks for a rating.

cricreel.highlights.plan says which line and which word go on which clip. This
file only draws them and has ffmpeg lay them over the video: the times are the
ball's, found the same way as for every other reel.
"""
import math
import random
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from api import media
from cricreel import config
from cricreel.run import run
from cricreel.video import MediaError

W, H, FPS = 1080, 1920, 30
FONT = config.ROOT / "assets" / "fonts" / "Anton-Regular.ttf"   # tall and heavy, open licence: assets/fonts/OFL.txt
TINTS = {"gold": (255, 204, 36), "red": (240, 58, 44), "cyan": (58, 214, 244), "white": (255, 255, 255)}
NIGHT = (10, 13, 26)        # the ground of a card
HOOK_Y, WORD_Y = 150, 262   # where the line and the word sit: under the phone's own top bar
BURST = 0.7                 # seconds the flash, ring and sparks last
PUNCH = 0.10                # how far the picture punches in on the ball
SPOT = (0.5, 0.56)          # where the batter is taken to be when nobody has looked


def _font(size):
    if FONT.exists():
        return ImageFont.truetype(str(FONT), size)
    return media._font(size, "outline")


def _fit(text, size, width=W - 90):
    """The font at `size`, or smaller if the words would not fit across."""
    font = _font(size)
    wide = font.getlength(text)
    return font if wide <= width else _font(max(24, int(size * width / wide)))


def _words(image, text, size, y, fill, stroke=None, glow=None, alpha=255):
    """Write one centred line with its top at y: a black edge, a soft shadow, and a glow of its own colour if asked."""
    if not text:
        return
    font = _fit(text, size)
    stroke = max(3, font.size // 14) if stroke is None else stroke
    left, top, right, bottom = font.getbbox(text, stroke_width=stroke)
    x, y = (W - (right - left)) / 2 - left, y - top
    layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    if glow:
        draw.text((x, y), text, font=font, fill=(*glow, 150), stroke_width=stroke + 10, stroke_fill=(*glow, 150))
        layer = layer.filter(ImageFilter.GaussianBlur(18))
        draw = ImageDraw.Draw(layer)
    draw.text((x + 5, y + 7), text, font=font, fill=(0, 0, 0, 150), stroke_width=stroke, stroke_fill=(0, 0, 0, 150))
    draw.text((x, y), text, font=font, fill=(*fill, 255), stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
    if alpha < 255:
        layer.putalpha(layer.getchannel("A").point(lambda value: value * alpha // 255))
    image.alpha_composite(layer)


def _clear():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def hook_png(text, dest):
    """The line across the top of a clip."""
    image = _clear()
    _words(image, text, 84, HOOK_Y, TINTS["white"])
    image.save(dest)
    return dest


def word_png(text, tint, dest, scale=1.0, y=WORD_Y):
    """The word that lands on the ball, in its colour."""
    image = _clear()
    _word(image, text, tint, scale, y)
    image.save(dest)
    return dest


def _word(image, text, tint, scale=1.0, y=WORD_Y, alpha=255):
    size = int(200 * scale)
    # It grows from its middle, so a big one does not slide down the picture.
    _words(image, text, size, y - (size - 200) * 0.55, TINTS.get(tint, TINTS["gold"]), glow=TINTS.get(tint, TINTS["gold"]), alpha=alpha)


def _ease(u):
    return 1 - (1 - u) ** 3


def burst_pngs(folder, spot, tint, word="", seed=0, y=WORD_Y):
    """The frames of a burst, from the ball: a white flash, a ring opening from the batter, sparks, and the word landing.

    spot is where the batter is in the tall picture, (across, down) as shares of it. Returns how many frames.
    """
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    count = int(round(BURST * FPS))
    colour = TINTS.get(tint, TINTS["gold"])
    cx, cy = spot[0] * W, spot[1] * H
    rng = random.Random(seed)
    sparks = [(rng.uniform(0, math.tau), rng.uniform(0.6, 1.25), rng.choice((TINTS["gold"], TINTS["white"], colour)))
              for _ in range(64)]
    for index in range(count):
        u = index / max(1, count - 1)
        image = _clear()
        soft = _clear()
        draw = ImageDraw.Draw(soft)
        radius, fade = 110 + 470 * _ease(u), (1 - u) ** 1.3
        for angle, reach, spark in sparks:
            near, far = (70 + 380 * _ease(u)) * reach, (70 + 380 * _ease(u)) * reach + 26 + 70 * (1 - u)
            draw.line((cx + near * math.cos(angle), cy + near * math.sin(angle),
                       cx + far * math.cos(angle), cy + far * math.sin(angle)), fill=(*spark, int(245 * fade)), width=10)
        thick = int(12 + 34 * (1 - u))
        draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline=(*colour, int(255 * fade)), width=thick)
        image.alpha_composite(soft.filter(ImageFilter.GaussianBlur(14)))
        image.alpha_composite(soft)
        if u < 0.28:  # the flash: nearly white on the ball, gone in a fifth of a second
            image.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(225 * (1 - u / 0.28)))))
        if word:
            landed = min(1.0, u / 0.42)
            _word(image, word, tint, 1 + 0.85 * (1 - _ease(landed)), y, alpha=int(255 * min(1.0, 0.35 + landed)))
        image.save(folder / f"b_{index:03d}.png", compress_level=1)
    return count


def export_clip(src, dest, start, end, shot=None, x=0.5, spot=None, hook="", word="", tint="gold",
                zoom=1.0, low=False, seed=0):
    """Cut one clip the crazy way. shot is the ball, in match seconds; without one the clip is cut plain with its line.

    x is where the tall cut is taken, as media.export_vertical takes it. spot is the batter in the tall picture.
    zoom holds the picture that much closer throughout, as the replays are. low puts the word in the lower
    part of the picture, where a replay's goes.
    """
    src, dest = Path(src), Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if end <= start:
        raise MediaError("The clip has to end after it starts.")
    duration = end - start
    spot = spot or SPOT
    work = dest.with_suffix(".crazy")
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    at = None if shot is None or not start < shot < end else shot - start
    word_y = 1380 if low else WORD_Y
    try:
        cmd = ["ffmpeg", "-y", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(src)]
        tall = f"crop=ih*9/16:ih:(iw-ow)*{min(1.0, max(0.0, x)):.3f}:0,scale={W}:{H},setsar=1,fps={FPS}"
        z = f"{zoom:.3f}"
        if at is not None:
            # Punches in on the ball and shakes for a moment after it.
            z += f"+{PUNCH}*exp(-pow((on/{FPS}-{at + 0.06:.3f})/0.17\\,2))"
        shake = f"+if(gte(on/{FPS}\\,{at:.3f})\\,12*sin(on*2.3)*exp(-(on/{FPS}-{at:.3f})*6)\\,0)" if at is not None else ""
        graph = [f"[0:v]{tall},zoompan=z='{z}':x='(iw-iw/zoom)*{spot[0]:.3f}{shake}':y='(ih-ih/zoom)*{spot[1]:.3f}'"
                 f":d=1:s={W}x{H}:fps={FPS}[pic]"]
        last, inputs = "[pic]", 1
        if hook:
            cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{duration:.3f}", "-i", str(hook_png(hook, work / "hook.png"))]
            graph.append(f"{last}[{inputs}:v]overlay=0:0[hooked]")
            last, inputs = "[hooked]", inputs + 1
        if at is not None:
            burst_pngs(work, spot, tint, word, seed, word_y)
            cmd += ["-framerate", str(FPS), "-i", str(work / "b_%03d.png")]
            graph.append(f"[{inputs}:v]setpts=PTS+{at:.3f}/TB[burst]")
            graph.append(f"{last}[burst]overlay=0:0:eof_action=pass[burst_on]")
            last, inputs = "[burst_on]", inputs + 1
            if word and at + BURST < duration:
                cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{duration:.3f}", "-i",
                        str(word_png(word, tint, work / "word.png", y=word_y))]
                graph.append(f"{last}[{inputs}:v]overlay=0:0:enable='gte(t,{at + BURST:.3f})'[worded]")
                last, inputs = "[worded]", inputs + 1
        cmd += ["-filter_complex", ";".join(graph), "-map", last, "-map", "0:a?", "-t", f"{duration:.3f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                "-movflags", "+faststart", str(dest)]
        proc = run(cmd, capture_output=True, text=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if proc.returncode != 0 or not dest.exists():
        raise MediaError("Could not cut that clip.")
    return dest


# ---------- the cards: the opening, and the one that asks for a rating ----------

def _stripes(image):
    """Thin slanted stripes over a dark ground, as a card has."""
    draw = ImageDraw.Draw(image)
    for offset in range(-H, W + H, 54):
        draw.line((offset, 0, offset - 560, H), fill=(22, 27, 46), width=18)
    return image


def _rays(centre, colour, count=22):
    """A sunburst from `centre`: wedges of colour that fade to nothing at their point."""
    layer = _clear()
    draw = ImageDraw.Draw(layer)
    reach = math.hypot(W, H)
    for index in range(count):
        a, b = math.tau * index / count, math.tau * (index + 0.5) / count
        draw.polygon([centre, (centre[0] + reach * math.cos(a), centre[1] + reach * math.sin(a)),
                      (centre[0] + reach * math.cos(b), centre[1] + reach * math.sin(b))], fill=(*colour, 96))
    return layer


def _frozen(still, x, spot, close=1.45):
    """A frame of the match as the ground of the opening card: the tall cut, closer in, with the batter lit and
    the rest sunk into night under a sunburst. still is the whole picture; x and spot are the clip's."""
    whole = still.convert("RGB")
    width, height = whole.size
    strip = min(width, round(height * 9 / 16))
    left = round((width - strip) * min(1.0, max(0.0, x)))
    tall = whole.crop((left, 0, left + strip, height))
    box_w, box_h = strip / close, height / close
    cx = min(max(spot[0] * strip, box_w / 2), strip - box_w / 2)
    cy = min(max(spot[1] * height, box_h * 0.6), height - box_h * 0.4)
    tall = tall.crop((round(cx - box_w / 2), round(cy - box_h * 0.6), round(cx + box_w / 2), round(cy + box_h * 0.4)))
    lit = tall.resize((W, H), Image.LANCZOS).convert("RGBA")
    centre = (W / 2 if box_w >= strip else (spot[0] * strip - (cx - box_w / 2)) * W / box_w, H * 0.6)
    night = Image.blend(lit, Image.new("RGBA", (W, H), (*NIGHT, 255)), 0.72)
    night.alpha_composite(_rays(centre, (196, 96, 40)))
    # The batter shows through an oval the size of a person, soft at its edge.
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).ellipse((centre[0] - 300, centre[1] - 430, centre[0] + 300, centre[1] + 470), fill=255)
    night.paste(lit, (0, 0), mask.filter(ImageFilter.GaussianBlur(90)))
    return night


def intro_pngs(still, x, spot, numeral, tint, name, folder):
    """The two frames of the opening card: the numeral over STOP SCROLLING, then the name over THE SHOW BEGINS."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    ground = _frozen(still, x, spot or SPOT)
    first = ground.copy()
    if numeral:
        _words(first, numeral, 760 if len(numeral) == 1 else 430, 150, TINTS.get(tint, TINTS["gold"]),
               stroke=10, glow=TINTS.get(tint, TINTS["gold"]), alpha=235)
    _words(first, "STOP SCROLLING", 150, 1500, TINTS["white"])
    second = ground.copy()
    if name:
        _words(second, name, 330, 170, TINTS["cyan"], stroke=10, glow=TINTS["cyan"])
    _words(second, "THE SHOW BEGINS", 150, 1500, TINTS["white"])
    paths = [folder / "intro_1.png", folder / "intro_2.png"]
    first.convert("RGB").save(paths[0])
    second.convert("RGB").save(paths[1])
    return paths


def rate_pngs(asks, folder):
    """The last card's three frames, each adding a line: RATE THIS, 1 TO 10?, and who to tag."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    lines = (("RATE THIS", 210, 700, "white"), ("1 TO 10?", 250, 930, "gold"), (asks, 110, 1230, "cyan"))
    image, paths = _stripes(Image.new("RGBA", (W, H), (*NIGHT, 255))), []
    for index, (text, size, y, tint) in enumerate(lines):
        _words(image, text, size, y, TINTS[tint])
        paths.append(folder / f"rate_{index + 1}.png")
        image.convert("RGB").save(paths[-1])
    return paths


def card_video(pngs, seconds, dest, push=0.06):
    """A silent card made of stills shown one after another, each for its seconds, drifting closer, the first one
    coming up out of white."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd, graph, names = ["ffmpeg", "-y"], [], []
    for index, (png, length) in enumerate(zip(pngs, seconds)):
        frames = max(1, int(round(length * FPS)))
        cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{length:.3f}", "-i", str(png)]
        flash = f",fade=t=in:st=0:d=0.18:color=white" if push else ""
        graph.append(f"[{index}:v]scale={W}:{H},setsar=1,zoompan=z='1+{push}*on/{frames}':x='(iw-iw/zoom)/2'"
                     f":y='(ih-ih/zoom)/2':d=1:s={W}x{H}:fps={FPS}{flash},format=yuv420p[c{index}]")
        names.append(f"[c{index}]")
    total = sum(seconds)
    cmd += ["-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
    graph.append(f"{''.join(names)}concat=n={len(names)}:v=1:a=0[v]")
    cmd += ["-filter_complex", ";".join(graph), "-map", "[v]", "-map", f"{len(names)}:a", "-t", f"{total:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart", str(dest)]
    proc = run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not dest.exists():
        raise MediaError("Could not make that card.")
    return dest


def still(src, t):
    """The whole picture at t seconds."""
    import io
    proc = run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(src), "-frames:v", "1",
                "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "2", "-"], capture_output=True)
    if proc.returncode != 0 or not proc.stdout:
        raise MediaError("Could not read that frame.")
    return Image.open(io.BytesIO(proc.stdout))
