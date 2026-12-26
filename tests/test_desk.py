"""The desk can probe a file and cut a vertical clip."""
from pathlib import Path

from api.media import export_vertical, merge_vertical, probe, write_caption_png
from cricreel.run import run


def _sample(path):
    proc = run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=duration=4:size=1280x720:rate=30",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(path)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr
    return path


def test_probe_and_vertical_export(tmp_path):
    src = _sample(tmp_path / "source.mp4")
    info = probe(src)
    assert info["width"] == 1280
    assert info["height"] == 720
    assert info["duration"] >= 3.5

    dest = tmp_path / "clip.mp4"
    export_vertical(src, dest, 0.5, 2.5)
    cut = probe(dest)
    assert cut["width"] == 1080
    assert cut["height"] == 1920
    assert 1.5 <= cut["duration"] <= 2.6
    assert Path(dest).stat().st_size > 1000

    captioned = tmp_path / "captioned.mp4"
    export_vertical(
        src, captioned, 0.5, 2.5,
        caption="The point lands early",
        caption_position="top",
        caption_style="outline",
        effect="fade",
    )
    burned = probe(captioned)
    assert burned["width"] == 1080
    assert burned["height"] == 1920


def test_caption_styles_write_visible_png(tmp_path):
    from PIL import Image

    for style in ("classic", "boxed", "outline", "highlight", "bar"):
        dest = tmp_path / f"{style}.png"
        write_caption_png(
            "The point lands early",
            "bottom",
            dest,
            style=style,
            person="Host",
        )
        image = Image.open(dest)
        assert image.size == (1080, 1920)
        extrema = image.getextrema()
        assert extrema[3][1] > 0


def test_merge_vertical_joins_clips_in_order(tmp_path):
    src = _sample(tmp_path / "source.mp4")
    first = tmp_path / "first.mp4"
    second = tmp_path / "second.mp4"
    export_vertical(src, first, 0.2, 1.2, caption="First shot")
    export_vertical(src, second, 2.0, 3.2, caption="Second shot")

    dest = tmp_path / "merge.mp4"
    merge_vertical([second, first], dest)
    joined = probe(dest)
    assert joined["width"] == 1080
    assert joined["height"] == 1920
    assert 1.6 <= joined["duration"] <= 2.6
    assert dest.stat().st_size > 1000


def _pixels(video, box):
    """One frame from the middle of the video, cropped to box."""
    from PIL import Image
    still = video.with_suffix(".jpg")
    run(["ffmpeg", "-v", "error", "-y", "-ss", "1", "-i", str(video), "-frames:v", "1", str(still)], check=True)
    return Image.open(still).convert("L").crop(box)


def test_a_reel_carries_the_watermark_on_every_clip(tmp_path):
    from PIL import ImageChops
    src = _sample(tmp_path / "source.mp4")
    first, second = tmp_path / "first.mp4", tmp_path / "second.mp4"
    export_vertical(src, first, 0.2, 1.2)
    export_vertical(src, second, 2.0, 3.2)
    bare, marked = tmp_path / "bare.mp4", tmp_path / "marked.mp4"
    merge_vertical([first, second], bare)
    merge_vertical([first, second], marked, mark="RINSTA")
    assert abs(probe(marked)["duration"] - probe(bare)["duration"]) < 0.1
    assert not (tmp_path / "marked.mark.png").exists()
    corner, middle = (700, 300, 1080, 420), (200, 900, 880, 1100)
    changed = ImageChops.difference(_pixels(bare, corner), _pixels(marked, corner)).getextrema()[1]
    untouched = ImageChops.difference(_pixels(bare, middle), _pixels(marked, middle)).getextrema()[1]
    assert changed > 60       # the word is there, top right, on the second clip too
    assert untouched < 30     # and nowhere else
