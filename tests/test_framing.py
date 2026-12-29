"""The tall cut is taken where the cricket is across the wide picture, not always from its middle."""
from subprocess import run

import numpy as np
import pytest

from api import files, jobs, media, store
from cricreel.highlights import framing
from tests.test_player_reel import FOUND, _match

SHARE = (9 / 16) / (16 / 9)   # a 9:16 cut is this much of a 16:9 picture's width


def ground(seconds):
    """A still ground, as grey as a night match."""
    return np.full((int(seconds * framing.FPS), framing.H, framing.W), 60, dtype=np.uint8)


def player(views, column, start=0.0, seconds=None, row=40):
    """Someone moving at one place across the picture: there one view, a step along the next."""
    first = int(start * framing.FPS)
    last = len(views) if seconds is None else first + int(seconds * framing.FPS)
    for index in range(first, last):
        step = index % 2 * 2
        views[index, row:row + 14, column + step:column + step + 4] = 220
    return views


def test_the_cut_goes_where_the_movement_is():
    assert framing.place(framing.movement(player(ground(8), 120)), SHARE) > 0.85    # play on the right: cut on the right
    assert framing.place(framing.movement(player(ground(8), 30)), SHARE) < 0.2
    middle = framing.place(framing.movement(player(ground(8), 78)), SHARE)
    assert 0.4 < middle < 0.6


def test_nothing_moving_leaves_the_cut_in_the_middle():
    assert framing.place(framing.movement(ground(8)), SHARE) == 0.5
    assert framing.place(framing.movement(ground(0.1)), SHARE) == 0.5               # one view is nothing to compare


def test_the_score_bar_and_the_sky_are_not_the_cricket():
    views = player(ground(8), 120)
    player(views, 20, row=int(framing.H * framing.BAR) + 3)      # the bar ticks over on the left
    player(views, 20, row=2)                                     # and a light flickers above it
    assert framing.place(framing.movement(views), SHARE) > 0.85


def test_what_moves_at_the_ball_counts_for_more_than_what_moves_long_before():
    views = player(ground(10), 20, start=0.0, seconds=2.0)       # a fielder strolls on the left, early
    player(views, 120, start=7.0, seconds=2.0)                   # the shot is on the right
    assert framing.place(framing.movement(views, shot=8.0), SHARE) > 0.85
    assert framing.place(framing.movement(views, shot=1.0), SHARE) < 0.2


def test_a_clip_drawn_off_is_cut_where_the_moments_round_it_agree():
    moments = [(100 * n, 0.7) for n in range(9)]
    moments[4] = (400, 0.1)                                      # one clip followed a man walking off
    assert framing.steady(400, moments) == 0.7
    assert framing.steady(430, moments) == 0.7                   # a clip cut by hand takes the same line
    assert framing.steady(10, []) == 0.5


def test_a_camera_turned_between_overs_is_followed():
    moments = [(100 * n, 0.5) for n in range(12)] + [(100 * n, 0.75) for n in range(12, 24)]
    assert framing.steady(300, moments) == 0.5
    assert framing.steady(2000, moments) == 0.75


def _off_centre(path):
    """Four seconds of a dark ground with one bright figure shuffling about, well right of the middle."""
    proc = run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=0x202020:s=1280x720:r=30:d=4",
         "-f", "lavfi", "-i", "color=c=white:s=40x120:r=30:d=4",
         "-filter_complex", "[0:v][1:v]overlay=x='1000+30*sin(t*8)':y=300",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr
    return path


def _light(path):
    """How bright the middle of a clip is: the figure is the only bright thing in it."""
    proc = run(["ffmpeg", "-v", "error", "-ss", "1", "-i", str(path), "-frames:v", "1",
                "-vf", "scale=54:96", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True)
    return float(np.frombuffer(proc.stdout, dtype=np.uint8).max())


def test_a_figure_off_to_one_side_is_in_the_clip(tmp_path):
    src = _off_centre(tmp_path / "source.mp4")
    x = framing.find(src, 0.5, 3.5, shot=2.0)
    assert x > 0.8
    media.export_vertical(src, tmp_path / "middle.mp4", 0.5, 3.5)
    media.export_vertical(src, tmp_path / "found.mp4", 0.5, 3.5, x=x)
    assert media.probe(tmp_path / "found.mp4")["width"] == 1080 and media.probe(tmp_path / "found.mp4")["height"] == 1920
    assert _light(tmp_path / "middle.mp4") < 80        # cut from the middle, the figure is not there
    assert _light(tmp_path / "found.mp4") > 200


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(files, "WORKSPACES", tmp_path / "work")
    monkeypatch.setattr(store, "WORKSPACES", tmp_path / "work")
    monkeypatch.setattr(jobs, "start", lambda name, *args: store.TASKS[name](*args))
    return tmp_path


def test_each_moment_is_looked_at_once_and_a_clip_remembers_its_cut(desk, monkeypatch):
    pid = _match(desk)
    looked = []
    monkeypatch.setattr(framing, "find", lambda video, start, end, shot=None, share=1: looked.append(start) or 0.8)
    clip = store.accept_event(pid, "asha-six")
    store._export_clip(pid, clip["id"])
    assert store.get_clip(pid, clip["id"])["crop_x"] == 0.8
    assert sorted(looked) == sorted(row["start"] for row in FOUND)

    other = store.accept_event(pid, "dev-out")
    store._export_clip(pid, other["id"])
    assert len(looked) == len(FOUND)                   # the second clip looks nothing up again


def test_a_clip_cut_before_the_cut_followed_the_cricket_is_cut_again_for_the_next_reel(desk, monkeypatch):
    pid = _match(desk)
    clip = store.accept_event(pid, "asha-six")
    store._export_clip(pid, clip["id"])
    rows = store._read(store._clips_file(pid), [])
    for row in rows:
        row.pop("crop_x")                              # as a clip made last week is
    store._write(store._clips_file(pid), rows)
    store.save_merge_order(pid, [clip["id"]])
    cuts = []
    real = media.export_vertical
    monkeypatch.setattr(media, "export_vertical", lambda *args, **kwargs: cuts.append(kwargs["x"]) or real(*args, **kwargs))
    store._export_merge(pid)
    assert len(cuts) == 1 and "crop_x" in store.get_clip(pid, clip["id"])
    store._export_merge(pid)
    assert len(cuts) == 1                              # and only the once


def test_a_clip_is_still_cut_when_the_looking_fails(desk, monkeypatch):
    pid = _match(desk)
    def broken(*args, **kwargs):
        raise RuntimeError("no picture")
    monkeypatch.setattr(framing, "find", broken)
    clip = store.accept_event(pid, "asha-six")
    store._export_clip(pid, clip["id"])
    assert store.get_clip(pid, clip["id"])["crop_x"] == 0.5 and store.get_clip(pid, clip["id"])["exported"]


# ---------- the stumps, as the editor's model sees them ----------

from cricreel.highlights.events import Event  # noqa: E402


def _event(t, ball=None):
    return Event(kind="six", t=t, start=t - 16, end=t - 8, over="1.1", runs=6, wickets=0, player="Khan", player_runs=6,
                 bowler="", detail="", d_runs=6, motion=20.0, ball=t - 12 if ball is None else ball)


def test_the_answer_is_columns_and_they_become_shares_of_the_picture():
    assert framing.read('{"near": 13, "far": 13, "striker": [12, "E"]}') == (0.625, (0.575, 0.375))
    assert framing.read('Here:\n```json\n{"near": 10.5, "far": 11.5, "striker": null}\n```') == (0.525, None)
    assert framing.read('{"near": null, "far": 11, "striker": [11, "g"]}') == (0.525, (0.525, 0.542))
    assert framing.read('{"near": null, "far": null, "striker": [3, "Z"]}') == (None, None)     # nothing it could see
    assert framing.read('{"near": 40, "far": true, "striker": [99, "A"]}') == (None, None)      # nor a column not on the frame
    for bad in ("column 13", "", "[13, 13]"):
        with pytest.raises(ValueError):
            framing.read(bad)
    assert f"{framing.COLS} columns" in framing.brief() and '"striker"' in framing.brief()


def test_the_cut_is_centred_on_the_stumps_and_leans_to_the_batter():
    assert framing.centre(0.625) == 0.625
    assert framing.centre(0.5, (0.6, 0.5)) == 0.535                    # a third of the way to a batter a step off the stumps
    assert framing.centre(0.5, (0.1, 0.5)) == 0.5                      # someone that far away is not the batter
    # a strip a third of the picture wide, with its middle on the stumps
    assert framing.strip_x(0.5, SHARE) == 0.5
    x = framing.strip_x(0.625, SHARE)
    assert abs((1 - SHARE) * x + SHARE / 2 - 0.625) < 0.001
    assert framing.strip_x(0.05, SHARE) == 0.0 and framing.strip_x(0.99, SHARE) == 1.0 and framing.strip_x(0.3, 1.0) == 0.5


def test_each_moment_is_cut_where_its_own_stumps_are_and_a_lone_odd_answer_is_looked_at_again(monkeypatch):
    monkeypatch.setattr(framing, "still", lambda video, t, width=0: b"%.2f" % t)
    monkeypatch.setattr(framing, "ruled", lambda picture: picture)
    # the camera is turned for two overs: the stumps move from column 11 to 13 and back
    stands = {100: 11, 200: 11, 300: 13, 400: 13, 500: 11, 600: 11, 700: 11}
    asked = []

    def see(words, picture):
        at = float(picture)
        asked.append(at)
        column = stands[round(at + 12, -2)]
        if round(at + 12) == 600:
            column = 4                                                 # one mistake, on the first look only
        return '{"near": %s, "far": %s, "striker": [%s, "G"]}' % (column, column, column)

    events = [_event(t) for t in stands]
    assert framing.settle("match.mp4", events, see, workers=1) == 7
    assert [event.across for event in events] == [0.525, 0.525, 0.625, 0.625, 0.525, 0.525, 0.525]
    assert events[2].striker == [0.625, 0.542]
    assert sorted(asked)[-3:] == [600 - 12 - framing.EARLIER, 600 - 12, 700 - 12]   # only the odd one was looked at twice
    assert framing.settle("match.mp4", events, see, workers=1) == 0   # and nothing is looked at twice over

    # a camera turned for one ball alone is believed when the second look agrees
    turned = [_event(t) for t in (100, 200, 300)]
    answer = lambda words, picture: '{"near": %s, "far": null, "striker": null}' % (15 if 180 < float(picture) < 190 else 11)
    framing.settle("match.mp4", turned, answer, workers=1)
    assert [event.across for event in turned] == [0.525, 0.725, 0.525]

    # one the model cannot be asked about, or cannot see the stumps of, is left for the movement to place
    def broken(words, picture):
        raise RuntimeError("busy")
    lost, blind, untimed = _event(100), _event(200), _event(300)
    untimed.ball = None
    assert framing.settle("match.mp4", [lost, untimed], broken, workers=1) == 0
    assert framing.settle("match.mp4", [blind], lambda words, picture: '{"near": null, "far": null}', workers=1) == 0
    assert lost.across is None and blind.across is None and untimed.across is None


def test_a_ruled_frame_is_the_frame_with_a_margin_for_its_numbers():
    from io import BytesIO
    from PIL import Image
    data = BytesIO()
    Image.new("RGB", (640, 360), (40, 90, 40)).save(data, "JPEG")
    out = Image.open(BytesIO(framing.ruled(data.getvalue())))
    assert out.size == (640 + 2 * framing.RULE, 360 + 2 * framing.RULE)
    assert out.getpixel((2, 2)) == (0, 0, 0) and out.getpixel((framing.RULE + 17, framing.RULE + 17))[1] > 60


def test_a_clip_of_a_moment_whose_stumps_were_seen_is_cut_round_them(desk, monkeypatch):
    rows = [{**row, "across": 0.7, "striker": [0.72, 0.5]} if row["id"] == "asha-six" else row for row in FOUND]
    pid = _match(desk, rows)
    monkeypatch.setattr(framing, "find", lambda video, start, end, shot=None, share=1: 0.2)   # what the movement says
    seen, unseen = store.accept_event(pid, "asha-six"), store.accept_event(pid, "dev-out")
    share = store._strip_share(pid)
    assert store._crop_x(pid, seen) == framing.strip_x(0.7, share) and store._crop_x(pid, unseen) == 0.2
    across, down = store._spot(pid, seen, store._crop_x(pid, seen))
    assert abs(across - (0.5 + 0.02 / share)) < 0.01 and down == 0.5    # the batter, a little right of the middle of the reel
    assert store._spot(pid, unseen, 0.2) is None

    # a clip cut before its stumps were seen is cut again for the next reel, where they are
    store._export_clip(pid, unseen["id"])
    store.save_merge_order(pid, [unseen["id"]])
    store._export_merge(pid)
    assert store.get_clip(pid, unseen["id"])["crop_x"] == 0.2
    found = store._read(store._events_file(pid), [])
    for row in found:
        if row["id"] == "dev-out":
            row["across"] = 0.4
    store._write(store._events_file(pid), found)
    store._export_merge(pid)
    assert store.get_clip(pid, unseen["id"])["crop_x"] == framing.strip_x(0.4, share)


def test_a_moment_nobody_has_looked_at_is_looked_at_when_its_reel_is_made(desk, monkeypatch):
    from api import main
    from api.schemas import ReelPlan
    from cricreel import editor
    from cricreel.highlights import check
    pid = _match(desk)
    monkeypatch.setattr(editor, "ready", lambda: True)
    monkeypatch.setattr(check, "settle", lambda video, events, see, workers=0: {"seen": 0, "moved": 0, "unseen": 0, "failed": 0})
    monkeypatch.setattr(editor, "see", lambda words, picture: '{"near": 14, "far": 14, "striker": [14, "F"]}')
    reel = main.make_reel(pid, ReelPlan(player="Asha", role="both"))
    assert reel["auto"]["status"] == "done"
    rows = {row["id"]: row for row in store.load_highlights(pid)}
    assert rows["asha-six"]["across"] == 0.675 and rows["dev-out"]["across"] == 0.675 and rows["asha-out"].get("across") is None
    assert all(clip["crop_x"] == framing.strip_x(0.675, store._strip_share(pid)) for clip in store._read(store._clips_file(pid), []))
