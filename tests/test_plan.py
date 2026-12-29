"""A reel's plan: what can be asked of it, in ticks or in words, and what each choice does to the clips."""
import json
import shutil

import numpy as np
import pytest

from api import main, media, store
from api.schemas import EditAsk, ReelPlan
from cricreel import editor
from cricreel.highlights import plan as plans
from cricreel.highlights import sound
from cricreel.highlights.pick import arrange, of_player, pick
from tests.test_desk import _sample
from tests.test_player_reel import _match, desk, ids, moment  # noqa: F401  (desk is a fixture)


def wicket(event_id, start, how, bowler="Bala", fielder="", detail="", tier="A", score=50.0, ball=None, batter="Asha"):
    row = moment(event_id, start, start + 12, "wicket", tier, score, player=batter, bowler=bowler, ball=ball or start + 5)
    return {**row, "how": how, "fielder": fielder, "detail": detail}


MATCH = [
    wicket("deep", 100, "caught", fielder="Chand", detail="c Chand b Bala", tier="S", score=90),
    wicket("keeper", 200, "caught", fielder="Dev", detail="c †Dev b Bala", score=60),
    wicket("stumps", 300, "bowled", detail="b Bala", score=70),
    wicket("ran", 400, "run_out", bowler="Esha", fielder="Chand", detail="run out (Chand)", score=40),
    moment("six", 500, 508, "six", "A", 80, player="Chand", bowler="Bala", ball=504),
    moment("four", 600, 608, "four", "B", 20, player="Chand", bowler="Bala", ball=604),
]


def test_fielding_is_the_catches_stumpings_and_run_outs_that_were_theirs():
    assert ids(of_player(MATCH, "Chand", "fielding")) == ["deep", "ran"]
    assert ids(of_player(MATCH, "chand", "both")) == ["deep", "ran", "six", "four"]
    assert ids(of_player(MATCH, "Bala", "fielding")) == [] and ids(of_player(MATCH, "Bala", "bowling")) == ["deep", "keeper", "stumps"]


def test_a_plan_keeps_kinds_and_ways_of_getting_out_leaves_moments_out_and_orders_the_rest():
    assert ids(pick(MATCH, 0, "Bala", "bowling", dismissals=["caught"])) == ["deep", "keeper"]
    assert ids(pick(MATCH, 0, "Bala", "bowling", drop=["keeper"])) == ["deep", "stumps"]
    assert ids(pick(MATCH, 0, "Chand", "both", kinds=["six", "four"])) == ["six", "four"]
    assert ids(pick(MATCH, 0, "Chand", "both", dismissals=["caught"])) == ["deep", "six", "four"]   # only wickets are sifted
    rows = pick(MATCH, 0, "Bala", "bowling")
    assert ids(arrange(rows)) == ["deep", "keeper", "stumps"]
    assert ids(arrange(rows, "best_first")) == ["deep", "stumps", "keeper"]
    assert ids(arrange(rows, "best_last")) == ["keeper", "stumps", "deep"]


def test_a_plan_is_made_whole_and_a_wrong_value_is_refused():
    plan = plans.clean({"player": " Bala ", "kinds": ["four", "wicket"], "drop": ["b", "a", "a"], "seconds": 9000})
    assert plan == {
        "player": "Bala", "song": "", "seconds": 600.0, "role": "both", "order": "match", "catches": "wide",
        "captions": "tag", "pace": "normal", "sound": "both", "edit": "plain", "kinds": ["wicket", "four"],
        "dismissals": [], "drop": ["a", "b"], "rectify": [], "trim": {}, "fade": False,
    }
    assert plans.clean(ReelPlan(player="Bala").model_dump()) == plans.clean({"player": "Bala"})   # the API's shape is the plan's
    for wrong in ({"order": "backwards"}, {"dismissals": ["hit wicket"]}, {"seconds": "long"}):
        with pytest.raises(ValueError):
            plans.clean(wrong)


def test_each_choice_changes_the_cut_and_nothing_else():
    deep, keeper, six = MATCH[0], MATCH[1], MATCH[4]
    plain = plans.clean({"player": "Bala", "catches": "pitch", "captions": "none"})
    assert plans.look(plain, deep) == {"start": 100, "end": 112, "wide_from": None, "caption": "", "words": "", "effect": "none"}
    # a catch in the outfield cuts to the whole picture once the ball is in the air; the keeper's stays on the pitch
    wide = plans.clean({"player": "Bala"})
    assert plans.look(wide, deep)["wide_from"] == 105 + plans.WIDE_AFTER
    assert plans.look(wide, keeper)["wide_from"] is None and plans.look(wide, MATCH[2])["wide_from"] is None
    assert plans.outfield(deep) and not plans.outfield(keeper) and not plans.outfield(MATCH[3])
    # a clip says what happened in one word and no more, or nothing: nobody's name is written on it
    assert [plans.look(wide, row)["caption"] for row in (deep, six, MATCH[5])] == ["OUT", "6", "4"]
    assert plans.look(wide, deep)["words"] == "tag"
    faded = plans.look(plans.clean({"captions": "none", "fade": True}), six)
    assert faded == {"start": 500, "end": 508, "wide_from": None, "caption": "", "words": "", "effect": "fade"}
    # a plan kept from when the scorecard's line could be asked for is read as the one word
    assert plans.clean({"captions": "card"})["captions"] == "tag" and "card" not in plans.CAPTIONS
    assert plans.look(wide, {**six, "kind": "other"})["caption"] == ""                 # a moment with no word for it has none
    # tight is less either side of the ball, never more than the clip had
    tight = plans.look(plans.clean({"pace": "tight"}), deep)
    assert (tight["start"], tight["end"]) == (102, 109.5)
    # a moment whose ball is not in its clip is left as it was found
    lost = {**deep, "ball": 300}
    assert plans.look(plans.clean({"pace": "tight"}), lost)["start"] == 100 and plans.look(wide, lost)["wide_from"] is None


def test_the_plan_is_read_back_in_plain_words():
    plan = plans.clean({"player": "Bala", "role": "bowling", "order": "best_first"})
    rows = arrange(pick(MATCH, 0, "Bala", "bowling"), "best_first")
    said = plans.said(plan, rows)
    assert said.startswith("Bala's bowling: 3 wickets, the best first.")
    assert "1 catch cuts to the whole picture after the ball, to show the fielder." in said
    assert "4, 6 or OUT comes up on each clip." in said and "No music." in said and said.endswith("About 36s.")
    assert "Nothing is written on the clips." in plans.said({**plan, "captions": "none"}, rows)
    quiet = plans.said(plans.clean({"player": "Chand", "role": "batting", "sound": "music", "seconds": 10}), MATCH[4:], "Deep Urban")
    assert "Chand's batting: 1 six, 1 four, in match order." in quiet and "Deep Urban under it, with the match sound off." in quiet
    assert quiet.endswith("About 16s, kept to 10s.")
    assert "No song is chosen, so the match sound stays." in plans.said(plans.clean({"player": "Chand", "sound": "music"}), MATCH[4:])


# ---------- the editor: the plan from a sentence ----------

SONGS = [{"id": "deep-urban", "name": "Deep Urban"}]


def answer(plan=None, cannot=()):
    return lambda prompt: json.dumps({"plan": plan or {}, "cannot": list(cannot)})


def test_the_model_is_shown_the_choices_the_plan_the_moments_and_the_words():
    prompt = editor.brief("only the catches, slow", {"player": "Bala", "role": "bowling"}, MATCH, SONGS)
    assert "<words>\nonly the catches, slow\n</words>" in prompt
    assert "deep | wicket | 1.1 | Asha | Bala | caught | Chand | S" in prompt and "deep-urban | Deep Urban" in prompt
    assert '"role": "bowling"' in prompt and "best_first" in prompt and "caught_and_bowled" in prompt
    assert '"captions": tag (4, 6 or OUT' in prompt and '"replay"' not in prompt
    assert len(editor.brief("x" * 5000, {}, MATCH)) < len(prompt) + editor.WORDS + 200       # a long request is cut short


def test_the_editors_answer_changes_only_what_it_names_and_only_to_what_a_plan_allows():
    was = {"player": "Bala", "role": "both", "captions": "none"}
    plan, cannot = editor.edit("his catches only, tight, best first, no song", was, MATCH, SONGS, model=answer(
        {"role": "bowling", "dismissals": ["caught"], "pace": "tight", "order": "best_first", "sound": "match", "drop": ["keeper"]}))
    assert cannot == []
    assert plan == plans.clean({**was, "role": "bowling", "dismissals": ["caught"], "pace": "tight", "order": "best_first",
                                "sound": "match", "drop": ["keeper"]})
    assert plan["captions"] == "none"                                                         # what it did not name stays

    # whatever is not a choice is passed over: a made-up value, a moment the match does not have, a song not in the library
    plan, cannot = editor.edit("zoom in on the stumps and write BOOM", was, MATCH, SONGS, model=answer(
        {"replay": "wickets", "order": "sideways", "drop": ["keeper", "no-such-moment"], "song": "their-own.mp3", "seconds": "long",
         "fade": "yes", "kinds": ["wicket", "wide"], "start": 3.0, "caption": "BOOM", "player": "Somebody Else"},
        ["A reel cannot zoom in.", "Text of your own is not something the editor writes.", 7, "", "x" * 400, "five", "six"]))
    assert plan == plans.clean({**was, "drop": ["keeper"], "kinds": ["wicket"]}) and "replay" not in plan
    assert cannot[:2] == ["A reel cannot zoom in.", "Text of your own is not something the editor writes."]
    assert len(cannot) == editor.NOTES and all(len(note) <= editor.NOTE for note in cannot)

    # a player is one the scorecard named, however it was typed; a song is one from the library
    plan, _ = editor.edit("make it chand's", was, MATCH, SONGS, model=answer({"player": " CHAND ", "song": "deep-urban", "seconds": 45}))
    assert (plan["player"], plan["song"], plan["seconds"]) == ("Chand", "deep-urban", 45.0)


def test_an_answer_wrapped_in_a_fence_is_read_and_one_that_is_not_json_is_refused():
    fenced = lambda prompt: 'Here you go:\n```json\n{"plan": {"pace": "tight"}, "cannot": []}\n```'
    assert editor.edit("quick", {"player": "Bala"}, MATCH, model=fenced)[0]["pace"] == "tight"
    for text in ("I would cut it tight.", "{not json}", "[1, 2]", ""):
        with pytest.raises(editor.NoEditor):
            editor.edit("quick", {"player": "Bala"}, MATCH, model=lambda prompt: text)
    with pytest.raises(ValueError, match="Say how"):
        editor.edit("  ", {"player": "Bala"}, MATCH, model=answer())


def test_with_no_key_there_is_no_editor_and_it_says_so(monkeypatch):
    monkeypatch.setattr(editor.config, "CURSOR_API_KEY", "")
    monkeypatch.setattr(editor.config, "ANTHROPIC_API_KEY", "")
    with pytest.raises(editor.NoEditor, match="not set up"):
        editor.ask("anything")


needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")

# A four second match: Bala bowls Asha, then has Dev caught in the deep by Chand.
FOUND = [
    {**moment("asha-out", 0.1, 1.0, "wicket", "A", 60, player="Asha", bowler="Bala", ball=0.5), "how": "bowled", "detail": "b Bala"},
    {**moment("dev-out", 1.0, 3.9, "wicket", "S", 90, player="Dev", bowler="Bala", ball=1.1), "how": "caught", "fielder": "Chand",
     "detail": "c Chand b Bala"},
]


@needs_ffmpeg
def test_words_become_a_plan_and_the_plan_is_what_gets_built(desk, monkeypatch):
    pid = _match(desk, FOUND)
    asked = []

    def model(prompt):
        asked.append(prompt)
        return json.dumps({"plan": {"role": "bowling", "captions": "none", "order": "best_first"},
                           "cannot": ["A reel cannot follow the ball."]})
    monkeypatch.setattr(editor, "ask", model)

    body = EditAsk(words="his wickets, best first, nothing written on them. follow the ball", plan=ReelPlan(player="Bala"))
    made = main.plan_reel(pid, body)
    assert "dev-out | wicket" in asked[0] and "follow the ball" in asked[0]
    assert made["cannot"] == ["A reel cannot follow the ball."]
    assert made["plan"]["captions"] == "none" and made["plan"]["player"] == "Bala"
    assert made["said"].startswith("Bala's bowling: 2 wickets, the best first.") and "Nothing is written" in made["said"]
    assert store.load(pid).get("auto") is None and not store.load(pid)["clips"]             # asking builds nothing

    # the page sends the plan back as it came, and the reel is cut from it
    reel = main.make_reel(pid, ReelPlan(**made["plan"]))
    assert reel["auto"]["status"] == "done" and reel["auto"]["plan"]["captions"] == "none"
    clips = {clip["label"]: clip for clip in reel["clips"]}
    caught, bowled = clips["WICKET — dev-out"], clips["WICKET — asha-out"]
    assert [row["id"] for row in reel["reel"]] == [caught["id"], bowled["id"]]              # the best first
    assert caught["caption"] == "" and bowled["caption"] == ""                              # and no name on either
    raw = {clip["id"]: clip for clip in store._read(store._clips_file(pid), [])}
    assert raw[caught["id"]]["wide_from"] == 2.3 and raw[bowled["id"]]["wide_from"] is None   # only the catch in the deep
    assert abs(reel["reel_seconds"] - 3.8) < 0.2

    # made again with nothing said, each clip has its one word in a badge at the top, and the catch stays on the pitch if asked
    plain = main.make_reel(pid, ReelPlan(player="Bala", role="bowling", catches="pitch"))
    assert [(clip["caption"], clip["caption_style"], clip["caption_position"]) for clip in plain["clips"]] == [("OUT", "tag", "top")] * 2
    raw = {clip["id"]: clip for clip in store._read(store._clips_file(pid), [])}
    assert all(raw[clip["id"]]["wide_from"] is None and raw[clip["id"]]["caption_auto"] == "tag" for clip in plain["clips"])

    # a caption someone types is theirs: it goes where captions go, and no later plan touches it
    store.update_clip(pid, bowled["id"], {"caption": "Castled!"})
    bare = main.make_reel(pid, ReelPlan(player="Bala", role="bowling", captions="none"))
    clips = {clip["label"]: clip for clip in bare["clips"]}
    assert clips["WICKET — dev-out"]["caption"] == "" and clips["WICKET — dev-out"]["caption_style"] == "bar"
    typed = clips["WICKET — asha-out"]
    assert (typed["caption"], typed["caption_style"], typed["caption_position"]) == ("Castled!", "bar", "bottom")
    again = main.make_reel(pid, ReelPlan(player="Bala", role="bowling"))
    assert {clip["label"]: clip["caption"] for clip in again["clips"]} == {"WICKET — dev-out": "OUT", "WICKET — asha-out": "Castled!"}


@needs_ffmpeg
def test_the_editor_failing_is_said_in_words_and_nothing_is_built(desk, monkeypatch):
    pid = _match(desk, FOUND)
    monkeypatch.setattr(editor.config, "CURSOR_API_KEY", "")
    monkeypatch.setattr(editor.config, "ANTHROPIC_API_KEY", "")
    with pytest.raises(main.HTTPException) as refused:
        main.plan_reel(pid, EditAsk(words="his wickets", plan=ReelPlan(player="Bala")))
    assert refused.value.status_code == 400 and "not set up" in refused.value.detail
    data = store.load(pid)
    data["highlights_status"] = "idle"
    store._save_project(data)
    with pytest.raises(ValueError, match="Find the moments first"):
        store.reel_plan(pid, "his wickets", {"player": "Bala"})


def _frame(video, at):
    raw = media.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", str(video), "-frames:v", "1", "-vf", "scale=270:480",
                     "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.uint8).reshape(480, 270, 3).astype(float)


@needs_ffmpeg
def test_a_clip_can_cut_to_the_whole_picture_after_the_ball(tmp_path):
    src = _sample(tmp_path / "source.mp4")
    dest = tmp_path / "clip.mp4"
    media.export_vertical(src, dest, 0.5, 3.5, wide_at=1.5, effect="fade")
    cut = media.probe(dest)
    assert (cut["width"], cut["height"]) == (1080, 1920) and abs(cut["duration"] - 3.0) < 0.2

    def sharpest(at, row):
        """The hardest edge along one row of a frame: a blurred picture has none."""
        return float(np.abs(np.diff(_frame(dest, at).mean(axis=2)[row])).max())

    top, middle = 40, 240
    assert sharpest(0.6, top) > 100                                  # the tall cut fills the frame
    # then the whole picture across the middle, with a blurred copy of itself above and below
    assert sharpest(2.5, middle) > 100 and sharpest(2.5, top) < 40


@needs_ffmpeg
def test_out_comes_up_in_a_red_badge_at_the_ball_and_a_boundary_in_a_gold_one(tmp_path):
    src = _sample(tmp_path / "source.mp4")

    def badge(frame, left):
        """The colour of the badge near the top of the frame, between its left edge and its first letter."""
        return frame[50:60, left:left + 8].mean(axis=(0, 1))

    out = tmp_path / "out.mp4"
    media.export_vertical(src, out, 0.5, 3.5, caption="OUT", caption_style="tag", caption_position="top", caption_at=1.5)
    before, after = badge(_frame(out, 0.5), 78), badge(_frame(out, 2.5), 78)
    assert after[0] > 170 and after[1] < 90 and after[2] < 100       # red, once the ball has been played
    assert np.abs(before - after).max() > 60                         # and not there before it
    six = tmp_path / "six.mp4"
    media.export_vertical(src, six, 0.5, 3.5, caption="6", caption_style="tag", caption_position="top")
    gold = badge(_frame(six, 0.5), 106)
    assert gold[0] > 200 and gold[1] > 160 and gold[2] < 120         # gold, on from the start when no time is given


def test_the_shout_is_where_the_sound_steps_up_and_stays_up():
    rate, rng = sound.RATE, np.random.default_rng(3)
    samples = rng.normal(0, 0.01, rate * 40)
    samples[rate * 20:rate * 26] *= 4          # the fielders go up at 20s and keep it up
    samples[rate * 31:rate * 36] *= 3.5        # and again, celebrating
    samples[rate * 8:rate * 8 + 400] *= 30     # a knock on its own is not a shout
    rise = sound.rises(samples)
    at = sound.first_shout(rise.copy())
    assert abs(at * sound.SHOUT_HOP - 20.0) <= 0.5 and rise[at] > 10
    assert sound.first_shout(sound.rises(rng.normal(0, 0.01, rate * 40))) is None      # a steady crowd: nobody shouted
    assert sound.first_shout([]) is None


def test_a_plan_can_ask_for_clips_to_be_looked_at_again_and_for_an_end_to_be_moved():
    plan = plans.clean({"player": "Bala", "role": "bowling", "rectify": ["stumps", "stumps"], "trim": {"deep": [1.5, 0], "keeper": [0, 0]}})
    assert plan["rectify"] == ["stumps"] and plan["trim"] == {"deep": [1.5, 0.0]}  # a trim that moves nothing is no trim
    rows = pick(MATCH, 0, "Bala", "bowling")
    assert plans.to_rectify(plan, rows) == {"stumps"}
    assert plans.to_rectify(plans.clean({"rectify": ["all"]}), rows) == {"deep", "keeper", "stumps"}
    assert plans.clean({"trim": {"deep": [99, -99]}})["trim"] == {"deep": [5.0, -5.0]}
    with pytest.raises(ValueError, match="trim"):
        plans.clean({"trim": {"deep": "later"}})
    # the deep catch is 100 to 112 with its ball at 105: its start moves and nothing else
    assert plans.look(plan, MATCH[0])["start"] == 101.5 and plans.look(plan, MATCH[0])["end"] == 112
    # however far an end is moved, a second is kept each side of the ball
    far = plans.clean({"trim": {"deep": [5, -5]}})
    assert (plans.look(far, MATCH[0])["start"], plans.look(far, MATCH[0])["end"]) == (104.0, 107.0)
    said = plans.said(plan, rows)
    assert "1 clip is looked at again, closely, and cut from the bowler's run-up before the reel is made." in said
    assert "The wicket at" in said and "starts 1.5s later." in said
    assert "Every clip is looked at again" in plans.said(plans.clean({"player": "Bala", "role": "bowling", "rectify": ["all"]}), rows)


def test_the_editor_can_ask_for_a_rectify_or_a_trim_and_only_of_moments_the_match_has():
    words = editor.brief("fix the clips", {"player": "Bala"}, MATCH)
    assert '"rectify"' in words and '"trim"' in words
    said = json.dumps({"plan": {"rectify": ["all", "stumps", "nobody"],
                                "trim": {"deep": [2, 0], "nobody": [1, 1], "keeper": "later", "ran": [True, 1]}}})
    made, _ = editor.read(said, {"player": "Bala", "role": "bowling"}, MATCH)
    assert made["rectify"] == ["all", "stumps"] and made["trim"] == {"deep": [2.0, 0.0]}
    # said again with nothing to fix, a rectify asked for before is taken off
    cleared, _ = editor.read(json.dumps({"plan": {"rectify": []}}), made, MATCH)
    assert cleared["rectify"] == [] and cleared["trim"] == {"deep": [2.0, 0.0]}


@needs_ffmpeg
def test_a_reel_asked_to_rectify_looks_at_those_clips_before_it_is_cut(desk, monkeypatch):
    pid = _match(desk, FOUND)
    looked = []

    def rectify(video, events, see):
        looked.extend(event.ball for event in events)
        for event in events:
            event.checked, event.start = "close", round(event.start + 0.2, 2)  # some waiting comes off the front
        return len(events)

    monkeypatch.setattr(editor, "ready", lambda: True)
    monkeypatch.setattr("cricreel.highlights.check.rectify", rectify)
    monkeypatch.setattr(store, "_look_over", lambda video, events: None)
    # Bala took two wickets. Only Dev's, from 1.0 to 3.9 with its ball at 1.1, is said to be wrong
    data = store.auto_reel(pid, {"player": "Bala", "role": "bowling", "rectify": ["dev-out"], "catches": "pitch"})
    assert data["auto"]["status"] == "done", data["auto"]
    assert looked == [1.1]
    after = {row["id"]: row for row in store.load_highlights(pid)}
    assert after["dev-out"]["checked"] == "close" and after["dev-out"]["start"] == 1.2
    assert after["asha-out"].get("checked", "") == "" and after["asha-out"]["start"] == 0.1   # not named: not looked at
    clips = {clip["label"]: clip for clip in store.load(pid)["clips"]}
    assert clips["WICKET — dev-out"]["start"] == 1.2 and clips["WICKET — asha-out"]["start"] == 0.1
    assert abs(data["reel_seconds"] - (0.9 + 2.7)) < 0.2          # the clip is cut from where the close look put it


@needs_ffmpeg
def test_a_rectify_with_no_editor_fails_and_says_why(desk, monkeypatch):
    pid = _match(desk, FOUND)
    monkeypatch.setattr(editor, "ready", lambda: False)
    monkeypatch.setattr(store, "_look_over", lambda video, events: None)
    data = store.auto_reel(pid, {"player": "Bala", "role": "bowling", "rectify": ["dev-out"]})
    assert data["auto"]["status"] == "failed" and "editor is not set up" in data["auto"]["error"]


# ---------- the crazy edit ----------

def test_a_crazy_edit_gives_each_clip_a_line_a_word_and_a_colour_and_cuts_it_short():
    plan = plans.clean({"player": "Chand", "role": "both", "edit": "crazy"})
    rows = [MATCH[4], MATCH[5], {**MATCH[4], "id": "six-2"}, {**MATCH[0], "bowler": "Chand", "fielder": ""},
            {**MATCH[2], "bowler": "Chand"}, MATCH[3]]
    wild = plans.crazy(plan, rows)
    assert [wild[row["id"]]["hook"] for row in rows] == [
        "WATCH THIS...", "AGAIN?!", "ARE YOU SERIOUS?", plans.THEN_THE_BALL, "HERE IT COMES...", "EYES ON THE BALL..."]
    assert [wild[row["id"]]["word"] for row in rows] == ["SIX!", "FOUR!", "SIX!", "WICKET!", "GONE!", "WICKET!"]
    assert [wild[row["id"]]["tint"] for row in rows[3:]] == ["red"] * 3 and wild["six"]["tint"] in plans.TINTS
    assert plans.crazy({**plan, "role": "fielding"}, [MATCH[0]])["deep"]["word"] == "CAUGHT!"     # a catch that was theirs
    # short round the ball, with nothing of the plain cut on it: no badge, no fade, no whole picture
    look = plans.look({**plan, "fade": True}, MATCH[0])
    assert look == {"start": 105 - 2.2, "end": 105 + 3.2, "wide_from": None, "caption": "", "words": "", "effect": "none"}
    assert (plans.look(plan, MATCH[4])["start"], plans.look(plan, MATCH[4])["end"]) == (504 - 1.8, 504 + 2.4)
    # with nothing to be written the burst stays and the words go
    assert plans.crazy({**plan, "captions": "none"}, rows)["six"] == {"hook": "", "word": "", "tint": wild["six"]["tint"]}
    assert plans.crazy(plans.clean({"player": "Chand"}), rows) == {}                              # a plain plan has none
    with pytest.raises(ValueError, match="edit is one of"):
        plans.clean({"edit": "wild"})


def test_a_crazy_edit_opens_on_what_the_reel_is_of_and_replays_its_best():
    assert plans.numeral(MATCH) == ("6", "gold") and plans.numeral(MATCH[5:]) == ("4", "gold")
    assert plans.numeral(MATCH[:4]) == ("OUT", "red") and plans.numeral([]) == ("", "gold")
    assert [plans.first_name(name) for name in ("Lakshay Gera", "Lokesh_03", "NAVEEN", "A Kumar", "", "07")] == [
        "LAKSHAY", "LOKESH", "NAVEEN", "KUMAR", "", ""]
    assert ids(plans.replays(MATCH)) == ["deep", "keeper", "stumps", "six"]          # the best four, as they were played
    assert plans.replays(MATCH[:1]) == []                                            # one ball is not worth playing twice
    assert plans.replays([{**row, "ball": None} for row in MATCH]) == []
    said = plans.said(plans.clean({"player": "Chand", "role": "batting", "edit": "crazy", "pace": "tight", "fade": True}), MATCH[4:])
    assert "Cut crazy: an opening card, a line and a word on each clip" in said and "4, 6 or OUT comes up" not in said
    assert "tight" not in said and "fades" not in said
    assert said.endswith(f"About {round(4.2 * 2 + sum(plans.INTRO) + sum(plans.RATE) + sum(plans.REPLAY) * 2)}s.")
    assert '"edit": plain, or crazy' in editor.brief("make it crazy", {"player": "Chand"}, MATCH)
    plan, _ = editor.edit("make it crazy", {"player": "Chand"}, MATCH, model=answer({"edit": "crazy", "captions": "card"}))
    assert plan["edit"] == "crazy" and plan["captions"] == "tag"                     # nobody's name can be asked on to a clip


@needs_ffmpeg
def test_a_crazy_reel_has_its_cards_round_the_clips_and_stays_crazy_when_rebuilt(desk):
    pid = _match(desk, FOUND)
    reel = main.make_reel(pid, ReelPlan(player="Bala", role="bowling", edit="crazy"))
    assert reel["auto"]["status"] == "done" and reel["merged"]
    raw = {clip["label"]: clip for clip in store._read(store._clips_file(pid), [])}
    bowled, caught = raw["WICKET — asha-out"], raw["WICKET — dev-out"]
    assert bowled["crazy"] == {"hook": "HERE IT COMES...", "word": "WICKET!", "tint": "red"}
    assert caught["crazy"]["word"] == "GONE!" and bowled["caption"] == "" and caught["wide_from"] is None
    # the opening card plays before the first clip, and the balls again and the rating card after the last
    first = reel["reel"][0]
    assert first["id"] == bowled["id"] and abs(first["at"] - sum(plans.INTRO)) < 0.1
    clips = sum(row["seconds"] for row in reel["reel"])
    extras = sum(plans.INTRO) + sum(plans.REPLAY) * 2 + sum(plans.RATE)
    assert abs(reel["reel_seconds"] - clips - extras) < 0.3
    whole = media.probe(store.merge_path(pid))["duration"]
    assert abs(whole - reel["reel_seconds"] - media.OUTRO_SECONDS) < 0.3
    assert media.probe(store.merge_path(pid))["width"] == 1080

    # taken apart by hand and built again, it is still a crazy reel
    store.save_merge_order(pid, [caught["id"]])
    again = store.export_merge(pid)
    assert again["merged"] and abs(again["reel"][0]["at"] - sum(plans.INTRO)) < 0.1
    assert abs(again["reel_seconds"] - again["reel"][0]["seconds"] - sum(plans.INTRO) - sum(plans.RATE)) < 0.3   # one ball: no replay

    # and made plain again, the cards and the words are gone
    plain = main.make_reel(pid, ReelPlan(player="Bala", role="bowling"))
    assert plain["reel"][0]["at"] == 0 and all(not clip.get("crazy") for clip in store._read(store._clips_file(pid), []))
    assert abs(plain["reel_seconds"] - sum(row["seconds"] for row in plain["reel"])) < 0.01
    assert [clip["caption"] for clip in plain["clips"]] == ["OUT", "OUT"]


# ---------- the editor on a desk: Claude Code, whatever keys are set ----------

def test_a_desk_can_ask_its_own_claude_code_instead_of_a_key(tmp_path, monkeypatch):
    # a stand-in for the program: it says back how many pictures it was sent, and keeps what it was started with
    program = tmp_path / "claude"
    program.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        "sent = json.loads(sys.stdin.readline())['message']['content']\n"
        f"open({str(tmp_path / 'args')!r}, 'w').write(' '.join(sys.argv[1:]))\n"
        "print(json.dumps({'type': 'system'}))\n"
        "print('not json')\n"
        "pictures = sum(part['type'] == 'image' for part in sent)\n"
        "print(json.dumps({'type': 'result', 'is_error': sent[-1]['text'] == 'fail', 'result': f'{pictures} of {len(sent)}'}))\n")
    program.chmod(0o755)
    monkeypatch.setattr(editor.config, "TOOL_PATH", str(tmp_path))
    monkeypatch.setattr(editor.config, "CURSOR_API_KEY", "a-key-that-must-not-be-used")
    monkeypatch.setattr(editor.config, "EDITOR", "claude-code")
    monkeypatch.setattr(editor.config, "CODE_MODEL", "some-model")
    assert editor.ready()
    assert editor.ask("how many?") == "0 of 1" and editor.see("how many?", b"jpeg") == "1 of 2"
    args = (tmp_path / "args").read_text()
    assert "--tools  " in args and "--safe-mode" in args and "--model some-model" in args     # no tools, none of the desk's settings
    with pytest.raises(editor.NoEditor, match="no answer"):
        editor.ask("fail")

    # asked for but not installed, there is no editor, and the keys are not fallen back on
    monkeypatch.setattr(editor.shutil, "which", lambda name, path=None: None)
    assert not editor.ready()
    with pytest.raises(editor.NoEditor, match="not installed"):
        editor.ask("anything")
