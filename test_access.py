import secrets
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

import auth


def sign_in(app: AppTest) -> AppTest:
    app.text_input[0].input(auth.password())
    return app.button[0].click().run()


def test_access(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth, "password", lambda: "")
    app = AppTest.from_file("app.py", default_timeout=30).run()
    assert (
        not app.exception
        and not app.sidebar
        and not app.text_input
        and "data" not in app.session_state
    )
    token = secrets.token_urlsafe()
    monkeypatch.setattr(auth, "password", lambda: token)
    app.run()
    for _ in range(5):
        app.text_input[0].input("wrong")
        app.button[0].click().run()
    assert app.text_input[0].disabled and "data" not in app.session_state
    new = AppTest.from_file("app.py").run()
    assert new.text_input[0].disabled
    gate = auth.attempts(auth.fingerprint(token))
    with patch.object(gate, "until", 0):
        app.run()
        sign_in(app)
        assert not app.exception and "data" in app.session_state
        monkeypatch.setattr(auth, "password", secrets.token_urlsafe)
        app.run()
        assert not app.exception and "data" not in app.session_state and not app.sidebar


def test_startup_cached_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys
    from types import SimpleNamespace

    import streamlit as st

    from app_title import TITLE

    assert auth.TITLE == TITLE == "Định giá Nội tại chứng khoán Việt Nam"

    def login() -> None:
        st.title("Đăng nhập")
        st.stop()

    monkeypatch.setitem(sys.modules, "auth", SimpleNamespace(require_login=login))
    app = AppTest.from_file("app.py", default_timeout=30).run()
    assert not app.exception and app.title[0].value == "Đăng nhập"
    assert not app.sidebar and "data" not in app.session_state
