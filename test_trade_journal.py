import json
import secrets
from typing import Any

import pytest
from streamlit.testing.v1 import AppTest

from test_access import sign_in
from trade_journal import Book, Conflict, decode, encode, image, summary


def item() -> dict[str, Any]:
    return dict(
        id="example",
        rev=0,
        name="TEST",
        side="SELL",
        when="2026-01-01T12:34",
        result="Thắng",
        rule="Đúng quy tắc",
        pics=[],
    )


def test_journal_atomic() -> None:
    a, b = Book(""), Book("")
    a.save(item(), {})
    assert not b.rows()
    old = a.rows()[0]
    a.save(dict(old, result="Thua"), {})
    with pytest.raises(Conflict):
        a.save(old, {})
    assert a.rows()[0]["result"] == "Thua"
    b.restore(*decode(encode(a, a.rows())))
    assert b.rows() == a.rows()
    with pytest.raises(Conflict):
        b.restore([item()], {})
    assert summary([item(), dict(item(), method=True), dict(item(), deleted=True)])[0]["Thắng"] == 1


def test_invalid_journal() -> None:
    a = Book("")
    with pytest.raises(ValueError):
        a.restore([item(), dict(item(), id="bad", when="invalid")], {})
    assert not a.rows()
    with pytest.raises(ValueError):
        decode(
            json.dumps(
                {
                    "version": 1,
                    "rows": [dict(item(), pics=[{"url": "x", "label": "M1"}])],
                    "images": {},
                }
            ).encode()
        )
    with pytest.raises(ValueError):
        image(b"not a real photo")


def test_journal_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JOURNAL_PASSWORD", "")
    monkeypatch.setenv("TRADELOG_URL", "")
    app = sign_in(AppTest.from_file("app.py", default_timeout=40).run())
    app.segmented_control[0].set_value("Nhật ký giao dịch").run()
    assert not app.exception and any("JOURNAL_PASSWORD" in x.value for x in app.warning)
    token = secrets.token_urlsafe()
    monkeypatch.setenv("JOURNAL_PASSWORD", token)
    app.run()

    def unlock(secret: str) -> None:
        app.text_input(key="journal_entry").input(secret)
        next(x for x in app.button if x.label == "Mở nhật ký").click().run()

    unlock("incorrect")
    assert "journal_version" not in app.session_state
    unlock(token)
    assert not app.exception and "journal_version" in app.session_state
    assert any("TRADELOG_URL" in x.value for x in app.warning)
    assert not app.get("link_button")
    url = "https://script.google.com/macros/s/test-id_123/exec"
    for invalid in [url + "?auth=test", url.replace(".com/", ".com.example/"), url[:-4] + "dev"]:
        monkeypatch.setenv("TRADELOG_URL", invalid)
        app.run()
        unlock(token)
        assert not app.exception and not app.get("link_button")
    monkeypatch.setenv("TRADELOG_URL", url)
    app.run()
    assert not app.get("link_button")
    unlock(token)
    links = app.get("link_button")
    assert len(links) == 1 and links[0].proto.url == url
    assert links[0].proto.label == "Mở nhật ký giao dịch"
    assert not app.warning and "journal_temp" not in app.session_state
    app.segmented_control[0].set_value("Định giá").run()
    assert "journal_version" not in app.session_state
    app.segmented_control[0].set_value("Nhật ký giao dịch").run()
    unlock(token)
    monkeypatch.setenv("JOURNAL_PASSWORD", secrets.token_urlsafe())
    app.run()
    assert "journal_version" not in app.session_state


def test_round_trip_with_image() -> None:
    import io

    from PIL import Image

    data = io.BytesIO()
    Image.new("RGB", (2, 2), "blue").save(data, format="PNG")
    photos = {"photo": image(data.getvalue())}
    rows = [dict(item(), pics=[{"label": "H4", "url": "photo"}])]
    a = Book("")
    a.restore(rows, photos)
    restored = Book("")
    restored.restore(*decode(encode(a, a.rows())))
    assert restored.photo("photo") == photos["photo"]
    with pytest.raises(Conflict):
        restored.save(dict(restored.rows()[0], pics=[{"label": "M1", "url": "missing"}]), {})
    assert restored.rows() == a.rows()


def test_journal_attempts(monkeypatch: pytest.MonkeyPatch) -> None:
    from auth import fingerprint
    from ui.journal import attempts

    token = secrets.token_urlsafe()
    gate = attempts(fingerprint(token))
    monkeypatch.setenv("JOURNAL_PASSWORD", token)
    app = sign_in(AppTest.from_file("app.py", default_timeout=35).run())
    app.segmented_control[0].set_value("Nhật ký giao dịch").run()
    for _ in range(5):
        app.text_input(key="journal_entry").input("incorrect")
        next(x for x in app.button if x.label == "Mở nhật ký").click().run()
    assert gate.until > 0 and "journal_version" not in app.session_state
    app.segmented_control[0].set_value("Định giá").run()
    assert not app.exception and "data" in app.session_state
