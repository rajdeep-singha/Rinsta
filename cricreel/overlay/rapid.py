"""A score bar reader that runs anywhere: RapidOCR on ONNX Runtime.

This is the reader for the server. It needs the `server` extra. Its models ship
inside the package, so nothing is fetched when it runs.
"""
import threading

_local = threading.local()


def _engine():
    if not hasattr(_local, "engine"):
        from rapidocr import RapidOCR
        _local.engine = RapidOCR(params={
            "Global.use_cls": False, "Global.log_level": "error",
            # The bar strip is short and wide. The default blows it up five times for nothing.
            "Det.limit_side_len": 320,
        })
    return _local.engine


def read_frames(paths):
    """A list of {file, width, height, lines} for images already cropped to the bar."""
    import cv2
    engine = _engine()
    out = []
    for path in paths:
        image = cv2.imread(str(path))
        if image is None:
            out.append({"file": str(path), "width": 0, "height": 0, "lines": []})
            continue
        height, width = image.shape[:2]
        found = engine(image)
        lines = []
        if found.txts:
            for box, text, score in zip(found.boxes, found.txts, found.scores):
                xs = [point[0] for point in box]
                ys = [point[1] for point in box]
                lines.append({
                    "text": text,
                    "x": float(min(xs)) / width,
                    "y": 1 - float(min(ys) + max(ys)) / 2 / height,  # y grows upward
                    "conf": float(score),
                })
        out.append({"file": str(path), "width": width, "height": height, "lines": lines})
    return out
