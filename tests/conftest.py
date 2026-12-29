"""No test asks a real model. A desk whose .env sets CRICREEL_EDITOR would otherwise start Claude Code from a test."""
import pytest

from cricreel import config


@pytest.fixture(autouse=True)
def no_desk_editor(monkeypatch):
    monkeypatch.setattr(config, "EDITOR", "")
