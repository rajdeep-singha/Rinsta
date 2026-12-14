"""The one place that picks how the score bar is read.

A reader takes images already cropped to the bar and returns, for each, the
words on it with their positions: {file, lines: [{text, x, y, conf}]}. x and y
run 0 to 1 and y grows upward. `vision` is Apple's reader, on a Mac only.
`rapid` runs anywhere and is the one for the server. CRICREEL_READER picks.
"""
from concurrent.futures import ThreadPoolExecutor

from cricreel import config


def _vision(paths):
    from cricreel.overlay.vision import read_frames
    return read_frames(paths, full=True)


def _rapid(paths):
    from cricreel.overlay.rapid import read_frames
    return read_frames(paths)


READERS = {"vision": _vision, "rapid": _rapid}


def read_bars(paths, workers=4, chunk=150):
    """Read every bar image, a few batches at a time, in the order given."""
    name = config.READER
    if name not in READERS:
        raise RuntimeError(f"No score bar reader called {name}.")
    reader = READERS[name]
    paths = [str(p) for p in paths]
    batches = [paths[i:i + chunk] for i in range(0, len(paths), chunk)]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        done = list(pool.map(reader, batches))
    by_file = {row["file"]: row for batch in done for row in batch}
    return [by_file.get(path) for path in paths]
