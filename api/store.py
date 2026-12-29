"""One folder per project: JSON beside the video in media/.

The folder is on this machine or in a bucket; api.files hides which. Anything
that needs the video itself is a task at the bottom of this file, and
api.jobs decides where tasks run.
"""
import re
import secrets
import shutil
import threading
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from api import files, jobs, media
from cricreel import config
from cricreel.workspace import WORKSPACES, key_for

LOCK = threading.Lock()
SAFE = re.compile(r"^[\w-]{1,80}$")
POSITIONS = {"top", "center", "bottom"}
STYLES = {"classic", "boxed", "outline", "highlight", "bar", "tag"}
EFFECTS = {"none", "fade"}


def _now():
    return datetime.now(timezone.utc).isoformat()


_read = files.read_json
_write = files.write_json
# Where in a moment its poster frame is taken: just after the ball. The web asks for start + this.
POSTER_AT = 2.5


def folder_for(project_id):
    if not SAFE.match(project_id or ""):
        raise KeyError(project_id)
    return WORKSPACES / project_id


def source_path(project_id):
    return folder_for(project_id) / "media" / "source.mp4"


def _frame_file(project_id, t):
    t = max(0.0, round(float(t), 1))
    return folder_for(project_id) / "frames" / f"{int(t * 10):07d}.jpg", t


def frame_path(project_id, t):
    """A cached still at t seconds, made the first time it is asked for."""
    dest, t = _frame_file(project_id, t)
    if files.REMOTE:
        return dest  # made by the scan; see _posters
    src = source_path(project_id)
    if not src.exists():
        raise KeyError(project_id)
    if not dest.exists():
        media.frame(src, dest, t)
    return dest


def _posters(project_id, rows):
    """With a bucket the API has no video to cut stills from, so the scan makes them."""
    if not files.REMOTE:
        return
    src = source_path(project_id)
    for row in rows:
        dest, t = _frame_file(project_id, row["start"] + POSTER_AT)
        try:
            media.frame(src, dest, t)
            files.publish(dest, "image/jpeg")
        except Exception:
            pass


def _project_file(project_id):
    return folder_for(project_id) / "project.json"


def _clips_file(project_id):
    return folder_for(project_id) / "clips.json"


def _merge_file(project_id):
    return folder_for(project_id) / "merge.json"


def _events_file(project_id):
    return folder_for(project_id) / "events.json"


def _detector():
    from cricreel.highlights.events import DETECTOR
    return DETECTOR


def load_highlights(project_id):
    """The moments from the last scan. None are shown if an older detector made them."""
    data = load(project_id)
    if data["highlights_status"] != "ready":
        return []
    return _read(_events_file(project_id), [])


def _resync_clips(project_id, rows):
    """Bring clips that came from moments into line with a fresh set of moments.

    A clip nobody has re-timed by hand follows its moment to the new times. If
    the new scan no longer has that moment, the clip is dropped, so a wrong
    moment cannot outlive the scan that made it.
    """
    from cricreel.highlights.events import ball_time, event_key
    by_key = {}
    for row in rows:
        by_key.setdefault(event_key(row), row)
    gone, moved = [], set()
    with LOCK:
        clips = _read(_clips_file(project_id), [])
        for clip in clips:
            if not clip.get("auto"):
                continue
            row = by_key.get(clip.get("event_key") or "")
            if row is None:
                gone.append(clip["id"])
                continue
            clip["shot"], clip["label"] = ball_time(row), row.get("caption") or ""
            if clip.get("caption_auto") == "card":
                # A plan asked for the scorecard's line on the clip: it follows the line.
                if clip.get("caption") != clip["label"]:
                    clip["caption"], clip["exported"] = clip["label"], False
                    moved.add(clip["id"])
            elif not clip.get("caption_auto") and clip.get("caption") and clip["caption"] == clip["label"]:
                # The stock caption nobody reworded. Moments no longer come with one burned in.
                clip["caption"], clip["exported"] = "", False
                moved.add(clip["id"])
            if (clip["start"], clip["end"]) != (round(row["start"], 3), round(row["end"], 3)):
                clip["start"], clip["end"] = round(row["start"], 3), round(row["end"], 3)
                # A plan's whole picture was timed to the old ball. Making the reel again sets it.
                clip["wide_from"] = None
                clip["exported"] = False
                moved.add(clip["id"])
        _write(_clips_file(project_id), clips)
        merge = _merge_state(project_id, clips)
        if merge["merged"] and moved & set(merge["clip_ids"]):
            merge["merged"] = False  # the reel was built from the old cuts
            _write(_merge_file(project_id), merge)
    for clip_id in gone:
        delete_clip(project_id, clip_id)
    return gone


def _set_highlights(project_id, status, error=""):
    with LOCK:
        data = load(project_id)
        data["highlights_status"] = status
        data["highlights_error"] = error
        _save_project(data)


def _coverage_file(project_id):
    return folder_for(project_id) / "coverage.json"


def _card_file(project_id):
    return folder_for(project_id) / "match.json"


def load_coverage(project_id):
    folder_for(project_id)
    return _read(_coverage_file(project_id), [])


def load_card(project_id):
    """The saved scorecard as a Match, or None."""
    from cricreel.models import Match
    try:
        data = _read(_card_file(project_id), None)
        return Match.from_dict(data) if data else None
    except Exception:
        return None


def _card_line(match):
    return "  ·  ".join(f"{inn.team} {inn.runs}/{inn.wickets} ({inn.overs})" for inn in match.innings)


def save_scorecard(project_id, url="", html=""):
    """Attach a CricHeroes scorecard from its link or from a saved page."""
    if html:
        return _save_scorecard(project_id, html=html)
    # Opening a link goes where the downloads go: the worker has the YouTube session.
    return jobs.call("scorecard", project_id, url)


def _save_scorecard(project_id, url="", html=""):
    from cricreel.scorecard.cricheroes import ScorecardError, fetch, from_html
    folder_for(project_id)
    try:
        match = from_html(html, "upload") if html else fetch((url or "").strip())
    except ScorecardError as exc:
        raise ValueError(str(exc))
    except Exception:
        raise ValueError("Could not open that scorecard.")
    _write(_card_file(project_id), match.to_dict())
    with LOCK:
        data = load(project_id)
        data["scorecard"] = _card_line(match)
        _save_project(data)
    return load(project_id)


def _set_progress(project_id, share):
    with LOCK:
        data = load(project_id)
        data["highlights_progress"] = round(float(share), 3)
        _save_project(data)


def detect_highlights(project_id):
    data = load(project_id)
    if data["status"] != "ready":
        raise ValueError("The video is not ready yet.")
    if data.get("highlights_status") == "running":
        return data
    _set_highlights(project_id, "running")
    _set_progress(project_id, 0)
    jobs.start("detect", project_id)
    return load(project_id)


def _scan_window(project_id, start, span):
    from cricreel.highlights import scan
    if not files.fetch(source_path(project_id)):
        raise ValueError("The video is not there any more.")
    return scan.scan_window(source_path(project_id), start, span)


def _detect(project_id):
    try:
        from cricreel import highlights
        from cricreel.highlights import scan as scanner
        data = load(project_id)
        url = data.get("url") or ""
        match = load_card(project_id)
        if match is None and url:
            # No card attached yet: look for the CricHeroes link under the video.
            try:
                _save_scorecard(project_id, url=url)
                match = load_card(project_id)
            except Exception:
                match = None
        # Reading the bar is the slow part and only depends on the video,
        # so it is kept. Detecting again re-times and re-ranks in a blink.
        scan_file = folder_for(project_id) / "scan.json"
        try:
            scan = _read(scan_file, None)
        except Exception:
            scan = None
        if not highlights.usable(scan):
            todo = scanner.windows(data["duration"])
            parts = jobs.fan(
                "scan_window", [(project_id, start, span) for start, span in todo],
                done=lambda count: _set_progress(project_id, count / len(todo)))
            scan = scanner.assemble(data["duration"], parts)
            _write(scan_file, scan)
        events, report = highlights.find(scan, match)
        have_video = files.fetch(source_path(project_id))
        if have_video:
            try:
                # The movement puts a ball within a second or two; the sound of the bat is the ball.
                # Before that the card is looked for in the picture, so it is never taken for the ball.
                highlights.settle(source_path(project_id), events, scan["peaks"])
            except Exception:
                pass  # the moments keep the times the movement gave
            _look_over(source_path(project_id), events)
        rows = []
        for event in events:
            row = asdict(event)
            row["id"] = uuid.uuid4().hex[:8]
            rows.append(row)
        if files.REMOTE and have_video:
            _posters(project_id, rows)
        _write(_events_file(project_id), rows)
        _write(_coverage_file(project_id), report)
        _resync_clips(project_id, rows)
        if have_video:
            try:
                _frame_moments(project_id, rows)
            except Exception:
                pass  # it is looked for again when the first clip is cut
        with LOCK:
            stamped = load(project_id)
            stamped["detector"] = _detector()
            _save_project(stamped)
        _set_progress(project_id, 1)
        _set_highlights(project_id, "ready")
    except Exception as exc:
        _set_highlights(project_id, "failed", str(exc) or "Could not read the match.")


# ---------- each ball looked at before anyone watches the clip ----------

def _look_over(video, events):
    """Show each moment to the editor's model: cut its clip round the ball it sees, and note where its stumps stand.

    This is the check someone would make by watching every clip: is the shot in
    it, does it start on the run-up, and is the batter in the middle of the
    reel. With no editor set up, or one that cannot be reached, the moments keep
    the times the sound gave them and are cut where things move.
    """
    from cricreel import editor
    from cricreel.highlights import check, framing
    if not editor.ready():
        return None
    try:
        counts = check.settle(video, events, editor.see)
    except Exception:
        counts = None
    try:
        # After the ball is found, because the batter is at the crease then.
        placed = framing.settle(video, events, editor.see)
    except Exception:
        placed = 0
    if counts is None and not placed:
        return None
    return {**(counts or {"seen": 0, "moved": 0, "unseen": 0, "failed": 0}), "placed": placed}


def _as_event(row):
    """A moment from its saved row. A row saved without a field the engine needs has it blank."""
    from dataclasses import MISSING, fields
    from cricreel.highlights.events import Event
    blank = {"str": "", "int": 0, "float": 0.0}
    values = {}
    for field in fields(Event):
        if field.name in row:
            values[field.name] = row[field.name]
        elif field.default is MISSING:
            values[field.name] = blank.get(field.type if isinstance(field.type, str) else field.type.__name__)
    return Event(**values)


def _check_moments(project_id, ids):
    """Look at the ball of these moments, where nobody has yet, before a reel is made of them.

    Finding the moments looks at every ball. This is for the ones it could not
    ask about then: the editor was not set up, or was busy. Returns how many were looked at.
    """
    rows = load_highlights(project_id)
    todo = [row for row in rows if row.get("id") in ids and _unlooked(row)]
    if not todo or not files.fetch(source_path(project_id)):
        return 0
    events = [_as_event(row) for row in todo]
    counts = _look_over(source_path(project_id), events)
    if not counts:
        return 0
    for row, event in zip(todo, events):
        row.update(asdict(event))
    _write(_events_file(project_id), rows)
    _resync_clips(project_id, rows)
    return counts["seen"] + counts["unseen"] + counts["placed"]


def _unlooked(row):
    """True for a moment with a ball time that the model has not looked at: for its ball, or for where its stumps stand."""
    return row.get("ball") is not None and (not row.get("checked") or row.get("across") is None)


def _rectify_moments(project_id, ids):
    """Look closely at these moments again and cut each from its run-up, because someone said the clips are not right.

    Returns how many clips changed. With no editor to look, it says so: they asked for a fix and would not get one.
    """
    from cricreel import editor
    from cricreel.highlights import check
    if not editor.ready():
        raise ValueError("The clips could not be looked at again: the editor is not set up.")
    rows = load_highlights(project_id)
    todo = [row for row in rows if row.get("id") in ids and row.get("ball") is not None]
    if not todo or not files.fetch(source_path(project_id)):
        return 0
    events = [_as_event(row) for row in todo]
    changed = check.rectify(source_path(project_id), events, editor.see)
    for row, event in zip(todo, events):
        row.update(asdict(event))
    _write(_events_file(project_id), rows)
    _resync_clips(project_id, rows)
    return changed


# ---------- where across the picture a clip is cut ----------

def _framing_file(project_id):
    return folder_for(project_id) / "framing.json"


def _strip_share(project_id):
    """How much of the picture's width a 9:16 cut takes: about a third of a 16:9 picture."""
    data = load(project_id)
    if not data.get("width") or not data.get("height"):
        return 1.0
    return min(1.0, data["height"] * 9 / 16 / data["width"])


def _frame_moments(project_id, rows):
    """(time, where the cricket is across the picture) for each moment. Looked for once a moment and kept."""
    from concurrent.futures import ThreadPoolExecutor
    from cricreel.highlights import framing
    from cricreel.highlights.events import ball_time
    share = _strip_share(project_id)
    name = lambda row: f"{row['start']:.2f}-{row['end']:.2f}"
    kept = _read(_framing_file(project_id), {})
    todo = [row for row in rows if name(row) not in kept]
    if todo:
        look = lambda row: framing.find(source_path(project_id), row["start"], row["end"], ball_time(row), share)
        with ThreadPoolExecutor(4) as pool:
            kept.update(zip(map(name, todo), pool.map(look, todo)))
        _write(_framing_file(project_id), {name(row): kept[name(row)] for row in rows})
    return [(row["t"], kept[name(row)]) for row in rows]


def _crop_x(project_id, clip):
    """Where the tall cut for this clip is taken from the wide picture: 0 hard left, 0.5 the middle, 1 hard right."""
    from cricreel.highlights import framing
    from cricreel.highlights.events import event_key
    try:
        rows = load_highlights(project_id)
        if rows:
            # A moment whose stumps the model saw is cut round them. The rest go where things move.
            seen = next((row for row in rows if clip.get("event_key") and event_key(row) == clip["event_key"]
                         and row.get("across") is not None), None)
            if seen:
                return framing.strip_x(seen["across"], _strip_share(project_id))
            at = clip.get("shot") or (clip["start"] + clip["end"]) / 2
            return framing.steady(at, _frame_moments(project_id, rows))
        return framing.find(source_path(project_id), clip["start"], clip["end"], clip.get("shot"), _strip_share(project_id))
    except Exception:
        return 0.5  # a clip cut from the middle is better than no clip


def _spot(project_id, clip, crop_x):
    """Where the batter on strike is in this clip's tall picture, (across, down) as shares of it, or None when
    nobody has looked. A crazy edit's burst opens from there."""
    from cricreel.highlights.events import event_key
    row = next((row for row in load_highlights(project_id)
                if clip.get("event_key") and event_key(row) == clip["event_key"] and row.get("striker")), None)
    if not row:
        return None
    share = _strip_share(project_id)
    across = (row["striker"][0] - (1 - share) * crop_x) / share if share < 1 else row["striker"][0]
    return min(0.85, max(0.15, across)), min(0.8, max(0.3, row["striker"][1]))


def accept_event(project_id, event_id):
    from cricreel.highlights.events import ball_time, event_key
    for row in load_highlights(project_id):
        if row.get("id") == event_id:
            # A moment has one clip. Asked for again, it is the same clip, with any edits made to it.
            for clip in load(project_id)["clips"]:
                if clip.get("event_key") == event_key(row):
                    return clip
            # No caption is burned in unless someone writes one. The label only names the clip on the page.
            clip = add_clip(project_id, row["start"], row["end"], "", row.get("player") or "")
            return update_clip(project_id, clip["id"], {
                "caption_style": "bar", "auto": True, "event_key": event_key(row), "shot": ball_time(row),
                "label": row.get("caption") or "",
            })
    raise KeyError(event_id)


def _merge_state(project_id, clips=None):
    data = _read(_merge_file(project_id), {"clip_ids": [], "merged": False})
    known = {clip["id"] for clip in (clips or [])}
    ids = []
    for clip_id in data.get("clip_ids") or []:
        if clip_id in known and clip_id not in ids:
            ids.append(clip_id)
    merged = bool(data.get("merged")) and bool(ids)
    return {
        "clip_ids": ids,
        "merged": merged,
        # Where each clip sits in the built reel. Only true of the reel while it is merged.
        "layout": data.get("layout") or [],
        "music": data.get("music") or None,
        "scored": merged and bool(data.get("scored")) and bool(data.get("music")),
        # Seconds of end card after the last clip. No song plays under it.
        "outro": float(data.get("outro") or 0) if merged else 0.0,
        # How the reel is cut: plain, or crazy (api/crazy.py), with the name and the side of the game its cards
        # speak of. lead and after are the seconds a crazy reel runs before its first clip and after its last.
        "edit": data.get("edit") or "plain",
        "name": data.get("name") or "",
        "role": data.get("role") or "both",
        "lead": float(data.get("lead") or 0) if merged else 0.0,
        "after": float(data.get("after") or 0) if merged else 0.0,
    }


# A download that has not finished in this long was stopped: the worker's own limit is two hours.
DOWNLOAD_HOURS = 2.1


def _age_hours(data):
    try:
        made = datetime.fromisoformat(data.get("created_at") or "")
    except ValueError:
        return 0.0
    return (datetime.now(timezone.utc) - made).total_seconds() / 3600


def list_projects():
    """Every match, newest first. Matches past the keep time are deleted on the way."""
    found = []
    for project_id in files.project_ids():
        try:
            data = load(project_id)
        except KeyError:
            continue
        if config.RETAIN_HOURS and _age_hours(data) > config.RETAIN_HOURS:
            files.remove_folder(folder_for(project_id))
            continue
        found.append(data)
    return sorted(found, key=lambda row: row.get("created_at") or "", reverse=True)


def _clip_defaults(clip):
    clip.setdefault("caption_position", "bottom")
    clip.setdefault("caption_style", "classic")
    clip.setdefault("effect", "none")
    clip.setdefault("song", "")
    clip.setdefault("label", "")
    clip.setdefault("exported", False)
    return clip


def load(project_id):
    data = _read(_project_file(project_id), None)
    if not data:
        raise KeyError(project_id)
    if data.get("status") == "downloading" and _age_hours(data) > DOWNLOAD_HOURS:
        # The worker was stopped before it could say so. Without this the page waits for ever.
        data["status"] = "failed"
        data["error"] = "The download did not finish. Open the link again from New match to retry."
    data.setdefault("highlights_status", "idle")
    data.setdefault("highlights_error", "")
    data.setdefault("highlights_progress", 0)
    if data["highlights_status"] == "ready" and data.get("detector") != _detector():
        data["highlights_status"] = "idle"  # found by an older detector: scan again
    data.setdefault("scorecard", "")
    auto = data.get("auto")
    if auto and auto.get("status") == "running" and _age_hours({"created_at": auto.get("at")}) > AUTO_HOURS:
        # The worker was stopped before it could say so.
        data["auto"] = {**auto, "status": "failed", "error": "The reel did not finish. Start it again."}
    data["clips"] = [_clip_defaults(clip) for clip in _read(_clips_file(project_id), [])]
    merge = _merge_state(project_id, data["clips"])
    data["merge_ids"] = merge["clip_ids"]
    data["merged"] = merge["merged"]
    data["reel"] = merge["layout"] if merge["merged"] else []
    data["reel_seconds"] = round(merge["lead"] + sum(row["seconds"] for row in data["reel"]) + merge["after"], 3)
    data["music"] = merge["music"]
    data["scored"] = merge["scored"]
    return data


def people_of(project_id):
    """The emails of everyone who opened this match."""
    data = _read(_project_file(project_id), None)
    if not data:
        raise KeyError(project_id)
    return data.get("users", [])


def _save_project(data):
    clips = data.pop("clips", None)
    _write(WORKSPACES / data["id"] / "project.json", data)
    if clips is not None:
        data["clips"] = clips
    return data


def _blank(project_id, title, source, url="", user="", user_name=""):
    folder = WORKSPACES / project_id
    (folder / "media").mkdir(parents=True, exist_ok=True)
    (folder / "exports").mkdir(exist_ok=True)
    data = {
        "id": project_id,
        "title": title,
        "source": source,
        "url": url,
        "status": "downloading" if source == "youtube" else "ready",
        "error": "",
        "duration": 0,
        "width": 0,
        "height": 0,
        "created_at": _now(),
        # Who opened it. The first person is shown to admins; everyone who opened it sees it in their list.
        "users": [user] if user else [],
        "user_name": user_name,
        "highlights_status": "idle",
        "highlights_error": "",
        "clips": [],
    }
    _write(folder / "project.json", {k: v for k, v in data.items() if k != "clips"})
    _write(folder / "clips.json", [])
    _write(folder / "merge.json", {"clip_ids": [], "merged": False})
    return data


def _mark_ready(project_id):
    info = media.probe(source_path(project_id))
    with LOCK:
        data = load(project_id)
        data.update(info)
        data["status"] = "ready"
        data["error"] = ""
        _save_project(data)
        return load(project_id)


def _mark_failed(project_id, error):
    with LOCK:
        data = load(project_id)
        data["status"] = "failed"
        data["error"] = str(error)
        _save_project(data)


def _join(project_id, user):
    """Put this person on a match someone else already opened, so it shows in their list too."""
    if not user:
        return
    with LOCK:
        data = load(project_id)
        if user not in data.get("users", []):
            data["users"] = [*data.get("users", []), user]
            _save_project(data)


def create_from_url(url, user="", user_name=""):
    url = (url or "").strip()
    if not url:
        raise ValueError("Paste a YouTube link.")
    project_id = key_for(url)
    if project_id == "match":
        project_id = uuid.uuid4().hex[:10]
    existing = _read(WORKSPACES / project_id / "project.json", None)
    if existing and (existing.get("status") == "ready"
                     or (existing.get("status") == "downloading" and _age_hours(existing) < DOWNLOAD_HOURS)):
        _join(project_id, user)
        return load(project_id)
    data = _blank(project_id, "Match", "youtube", url, user, user_name)
    jobs.start("download", project_id, url)
    return data


def _download(project_id, url):
    try:
        title = media.title_for(url)
        if title != url:
            with LOCK:
                data = load(project_id)
                data["title"] = title
                _save_project(data)
        media.download(url, source_path(project_id))
        files.publish(source_path(project_id), "video/mp4")
        _mark_ready(project_id)
    except Exception as exc:
        _mark_failed(project_id, exc)


def _ingest(project_id):
    """An uploaded video: measure it and mark it ready."""
    try:
        if not files.fetch(source_path(project_id)):
            raise ValueError("The upload did not arrive.")
        return _mark_ready(project_id)
    except Exception as exc:
        _mark_failed(project_id, exc)
        raise


def create_from_upload(filename, fileobj, user="", user_name=""):
    project_id = uuid.uuid4().hex[:10]
    title = Path(filename or "upload.mp4").stem or "Upload"
    _blank(project_id, title, "upload", "", user, user_name)
    dest = source_path(project_id)
    with dest.open("wb") as out:
        shutil.copyfileobj(fileobj, out)
    files.publish(dest, "video/mp4")
    jobs.call("ingest", project_id)
    if files.REMOTE:
        dest.unlink(missing_ok=True)  # the API machine keeps no video
    return load(project_id)


def add_clip(project_id, start, end, caption, person):
    with LOCK:
        data = load(project_id)
        if data["status"] != "ready":
            raise ValueError("The video is not ready yet.")
        if end <= start:
            raise ValueError("The clip has to end after it starts.")
        if data["duration"] and start >= data["duration"]:
            raise ValueError("That start is past the end of the video.")
        clip = {
            "id": uuid.uuid4().hex[:8],
            "project_id": project_id,
            "start": round(float(start), 3),
            "end": round(float(end), 3),
            "caption": (caption or "").strip(),
            "person": (person or "").strip(),
            "caption_position": "bottom",
            "caption_style": "classic",
            "effect": "none",
            "song": "",
            "exported": False,
        }
        clips = data["clips"]
        clips.append(clip)
        _write(_clips_file(project_id), clips)
        return clip


def get_clip(project_id, clip_id):
    for clip in load(project_id)["clips"]:
        if clip["id"] == clip_id:
            return clip
    raise KeyError(clip_id)


def delete_clip(project_id, clip_id):
    if not SAFE.match(clip_id or ""):
        raise KeyError(clip_id)
    with LOCK:
        data = load(project_id)
        kept = [clip for clip in data["clips"] if clip["id"] != clip_id]
        if len(kept) == len(data["clips"]):
            raise KeyError(clip_id)
        _write(_clips_file(project_id), kept)
        merge = _merge_state(project_id, kept)
        merge["clip_ids"] = [item for item in merge["clip_ids"] if item != clip_id]
        merge["merged"] = False
        if merge["music"] and merge["music"].get("pin") == clip_id:
            merge["music"]["pin"] = ""
        _write(_merge_file(project_id), merge)
    exports = folder_for(project_id) / "exports"
    for name in (f"{clip_id}.mp4", f"{clip_id}.txt", f"{clip_id}.song", f"{clip_id}.caption.png", "merge.mp4", "reel.mp4"):
        files.remove(exports / name)
    return load(project_id)


def update_clip(project_id, clip_id, changes):
    with LOCK:
        data = load(project_id)
        found = None
        for clip in data["clips"]:
            if clip["id"] == clip_id:
                found = clip
                break
        if not found:
            raise KeyError(clip_id)
        before = (found["start"], found["end"])
        if "start" in changes and changes["start"] is not None:
            found["start"] = round(float(changes["start"]), 3)
        if "end" in changes and changes["end"] is not None:
            found["end"] = round(float(changes["end"]), 3)
        if "auto" in changes:
            found["auto"], found["event_key"] = bool(changes["auto"]), changes.get("event_key") or ""
            found["shot"] = changes.get("shot")
            found["label"] = changes.get("label") or ""
        elif (found["start"], found["end"]) != before:
            found["auto"] = False  # re-timed by hand: a later scan leaves it alone
        if found["end"] <= found["start"]:
            raise ValueError("The clip has to end after it starts.")
        if "caption" in changes and changes["caption"] is not None:
            if str(changes["caption"]).strip() != found.get("caption"):
                if found.get("caption_auto") == "tag":
                    # A badge holds one short word. Their own words go where captions usually do.
                    found["caption_style"], found["caption_position"] = "bar", "bottom"
                found["caption_auto"] = ""  # reworded by hand: a plan leaves it alone from here on
            found["caption"] = str(changes["caption"]).strip()
        if "person" in changes and changes["person"] is not None:
            found["person"] = str(changes["person"]).strip()
        if "caption_position" in changes and changes["caption_position"] is not None:
            position = str(changes["caption_position"])
            if position not in POSITIONS:
                raise ValueError("Caption position is top, center, or bottom.")
            found["caption_position"] = position
        if "caption_style" in changes and changes["caption_style"] is not None:
            style = str(changes["caption_style"])
            if style not in STYLES:
                raise ValueError("Caption style is classic, boxed, outline, highlight, or bar.")
            found["caption_style"] = style
        if "effect" in changes and changes["effect"] is not None:
            effect = str(changes["effect"])
            if effect not in EFFECTS:
                raise ValueError("Effect is none or fade.")
            found["effect"] = effect
        if "song" in changes and changes["song"] is not None:
            found["song"] = str(changes["song"]).strip()
        found["exported"] = False
        _write(_clips_file(project_id), data["clips"])
        merge = _merge_state(project_id, data["clips"])
        if clip_id in merge["clip_ids"]:
            merge["merged"] = False
            _write(_merge_file(project_id), merge)
        return found


def song_path(project_id, clip_id):
    return folder_for(project_id) / "exports" / f"{clip_id}.song"


def save_song(project_id, clip_id, filename, fileobj):
    get_clip(project_id, clip_id)
    dest = song_path(project_id, clip_id)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("wb") as out:
        shutil.copyfileobj(fileobj, out)
    files.publish(dest)
    return update_clip(project_id, clip_id, {"song": Path(filename or "song").name})


def export_clip(project_id, clip_id):
    get_clip(project_id, clip_id)
    jobs.call("export_clip", project_id, clip_id)
    return get_clip(project_id, clip_id)


def _export_clip(project_id, clip_id):
    clip = get_clip(project_id, clip_id)
    folder = folder_for(project_id)
    dest = folder / "exports" / f"{clip_id}.mp4"
    caption = folder / "exports" / f"{clip_id}.txt"
    song = song_path(project_id, clip_id)
    if not files.fetch(source_path(project_id)):
        raise ValueError("The video is not there any more.")
    has_song = bool(clip.get("song")) and files.fetch(song)
    dest.parent.mkdir(parents=True, exist_ok=True)
    crop_x = _crop_x(project_id, clip)
    # A plan's whole picture is kept as match seconds, so a clip re-timed by hand keeps it in place.
    wide_at = clip.get("wide_from")
    wide_at = wide_at - clip["start"] if wide_at is not None and clip["start"] <= wide_at < clip["end"] and _strip_share(project_id) < 1 else None
    # A plan's 4, 6 or OUT comes on just after the ball, when the ball is in the clip. Other words are on throughout.
    caption_at = None
    if clip.get("caption_auto") == "tag" and clip.get("shot") is not None:
        from cricreel.highlights.plan import TAG_AFTER
        if clip["start"] < clip["shot"] + TAG_AFTER < clip["end"]:
            caption_at = clip["shot"] + TAG_AFTER - clip["start"]
    wild = clip.get("crazy")
    if wild and not (clip.get("caption") or "").strip():
        # A crazy edit's clip: its line, its word and its burst, and nothing else written. A caption someone
        # typed on it since is theirs, and the clip is cut plain with it.
        from api import crazy
        crazy.export_clip(
            source_path(project_id), dest, clip["start"], clip["end"], shot=clip.get("shot"), x=crop_x,
            spot=_spot(project_id, clip, crop_x), hook=wild.get("hook") or "", word=wild.get("word") or "",
            tint=wild.get("tint") or "gold", seed=int(clip_id[:6], 16) if SAFE.match(clip_id) and len(clip_id) >= 6 else 0,
        )
    else:
        media.export_vertical(
            source_path(project_id), dest, clip["start"], clip["end"], x=crop_x, wide_at=wide_at, caption_at=caption_at,
            caption=clip.get("caption") or "",
            caption_position=clip.get("caption_position") or "bottom",
            caption_style=clip.get("caption_style") or "classic",
            person=clip.get("person") or "",
            effect=clip.get("effect") or "none",
            song=song if has_song else None,
        )
    text = clip["caption"] or clip.get("label") or clip["person"] or "clip"
    caption.write_text(text + "\n")
    files.publish(dest, "video/mp4")
    files.publish(caption, "text/plain")
    with LOCK:
        clips = _read(_clips_file(project_id), [])
        for row in clips:
            if row["id"] == clip_id:
                row["exported"] = True
                row["crop_x"] = crop_x
        _write(_clips_file(project_id), clips)
    return True


def export_path(project_id, clip_id, kind):
    name = f"{clip_id}.mp4" if kind == "video" else f"{clip_id}.txt"
    path = folder_for(project_id) / "exports" / name
    if not files.exists(path):
        raise KeyError(clip_id)
    return path


def save_merge_order(project_id, clip_ids):
    with LOCK:
        data = load(project_id)
        known = {clip["id"] for clip in data["clips"]}
        ordered = []
        for clip_id in clip_ids or []:
            if clip_id not in known:
                raise ValueError("Every merge clip has to belong to this project.")
            if clip_id in ordered:
                raise ValueError("Each clip can sit in the merge once.")
            ordered.append(clip_id)
        current = _merge_state(project_id, data["clips"])
        merged = current["merged"] and current["clip_ids"] == ordered
        _write(_merge_file(project_id), {**current, "clip_ids": ordered, "merged": merged})
    if not merged:
        for name in ("merge.mp4", "reel.mp4"):
            files.remove(folder_for(project_id) / "exports" / name)
    return load(project_id)


def merge_path(project_id, clean=False):
    """The built reel: with its music when it has some, unless the bare one is asked for."""
    scored = _merge_state(project_id, load(project_id)["clips"])["scored"]
    path = folder_for(project_id) / "exports" / ("reel.mp4" if scored and not clean else "merge.mp4")
    if not files.exists(path):
        raise KeyError(project_id)
    return path


def export_merge(project_id):
    if not load(project_id).get("merge_ids"):
        raise ValueError("Add a clip to build the reel.")
    jobs.call("export_merge", project_id)
    return load(project_id)


def _export_merge(project_id):
    clip_ids = load(project_id).get("merge_ids") or []
    paths = []
    for clip_id in clip_ids:
        clip = get_clip(project_id, clip_id)
        export_file = folder_for(project_id) / "exports" / f"{clip_id}.mp4"
        # A clip cut before the cut followed the cricket has no crop_x, and one cut before its stumps were
        # seen has the wrong one: either is cut again.
        if (not clip.get("exported") or "crop_x" not in clip or not files.fetch(export_file)
                or (clip.get("event_key") and clip["crop_x"] != _crop_x(project_id, clip))):
            _export_clip(project_id, clip_id)
        paths.append(export_file)
    dest = folder_for(project_id) / "exports" / "merge.mp4"
    outro = media.OUTRO_SECONDS if config.END_CARD else 0.0
    was = _merge_state(project_id, load(project_id)["clips"])
    before, after = _crazy_extras(project_id, clip_ids, was) if was["edit"] == "crazy" else ([], [])
    media.merge_vertical([*before, *paths, *after], dest, outro=config.END_CARD)
    files.publish(dest, "video/mp4")
    lead = sum(media.probe(path)["duration"] for path in before)
    layout = _layout(project_id, clip_ids, paths, lead)
    with LOCK:
        old = _merge_state(project_id, load(project_id)["clips"])
        music = old["music"]
        if music and music.get("pin"):
            # The reel changed shape. Keep the hook on the shot it was put on.
            was, now = _shot_at(old["layout"], music["pin"]), _shot_at(layout, music["pin"])
            if was is not None and now is not None:
                music["offset"] = round(music["offset"] + was - now, 3)
        _write(_merge_file(project_id), {
            "clip_ids": clip_ids, "merged": True, "layout": layout, "music": music, "scored": False,
            "outro": outro, "edit": old["edit"], "name": old["name"], "role": old["role"],
            "lead": round(lead, 3), "after": round(sum(media.probe(path)["duration"] for path in after), 3),
        })
    if music:
        try:
            _score_reel(project_id)
        except Exception:
            pass  # the reel is built; the music can be laid again from the page
    return True


def _crazy_extras(project_id, clip_ids, state):
    """What a crazy reel has round its clips: ([the opening card], [the best balls again, the card that asks for a rating]).

    Each is a short video in the exports folder, made again with the reel. One that cannot be made is left out:
    the reel is still the clips.
    """
    import tempfile
    from api import crazy
    from cricreel.highlights import plan as plans
    from cricreel.highlights.events import event_key
    exports = folder_for(project_id) / "exports"
    by_key = {}
    for row in load_highlights(project_id):
        by_key.setdefault(event_key(row), row)
    clips = [get_clip(project_id, clip_id) for clip_id in clip_ids]
    # Each clip with its moment as the clip has it now: someone may have trimmed it since.
    shown = [(clip, {**by_key[clip["event_key"]], "start": clip["start"], "end": clip["end"], "ball": clip.get("shot")})
             for clip in clips if clip.get("event_key") in by_key and clip.get("shot") is not None]
    rows = [row for _, row in shown]
    clip_of = {row["id"]: clip for clip, row in shown}
    work = Path(tempfile.mkdtemp(prefix="cricreel-crazy-"))
    before, after = [], []
    try:
        timed = [row for row in rows if row["start"] < row["ball"] < row["end"]]
        if timed:
            try:
                numeral, tint = plans.numeral(rows)
                # The opening card freezes the first ball of the kind its numeral names.
                kind = {"6": "six", "4": "four", "OUT": "wicket"}.get(numeral)
                row = next((row for row in timed if row.get("kind") == kind), timed[0])
                clip = clip_of[row["id"]]
                x = clip.get("crop_x", 0.5)
                pngs = crazy.intro_pngs(crazy.still(source_path(project_id), row["ball"] + 0.12), x, _spot(project_id, clip, x),
                                        numeral, tint, state["name"], work)
                before.append(crazy.card_video(pngs, plans.INTRO, exports / "intro.mp4"))
            except Exception:
                pass
        for index, row in enumerate(plans.replays(rows)):
            try:
                clip = clip_of[row["id"]]
                x = clip.get("crop_x", 0.5)
                after.append(crazy.export_clip(
                    source_path(project_id), exports / f"replay_{index + 1}.mp4", row["ball"] - plans.REPLAY[0],
                    row["ball"] + plans.REPLAY[1], shot=row["ball"], x=x, spot=_spot(project_id, clip, x),
                    hook=plans.REPLAY_HOOK, tint=plans.TINTS[(index + 1) % len(plans.TINTS)], zoom=1.25, seed=index + 1))
            except Exception:
                pass
        try:
            pngs = crazy.rate_pngs(plans.ASKS.get(state["role"], plans.ASKS["both"]), work)
            after.append(crazy.card_video(pngs, plans.RATE, exports / "rate.mp4", push=0))
        except Exception:
            pass
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return before, after


# ---------- the reel's shape, and the song under it ----------

def _shot_at(layout, clip_id):
    for row in layout or []:
        if row["id"] == clip_id:
            return row.get("shot")
    return None


def _layout(project_id, clip_ids, paths, lead=0.0):
    """Where each clip begins in the reel, and where in the reel its ball is played. lead is what plays before the first."""
    from cricreel.highlights.events import ball_time, event_key
    by_key = {}
    for row in _read(_events_file(project_id), []):
        by_key.setdefault(event_key(row), row)
    clips = {clip["id"]: clip for clip in load(project_id)["clips"]}
    out, at = [], lead
    for clip_id, path in zip(clip_ids, paths):
        clip = clips[clip_id]
        seconds = media.probe(path)["duration"]
        ball = clip.get("shot")
        if ball is None and clip.get("event_key") in by_key:
            ball = ball_time(by_key[clip["event_key"]])
        inside = ball is not None and clip["start"] < ball < clip["end"]
        out.append({
            "id": clip_id, "at": round(at, 3), "seconds": round(seconds, 3),
            "shot": round(at + ball - clip["start"], 3) if inside else None,
        })
        at += seconds
    return out


def set_music(project_id, music):
    """Put a song under the built reel, or move the one that is there."""
    _note_music(project_id, music)
    jobs.call("score_reel", project_id)
    return load(project_id)


def _note_music(project_id, music):
    """Write down which song goes under the reel and where. Laying it is _score_reel."""
    song = load_song(music["song"])
    with LOCK:
        data = load(project_id)
        if not data["merged"]:
            raise ValueError("Build the reel first. The music goes under the finished reel.")
        offset = float(music.get("offset") or 0)
        if offset <= -data["reel_seconds"] or offset >= song["duration"]:
            raise ValueError("Placed there, the song would not be heard in the reel.")
        pin = music.get("pin") or ""
        state = _merge_state(project_id, data["clips"])
        state["music"] = {
            "song": song["id"],
            "offset": round(offset, 3),
            "volume": min(2.0, max(0.0, float(music.get("volume", 0.8)))),
            "match_volume": min(1.0, max(0.0, float(music.get("match_volume", 1.0)))),
            "pin": pin if pin in data["merge_ids"] else "",
        }
        state["scored"] = False
        _write(_merge_file(project_id), state)


def clear_music(project_id):
    with LOCK:
        state = _merge_state(project_id, load(project_id)["clips"])
        state["music"], state["scored"] = None, False
        _write(_merge_file(project_id), state)
    files.remove(folder_for(project_id) / "exports" / "reel.mp4")
    return load(project_id)


def _score_reel(project_id):
    state = _merge_state(project_id, load(project_id)["clips"])
    music = state["music"]
    exports = folder_for(project_id) / "exports"
    if not music or not state["merged"] or not files.fetch(exports / "merge.mp4"):
        raise ValueError("Build the reel first. The music goes under the finished reel.")
    if not files.fetch(song_file(music["song"])):
        raise ValueError("That song is not in the library any more.")
    dest = exports / "reel.mp4"
    media.add_music(exports / "merge.mp4", song_file(music["song"]), dest,
                    offset=music["offset"], volume=music["volume"], match_volume=music["match_volume"],
                    tail=state["outro"])
    files.publish(dest, "video/mp4")
    with LOCK:
        state = _merge_state(project_id, load(project_id)["clips"])
        if state["merged"] and state["music"] == music:
            state["scored"] = True
            _write(_merge_file(project_id), state)
    return True


# ---------- a player's reel, made in one go ----------
# Once the moments are found, a player is chosen and the rest is done for them:
# that player's moments are picked, cut and joined in match order, and the song
# is laid. Every other reel is ticked by hand on the match page, as before.
# project.json keeps how far it has got, as "auto": {plan, status, step, error, at}.

AUTO_HOURS = 2.1   # the worker's own limit is two hours


def _plan_rows(project_id, plan):
    """The moments a plan picks, in the order it plays them."""
    from cricreel.highlights.pick import arrange, pick
    rows = pick(load_highlights(project_id), plan.get("seconds") or 0, plan.get("player") or "", plan.get("role") or "both",
                plan.get("kinds") or (), plan.get("dismissals") or (), plan.get("drop") or ())
    return arrange(rows, plan.get("order") or "match")


def _whole_plan(plan):
    """A plan with every field in it, checked. The song has to be in the library."""
    from cricreel.highlights import plan as plans
    wanted = plans.clean(plan)
    if not wanted["player"]:
        raise ValueError("Choose a player.")
    if wanted["song"]:
        load_song(wanted["song"])
    return wanted


def _plan_said(project_id, plan):
    """A plan read back in plain words, with what it comes to on this match."""
    from cricreel.highlights import plan as plans
    song = ""
    if plan.get("song"):
        try:
            song = load_song(plan["song"]).get("name") or ""
        except KeyError:
            pass
    return plans.said(plan, _plan_rows(project_id, plan) if plan.get("player") else [], song)


def _reel_plan(project_id, words, plan=None):
    """Ask the editor what plan someone's words come to. The answer is a plan, never a cut: see cricreel/editor.py.

    It runs where the slow work does, because that is where the model's key and library are. A failure comes
    back as words in "error", so it reads the same from this machine and from the worker.
    """
    from cricreel import editor
    from cricreel.highlights import plan as plans
    try:
        was = plans.clean(plan)
        made, cannot = editor.edit(words, was, load_highlights(project_id), list_songs())
        return {"plan": made, "said": _plan_said(project_id, made), "cannot": cannot, "error": ""}
    except ValueError as exc:
        return {"plan": None, "said": "", "cannot": [], "error": str(exc) or "The editor could not be asked."}


def reel_plan(project_id, words, plan=None):
    """The plan for a reel, from how someone says they want it cut. Nothing is built until they make the reel."""
    data = load(project_id)
    if data["status"] != "ready" or data["highlights_status"] != "ready":
        raise ValueError("Find the moments first. The editor cuts a reel from them.")
    answer = jobs.call("reel_plan", project_id, words, plan)
    if answer.get("error"):
        raise ValueError(answer["error"])
    return {"plan": answer["plan"], "said": answer["said"], "cannot": answer["cannot"]}


def auto_reel(project_id, plan=None):
    """Make one player's reel in one go, from the moments already found."""
    wanted = _whole_plan(plan)
    player, role = wanted["player"], wanted["role"]
    with LOCK:
        data = load(project_id)
        if (data.get("auto") or {}).get("status") == "running":
            return data  # one at a time: the one under way finishes first
        if data["status"] != "ready" or data["highlights_status"] != "ready":
            raise ValueError("Find the moments first. A player is chosen from them.")
        if not _plan_rows(project_id, wanted):
            what = {"batting": "sixes or fours", "bowling": "wickets", "fielding": "catches", "both": "moments"}[role]
            raise ValueError(f"No {what} were found for {player}.")
        data["auto"] = {"plan": wanted, "status": "running", "step": "cutting", "error": "", "at": _now()}
        _save_project(data)
    jobs.start("auto_reel", project_id)
    return load(project_id)


def _auto_note(project_id, **changes):
    with LOCK:
        data = load(project_id)
        data["auto"] = {**(data.get("auto") or {}), **changes}
        _save_project(data)
        return data["auto"]


def _auto_reel(project_id):
    try:
        plan = _auto_note(project_id, status="running", step="cutting", error="", at=_now()).get("plan") or {}
        from cricreel.highlights import plan as plans
        plan = plans.clean(plan)
        rows = _plan_rows(project_id, plan)
        if not rows:
            raise ValueError(f"No moments were found for {plan.get('player') or 'that player'}.")
        if any(_unlooked(row) for row in rows):
            _auto_note(project_id, step="checking")
            try:
                if _check_moments(project_id, {row["id"] for row in rows}):
                    rows = _plan_rows(project_id, plan) or rows  # a ball that could not be found has dropped out
            except Exception:
                pass  # the reel is made of the clips as they are
            _auto_note(project_id, step="cutting")
        again = plans.to_rectify(plan, rows)
        if again:
            # They said these clips are not right. Each is looked at closely before it is cut.
            _auto_note(project_id, step="checking")
            _rectify_moments(project_id, again)
            rows = _plan_rows(project_id, plan) or rows
            _auto_note(project_id, step="cutting")
        clip_ids, wild = [], plans.crazy(plan, rows)
        for row in rows:
            clip = accept_event(project_id, row["id"])
            _dress(project_id, clip["id"], plans.look(plan, row), wild.get(row["id"]))
            clip_ids.append(clip["id"])
        save_merge_order(project_id, clip_ids)
        with LOCK:
            # How this reel is cut stays with it, so rebuilding it after a change by hand cuts it the same way.
            state = _merge_state(project_id, load(project_id)["clips"])
            state.update(edit=plan["edit"], name=plans.first_name(plan["player"]), role=plan["role"])
            _write(_merge_file(project_id), state)
        _export_merge(project_id)
        if plan["song"] and plan["sound"] != "match":
            _auto_note(project_id, step="music")
            _lay_song(project_id, plan["song"], match_volume=0.0 if plan["sound"] == "music" else 1.0)
        elif load(project_id)["music"]:
            clear_music(project_id)  # the song of the reel before this one
        _auto_note(project_id, status="done", step="")
    except Exception as exc:
        _auto_note(project_id, status="failed", error=str(exc) or "Could not make the reel.")
    return True


def _dress(project_id, clip_id, look, wild=None):
    """Cut a moment's clip the way the plan asks. look is cricreel.highlights.plan.look for it, and wild what a
    crazy edit puts on it (cricreel.highlights.plan.crazy), or None for a plain one.

    A clip someone re-timed by hand keeps its times, and a caption someone typed stays theirs.
    """
    with LOCK:
        clips = _read(_clips_file(project_id), [])
        for clip in clips:
            if clip["id"] != clip_id:
                continue
            was = dict(clip)
            if clip.get("auto"):
                clip["start"], clip["end"] = look["start"], look["end"]
            clip["wide_from"], clip["effect"] = look["wide_from"], look["effect"]
            clip["crazy"] = dict(wild) if wild else None
            if not clip.get("caption") or clip.get("caption_auto"):  # none, or one a plan wrote: this plan's to set
                if look["words"]:
                    clip["caption"], clip["caption_auto"] = look["caption"], look["words"]
                    clip["caption_style"], clip["caption_position"] = ("tag", "top") if look["words"] == "tag" else ("bar", "bottom")
                elif clip.get("caption_auto"):
                    clip["caption"], clip["caption_auto"] = "", ""
                    clip["caption_style"], clip["caption_position"] = "bar", "bottom"
            if clip != was:
                clip["exported"] = False
        _write(_clips_file(project_id), clips)


def _lay_song(project_id, song_id, match_volume=1.0):
    """A song under the reel with its strongest hook on the first shot, as the music panel puts it when a song is picked."""
    song = load_song(song_id)
    data = load(project_id)
    shots = [row for row in data["reel"] if row.get("shot") is not None]
    hooks = song.get("hooks") or []
    offset, pin = 0.0, ""
    if hooks and shots:
        offset, pin = round(hooks[0]["t"] - shots[0]["shot"], 2), shots[0]["id"]
    if offset <= -data["reel_seconds"] or offset >= song["duration"]:
        offset, pin = 0.0, ""
    _note_music(project_id, {"song": song_id, "offset": offset, "pin": pin, "match_volume": match_volume})
    _score_reel(project_id)


# ---------- the song library ----------
# Songs belong to the site, not to one match: songs/<id>/ holds the audio and
# what was heard in it. One is added from the page, or by dropping a file in the
# songs folder of the repo, which is taken in the next time the list is asked for.

SONG_FOLDER = config.ROOT / "songs"
AUDIO = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac", ".wav": "audio/wav",
         ".ogg": "audio/ogg", ".flac": "audio/flac"}


def _song_folder(song_id):
    if not SAFE.match(song_id or ""):
        raise KeyError(song_id)
    return WORKSPACES / "songs" / song_id


def song_file(song_id):
    return _song_folder(song_id) / "audio"


def _song_id(filename):
    return re.sub(r"[^\w]+", "-", Path(filename or "").stem, flags=re.ASCII).strip("-_").lower()[:60]


def load_song(song_id):
    data = _read(_song_folder(song_id) / "song.json", None)
    if not data:
        raise KeyError(song_id)
    return data


def list_songs():
    ids = set(files.folders(WORKSPACES / "songs"))
    if SONG_FOLDER.exists():
        for path in sorted(SONG_FOLDER.iterdir()):
            if path.suffix.lower() in AUDIO and _song_id(path.name) and _song_id(path.name) not in ids:
                try:
                    with path.open("rb") as handle:
                        ids.add(add_song(path.name, handle)["id"])
                except Exception:
                    continue  # not a song ffmpeg can read: leave it
    found = []
    for song_id in ids:
        try:
            found.append(load_song(song_id))
        except KeyError:
            continue
    return sorted(found, key=lambda row: row["name"].lower())


def add_song(filename, fileobj):
    kind = AUDIO.get(Path(filename or "").suffix.lower())
    song_id = _song_id(filename)
    if not kind or not song_id:
        raise ValueError("A song is an mp3, m4a, aac, wav, ogg or flac file.")
    dest = song_file(song_id)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("wb") as out:
        shutil.copyfileobj(fileobj, out)
    files.publish(dest, kind)
    try:
        jobs.call("song", song_id, Path(filename).stem, kind)
    except Exception:
        files.remove_folder(_song_folder(song_id))
        raise ValueError("Could not read that song.")
    if files.REMOTE:
        dest.unlink(missing_ok=True)
    return load_song(song_id)


def _listen(song_id, name, kind):
    """Find the song's length, shape and hooks, and write them beside it."""
    from cricreel import music
    if not files.fetch(song_file(song_id)):
        raise ValueError("The song did not arrive.")
    heard = music.analyse(song_file(song_id))
    _write(_song_folder(song_id) / "song.json", {"id": song_id, "name": name, "type": kind, "added_at": _now(), **heard})
    return True


def remove_song(song_id):
    load_song(song_id)
    files.remove_folder(_song_folder(song_id))


# ---------- public pages ----------
# Making a match public copies its finished reel and clips to public/<share id>/.
# That copy is the whole public page: it stays when the match itself is cleared
# out after a day, and it goes when the page is made private again.

def _share_folder(share_id):
    if not SAFE.match(share_id or ""):
        raise KeyError(share_id)
    return WORKSPACES / "public" / share_id


def load_share(share_id):
    data = _read(_share_folder(share_id) / "share.json", None)
    if not data:
        raise KeyError(share_id)
    return data


def list_shares():
    found = []
    for share_id in files.folders(WORKSPACES / "public"):
        try:
            found.append(load_share(share_id))
        except KeyError:
            continue
    return sorted(found, key=lambda row: row.get("created_at") or "", reverse=True)


def share_file(share_id, name):
    """The reel or one clip of a public page. name is "reel" or a clip id."""
    data = load_share(share_id)
    if name == "reel":
        if not data.get("reel"):
            raise KeyError(name)
    elif name not in {clip["id"] for clip in data.get("clips", [])}:
        raise KeyError(name)
    return _share_folder(share_id) / f"{name}.mp4"


def publish_match(project_id, user="", user_name=""):
    """Put the match's reel and finished clips on a public page, or refresh the page it has."""
    with LOCK:
        data = load(project_id)
        exports = folder_for(project_id) / "exports"
        in_reel = data["merge_ids"] if data["merged"] else []
        clips = [clip for clip in data["clips"] if clip.get("exported") and files.exists(exports / f"{clip['id']}.mp4")]
        clips.sort(key=lambda clip: (in_reel.index(clip["id"]) if clip["id"] in in_reel else len(in_reel), clip["start"]))
        reel_file = exports / ("reel.mp4" if data["scored"] else "merge.mp4")
        reel = bool(data["merged"]) and files.exists(reel_file)
        if not reel and not clips:
            raise ValueError("Build the reel first. A public page shows the reel and its clips.")
        share_id = data.get("share") or secrets.token_urlsafe(12)
        folder = _share_folder(share_id)
        old = _read(folder / "share.json", None) or {}
        files.remove_folder(folder)
        if reel:
            files.copy(reel_file, folder / "reel.mp4")
        for clip in clips:
            files.copy(exports / f"{clip['id']}.mp4", folder / f"{clip['id']}.mp4")
        _write(folder / "share.json", {
            "id": share_id,
            "project_id": project_id,
            "title": data["title"],
            "user": old.get("user") or user,
            "user_name": old.get("user_name") or user_name,
            "created_at": old.get("created_at") or _now(),
            "updated_at": _now(),
            "reel": reel,
            "clips": [{"id": clip["id"], "caption": clip.get("caption") or clip.get("label") or clip.get("person") or "",
                       "seconds": round(clip["end"] - clip["start"], 1)} for clip in clips],
        })
        data["share"] = share_id
        _save_project(data)
        return load(project_id)


def unpublish(share_id):
    """Take a public page down. The match, if it is still there, goes back to private."""
    with LOCK:
        share = load_share(share_id)
        files.remove_folder(_share_folder(share_id))
        try:
            data = load(share["project_id"])
        except KeyError:
            return
        if data.get("share") == share_id:
            data["share"] = ""
            _save_project(data)


# The work that needs the video on disk. api.jobs runs these here or on the worker.
TASKS = {
    "download": _download,
    "ingest": _ingest,
    "detect": _detect,
    "scorecard": _save_scorecard,
    "scan_window": _scan_window,
    "export_clip": _export_clip,
    "export_merge": _export_merge,
    "score_reel": _score_reel,
    "auto_reel": _auto_reel,
    "reel_plan": _reel_plan,
    "song": _listen,
}
