"""Settings, read from the environment and from a .env file at the repo root.

Nothing that changes between machines is written in the code. Copy
.env.example to .env and fill in what you need; a real environment variable
always wins over the file, which is how a server sets these.
"""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(path):
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key.strip(), value)


_load(ROOT / ".env")


def _get(name, default=""):
    return os.environ.get(name, "").strip() or default


def _path(name, default):
    value = Path(_get(name, str(default))).expanduser()
    return value if value.is_absolute() else ROOT / value


# Where match folders live: the video, the scan, the clips.
WORKSPACES = _path("CRICREEL_WORKSPACES", ROOT / "workspaces")
# Web addresses allowed to call the API, comma separated.
CORS_ORIGINS = [item.strip("\"' ").rstrip("/") for item in re.split(r"[,;\s]+", _get(
    "CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173")) if item.strip("\"' ")]
# Which score bar reader to use. See cricreel/overlay/reader.py.
READER = _get("CRICREEL_READER", "vision")
# A Netscape cookies file for yt-dlp. YouTube asks for one from server addresses.
YT_COOKIES = _get("YT_COOKIES")
# A residential proxy for yt-dlp, as http://user:pass@host:port. Does not expire like cookies.
YT_PROXY = _get("YT_PROXY")
# The tallest picture to download. 720 is sharp enough for a reel; 480 is about half the data.
YT_MAX_HEIGHT = int(_get("YT_MAX_HEIGHT", "720") or 720)
# Extra folders to look in for ffmpeg, yt-dlp and swiftc, colon separated.
TOOL_PATH = _get("CRICREEL_TOOL_PATH", "/opt/homebrew/bin:/usr/local/bin")
# The editor, which turns "how to cut it" in words into a reel's plan: cricreel/editor.py. The Cursor agent when
# its key is set, Claude when ANTHROPIC_API_KEY is. With neither there is no editor; the rest works without one.
CURSOR_API_KEY = _get("CURSOR_API_KEY")
CURSOR_MODEL = _get("CURSOR_MODEL", "composer-2.5")
# The model the editor asks through the Cursor key, to turn words into a plan. Its own setting, so it can be a
# stronger one than the rest uses: any model the key can use.
EDITOR_MODEL = _get("EDITOR_MODEL", "claude-opus-5-6")
# The model shown each ball's frames (cricreel/highlights/check.py). Its own setting again, because reading a
# sheet of small frames is a different job from reading a sentence, and the models are not equally good at it.
CHECK_MODEL = _get("CHECK_MODEL", "claude-opus-5-6")
ANTHROPIC_API_KEY = _get("ANTHROPIC_API_KEY")
CLAUDE_MODEL = _get("CLAUDE_MODEL", "claude-opus-5-6")
# "claude-code" asks the Claude Code signed in on this machine, whatever keys are set: for trying things out on a
# desk without spending on a key. Anything else, or nothing, is the keys above. CLAUDE_CODE_MODEL is the model it is
# asked for; empty is the one Claude Code uses there.
EDITOR = _get("CRICREEL_EDITOR").lower()
CODE_MODEL = _get("CLAUDE_CODE_MODEL")

# Where files are kept: "local" is the workspaces folder, "r2" is a Cloudflare R2 bucket.
STORE = _get("STORE", "local")
R2_ACCOUNT_ID = _get("R2_ACCOUNT_ID")
R2_ACCESS_KEY_ID = _get("R2_ACCESS_KEY_ID")
R2_SECRET_ACCESS_KEY = _get("R2_SECRET_ACCESS_KEY")
R2_BUCKET = _get("R2_BUCKET")
# Who does the slow work: "local" is this machine, "modal" is the Modal worker.
RUNNER = _get("RUNNER", "local")
MODAL_APP = _get("MODAL_APP", "cricreel-worker")
# Matches older than this many hours are deleted. 0 keeps them for good.
RETAIN_HOURS = float(_get("RETAIN_HOURS", "0"))
# The word on the card that ends every built reel. Set it to "off" for no card. Nothing is written over the cricket.
END_CARD = "" if _get("CRICREEL_END_CARD", "RINSTA").lower() in {"off", "none", "no"} else _get("CRICREEL_END_CARD", "RINSTA")
# Sign-in. With no Google client id and no access code, anyone who can reach the API can use it.
GOOGLE_CLIENT_ID = _get("GOOGLE_CLIENT_ID")
ALLOWED_EMAILS = {item.strip().lower() for item in _get("ALLOWED_EMAILS").split(",") if item.strip()}
# Access codes, comma separated. Anyone who types one is let in as a guest, without a Google account.
ACCESS_CODES = {item.strip().upper() for item in _get("ACCESS_CODES").split(",") if item.strip()}
SECRET = _get("SECRET", "dev")

# The cookies file can also arrive as base64 text, which is how a server secret carries it.
if not YT_COOKIES and _get("YT_COOKIES_B64"):
    import base64
    import tempfile
    _cookies = Path(tempfile.gettempdir()) / "cricreel-youtube-cookies.txt"
    _cookies.write_bytes(base64.b64decode(_get("YT_COOKIES_B64")))
    YT_COOKIES = str(_cookies)
