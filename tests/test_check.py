"""Each moment's ball is looked at in the picture, and its clip is cut round what is seen."""
import shutil
import subprocess

import pytest

from cricreel.highlights import check
from cricreel.highlights.events import FOLLOW, LEAD, LEAD_LEAST, RUN_UP, WICKET_FOLLOW, Event, cut
from cricreel.highlights.pick import pick


def event(kind="six", ball=20.0, after=5.0, heard=True, how="", card=None):
    start, end = cut(kind, ball, card, heard=heard, how=how)
    return Event(kind=kind, t=ball + 12, start=start, end=end, over="1.1", runs=6, wickets=0, player="Khan",
                 player_runs=6, bowler="", detail="", d_runs=6, motion=20.0, ball=ball, card=card, after=after,
                 heard=heard, how=how)


def test_the_answer_is_a_frame_number_and_nothing_else():
    assert check.read('{"released": 21, "frame": 24}', 40) == 24
    assert check.read('Here you go:\n```json\n{"frame": 7, "released": 5}\n```', 40) == 7
    assert check.read('{"frame": null}', 40) is None
    for bad in ("frame 24", '{"frame": 41}', '{"frame": 0}', '{"frame": "24"}', '{"frame": true}', "", '{"released": 3}'):
        with pytest.raises(check.Unclear):
            check.read(bad, 40)


def test_the_question_says_what_happened():
    words = check.brief("wicket", "caught_and_bowled", 48, 0.25)
    assert "48 frames" in words and "0.25 seconds apart" in words and "is out (caught and bowled)" in words
    assert "hits it for six" in check.brief("six", "", 40, 0.25)


def test_a_wicket_whose_ball_is_seen_starts_on_the_run_up():
    # the shout put it at 100; the ball is seen three seconds later. No slack is kept for a time that is known.
    out = event("wicket", 100.0, how="stumped")
    assert out.start == 100.0 - 8.0  # five for a wicket and three more for a stumping, while it is only heard
    assert check.place(out, 103.25) is True
    assert out.checked == "seen" and out.ball == 103.25
    assert (out.start, out.end) == (103.25 - LEAD, 103.25 + WICKET_FOLLOW)


def test_a_bat_that_was_heard_keeps_its_time_when_the_eye_agrees():
    six = event("six", 20.0)
    assert check.place(six, 19.5) is False  # a quarter-second frame is coarser than the crack of the bat
    assert six.ball == 20.0 and six.checked == "seen"
    assert check.place(six, 17.0) is True   # but three seconds out is another sound: the ball is where it was seen
    assert (six.ball, six.start, six.end) == (17.0, 17.0 - LEAD, 17.0 + FOLLOW)


def test_a_ball_only_guessed_from_movement_goes_where_it_is_seen():
    four = event("four", 20.0, heard=False)
    assert four.start == 20.0 - LEAD - 1.0
    assert check.place(four, 20.5) is True
    assert (four.ball, four.start) == (20.5, 20.5 - LEAD)


def test_a_ball_that_cannot_be_found_is_marked_and_left_as_it_was():
    six = event("six", 20.0)
    was = (six.ball, six.start, six.end)
    assert check.place(six, None) is False
    assert six.checked == "unseen" and (six.ball, six.start, six.end) == was


def test_a_reel_made_in_one_go_leaves_out_a_ball_nobody_could_find():
    rows = [{"id": "a", "kind": "six", "t": 10.0, "start": 6.0, "end": 14.0, "player": "Khan", "checked": "seen", "score": 1},
            {"id": "b", "kind": "six", "t": 50.0, "start": 46.0, "end": 54.0, "player": "Khan", "checked": "unseen", "score": 9},
            {"id": "c", "kind": "four", "t": 90.0, "start": 86.0, "end": 94.0, "player": "Khan", "checked": "", "score": 1}]
    assert [row["id"] for row in pick(rows)] == ["a", "c"]
    assert [row["id"] for row in pick(rows[1:2])] == ["b"]  # unless it is all there is


pytestmark_video = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


@pytest.fixture
def video(tmp_path):
    path = tmp_path / "match.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=60:size=640x360:rate=10",
                    "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


class Model:
    """Stands in for the editor's model: answers each sheet from a list, and keeps what it was shown."""

    def __init__(self, *answers):
        self.answers, self.shown = list(answers), []

    def __call__(self, words, picture):
        self.shown.append((words, picture))
        return self.answers.pop(0)


@pytestmark_video
def test_a_sheet_is_numbered_frames_of_the_pitch(video):
    from io import BytesIO
    from PIL import Image
    pictures = check.frames(video, 10.0, 20, 0.25)
    assert len(pictures) == 20
    sheet = Image.open(BytesIO(check.sheet(pictures)))
    assert sheet.size == (check.COLS * check.TILE[0], 3 * check.TILE[1])


@pytestmark_video
def test_the_ball_is_where_the_frame_it_names_is(video):
    six, model = event("six", 20.0), Model('{"released": 22, "frame": 25}')
    # the sheet starts six seconds before the time it has: frame 25 is that time
    assert check.find(video, six, model) == 20.0
    assert len(model.shown) == 1 and "40 frames" in model.shown[0][0] and model.shown[0][1][:2] == b"\xff\xd8"


@pytestmark_video
def test_an_answer_that_makes_no_sense_is_asked_for_again(video):
    model = Model("I cannot tell.", '{"frame": 29}')
    assert check.find(video, event("six", 20.0), model) == 21.0
    assert len(model.shown) == 2


@pytestmark_video
def test_a_ball_at_the_edge_of_the_sheet_is_looked_at_again_in_the_middle(video):
    # frame 3 is half a second in: the run-up is off the sheet. The second sheet starts five seconds before it.
    model = Model('{"frame": 3}', '{"frame": 22}')
    assert check.find(video, event("six", 20.0), model) == 14.5 - 5.0 + 21 * 0.25
    assert len(model.shown) == 2


@pytestmark_video
def test_with_no_ball_on_the_sheet_the_wait_since_the_bar_changed_is_searched(video):
    # the sound was wrong: the six was played a few seconds before the bar's last change, far from where it was put
    six = event("six", 40.0, after=22.0)
    model = Model('{"frame": null}', '{"frame": 9}', '{"frame": 21}')
    found = check.find(video, six, model)
    wide = model.shown[1][0]
    assert "0.5 seconds apart" in wide and "64 frames" in wide  # from ten seconds before the bar changed to four after the time it had
    assert found == (12.0 + 8 * 0.5) - 5.0 + 20 * 0.25 == 16.0
    assert check.place(six, found) and six.start == 16.0 - LEAD


@pytestmark_video
def test_no_ball_anywhere_is_unseen(video):
    six = event("six", 40.0, after=22.0)
    assert check.find(video, six, Model('{"frame": null}', '{"frame": null}')) is None


@pytestmark_video
def test_every_timed_moment_is_looked_at_once_and_a_model_that_fails_leaves_it_alone(video):
    def model(words, picture):
        if "is out" in words:
            raise RuntimeError("busy")
        return '{"frame": 25}'
    six, out, loose, done = event("six", 20.0), event("wicket", 40.0), event("four", 30.0), event("four", 50.0)
    loose.ball, done.checked = None, "seen"
    counts = check.settle(video, [six, out, loose, done], model, workers=2)
    assert counts == {"seen": 1, "moved": 0, "unseen": 0, "failed": 1}
    assert six.checked == "seen" and out.checked == "" and loose.checked == ""
    assert (out.start, out.end) == cut("wicket", 40.0, heard=True)


def test_a_close_look_names_the_run_up_and_the_ball():
    assert check.read_close('{"runup": 14, "frame": 25}', 40) == (14, 25)
    assert check.read_close('{"runup": 30, "frame": 25}', 40) == (None, 25)  # a run-up after the ball is no run-up
    assert check.read_close('{"frame": 25}', 40) == (None, 25)
    assert check.read_close('{"frame": null}', 40) == (None, None)
    assert "should start as the bowler sets off" in check.close_brief("wicket", "bowled", 40, 0.25)


def test_a_clip_looked_at_closely_starts_just_before_the_run_up_that_was_seen():
    out = event("wicket", 100.0, how="bowled")
    check.place(out, 100.0)
    assert out.start == 96.0  # the first look: the usual four seconds
    assert check.place_close(out, 98.25, 100.0) is True
    assert out.checked == "close" and out.runup == 98.25
    assert (out.start, out.end) == (100.0 - 1.75 - RUN_UP, 100.0 + WICKET_FOLLOW)
    # a run-up nobody could name keeps the usual start, one seen far back is no longer than the usual, one very late is not cut into
    assert cut("wicket", 100.0, sure=True, runup=None)[0] == 96.0
    assert cut("wicket", 100.0, sure=True, runup=92.0)[0] == 100.0 - LEAD
    assert cut("six", 100.0, sure=True, runup=99.5)[0] == 100.0 - LEAD_LEAST


@pytestmark_video
def test_rectify_looks_closely_and_searches_again_when_the_ball_is_not_there(video):
    # the first moment's ball is where it was thought; the second's sheet has no ball, so it is found afresh and then looked at closely
    first, second = event("wicket", 20.0, how="bowled"), event("six", 44.0, after=30.0)
    def model(words, picture):
        if "is out" in words:
            return '{"runup": 17, "frame": 25}'   # the sheet starts six seconds before: frame 25 is the ball, 17 two seconds before
        model.six.append(words)
        return ['{"frame": null}', '{"frame": null}', '{"frame": 9}', '{"frame": 21}', '{"runup": 15, "frame": 25}'][len(model.six) - 1]
    model.six = []
    assert check.rectify(video, [first, second], model, workers=1) == 2
    assert (first.ball, first.runup, first.start, first.checked) == (20.0, 18.0, 18.0 - RUN_UP, "close")
    # searched from ten seconds before the bar changed: frame 9 of that is 24.0, and the close look round it agrees
    assert second.checked == "close" and second.ball == 24.0 and second.runup == 21.5
    assert second.start == 24.0 - 2.5 - RUN_UP
