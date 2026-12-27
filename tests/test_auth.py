"""Sign-in lets in the listed emails and nobody else."""
import time

import pytest
from fastapi import HTTPException

from api import auth
from cricreel import config


class Req:
    def __init__(self, method="GET", ticket=""):
        self.method = method
        self.query_params = {"ticket": ticket} if ticket else {}


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setattr(auth, "ENABLED", True)
    monkeypatch.setattr(config, "SECRET", "a long test secret")
    monkeypatch.setattr(config, "ALLOWED_EMAILS", {"captain@example.com"})
    monkeypatch.setattr(auth, "_users", {"at": time.time() + 3600, "data": {}})


def test_with_sign_in_off_everything_is_open():
    assert auth.require(Req("POST"), "") == ""


def test_a_listed_email_gets_in(on):
    token = auth.make_token("captain@example.com")
    assert auth.require(Req("POST"), f"Bearer {token}") == "captain@example.com"


def test_no_token_a_forged_token_and_an_old_token_are_refused(on):
    good = auth.make_token("captain@example.com")
    old = auth.make_token("captain@example.com", now=time.time() - auth.TOKEN_SECONDS - 5)
    for bearer in ("", "Bearer nonsense", f"Bearer {good[:-2]}xx", f"Bearer {old}"):
        with pytest.raises(HTTPException) as err:
            auth.require(Req("POST"), bearer)
        assert err.value.status_code == 401


def test_an_email_taken_off_the_list_loses_access(on, monkeypatch):
    token = auth.make_token("captain@example.com")
    monkeypatch.setattr(config, "ALLOWED_EMAILS", {"someone-else@example.com"})
    with pytest.raises(HTTPException):
        auth.require(Req("GET"), f"Bearer {token}")


def test_a_ticket_opens_reads_only(on):
    ticket = auth.make_ticket("captain@example.com")
    assert auth.require(Req("GET", ticket), "") == "captain@example.com"   # it names the person
    with pytest.raises(HTTPException):
        auth.require(Req("POST", ticket), "")
    with pytest.raises(HTTPException):
        auth.require(Req("GET", auth.make_ticket("captain@example.com", now=time.time() - auth.TICKET_SECONDS - 5)), "")
    for nobody in (auth.make_ticket(), auth.make_ticket("stranger@example.com")):
        with pytest.raises(HTTPException):
            auth.require(Req("GET", nobody), "")


def test_the_access_list_lets_people_in_and_out_without_a_restart(on, monkeypatch, tmp_path):
    from api import files
    monkeypatch.setattr(files, "WORKSPACES", tmp_path)
    monkeypatch.setattr(config, "ALLOWED_EMAILS", set())
    monkeypatch.setattr(auth, "_users", {"at": 0, "data": {}})
    token = auth.make_token("bowler@example.com")
    with pytest.raises(HTTPException):
        auth.require(Req("POST"), f"Bearer {token}")

    files.write_setting(auth.USERS_FILE, {"bowler@example.com": {"name": "Bowler"}})
    auth._users["at"] = 0
    assert auth.require(Req("POST"), f"Bearer {token}") == "bowler@example.com"

    files.write_setting(auth.USERS_FILE, {})
    auth._users["at"] = 0
    with pytest.raises(HTTPException):
        auth.require(Req("POST"), f"Bearer {token}")


def test_an_admin_is_marked_in_the_list_or_named_on_the_server(on, monkeypatch, tmp_path):
    from api import files
    monkeypatch.setattr(files, "WORKSPACES", tmp_path)
    monkeypatch.setattr(auth, "_users", {"at": 0, "data": {}})
    files.write_setting(auth.USERS_FILE, {"owner@example.com": {"name": "Owner", "admin": True},
                                          "bowler@example.com": {"name": "Bowler", "admin": False}})
    assert auth.is_admin("owner@example.com")
    assert auth.is_admin("captain@example.com")
    assert not auth.is_admin("bowler@example.com")
    assert not auth.is_admin("stranger@example.com")
    assert auth.name_of("bowler@example.com") == "Bowler"


def test_a_match_is_open_only_to_the_people_who_opened_it_and_to_admins(on, monkeypatch, tmp_path):
    from api import files, main, store
    monkeypatch.setattr(files, "WORKSPACES", tmp_path)
    monkeypatch.setattr(store, "WORKSPACES", tmp_path)
    monkeypatch.setattr(auth, "_users", {"at": time.time() + 3600, "data": {
        "player@example.com": {"name": "Player"}, "other@example.com": {"name": "Other"}}})
    store._blank("theirs", "Match", "upload", user="player@example.com")

    class At:
        def __init__(self, project_id=None):
            self.path_params = {"project_id": project_id} if project_id else {}

    main.member(At("theirs"), "player@example.com")
    main.member(At("theirs"), "captain@example.com")        # an admin
    main.member(At(), "other@example.com")                  # not a match route
    for project_id in ("theirs", "nosuchmatch"):
        with pytest.raises(HTTPException) as err:
            main.member(At(project_id), "other@example.com")
        assert err.value.status_code == 404
    # pasting the same link is opening it too
    store._join("theirs", "other@example.com")
    main.member(At("theirs"), "other@example.com")
    assert [row["id"] for row in main.list_projects("other@example.com")] == ["theirs"]
    # every match route goes through the check
    routes = [route for route in main.api.routes if "{project_id}" in route.path]
    assert routes and all(main.member in [dep.call for dep in route.dependant.dependencies] for route in routes)

    # and through the real app: by token, and by the ticket a video tag carries
    def status(path, email, ticket=False):
        import asyncio
        sent = []
        scope = {
            "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
            "path": path, "raw_path": path.encode(), "root_path": "", "server": ("test", 80), "client": ("test", 1),
            "query_string": f"ticket={auth.make_ticket(email)}".encode() if ticket else b"",
            "headers": [] if ticket else [(b"authorization", f"Bearer {auth.make_token(email)}".encode())],
        }

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            sent.append(message)

        asyncio.run(main.app(scope, receive, send))
        return sent[0]["status"]

    store._blank("private", "Match", "upload", user="player@example.com")
    assert status("/api/projects/private", "player@example.com") == 200
    assert status("/api/projects/private", "captain@example.com") == 200
    assert status("/api/projects/private", "other@example.com") == 404
    assert status("/api/projects/private/highlights", "other@example.com") == 404
    assert status("/api/projects/private/highlights", "other@example.com", ticket=True) == 404
    assert status("/api/projects/private/highlights", "player@example.com", ticket=True) == 200

    monkeypatch.setattr(auth, "ENABLED", False)
    main.member(At("theirs"), "")                           # one machine, no sign-in: all open


@pytest.fixture
def code(on, monkeypatch):
    monkeypatch.setattr(config, "ACCESS_CODES", {"APTO27"})
    monkeypatch.setattr(auth, "_misses", [])
    monkeypatch.setattr(auth.time, "sleep", lambda seconds: None)


def test_an_access_code_lets_a_guest_in(code):
    row = auth.sign_in_code("  apto27 ")                       # however it is typed
    assert row["admin"] is False and row["name"] == "Guest"
    assert "APTO27" not in row["email"].upper()                 # the name others see does not spell the code
    assert auth.require(Req("POST"), f"Bearer {row['token']}") == row["email"]
    assert auth.require(Req("GET", row["ticket"]), "") == row["email"]
    assert not auth.is_admin(row["email"])
    assert auth.sign_in_code("APTO27")["email"] == row["email"]  # one code, one guest: its holders share matches


def test_a_wrong_code_is_refused_and_guessing_is_stopped(code):
    for wrong in ("", "APTO28", "APTO270", "ÀPTO27"):
        with pytest.raises(HTTPException) as err:
            auth.sign_in_code(wrong)
        assert err.value.status_code == 403
    for _ in range(auth.CODE_TRIES):
        with pytest.raises(HTTPException):
            auth.sign_in_code("GUESS")
    with pytest.raises(HTTPException) as err:
        auth.sign_in_code("APTO27")                             # even the right one waits out the window
    assert err.value.status_code == 429
    auth._misses[:] = [at - auth.CODE_WINDOW - 1 for at in auth._misses]
    assert auth.sign_in_code("APTO27")["token"]


def test_a_code_taken_out_of_the_settings_stops_working(code, monkeypatch):
    token = auth.sign_in_code("APTO27")["token"]
    monkeypatch.setattr(config, "ACCESS_CODES", set())
    with pytest.raises(HTTPException) as err:
        auth.sign_in_code("APTO27")
    assert err.value.status_code == 503
    with pytest.raises(HTTPException):
        auth.require(Req("GET"), f"Bearer {token}")


def test_a_guest_sees_only_the_matches_opened_with_the_code(code, monkeypatch, tmp_path):
    from api import files, main, store
    monkeypatch.setattr(files, "WORKSPACES", tmp_path)
    monkeypatch.setattr(store, "WORKSPACES", tmp_path)
    guest = auth.sign_in_code("APTO27")["email"]
    store._blank("theirs", "Match", "upload", user="captain@example.com")
    store._blank("ours", "Match", "upload", user=guest, user_name=auth.name_of(guest))
    assert [row["id"] for row in main.list_projects(guest)] == ["ours"]

    class At:
        path_params = {"project_id": "theirs"}

    with pytest.raises(HTTPException) as err:
        main.member(At(), guest)
    assert err.value.status_code == 404
