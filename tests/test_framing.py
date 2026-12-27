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
