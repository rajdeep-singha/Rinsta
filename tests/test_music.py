"""A song is heard once for its hooks, then laid under a built reel so a hook lands on a shot."""
import pytest

from api import files, main, media, store
from cricreel import music
from cricreel.run import run
from tests.test_bucket import bucket, wipe  # noqa: F401
from tests.test_desk import _sample

DROP = 7.0


def _song(path, seconds=16):
    """Quiet for seven seconds, then loud with bass: one clear hook at the step."""
    proc = run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=frequency=880:duration={seconds}",
         "-f", "lavfi", "-i", f"sine=frequency=60:duration={seconds}",
         "-filter_complex",
         f"[0:a]volume='if(lt(t,{DROP}),0.03,0.5)':eval=frame[a];[1:a]volume='if(lt(t,{DROP}),0,0.9)':eval=frame[b];"
         "[a][b]amix=inputs=2:normalize=0[out]",
         "-map", "[out]", str(path)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr
    return path


def _level(path, start, seconds=1.0):
    """Mean loudness of a stretch of a file's sound, in dB."""
    proc = run(
        ["ffmpeg", "-v", "info", "-ss", str(start), "-t", str(seconds), "-i", str(path),
         "-vn", "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    line = [row for row in proc.stderr.splitlines() if "mean_volume" in row][-1]
    return float(line.split("mean_volume:")[1].split("dB")[0])


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(files, "WORKSPACES", tmp_path / "work")
    monkeypatch.setattr(store, "WORKSPACES", tmp_path / "work")
    monkeypatch.setattr(store, "SONG_FOLDER", tmp_path / "songs")
    return tmp_path


def test_the_hook_is_where_the_song_steps_up(tmp_path):
    heard = music.analyse(_song(tmp_path / "song.wav"))
    assert 15.5 <= heard["duration"] <= 16.5
    assert abs(heard["hooks"][0]["t"] - DROP) < 0.25 and heard["hooks"][0]["strength"] == 1
    assert len(heard["shape"]) == music.SHAPE and max(heard["shape"]) == 1


def test_a_level_song_has_no_hook(tmp_path):
    flat = tmp_path / "flat.wav"
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=12", str(flat)], capture_output=True)
    assert music.analyse(flat)["hooks"] == []


def test_music_goes_under_the_reel_where_it_is_put(tmp_path):
    video = _sample(tmp_path / "video.mp4")
    song = _song(tmp_path / "song.wav")
    late = media.add_music(video, song, tmp_path / "late.mp4", offset=-2.0, volume=1, match_volume=0)
    assert abs(media.probe(late)["duration"] - media.probe(video)["duration"]) < 0.1
    assert _level(late, 0.2) < -60 < _level(late, 2.5)   # nothing until the song comes in
    # the reel begins five seconds into the song, so the drop lands two seconds in
    hit = media.add_music(video, song, tmp_path / "hit.mp4", offset=DROP - 2.0, volume=1, match_volume=0)
    assert _level(hit, 2.2, 0.5) - _level(hit, 1.3, 0.5) > 12


def test_songs_folder_is_taken_in_and_a_reel_keeps_its_hook_on_the_shot(desk):
    (desk / "songs").mkdir()
    _song(desk / "songs" / "Deep Urban (demo).wav")
    (desk / "songs" / "notes.txt").write_text("not a song")
    songs = store.list_songs()
    assert [row["id"] for row in songs] == ["deep-urban-demo"] and songs[0]["name"] == "Deep Urban (demo)"
    hook = songs[0]["hooks"][0]["t"]
    assert main.song_audio("deep-urban-demo").media_type == "audio/wav"
    with pytest.raises(ValueError):
        store.add_song("song.exe", open(desk / "songs" / "notes.txt", "rb"))

    with _sample(desk / "upload.mp4").open("rb") as handle:
        pid = store.create_from_upload("upload.mp4", handle)["id"]
    one = store.add_clip(pid, 0.2, 1.4, "First", "")
    two = store.add_clip(pid, 1.6, 3.6, "Second", "")
    store.update_clip(pid, two["id"], {"auto": True, "event_key": "k", "shot": 2.6})
    with pytest.raises(ValueError):
        store.set_music(pid, {"song": "deep-urban-demo"})   # no reel yet
    store.save_merge_order(pid, [one["id"], two["id"]])
    built = store.export_merge(pid)
    first, second = built["reel"]
    assert first["at"] == 0 and first["shot"] is None
    assert abs(second["at"] - 1.2) < 0.1 and abs(second["shot"] - (second["at"] + 1.0)) < 0.01
    assert built["music"] is None and not built["scored"]

    scored = store.set_music(pid, {"song": "deep-urban-demo", "offset": hook - second["shot"], "pin": two["id"], "match_volume": 0})
    assert scored["scored"] and scored["music"]["pin"] == two["id"]
    assert store.merge_path(pid).name == "reel.mp4" and store.merge_path(pid, clean=True).name == "merge.mp4"
    with pytest.raises(ValueError):
        store.set_music(pid, {"song": "deep-urban-demo", "offset": 500})

    # swap the clips: the reel is built again and the hook follows its shot
    store.save_merge_order(pid, [two["id"], one["id"]])
    assert not store.load(pid)["scored"]
    again = store.export_merge(pid)
    assert again["scored"] and abs(again["reel"][0]["shot"] - 1.0) < 0.01
    assert abs(again["music"]["offset"] - (hook - 1.0)) < 0.02
    reel = store.merge_path(pid)
    assert _level(reel, 1.1, 0.4) - _level(reel, 0.3, 0.4) > 6   # the drop, on the shot

    assert store.clear_music(pid)["music"] is None
    assert store.merge_path(pid).name == "merge.mp4"
    store.remove_song("deep-urban-demo")
    (desk / "songs" / "Deep Urban (demo).wav").unlink()
    assert store.list_songs() == []


def test_songs_and_the_scored_reel_live_in_the_bucket(bucket, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(store, "SONG_FOLDER", tmp_path / "none")
    with _song(tmp_path.parent / "bucket-song.wav").open("rb") as handle:
        song = store.add_song("Bucket Song.wav", handle)
    assert "songs/bucket-song/audio" in bucket.rows and "songs/bucket-song/song.json" in bucket.rows
    assert not store.song_file(song["id"]).exists()
    assert main.song_audio(song["id"]).headers["location"].endswith("songs/bucket-song/audio")

    with _sample(tmp_path.parent / "bucket-video.mp4").open("rb") as handle:
        pid = store.create_from_upload("upload.mp4", handle)["id"]
    one = store.add_clip(pid, 0.2, 1.4, "First", "")
    two = store.add_clip(pid, 1.6, 3.0, "Second", "")
    store.save_merge_order(pid, [one["id"], two["id"]])
    store.export_merge(pid)
    wipe(tmp_path)
    assert store.set_music(pid, {"song": song["id"], "offset": 1.0})["scored"]
    assert f"workspaces/{pid}/exports/reel.mp4" in bucket.rows
    wipe(tmp_path)
    assert main.download_merge(pid).headers["location"].endswith("/exports/reel.mp4")
    share = store.publish_match(pid)["share"]
    assert bucket.rows[f"public/{share}/reel.mp4"] == bucket.rows[f"workspaces/{pid}/exports/reel.mp4"]
