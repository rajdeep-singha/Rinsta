"""The same desk, with the files in a bucket instead of a folder.

A small stand-in plays the bucket, so this runs with no account. It checks the
thing that matters for deploying: after each step the bucket alone holds
everything, and the API can answer with nothing on its own disk.
"""
import io
import shutil

import pytest

from api import files, main, store
from tests.test_desk import _sample


class Missing(Exception):
    response = {"Error": {"Code": "NoSuchKey"}}


class Bucket:
    def __init__(self):
        self.rows = {}

    def put_object(self, Bucket, Key, Body, **_):
        self.rows[Key] = Body

    def get_object(self, Bucket, Key):
        if Key not in self.rows:
            raise Missing()
        return {"Body": io.BytesIO(self.rows[Key])}

    def head_object(self, Bucket, Key):
        if Key not in self.rows:
            raise Missing()

    def upload_file(self, path, bucket, key, ExtraArgs=None):
        self.rows[key] = open(path, "rb").read()

    def download_file(self, bucket, key, path):
        if key not in self.rows:
            raise Missing()
        open(path, "wb").write(self.rows[key])

    def copy_object(self, Bucket, Key, CopySource):
        if CopySource["Key"] not in self.rows:
            raise Missing()
        self.rows[Key] = self.rows[CopySource["Key"]]

    def delete_object(self, Bucket, Key):
        self.rows.pop(Key, None)

    def delete_objects(self, Bucket, Delete):
        for row in Delete["Objects"]:
            self.rows.pop(row["Key"], None)

    def generate_presigned_url(self, op, Params, ExpiresIn):
        return f"https://bucket.example/{Params['Key']}"

    def get_paginator(self, _):
        rows = self.rows

        class Pages:
            def paginate(self, Bucket, Prefix, Delimiter=None):
                keys = [key for key in rows if key.startswith(Prefix)]
                if Delimiter:
                    tops = sorted({Prefix + key[len(Prefix):].split("/")[0] + "/" for key in keys})
                    return [{"CommonPrefixes": [{"Prefix": top} for top in tops]}]
                return [{"Contents": [{"Key": key} for key in keys]}]

        return Pages()


@pytest.fixture
def bucket(tmp_path, monkeypatch):
    fake = Bucket()
    monkeypatch.setattr(files, "REMOTE", True)
    monkeypatch.setattr(files, "_client", fake)
    monkeypatch.setattr(files, "WORKSPACES", tmp_path)
    monkeypatch.setattr(store, "WORKSPACES", tmp_path)
    return fake


def wipe(tmp_path):
    """Forget the working copy, as a fresh machine would."""
    for path in tmp_path.iterdir():
        shutil.rmtree(path)


def test_upload_cut_and_merge_leave_everything_in_the_bucket(bucket, tmp_path):
    video = _sample(tmp_path.parent / "upload.mp4")
    with video.open("rb") as handle:
        project = store.create_from_upload("upload.mp4", handle)
    pid = project["id"]
    assert project["status"] == "ready" and project["duration"] >= 3.5
    assert f"workspaces/{pid}/media/source.mp4" in bucket.rows
    assert not store.source_path(pid).exists()  # the API machine keeps no video

    one = store.add_clip(pid, 0.2, 1.4, "First", "")
    two = store.add_clip(pid, 1.6, 3.0, "Second", "")
    wipe(tmp_path)
    store.save_merge_order(pid, [one["id"], two["id"]])
    merged = store.export_merge(pid)
    assert merged["merged"] is True
    for name in (f"{one['id']}.mp4", f"{two['id']}.mp4", f"{one['id']}.txt", "merge.mp4"):
        assert f"workspaces/{pid}/exports/{name}" in bucket.rows

    wipe(tmp_path)
    assert [row["id"] for row in store.list_projects()] == [pid]
    assert all(clip["exported"] for clip in store.load(pid)["clips"])
    # the API answers with a link into the bucket, not a file of its own
    answer = main.get_video(pid)
    assert answer.status_code == 307 and answer.headers["location"].endswith("/media/source.mp4")
    assert main.download_merge(pid).headers["location"].endswith("/exports/merge.mp4")

    store.delete_clip(pid, one["id"])
    assert f"workspaces/{pid}/exports/{one['id']}.mp4" not in bucket.rows
    assert f"workspaces/{pid}/exports/merge.mp4" not in bucket.rows


def test_a_match_past_its_keep_time_is_deleted(bucket, tmp_path, monkeypatch):
    data = store._blank("oldmatch", "Old", "upload")
    data["created_at"] = "2020-01-01T00:00:00+00:00"
    store._save_project(data)
    store._blank("newmatch", "New", "upload")
    monkeypatch.setattr(store.config, "RETAIN_HOURS", 24.0)
    assert [row["id"] for row in store.list_projects()] == ["newmatch"]
    assert not [key for key in bucket.rows if key.startswith("workspaces/oldmatch/")]


def test_a_public_page_outlives_its_match_and_goes_when_made_private(bucket, tmp_path, monkeypatch):
    video = _sample(tmp_path.parent / "public.mp4")
    with video.open("rb") as handle:
        pid = store.create_from_upload("public.mp4", handle, "owner@example.com", "Owner")["id"]
    with pytest.raises(ValueError):
        store.publish_match(pid)  # nothing to show yet

    one = store.add_clip(pid, 0.2, 1.4, "First", "")
    two = store.add_clip(pid, 1.6, 3.0, "Second", "")
    store.save_merge_order(pid, [two["id"], one["id"]])
    store.export_merge(pid)
    share_id = store.publish_match(pid, "owner@example.com", "Owner")["share"]
    page = main.public_page(share_id)
    assert page["reel"] and [clip["id"] for clip in page["clips"]] == [two["id"], one["id"]]
    assert "user" not in page  # the email stays private
    # the page lives beside workspaces/, where the clear-out of old matches cannot reach it
    assert f"public/{share_id}/reel.mp4" in bucket.rows and f"public/{share_id}/{one['id']}.mp4" in bucket.rows
    assert main.public_video(share_id, "reel").headers["location"].endswith(f"public/{share_id}/reel.mp4")
    with pytest.raises(main.HTTPException):
        main.public_video(share_id, "source")
    with pytest.raises(main.HTTPException):
        main.public_page("nosuchpage")

    # publishing again refreshes the same page, not a second one
    assert store.publish_match(pid)["share"] == share_id
    assert [row["id"] for row in store.list_shares()] == [share_id]

    # the match is cleared out after its day; the page is still there
    data = store.load(pid)
    data["created_at"] = "2020-01-01T00:00:00+00:00"
    store._save_project(data)
    monkeypatch.setattr(store.config, "RETAIN_HOURS", 24.0)
    assert store.list_projects() == []
    assert main.public_page(share_id)["title"] == "public"

    store.unpublish(share_id)
    assert not [key for key in bucket.rows if key.startswith("public/")]
    with pytest.raises(main.HTTPException):
        main.public_page(share_id)


def test_only_the_owner_or_an_admin_changes_a_public_page(monkeypatch):
    monkeypatch.setattr(main.auth, "ENABLED", True)
    monkeypatch.setattr(main.auth, "is_admin", lambda email: email == "admin@example.com")
    row = {"user": "owner@example.com"}
    assert main._own(row, "owner@example.com") and main._own(row, "admin@example.com")
    assert not main._own(row, "other@example.com") and not main._own(row, "")
