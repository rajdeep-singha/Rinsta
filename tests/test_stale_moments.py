"""A wrong moment must not outlive the scan that made it."""
import json

import pytest

from api import store
from cricreel.highlights.events import DETECTOR


def moment(event_id, start, end, over="8.2", player="Aanuj Agarwwal"):
    return {
        "id": event_id, "kind": "wicket", "tier": "S", "score": 90.0, "t": end - 5, "start": start, "end": end,
        "over": over, "player": player, "bowler": "Manish", "caption": f"OUT — {player}",
        "innings": 1, "confidence": "exact", "runs": 86, "wickets": 1,
    }


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "WORKSPACES", tmp_path)
    data = store._blank("match1", "A match", "upload")
    data.update(status="ready", duration=20000, highlights_status="ready", detector=DETECTOR)
    store._save_project(data)
    store._write(store._events_file("match1"), [moment("old", 3430.0, 3448.0, over="8.4")])
    return "match1"


def test_a_rescan_moves_an_accepted_clip_to_the_new_time(project):
    clip = store.accept_event(project, "old")
    assert clip["auto"] and (clip["start"], clip["end"]) == (3430.0, 3448.0)
    # the same ball, found again in a different place
    store._resync_clips(project, [moment("new", 3213.0, 3232.0, over="8.4")])
    [moved] = store.load(project)["clips"]
    assert (moved["start"], moved["end"]) == (3213.0, 3232.0)
    assert moved["exported"] is False


def test_a_moment_is_accepted_with_no_caption_burned_in(project):
    clip = store.accept_event(project, "old")
    assert clip["caption"] == ""
    assert clip["label"] == "OUT — Aanuj Agarwwal"


def test_a_rescan_takes_the_stock_caption_off_and_marks_the_reel_stale(project):
    first = store.accept_event(project, "old")
    second = store.add_clip(project, 100.0, 105.0, "My cut", "")
    # as an older version left it: the stock caption burned in, and a reel built from it
    store.update_clip(project, first["id"], {"caption": "OUT — Aanuj Agarwwal"})
    store._write(store._merge_file(project), {"clip_ids": [first["id"], second["id"]], "merged": True})
    assert store.load(project)["merged"]
    store._resync_clips(project, [{**moment("new", 3430.0, 3448.0, over="8.4"), "ball": 3433.0}])
    data = store.load(project)
    clip = next(row for row in data["clips"] if row["id"] == first["id"])
    assert clip["caption"] == "" and clip["label"] == "OUT — Aanuj Agarwwal"
    assert clip["shot"] == 3433.0
    assert next(row for row in data["clips"] if row["id"] == second["id"])["caption"] == "My cut"
    assert not data["merged"]


def test_a_rescan_keeps_a_caption_someone_wrote(project):
    clip = store.accept_event(project, "old")
    store.update_clip(project, clip["id"], {"caption": "What a ball"})
    store._resync_clips(project, [moment("new", 3430.0, 3448.0, over="8.4")])
    [kept] = store.load(project)["clips"]
    assert kept["caption"] == "What a ball"


def test_a_rescan_drops_a_clip_whose_moment_is_gone(project):
    store.accept_event(project, "old")
    # the new scan puts this wicket at 8.2, so the 8.4 moment no longer exists
    gone = store._resync_clips(project, [moment("new", 3213.0, 3232.0, over="8.2")])
    assert len(gone) == 1
    assert store.load(project)["clips"] == []


def test_a_clip_retimed_by_hand_is_left_alone(project):
    clip = store.accept_event(project, "old")
    store.update_clip(project, clip["id"], {"start": 3425.0})
    assert store._resync_clips(project, []) == []
    [kept] = store.load(project)["clips"]
    assert kept["start"] == 3425.0


def test_a_hand_cut_clip_is_never_touched(project):
    store.add_clip(project, 100.0, 130.0, "My cut", "")
    assert store._resync_clips(project, []) == []
    assert len(store.load(project)["clips"]) == 1


def test_moments_from_an_older_detector_are_not_shown(project):
    assert len(store.load_highlights(project)) == 1
    meta = store.WORKSPACES / project / "project.json"
    data = json.loads(meta.read_text())
    data["detector"] = DETECTOR - 1
    meta.write_text(json.dumps(data))
    assert store.load(project)["highlights_status"] == "idle"
    assert store.load_highlights(project) == []
