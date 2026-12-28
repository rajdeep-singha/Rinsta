"""Highlight desk: load a video, keep a clip, download a vertical cut."""
from fastapi import APIRouter, Body, Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse

from api import auth, files, store
from cricreel import config
from api.schemas import (
    Clip,
    Coverage,
    ClipCreate,
    ClipUpdate,
    EditAnswer,
    EditAsk,
    HighlightEvent,
    MergeUpdate,
    Music,
    Project,
    ProjectCreateUrl,
    ReelPlan,
    ScorecardLink,
    Song,
)

app = FastAPI(title="Rinsta")
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)
def member(request: Request, email: str = Depends(auth.require)):
    """With sign-in on, a match is open to the people who opened it and to admins.

    To anyone else it does not exist: knowing a match's id, which for a YouTube
    match is the video's id, opens nothing.
    """
    project_id = request.path_params.get("project_id")
    if not project_id or not auth.ENABLED or auth.is_admin(email):
        return
    try:
        people = store.people_of(project_id)
    except KeyError:
        people = []
    if email not in people:
        raise HTTPException(404, "No project with that id.")


# Everything about a match needs a signed-in person when sign-in is on, and one who opened that match.
api = APIRouter(dependencies=[Depends(auth.require), Depends(member)])


def _send(path, media_type, filename=None, cache=False):
    """A file to the browser: from disk, or as a link into the bucket."""
    link = files.link(path, download_name=filename)
    if link:
        return RedirectResponse(link, status_code=307)
    headers = {"Cache-Control": "public, max-age=86400"} if cache else None
    return FileResponse(path, media_type=media_type, filename=filename, headers=headers)


def _project(project_id):
    try:
        return store.load(project_id)
    except KeyError:
        raise HTTPException(404, "No project with that id.")


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/config")
def site_config():
    """What the web needs before anyone has signed in."""
    return {"sign_in": auth.ENABLED, "google_client_id": config.GOOGLE_CLIENT_ID,
            "access_code": bool(config.ACCESS_CODES)}


@app.post("/api/login/google")
def login_google(credential: str = Body("", embed=True)):
    return auth.sign_in(credential.strip())


@app.post("/api/login/code")
def login_code(code: str = Body("", embed=True)):
    return auth.sign_in_code(code)


@app.get("/api/me")
def me(email: str = Depends(auth.require)):
    return {"email": email, "ticket": auth.make_ticket(email) if auth.ENABLED else "", "admin": auth.is_admin(email)}


def _own(row, email):
    """With sign-in on, a person changes only what they opened. An admin changes anything."""
    if not auth.ENABLED:
        return True
    return bool(email) and (auth.is_admin(email) or email in row.get("users", []) or email == row.get("user"))


def _share(share_id):
    try:
        return store.load_share(share_id)
    except KeyError:
        raise HTTPException(404, "That page is not public.")


def _public(share):
    return {key: share.get(key) for key in ("id", "project_id", "title", "user_name", "created_at", "updated_at", "reel", "clips")}


@app.get("/api/public/{share_id}")
def public_page(share_id: str):
    """Open to anyone who has the link. Nothing else about the match is reachable from here."""
    return _public(_share(share_id))


@app.get("/api/public/{share_id}/{name}")
def public_video(share_id: str, name: str, download: int = 0):
    _share(share_id)
    try:
        path = store.share_file(share_id, name)
    except KeyError:
        raise HTTPException(404, "That video is not on this page.")
    return _send(path, "video/mp4", filename=f"rinsta-{name}.mp4" if download else None, cache=True)


@api.get("/api/shares")
def list_shares(email: str = Depends(auth.require)):
    return [_public(row) for row in store.list_shares() if _own(row, email)]


@api.delete("/api/shares/{share_id}")
def remove_share(share_id: str, email: str = Depends(auth.require)):
    if not _own(_share(share_id), email):
        raise HTTPException(403, "Only the person who made it public, or an admin, can take it down.")
    store.unpublish(share_id)
    return {"ok": True}


@api.post("/api/projects/{project_id}/share", response_model=Project)
def share_project(project_id: str, email: str = Depends(auth.require)):
    if not _own(_project(project_id), email):
        raise HTTPException(403, "Only the person who opened this match, or an admin, can make it public.")
    try:
        return store.publish_match(project_id, email, auth.name_of(email) if email else "")
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@api.get("/api/projects", response_model=list[Project])
def list_projects(email: str = Depends(auth.require)):
    """An admin gets every match. Everyone else gets the ones they opened."""
    rows = store.list_projects()
    if not email or auth.is_admin(email):
        return rows
    return [row for row in rows if email in row.get("users", [])]


@api.post("/api/projects", response_model=Project)
def create_from_url(body: ProjectCreateUrl, email: str = Depends(auth.require)):
    try:
        return store.create_from_url(body.url, email, auth.name_of(email) if email else "")
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@api.post("/api/projects/upload", response_model=Project)
async def create_from_upload(file: UploadFile = File(...), email: str = Depends(auth.require)):
    try:
        return store.create_from_upload(file.filename, file.file, email, auth.name_of(email) if email else "")
    except Exception as exc:
        raise HTTPException(400, str(exc) or "Could not read that file.")


@api.get("/api/projects/{project_id}", response_model=Project)
def get_project(project_id: str):
    return _project(project_id)


@api.get("/api/projects/{project_id}/video")
def get_video(project_id: str):
    if _project(project_id)["status"] != "ready":
        raise HTTPException(404, "The video is not ready yet.")
    path = store.source_path(project_id)
    link = files.link(path)
    if link:
        return RedirectResponse(link, status_code=307)
    if not path.exists():
        raise HTTPException(404, "The video is not ready yet.")
    return FileResponse(path, media_type="video/mp4", filename="source.mp4")


@api.get("/api/projects/{project_id}/frame")
def get_frame(project_id: str, t: float = 0):
    _project(project_id)
    try:
        path = store.frame_path(project_id, t)
    except KeyError:
        raise HTTPException(404, "The video is not ready yet.")
    except Exception as exc:
        raise HTTPException(400, str(exc))
    return _send(path, "image/jpeg", cache=True)


@api.post("/api/projects/{project_id}/clips", response_model=Clip)
def create_clip(project_id: str, body: ClipCreate):
    _project(project_id)
    try:
        return store.add_clip(project_id, body.start, body.end, body.caption, body.person)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@api.delete("/api/projects/{project_id}/clips/{clip_id}", response_model=Project)
def remove_clip(project_id: str, clip_id: str):
    _project(project_id)
    try:
        return store.delete_clip(project_id, clip_id)
    except KeyError:
        raise HTTPException(404, "No clip with that id.")


@api.patch("/api/projects/{project_id}/clips/{clip_id}", response_model=Clip)
def patch_clip(project_id: str, clip_id: str, body: ClipUpdate):
    _project(project_id)
    try:
        return store.update_clip(project_id, clip_id, body.model_dump())
    except KeyError:
        raise HTTPException(404, "No clip with that id.")
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@api.post("/api/projects/{project_id}/clips/{clip_id}/song", response_model=Clip)
async def upload_song(project_id: str, clip_id: str, file: UploadFile = File(...)):
    _project(project_id)
    try:
        return store.save_song(project_id, clip_id, file.filename, file.file)
    except KeyError:
        raise HTTPException(404, "No clip with that id.")
    except Exception as exc:
        raise HTTPException(400, str(exc) or "Could not read that song.")


@api.post("/api/projects/{project_id}/clips/{clip_id}/export", response_model=Clip)
def export_clip(project_id: str, clip_id: str):
    _project(project_id)
    try:
        return store.export_clip(project_id, clip_id)
    except KeyError:
        raise HTTPException(404, "No clip with that id.")
    except Exception as exc:
        raise HTTPException(400, str(exc))


@api.get("/api/projects/{project_id}/clips/{clip_id}/video")
def download_clip(project_id: str, clip_id: str):
    _project(project_id)
    try:
        path = store.export_path(project_id, clip_id, "video")
    except KeyError:
        raise HTTPException(404, "Export that clip first.")
    return _send(path, "video/mp4", f"{clip_id}.mp4")


@api.get("/api/projects/{project_id}/clips/{clip_id}/caption")
def download_caption(project_id: str, clip_id: str):
    _project(project_id)
    try:
        path = store.export_path(project_id, clip_id, "caption")
    except KeyError:
        raise HTTPException(404, "Export that clip first.")
    return _send(path, "text/plain", f"{clip_id}.txt")


@api.post("/api/projects/{project_id}/highlights", response_model=Project)
def start_highlights(project_id: str):
    _project(project_id)
    try:
        return store.detect_highlights(project_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@api.get("/api/projects/{project_id}/highlights", response_model=list[HighlightEvent])
def get_highlights(project_id: str):
    _project(project_id)
    return store.load_highlights(project_id)


@api.get("/api/projects/{project_id}/coverage", response_model=list[Coverage])
def get_coverage(project_id: str):
    _project(project_id)
    return store.load_coverage(project_id)


@api.post("/api/projects/{project_id}/scorecard", response_model=Project)
def scorecard_from_link(project_id: str, body: ScorecardLink):
    _project(project_id)
    try:
        return store.save_scorecard(project_id, url=body.url)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@api.post("/api/projects/{project_id}/scorecard/upload", response_model=Project)
async def scorecard_from_file(project_id: str, file: UploadFile = File(...)):
    _project(project_id)
    html = (await file.read()).decode("utf-8", "replace")
    try:
        return store.save_scorecard(project_id, html=html)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@api.post("/api/projects/{project_id}/highlights/{event_id}/accept", response_model=Clip)
def accept_highlight(project_id: str, event_id: str):
    _project(project_id)
    try:
        return store.accept_event(project_id, event_id)
    except KeyError:
        raise HTTPException(404, "No highlight with that id.")
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@api.post("/api/projects/{project_id}/reel", response_model=Project)
def make_reel(project_id: str, body: ReelPlan):
    """One player's reel in one go: their moments are picked from the ones found, cut and joined."""
    _project(project_id)
    try:
        return store.auto_reel(project_id, body.model_dump())
    except KeyError:
        raise HTTPException(404, "No song with that id.")
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@api.post("/api/projects/{project_id}/reel/plan", response_model=EditAnswer)
def plan_reel(project_id: str, body: EditAsk):
    """How someone wants the reel cut, in words, made into a plan. Nothing is built: the plan goes back to the page."""
    _project(project_id)
    try:
        return store.reel_plan(project_id, body.words, body.plan.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@api.put("/api/projects/{project_id}/merge", response_model=Project)
def save_merge(project_id: str, body: MergeUpdate):
    _project(project_id)
    try:
        return store.save_merge_order(project_id, body.clip_ids)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@api.post("/api/projects/{project_id}/merge/export", response_model=Project)
def export_merge(project_id: str):
    _project(project_id)
    try:
        return store.export_merge(project_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        raise HTTPException(400, str(exc))


@api.get("/api/projects/{project_id}/merge/video")
def download_merge(project_id: str, clean: int = 0):
    """The reel, with its music if it has some. clean=1 is the reel before the music."""
    _project(project_id)
    try:
        path = store.merge_path(project_id, clean=bool(clean))
    except KeyError:
        raise HTTPException(404, "Merge those clips first.")
    return _send(path, "video/mp4", "rinsta-reel.mp4")


@api.put("/api/projects/{project_id}/music", response_model=Project)
def set_music(project_id: str, body: Music):
    _project(project_id)
    try:
        return store.set_music(project_id, body.model_dump())
    except KeyError:
        raise HTTPException(404, "No song with that id.")
    except Exception as exc:
        raise HTTPException(400, str(exc) or "Could not add the music.")


@api.delete("/api/projects/{project_id}/music", response_model=Project)
def clear_music(project_id: str):
    _project(project_id)
    return store.clear_music(project_id)


@api.get("/api/songs", response_model=list[Song])
def list_songs():
    return store.list_songs()


@api.post("/api/songs", response_model=Song)
async def add_song(file: UploadFile = File(...)):
    try:
        return store.add_song(file.filename, file.file)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@api.delete("/api/songs/{song_id}")
def remove_song(song_id: str):
    try:
        store.remove_song(song_id)
    except KeyError:
        raise HTTPException(404, "No song with that id.")
    return {"ok": True}


@api.get("/api/songs/{song_id}/audio")
def song_audio(song_id: str):
    try:
        song = store.load_song(song_id)
    except KeyError:
        raise HTTPException(404, "No song with that id.")
    return _send(store.song_file(song_id), song.get("type") or "audio/mpeg", cache=True)


app.include_router(api)
