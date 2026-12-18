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


def ytdlp(*args):
    """A yt-dlp command line, with the proxy and the cookies file when they are set."""
    cmd = ["yt-dlp", "--no-playlist", "--no-warnings"]
    if config.YT_PROXY:
        cmd += ["--proxy", config.YT_PROXY]
    if config.YT_COOKIES:
        cmd += ["--cookies", config.YT_COOKIES]
    return [*cmd, *args]
