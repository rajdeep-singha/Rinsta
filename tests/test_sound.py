"""A moment is moved onto the sound of the bat."""
import shutil
import subprocess
import wave

import numpy as np
import pytest

from cricreel.highlights import sound
from cricreel.highlights.events import Event, cut

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


def crowd_with_a_crack(path, seconds, crack_at):
    """Low steady noise, and one short loud knock."""
    rate = 16000
    rng = np.random.default_rng(1)
    samples = rng.normal(0, 0.004, int(seconds * rate))
    at = int(crack_at * rate)
    samples[at:at + 160] += rng.normal(0, 0.5, 160) * np.linspace(1, 0, 160)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return path


def event(kind="six", ball=10.0, card=None, motion=20.0, after=0.0):
    start, end = cut(kind, ball, card)
    return Event(kind=kind, t=20.0, start=start, end=end, over="1.1", runs=6, wickets=0, player="Khan",
                 player_runs=6, bowler="", detail="", d_runs=6, motion=motion, ball=ball, card=card, after=after)


def test_the_bat_is_heard_where_it_was_struck(tmp_path):
    audio = crowd_with_a_crack(tmp_path / "match.wav", 20, 8.6)
    assert abs(sound.hit(audio, 6.0, 12.0) - 8.6) <= 0.04
    assert sound.hit(audio, 10.0, 14.0) is None  # nothing but the crowd in here


def test_a_moment_moves_onto_the_sound_and_is_cut_round_it(tmp_path):
    audio = crowd_with_a_crack(tmp_path / "match.wav", 20, 8.6)
    six, quiet = event(ball=10.0), event(ball=15.0)
    assert sound.settle(audio, [six, quiet]) == 1
    assert six.heard and abs(six.ball - 8.6) <= 0.04
    assert (six.start, six.end) == cut("six", six.ball, heard=True)
    assert round(six.end - six.start, 2) == 5.0
    assert not quiet.heard and quiet.ball == 15.0


def test_the_stretch_before_the_card_is_listened_to_first(tmp_path):
    # the movement pointed four seconds late; the card says where a boundary's ball can be
    audio = crowd_with_a_crack(tmp_path / "match.wav", 30, 8.6)
    six = event(ball=12.6, card=17.0)
    assert sound.settle(audio, [six]) == 1
    assert abs(six.ball - 8.6) <= 0.04
    assert six.end <= 17.0 - 0.75


def test_a_moment_with_no_ball_time_is_left_alone(tmp_path):
    audio = crowd_with_a_crack(tmp_path / "match.wav", 20, 8.6)
    loose = event()
    loose.ball, loose.start, loose.end = None, 0.0, 19.0
    assert sound.settle(audio, [loose]) == 0
    assert (loose.start, loose.end) == (0.0, 19.0)
