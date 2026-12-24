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
    ticket = auth.make_ticket()
    assert auth.require(Req("GET", ticket), "") == ""
    with pytest.raises(HTTPException):
        auth.require(Req("POST", ticket), "")
    with pytest.raises(HTTPException):
        auth.require(Req("GET", auth.make_ticket(now=time.time() - auth.TICKET_SECONDS - 5)), "")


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
