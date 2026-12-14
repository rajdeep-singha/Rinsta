"""Apple's Vision text reader, compiled once and called on frames.

The reader only works on macOS. The bar parser does not depend on it, so the
tests run without it.
"""
import json

from cricreel.run import run
from cricreel.workspace import ROOT

SOURCE = ROOT / "tools" / "ocr_vision.swift"
BINARY = ROOT / "tools" / "ocr_vision"


class OcrError(Exception):
    pass


def ensure_binary():
    if BINARY.exists() and BINARY.stat().st_mtime >= SOURCE.stat().st_mtime:
        return BINARY
    proc = run(
        ["swiftc", "-O", "-o", str(BINARY), str(SOURCE)],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise OcrError((proc.stderr or "Could not build the score bar reader.").strip()[-500:])
    return BINARY


def read_frames(paths, full=False):
    """A list of {file, width, height, lines} for each image.

    full reads the whole image, for frames already cropped to the score bar.
    Otherwise only the bottom fifth of each frame is read.
    """
    if not paths:
        return []
    flag = ["--full"] if full else []
    proc = run(
        [str(ensure_binary()), *flag, *[str(p) for p in paths]],
        capture_output=True,
    )
    if proc.returncode != 0:
        raise OcrError(proc.stderr.decode("utf-8", "replace")[-500:] or "The score bar reader failed.")
    try:
        return json.loads(proc.stdout.decode("utf-8"))
    except ValueError as exc:
        raise OcrError("The score bar reader returned nothing readable.") from exc
