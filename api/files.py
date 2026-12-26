"""Where a match's files live: a folder on this machine, or an R2 bucket.

Every path is a normal path under the workspaces folder. With STORE=local that
is all there is. With STORE=r2 the bucket is the truth and the folder is only
a working copy: JSON is read and written straight to the bucket, a big file is
fetched before it is used and published after it is made.
"""
import json
import shutil
from pathlib import Path

from cricreel import config
from cricreel.workspace import WORKSPACES

REMOTE = config.STORE == "r2"
LINK_SECONDS = 6 * 3600
_client = None


def _s3():
    global _client
    if _client is None:
        import boto3
        from botocore.config import Config
        _client = boto3.client(
            "s3",
            endpoint_url=f"https://{config.R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
            aws_access_key_id=config.R2_ACCESS_KEY_ID,
            aws_secret_access_key=config.R2_SECRET_ACCESS_KEY,
            region_name="auto",
            config=Config(signature_version="s3v4", retries={"max_attempts": 4}),
        )
    return _client


# Folders that belong to the site, not to one match. In the bucket they sit beside
# workspaces/, so the rule that clears old matches out never touches them.
SITE_FOLDERS = ("config", "public", "songs")


def _key(path):
    rel = Path(path).relative_to(WORKSPACES).as_posix()
    return rel if rel.split("/")[0] in SITE_FOLDERS else "workspaces/" + rel


def copy(src, dest):
    """Copy one stored file to another place in the store. The bucket does it itself: nothing is downloaded."""
    src, dest = Path(src), Path(dest)
    if not REMOTE:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        return
    _s3().copy_object(Bucket=config.R2_BUCKET, Key=_key(dest),
                      CopySource={"Bucket": config.R2_BUCKET, "Key": _key(src)})


def folders(path):
    """The names of the folders directly inside a folder."""
    path = Path(path)
    if not REMOTE:
        return sorted(row.name for row in path.iterdir() if row.is_dir()) if path.exists() else []
    found = []
    prefix = _key(path) + "/"
    for page in _s3().get_paginator("list_objects_v2").paginate(Bucket=config.R2_BUCKET, Prefix=prefix, Delimiter="/"):
        found += [row["Prefix"][len(prefix):].strip("/") for row in page.get("CommonPrefixes", [])]
    return sorted(found)


def _missing(exc):
    code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
    return code in ("NoSuchKey", "404", "NotFound")


def read_json(path, default):
    path = Path(path)
    if not REMOTE:
        return json.loads(path.read_text()) if path.exists() else default
    try:
        return json.loads(_s3().get_object(Bucket=config.R2_BUCKET, Key=_key(path))["Body"].read())
    except Exception as exc:
        if _missing(exc):
            return default
        raise


def write_json(path, data):
    path = Path(path)
    text = json.dumps(data, indent=2) + "\n"
    if not REMOTE:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return
    _s3().put_object(Bucket=config.R2_BUCKET, Key=_key(path), Body=text.encode(), ContentType="application/json")


def _setting(name):
    return WORKSPACES / "config" / name


def read_setting(name, default):
    """A small JSON file that belongs to the site, not to one match: config/<name> in the bucket."""
    if not REMOTE:
        return read_json(_setting(name), default)
    try:
        return json.loads(_s3().get_object(Bucket=config.R2_BUCKET, Key=f"config/{name}")["Body"].read())
    except Exception as exc:
        if _missing(exc):
            return default
        raise


def write_setting(name, data):
    if not REMOTE:
        return write_json(_setting(name), data)
    _s3().put_object(Bucket=config.R2_BUCKET, Key=f"config/{name}",
                     Body=(json.dumps(data, indent=2) + "\n").encode(), ContentType="application/json")


def exists(path):
    path = Path(path)
    if not REMOTE:
        return path.exists()
    try:
        _s3().head_object(Bucket=config.R2_BUCKET, Key=_key(path))
        return True
    except Exception as exc:
        if _missing(exc):
            return False
        raise


def fetch(path):
    """Make sure the file is on this machine. False if there is no such file."""
    path = Path(path)
    if path.exists():
        return True
    if not REMOTE:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    try:
        _s3().download_file(config.R2_BUCKET, _key(path), str(part))
    except Exception as exc:
        part.unlink(missing_ok=True)
        if _missing(exc):
            return False
        raise
    part.replace(path)
    return True


def publish(path, content_type=None):
    """Send a file made on this machine to the store."""
    if REMOTE:
        extra = {"ContentType": content_type} if content_type else {}
        _s3().upload_file(str(path), config.R2_BUCKET, _key(path), ExtraArgs=extra)


def remove(path):
    path = Path(path)
    path.unlink(missing_ok=True)
    if REMOTE:
        _s3().delete_object(Bucket=config.R2_BUCKET, Key=_key(path))


def remove_folder(path):
    path = Path(path)
    shutil.rmtree(path, ignore_errors=True)
    if not REMOTE:
        return
    prefix = _key(path) + "/"
    keys = []
    for page in _s3().get_paginator("list_objects_v2").paginate(Bucket=config.R2_BUCKET, Prefix=prefix):
        keys += [{"Key": row["Key"]} for row in page.get("Contents", [])]
    for i in range(0, len(keys), 1000):
        _s3().delete_objects(Bucket=config.R2_BUCKET, Delete={"Objects": keys[i:i + 1000]})


def link(path, download_name=None):
    """A web address the browser can load the file from, or None when it is served from disk."""
    if not REMOTE:
        return None
    params = {"Bucket": config.R2_BUCKET, "Key": _key(path)}
    if download_name:
        params["ResponseContentDisposition"] = f'attachment; filename="{download_name}"'
    return _s3().generate_presigned_url("get_object", Params=params, ExpiresIn=LINK_SECONDS)


def project_ids():
    """Every match folder that has a project file."""
    if not REMOTE:
        if not WORKSPACES.exists():
            return []
        return [path.name for path in WORKSPACES.iterdir() if (path / "project.json").exists()]
    found = []
    pages = _s3().get_paginator("list_objects_v2").paginate(
        Bucket=config.R2_BUCKET, Prefix="workspaces/", Delimiter="/")
    for page in pages:
        found += [row["Prefix"].split("/")[1] for row in page.get("CommonPrefixes", [])]
    return found
