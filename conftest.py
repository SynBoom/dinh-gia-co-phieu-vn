import secrets

import pytest


@pytest.fixture(autouse=True)
def ephemeral_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_PASSWORD", secrets.token_urlsafe())
