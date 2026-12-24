"""The paid proxy is the last resort for a match download."""
from api import media
from cricreel import config, run


def _attempts(monkeypatch, tmp_path, cookies, proxy, works_on):
    monkeypatch.setattr(config, "YT_COOKIES", cookies)
    monkeypatch.setattr(config, "YT_PROXY", proxy)
    calls = []

    class Done:
        stderr = "ERROR: Sign in to confirm you are not a bot"

        def __init__(self, code):
            self.returncode = code

    def fake(cmd, **_):
        calls.append("--proxy" in cmd)
        if len(calls) == works_on:
            (tmp_path / "match.mp4").write_bytes(b"video")
            return Done(0)
        return Done(1)

    monkeypatch.setattr(media, "run", fake)
    media.download("https://youtu.be/x", tmp_path / "match.mp4")
    return calls


def test_with_cookies_the_download_goes_direct(monkeypatch, tmp_path):
    assert _attempts(monkeypatch, tmp_path, "/c.txt", "http://p:1", works_on=1) == [False]


def test_the_proxy_is_used_only_after_the_direct_way_is_refused(monkeypatch, tmp_path):
    assert _attempts(monkeypatch, tmp_path, "/c.txt", "http://p:1", works_on=3) == [False, False, True]


def test_with_no_cookies_the_proxy_is_used_from_the_start(monkeypatch, tmp_path):
    assert _attempts(monkeypatch, tmp_path, "", "http://p:1", works_on=1) == [True]


def test_small_lookups_skip_the_proxy_when_signed_in(monkeypatch):
    monkeypatch.setattr(config, "YT_COOKIES", "/c.txt")
    monkeypatch.setattr(config, "YT_PROXY", "http://p:1")
    assert "--proxy" not in run.ytdlp("--print", "title", "u")
    assert "--proxy" in run.ytdlp("--print", "title", "u", proxy=True)
