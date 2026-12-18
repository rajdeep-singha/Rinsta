"""One folder per match. Stages write JSON into it and leave the video there."""
import json
import re
from pathlib import Path

from cricreel.config import ROOT, WORKSPACES  # noqa: F401


def key_for(url, match_id=None, youtube_id=None):
    if youtube_id:
        return youtube_id
    if match_id:
        return str(match_id)
    found = re.search(r"[?&]v=([\w-]{6,})", url or "") or re.search(r"youtu\.be/([\w-]{6,})", url or "")
    return found.group(1) if found else "match"


def open_workspace(key):
    path = WORKSPACES / key
    path.mkdir(parents=True, exist_ok=True)
    (path / "media").mkdir(exist_ok=True)
    (path / "overlay").mkdir(exist_ok=True)
    return path


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")
    return path
