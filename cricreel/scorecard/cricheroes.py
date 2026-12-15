"""CricHeroes puts the scorecard inside the Next.js page as flight data.

There is no public match API used here. The page is fetched the way a browser
fetches it, and the batting card, bowling card and fall of wickets are read
out of that payload. A saved page works the same way, through from_html.
"""
import json
import re
import urllib.request
from urllib.parse import unquote

from cricreel.models import Batter, Bowler, Innings, Match, Person, Wicket, over_label
from cricreel.scorecard.dismissals import parse_dismissal

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"


class ScorecardError(Exception):
    """The page did not contain a scorecard we can read."""


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=40) as res:
        return res.read().decode("utf-8", "replace")


def flight_text(html):
    """The decoded flight strings from a CricHeroes scorecard page."""
    parts = []
    for match in re.finditer(r"self\.__next_f\.push\(", html):
        start = match.end()
        if start >= len(html) or html[start] != "[":
            continue
        i, depth, in_str, esc = start, 0, False, False
        while i < len(html):
            c = html[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            else:
                if c == '"':
                    in_str = True
                elif c == "[":
                    depth += 1
                elif c == "]":
                    depth -= 1
                    if depth == 0:
                        try:
                            arr = json.loads(html[start:i + 1])
                        except ValueError:
                            arr = None
                        if isinstance(arr, list) and len(arr) > 1 and isinstance(arr[1], str):
                            parts.append(arr[1])
                        break
            i += 1
    if not parts:
        raise ScorecardError("That page has no CricHeroes scorecard data.")
    return "\n".join(parts)


def _json_after(text, key):
    marker = f'"{key}":'
    i = text.find(marker)
    if i < 0:
        raise ScorecardError(f"The scorecard has no {key}.")
    j = text.find("[", i)
    if j < 0 or j - i > 40:
        raise ScorecardError(f"The scorecard has no {key} list.")
    depth, in_str, esc = 0, False, False
    for k in range(j, len(text)):
        c = text[k]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        else:
            if c == '"':
                in_str = True
            elif c == "[":
                depth += 1
            elif c == "]":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[j:k + 1])
                    except ValueError as exc:
                        raise ScorecardError(f"The {key} list could not be read.") from exc
    raise ScorecardError(f"The {key} list was cut off.")


def _roles(raw):
    text = raw or ""
    low = text.lower()
    keeper = "(wk)" in low or "†" in text
    captain = "(c)" in low
    name = re.sub(r"\s*\((?:wk|c)(?:/(?:wk|c))?\)\s*", " ", text, flags=re.I)
    name = re.sub(r"\s+", " ", name.replace("†", " ")).strip()
    return name, keeper, captain


def _person(raw, team):
    if isinstance(raw, str):
        name, keeper, captain = _roles(raw)
        return Person(None, name, team, keeper, captain)
    name, keeper, captain = _roles(raw.get("name") or raw.get("player_name") or "")
    pid = raw.get("player_id")
    return Person(int(pid) if pid else None, name, team, keeper, captain)


def from_flight(text, url=""):
    cards = _json_after(text, "scoreCardData")
    if not isinstance(cards, list) or not cards:
        raise ScorecardError("The scorecard listed no innings.")
    mid = re.search(r'"match_id":(\d+)', text)
    yt = re.search(r'"streaming_url":"([A-Za-z0-9_-]{6,})"', text)
    innings = []
    for card in cards:
        info = card.get("inning") or {}
        team = card.get("teamName") or ""
        extras = card.get("extras") or {}
        batters = []
        for row in card.get("batting") or []:
            name, keeper, captain = _roles(row.get("name") or "")
            batters.append(Batter(
                player_id=int(row.get("player_id") or 0),
                name=name,
                runs=int(row.get("runs") or 0),
                balls=int(row.get("balls") or 0),
                fours=int(row.get("4s") or 0),
                sixes=int(row.get("6s") or 0),
                how_out=row.get("how_to_out") or "",
                dismissal=parse_dismissal(row.get("how_to_out") or ""),
                keeper=keeper,
                captain=captain,
            ))
        bowlers = []
        for row in card.get("bowling") or []:
            name, _, _ = _roles(row.get("name") or row.get("player_name") or "")
            bowlers.append(Bowler(
                player_id=int(row.get("player_id") or 0),
                name=name,
                overs=over_label(row.get("overs") or 0, row.get("balls") or 0),
                runs=int(row.get("runs") or 0),
                wickets=int(row.get("wickets") or 0),
                maidens=int(row.get("maidens") or 0),
            ))
        fall = []
        fow = card.get("fall_of_wicket") or {}
        for row in (fow.get("data") or []) if isinstance(fow, dict) else []:
            fall.append(Wicket(
                runs=int(row.get("run") or 0),
                wicket=int(row.get("wicket") or 0),
                over=over_label(row.get("over") or 0),
                player_id=int(row.get("dismiss_player_id") or 0),
                name=_roles(row.get("dismiss_player_name") or "")[0],
            ))
        innings.append(Innings(
            number=int(info.get("inning") or len(innings) + 1),
            team_id=int(card.get("team_id") or 0),
            team=team,
            runs=int(info.get("total_run") or 0),
            wickets=int(info.get("total_wicket") or 0),
            overs=str(info.get("overs_played") or ""),
            extras=int(info.get("total_extra") or extras.get("total") or 0),
            extras_summary=(extras.get("summary") or "") if isinstance(extras, dict) else "",
            batters=batters,
            bowlers=bowlers,
            fall=fall,
            did_not_bat=[_person(p, team) for p in card.get("to_be_bat") or []],
        ))
    return Match(
        match_id=int(mid.group(1)) if mid else None,
        youtube_id=yt.group(1) if yt else None,
        url=url,
        innings=innings,
    )


def from_html(html, url=""):
    return from_flight(flight_text(html), url)


def scorecard_url(url):
    """A CricHeroes scorecard URL, a short link, or a YouTube link whose description has one."""
    if re.search(r"youtube\.com|youtu\.be", url):
        url = _link_in_description(url)
    if "cricheroes." in url and "/scorecard/" in url:
        return _direct(url)
    if "page.link" in url or "crichero.es" in url or "chshare.link" in url:
        return _from_short_link(url)
    raise ScorecardError("Give a YouTube link or a CricHeroes scorecard link.")


def _direct(url):
    url = url.split("?")[0].rstrip("/")
    if not url.endswith("/scorecard"):
        url += "/scorecard"
    return url.replace("://cricheroes.in/", "://cricheroes.com/")


def _from_short_link(url):
    html = _get(url + ("&" if "?" in url else "?") + "d=1")
    found = re.search(
        r"scorecard/(\d+)/((?:individual|tournament)/[A-Za-z0-9_-]+)",
        unquote(html),
    )
    if not found:
        raise ScorecardError("That link did not open a CricHeroes scorecard.")
    return f"https://cricheroes.com/scorecard/{found.group(1)}/{found.group(2)}/scorecard"


def _link_in_description(url):
    from cricreel.run import run, ytdlp
    proc = run(
        ytdlp("--no-download", "--print", "%(description)s", url),
        capture_output=True, text=True, timeout=120,
    )
    if proc.returncode != 0:
        raise ScorecardError("Could not read that YouTube link.")
    for candidate in re.findall(r"https://\S+", proc.stdout or ""):
        if any(host in candidate for host in ("cricheroes", "page.link", "crichero.es", "chshare.link")):
            return candidate.rstrip(").,")
    raise ScorecardError("The video description has no CricHeroes scorecard link.")


def fetch(url):
    page = scorecard_url(url)
    return from_html(_get(page), page)
