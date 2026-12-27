"""A built reel ends on a card: RINSTA, and a voice saying "Made with Rinsta". Nothing is written over the cricket."""
import numpy as np
import pytest
from PIL import Image

from api import files, jobs, media, store
from cricreel.run import run
from tests.test_desk import _sample
from tests.test_music import _level, _song
from tests.test_player_reel import _match

CARD = media.OUTRO_SECONDS


def _clips(tmp_path):
    src = _sample(tmp_path / "source.mp4")
    first, second = tmp_path / "first.mp4", tmp_path / "second.mp4"
    media.export_vertical(src, first, 0.2, 1.2)
    media.export_vertical(src, second, 2.0, 3.0)
    return [first, second]


def _still(video, at):
    still = video.with_suffix(f".{at}.png")
    run(["ffmpeg", "-v", "error", "-y", "-ss", str(at), "-i", str(video), "-frames:v", "1", str(still)], check=True)
    return np.asarray(Image.open(still).convert("L"), dtype=float)


def test_the_card_comes_after_the_last_clip_with_the_word_in_its_middle(tmp_path):
    clips = _clips(tmp_path)
    bare, ended = tmp_path / "bare.mp4", tmp_path / "ended.mp4"
    media.merge_vertical(clips, bare)
    media.merge_vertical(clips, ended, outro="RINSTA")
    cricket = media.probe(bare)["duration"]
    assert abs(media.probe(ended)["duration"] - cricket - CARD) < 0.1
    assert not (tmp_path / "ended.outro.png").exists()

    card = _still(ended, cricket + CARD - 0.5)
    assert card[:600].mean() < 25 and card[1250:].mean() < 25          # a dark ground above and below
    assert card[750:1210, 310:770].max() > 220                         # the logo's white letters in the middle
    assert card[750:1210, :300].max() < 60 and card[750:1210, 780:].max() < 60     # and nothing beside it
    assert card[300:420, 700:1080].max() < 60                          # nothing in the corner of the card
    assert np.abs(_still(ended, 1.0) - _still(bare, 1.0)).max() < 12   # and nothing written over the cricket before it


def test_the_card_draws_the_logo_for_rinsta_and_writes_any_other_word_out(tmp_path, monkeypatch):
    def card(word):
        return np.asarray(Image.open(media.write_outro_png(word, tmp_path / f"{word}.png")).convert("L"), dtype=float)
    assert media.OUTRO_LOGO.exists()
    logo, other = card("rinsta"), card("Gully")
    assert logo[1090:1200, 480:600].max() > 220 and other[1090:1200, 480:600].max() < 60    # the S at the foot of the ring
    assert other[880:1040, 150:930].max() > 220 and other[880:1040, :120].max() < 60    # the word, written across the middle
    monkeypatch.setattr(media, "OUTRO_LOGO", tmp_path / "nothing.png")
    plain = card("RINSTA")                                                              # no logo file: the word is written
    assert plain[880:1040, 150:930].max() > 220 and plain[1090:1200, 480:600].max() < 60


def test_the_voice_is_heard_on_the_card_and_a_missing_recording_leaves_it_silent(tmp_path, monkeypatch):
    clips = _clips(tmp_path)
    spoken, silent = tmp_path / "spoken.mp4", tmp_path / "silent.mp4"
    media.merge_vertical(clips, spoken, outro="RINSTA")
    cricket = media.probe(spoken)["duration"] - CARD
    assert media.OUTRO_VOICE.exists()
    assert _level(spoken, cricket + media.OUTRO_VOICE_AT, 1.0) > -35   # the voice
    assert _level(spoken, cricket + CARD - 0.4, 0.3) < -60             # then quiet to the end

    monkeypatch.setattr(media, "OUTRO_VOICE", tmp_path / "nothing.m4a")
    media.merge_vertical(clips, silent, outro="RINSTA")
    assert abs(media.probe(silent)["duration"] - cricket - CARD) < 0.1
    assert _level(silent, cricket + 0.2, CARD - 0.4) < -60


def test_no_word_no_card(tmp_path):
    clips = _clips(tmp_path)
    plain, bare = tmp_path / "plain.mp4", tmp_path / "bare.mp4"
    media.merge_vertical(clips, bare)
    media.merge_vertical(clips, plain, outro="")
    assert abs(media.probe(plain)["duration"] - media.probe(bare)["duration"]) < 0.1


def test_the_song_is_gone_by_the_card_and_the_voice_stays_even_with_the_match_turned_off(tmp_path):
    clips = _clips(tmp_path)
    ended = tmp_path / "ended.mp4"
    media.merge_vertical(clips, ended, outro="RINSTA")
    cricket = media.probe(ended)["duration"] - CARD
    song = _song(tmp_path / "song.wav")
    scored = media.add_music(ended, song, tmp_path / "scored.mp4", offset=8.0, volume=1, match_volume=0, tail=CARD)
    assert abs(media.probe(scored)["duration"] - cricket - CARD) < 0.1
    assert _level(scored, 0.2, 0.6) > -30                                              # the song, alone, under the cricket
    voice = cricket + media.OUTRO_VOICE_AT
    assert abs(_level(scored, voice, 1.0) - _level(ended, voice, 1.0)) < 1.5           # the card sounds as it did
    assert _level(scored, cricket + CARD - 0.4, 0.3) < -60                             # no song under it

    without = media.add_music(ended, song, tmp_path / "without.mp4", offset=8.0, volume=1, match_volume=0)
    assert abs(_level(without, 0.2, 0.6) - _level(scored, 0.2, 0.6)) < 1               # the same song under the cricket
    assert _level(without, cricket + CARD - 0.4, 0.3) > -40                            # but running on under the card


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(files, "WORKSPACES", tmp_path / "work")
    monkeypatch.setattr(store, "WORKSPACES", tmp_path / "work")
    monkeypatch.setattr(store, "SONG_FOLDER", tmp_path / "songs")
    monkeypatch.setattr(jobs, "start", lambda name, *args: store.TASKS[name](*args))
    return tmp_path


def test_a_reel_built_on_the_site_ends_on_the_card_and_its_length_is_still_the_cricket(desk, monkeypatch):
    pid = _match(desk)
    clip = store.accept_event(pid, "asha-six")
    store.save_merge_order(pid, [clip["id"]])
    store._export_merge(pid)
    project = store.load(pid)
    assert abs(project["reel_seconds"] - 1.0) < 0.1                    # what the page lays the song against
    assert abs(media.probe(store.merge_path(pid))["duration"] - 1.0 - CARD) < 0.15
    assert store._merge_state(pid, project["clips"])["outro"] == CARD

    monkeypatch.setattr(store.config, "END_CARD", "")                  # the card turned off
    store._export_merge(pid)
    assert abs(media.probe(store.merge_path(pid))["duration"] - 1.0) < 0.15
    assert store._merge_state(pid, store.load(pid)["clips"])["outro"] == 0


def test_a_song_that_goes_round_again_still_stops_for_the_card(tmp_path):
    clips = _clips(tmp_path)
    ended = tmp_path / "ended.mp4"
    media.merge_vertical(clips, ended, outro="RINSTA")
    cricket = media.probe(ended)["duration"] - CARD
    song = tmp_path / "song.mp3"
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=300:duration=20", str(song)], capture_output=True, check=True)
    # Begun a second from its end, the song is on its second lap before the cricket is over,
    # and a lap starts the song's clock again: it was being cut and faded a lap late.
    scored = media.add_music(ended, song, tmp_path / "scored.mp4", offset=19.0, volume=1, match_volume=0, tail=CARD)
    assert _level(scored, 1.2, 0.3) > -40                              # on its second lap, under the cricket
    assert _level(scored, cricket + CARD - 0.4, 0.3) < -60             # and not under the card
