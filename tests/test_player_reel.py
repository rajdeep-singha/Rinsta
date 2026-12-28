"""A player's reel in one go: once the moments are found, choose a player and the reel is made."""
import pytest

from api import files, jobs, main, media, store
from api.schemas import ReelPlan
from cricreel.highlights.events import DETECTOR
from cricreel.highlights.pick import of_player, pick
from tests.test_desk import _sample
from tests.test_music import _level, _song


def moment(event_id, start, end, kind="six", tier="A", score=50.0, player="Asha", bowler="Bala", confidence="exact", ball=None):
    return {
        "id": event_id, "kind": kind, "tier": tier, "score": score, "t": end, "start": start, "end": end,
        "ball": ball if ball is not None else (start + end) / 2, "over": "1.1", "player": player, "bowler": bowler,
        "caption": f"{kind.upper()} — {event_id}", "innings": 1, "confidence": confidence, "runs": 10, "wickets": 0,
    }


def ids(rows):
    return [row["id"] for row in rows]


MATCH = [
    moment("asha-four", 10, 18, "four", "B", 20, player="Asha", bowler="Bala"),
    moment("asha-six", 100, 108, "six", "A", 60, player="Asha", bowler="Chand"),
    moment("asha-out", 200, 210, "wicket", "S", 90, player="Asha", bowler="Bala"),
    moment("dev-six", 300, 308, "six", "A", 55, player="Dev", bowler="Asha"),
    moment("dev-out", 400, 410, "wicket", "S", 80, player="Dev", bowler="Asha"),
    moment("esha-out", 500, 510, "wicket", "A", 70, player="Esha", bowler="Asha"),
    moment("asha-guess", 600, 629, "six", "A", 80, player="Asha", bowler="Bala", confidence="window"),
]


def test_a_players_moments_are_the_boundaries_they_hit_and_the_wickets_they_took():
    assert ids(of_player(MATCH, "Asha", "batting")) == ["asha-four", "asha-six", "asha-guess"]
    assert ids(of_player(MATCH, "asha", "bowling")) == ["dev-out", "esha-out"]      # not the ball that got her out
    assert ids(of_player(MATCH, " Asha ", "both")) == ["asha-four", "asha-six", "dev-out", "esha-out", "asha-guess"]
    assert ids(of_player(MATCH, "Bala", "bowling")) == ["asha-out"]                  # nor the boundaries hit off him
    assert of_player(MATCH, "Bala", "batting") == [] and of_player(MATCH, "Nobody") == []


def test_the_reel_is_the_players_moments_in_match_order_and_the_best_when_it_is_kept_short():
    assert ids(pick(MATCH, 0, "Asha", "batting")) == ["asha-four", "asha-six"]       # all but the half minute of guessing
    assert ids(pick(MATCH, 0, "Asha", "both")) == ["asha-four", "asha-six", "dev-out", "esha-out"]
    assert ids(pick(MATCH, 0, "Bala", "bowling")) == ["asha-out"]                    # one moment is a reel too
    assert ids(pick(MATCH, 20, "Asha", "both")) == ["asha-six", "dev-out"]           # the best out, then the best boundary
    assert ids(pick(MATCH, 28, "Asha", "both")) == ["asha-four", "asha-six", "dev-out"]
    assert ids(pick(MATCH, 5, "Asha", "both")) == ["asha-six", "dev-out"]            # never fewer than two when there are two
    assert ids(pick([MATCH[-1]], 0, "Asha", "batting")) == ["asha-guess"]            # a guess is used when it is all there is
    long = [moment("long", 0, 25, "six", "A", 70), moment("short", 50, 58, "four", "B", 10), moment("six", 80, 88, "six", "A", 60)]
    assert ids(pick(long, 20, "Asha", "batting")) == ["short", "six"]                # the long one is passed over for ones that fit


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(files, "WORKSPACES", tmp_path / "work")
    monkeypatch.setattr(store, "WORKSPACES", tmp_path / "work")
    monkeypatch.setattr(store, "SONG_FOLDER", tmp_path / "songs")
    # the work is done on the spot, so a test can look at what came of it
    monkeypatch.setattr(jobs, "start", lambda name, *args: store.TASKS[name](*args))
    return tmp_path


# A four second match: Asha is out to Bala, hits a six off him, then bowls Dev.
FOUND = [
    moment("asha-six", 1.6, 2.6, "six", "A", 60, player="Asha", bowler="Bala", ball=2.1),
    moment("asha-out", 0.2, 1.4, "wicket", "S", 90, player="Asha", bowler="Bala", ball=0.8),
    moment("dev-out", 2.8, 3.8, "wicket", "S", 85, player="Dev", bowler="Asha", ball=3.3),
]


def _match(desk, rows=FOUND):
    """A match as a scan leaves it: the video here, its moments on file."""
    with _sample(desk / "upload.mp4").open("rb") as handle:
        pid = store.create_from_upload("upload.mp4", handle)["id"]
    store._write(store._events_file(pid), rows)
    data = store.load(pid)
    data.update(highlights_status="ready", detector=DETECTOR)
    store._save_project(data)
    return pid


def _labels(project):
    names = {clip["id"]: clip["label"] for clip in project["clips"]}
    return [names[row["id"]] for row in project["reel"]]


def test_a_players_reel_is_cut_joined_and_given_its_song_in_one_go(desk):
    (desk / "songs").mkdir()
    _song(desk / "songs" / "Deep Urban (demo).wav")
    hook = store.list_songs()[0]["hooks"][0]["t"]
    pid = _match(desk)

    made = main.make_reel(pid, ReelPlan(player="Asha", role="both", song="deep-urban-demo"))
    assert made["auto"]["status"] == "done" and made["auto"]["plan"]["player"] == "Asha"
    assert made["merged"] and made["scored"]
    assert _labels(made) == ["SIX — asha-six", "WICKET — dev-out"]            # hers alone, in match order
    first = made["reel"][0]
    assert abs(first["shot"] - 0.5) < 0.05                                    # the ball, half a second into its clip
    # the song's strongest hook is on that first shot
    assert made["music"]["pin"] == first["id"] and abs(made["music"]["offset"] - (hook - first["shot"])) < 0.02
    reel, bare = store.merge_path(pid), store.merge_path(pid, clean=True)
    # two seconds of cricket, then the end card
    assert reel.name == "reel.mp4" and abs(media.probe(reel)["duration"] - 2.0 - media.OUTRO_SECONDS) < 0.2
    assert abs(made["reel_seconds"] - 2.0) < 0.1
    assert _level(reel, 0.1, 0.3) - _level(bare, 0.1, 0.3) < 1                # before the shot the song is quiet
    assert _level(reel, 0.7, 0.4) - _level(bare, 0.7, 0.4) > 2                # from the shot on it is the louder of the two

    # the bowler's reel replaces it: the one wicket he took, a reel of one clip
    bowler = store.auto_reel(pid, {"player": "Bala", "role": "bowling"})
    assert bowler["auto"]["status"] == "done" and _labels(bowler) == ["WICKET — asha-out"]
    assert abs(bowler["reel_seconds"] - 1.2) < 0.1
    # and it can be built again after an edit, one clip or not
    assert store.export_merge(pid)["merged"]


def test_a_reel_is_refused_when_there_is_nothing_to_make_it_from(desk, monkeypatch):
    pid = _match(desk)
    for plan, why in (
        ({}, "Choose a player"),
        ({"player": "Asha", "role": "sideways"}, "role is one of"),
        ({"player": "Asha", "captions": "loud"}, "captions is one of"),
        ({"player": "Asha", "kinds": ["wide"]}, "kinds holds any of"),
        ({"player": "Asha", "role": "fielding"}, "No catches were found for Asha"),
        ({"player": "Bala", "role": "batting"}, "No sixes or fours were found for Bala"),
        ({"player": "Dev", "role": "bowling"}, "No wickets were found for Dev"),
        ({"player": "Nobody"}, "No moments were found for Nobody"),
    ):
        with pytest.raises(ValueError, match=why):
            store.auto_reel(pid, plan)
    with pytest.raises(KeyError):
        store.auto_reel(pid, {"player": "Asha", "song": "no-such-song"})
    assert store.load(pid).get("auto") is None and not store.load(pid)["merged"]

    # before the moments are found there is no player to choose
    data = store.load(pid)
    data["highlights_status"] = "idle"
    store._save_project(data)
    with pytest.raises(ValueError, match="Find the moments first"):
        store.auto_reel(pid, {"player": "Asha"})


def test_one_reel_is_made_at_a_time_and_a_failure_says_why(desk, monkeypatch):
    pid = _match(desk)
    started = []
    monkeypatch.setattr(jobs, "start", lambda name, *args: started.append((name, args)))
    first = store.auto_reel(pid, {"player": "Asha", "role": "batting"})
    assert first["auto"]["status"] == "running" and started == [("auto_reel", (pid,))]
    again = store.auto_reel(pid, {"player": "Bala", "role": "bowling"})
    assert again["auto"]["plan"]["player"] == "Asha" and len(started) == 1     # the one under way finishes first

    def broken(*args, **kwargs):
        raise media.MediaError("Could not merge those clips.")

    monkeypatch.setattr(media, "merge_vertical", broken)
    store.TASKS["auto_reel"](pid)
    failed = store.load(pid)["auto"]
    assert failed["status"] == "failed" and failed["error"] == "Could not merge those clips."


def test_a_reel_the_worker_never_finished_is_shown_as_failed(desk):
    pid = _match(desk)
    store._auto_note(pid, plan={"player": "Asha", "role": "both", "seconds": 0, "song": ""}, status="running",
                     step="cutting", error="", at="2020-01-01T00:00:00+00:00")
    stalled = store.load(pid)["auto"]
    assert stalled["status"] == "failed" and "did not finish" in stalled["error"]
    assert store.auto_reel(pid, {"player": "Asha"})["auto"]["status"] == "done"   # and it can be started again
