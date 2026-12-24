"""Run a local tool with the folders from the settings on its PATH."""
import os
import subprocess

from cricreel import config


def tool_env():
    env = os.environ.copy()
    env["PATH"] = config.TOOL_PATH + ":" + env.get("PATH", "")
    return env


def run(cmd, **kwargs):
    kwargs.setdefault("env", tool_env())
    return subprocess.run(cmd, **kwargs)


def ytdlp(*args, proxy=None):
    """A yt-dlp command line.

    The proxy is paid for by the gigabyte, so it is the last resort: with a
    cookies file the request goes straight out, signed in. proxy=True forces
    the proxy, for a retry after the direct way was refused.
    """
    cmd = ["yt-dlp", "--no-playlist", "--no-warnings"]
    if config.YT_COOKIES:
        cmd += ["--cookies", config.YT_COOKIES]
    if config.YT_PROXY and (proxy or (proxy is None and not config.YT_COOKIES)):
        cmd += ["--proxy", config.YT_PROXY]
    return [*cmd, *args]


def can_retry_with_proxy():
    """True when the first try went out directly and a proxy is there to fall back on."""
    return bool(config.YT_COOKIES and config.YT_PROXY)
