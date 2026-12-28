"""A moment is moved onto the sound of the bat."""
import shutil
import subprocess
import wave

import numpy as np
import pytest

from cricreel.highlights import sound
from cricreel.highlights.events import Event, cut

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


def crowd_with_a_crack(path, seconds, crack_at, also=(), loud=0.5):
    """Low steady noise, and one short knock, loud unless told. also is more knocks, as (when, how loud)."""
    rate = 16000
    rng = np.random.default_rng(1)
    samples = rng.normal(0, 0.004, int(seconds * rate))
    for when, loud in [(crack_at, loud), *also]:
        at = int(when * rate)
        samples[at:at + 160] += rng.normal(0, loud, 160) * np.linspace(1, 0, 160)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return path


def event(kind="six", ball=10.0, card=None, motion=20.0, after=0.0, card_seen=False):
    start, end = cut(kind, ball, card)
    return Event(kind=kind, t=20.0, start=start, end=end, over="1.1", runs=6, wickets=0, player="Khan",
                 player_runs=6, bowler="", detail="", d_runs=6, motion=motion, ball=ball, card=card, after=after,
                 card_seen=card_seen)


def test_the_bat_is_heard_where_it_was_struck(tmp_path):
    audio = crowd_with_a_crack(tmp_path / "match.wav", 20, 8.6)
    assert abs(sound.hit(audio, 6.0, 12.0) - 8.6) <= 0.04
    assert sound.hit(audio, 10.0, 14.0) is None  # nothing but the crowd in here


def test_a_moment_moves_onto_the_sound_and_is_cut_round_it(tmp_path):
    audio = crowd_with_a_crack(tmp_path / "match.wav", 20, 8.6)
    six, quiet = event(ball=10.0), event(ball=15.0, after=11.0)  # the second ball came after the bar had the first
    assert sound.settle(audio, [six, quiet]) == 1
    assert six.heard and abs(six.ball - 8.6) <= 0.04
    assert (six.start, six.end) == cut("six", six.ball, heard=True)
    assert round(six.end - six.start, 2) == 8.0
    assert not quiet.heard and quiet.ball == 15.0


def test_the_whole_wait_between_two_changes_of_the_bar_is_listened_to(tmp_path):
    # a slow scorer and no card: the bar changed forty seconds after the bat, and the movement pointed at the wait
    audio = crowd_with_a_crack(tmp_path / "match.wav", 60, 8.6)
    six = event(ball=38.0, after=4.0)
    six.t = 48.0
    assert sound.settle(audio, [six]) == 1
    assert abs(six.ball - 8.6) <= 0.04
    assert (six.start, six.end) == cut("six", six.ball, heard=True)


def test_a_sound_in_the_seconds_before_the_bar_changes_is_not_the_bat(tmp_path):
    # the bat, and then a louder knock two seconds before the bar changed: no boundary is entered that fast
    audio = crowd_with_a_crack(tmp_path / "match.wav", 30, 8.6, also=[(18.0, 0.9)])
    six = event(ball=16.0, after=2.0)
    assert sound.settle(audio, [six]) == 1
    assert abs(six.ball - 8.6) <= 0.04


def test_a_faint_bat_is_still_heard(tmp_path):
    # far from the microphone: a knock only a little over the crowd
    audio = crowd_with_a_crack(tmp_path / "match.wav", 30, 8.6, loud=0.02)
    six = event(ball=14.0, after=2.0)
    assert sound.settle(audio, [six]) == 1
    assert abs(six.ball - 8.6) <= 0.06


def test_the_card_bounds_the_wait_when_it_was_seen(tmp_path):
    audio = crowd_with_a_crack(tmp_path / "match.wav", 30, 8.6)
    six = event(ball=12.6, card=17.0, card_seen=True, after=2.0)
    assert sound.settle(audio, [six]) == 1
    assert abs(six.ball - 8.6) <= 0.04
    assert six.end <= 17.0 - 0.75


def test_a_moment_with_no_ball_time_is_left_alone(tmp_path):
    audio = crowd_with_a_crack(tmp_path / "match.wav", 20, 8.6)
    loose = event()
    loose.ball, loose.start, loose.end = None, 0.0, 19.0
    assert sound.settle(audio, [loose]) == 0
    assert (loose.start, loose.end) == (0.0, 19.0)


def test_a_card_seen_in_the_picture_is_listened_to_a_long_way_back(tmp_path):
    # a slow scorer: the card came up eighteen seconds after the bat
    audio = crowd_with_a_crack(tmp_path / "match.wav", 40, 8.6)
    six = event(ball=20.0, card=26.6, card_seen=True, after=2.0)
    assert sound.settle(audio, [six]) == 1
    assert abs(six.ball - 8.6) <= 0.04


def test_of_two_sounds_much_alike_the_one_nearer_the_card_is_the_bat(tmp_path):
    # a shout twenty seconds before the card, a touch louder than the bat ten seconds before it
    audio = crowd_with_a_crack(tmp_path / "match.wav", 40, 20.0, also=[(10.0, 0.6)])
    four = event(kind="four", ball=25.0, card=30.0, card_seen=True, after=2.0)
    assert sound.settle(audio, [four]) == 1
    assert abs(four.ball - 20.0) <= 0.04


def test_a_wicket_with_a_seen_card_is_heard_however_long_it_took_to_enter(tmp_path):
    audio = crowd_with_a_crack(tmp_path / "match.wav", 60, 8.6)
    out = event(kind="wicket", ball=40.0, card=50.0, card_seen=True, after=2.0)
    assert sound.settle(audio, [out]) == 1
    assert abs(out.ball - 8.6) <= 0.04
    assert (out.start, out.end) == cut("wicket", out.ball, 50.0, heard=True)
