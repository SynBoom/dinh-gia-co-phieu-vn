import json
from collections import Counter
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from cloud_session import export_data, import_data
from funnel import scan
from market_v3 import MarketFeed, overview_data
from normalizer import Block, raw
from sources import FROZEN
from store import Store
from test_access import sign_in


def test_catalog(tmp_path: Path) -> None:
    f = MarketFeed(Store(tmp_path / "c.db"), FROZEN)
    data = f.catalog()
    assert Counter(x["floor"] for x in data.values()) == {"HOSE": 412, "HNX": 299, "UPCOM": 804}
    assert sum(x["book"] != "SKIP" for x in data.values()) == len(data) == 1515
    for s, kind in {
        "VIC": "HOLDING",
        "MSN": "HOLDING",
        "GEX": "HOLDING",
        "VJC": "INFRA",
        "HVN": "INFRA",
        "VGI": "INFRA",
        "FOX": "INFRA",
        "VTP": "INFRA",
        "VHC": "FCFF",
        "ANV": "FCFF",
        "PAN": "FCFF",
        "HVX": "FCFF",
        "IMP": "FCFE",
        "DHG": "FCFE",
        "PVS": "INFRA",
        "IDC": "REAL_ESTATE",
        "SHS": "BROKER",
        "VEA": "FCFF",
        "MCH": "FCFF",
        "ACV": "INFRA",
        "BMI": "INSURER",
        "HCM": "BROKER",
        "FPT": "TECH",
        "CTD": "BUILD",
    }.items():
        assert data[s]["book"] == kind
    assert data["MCH"]["floor"] == "HOSE"


@pytest.mark.parametrize(("exchange", "s"), [("HNX", "PVS"), ("UPCOM", "ACV")])
def test_price_and_scan(tmp_path: Path, exchange: str, s: str) -> None:
    f = MarketFeed(Store(tmp_path / "s.db"), FROZEN)
    db = f.detail(s)
    assert db.info["floor"] == exchange
    assert raw(db, s, str(db.asof)) > 0
    db.info["floor"] = "HOSE"
    with pytest.raises(Block):
        raw(db, s, str(db.asof))
    _, rows = scan(f, [s, "HPG"], 0, 0)
    result = {r["Mã"]: r for r in rows}
    assert result["HPG"]["Trạng thái"] == "Ngoài sàn đã chọn"
    assert result[s]["GTKL 20 (tỷ)"] > 0


def test_isolation(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HOSE_DEPLOYMENT", "cloud")
    monkeypatch.setenv("HOSE_DB", str(tmp_path / "other.db"))
    a, b = [sign_in(AppTest.from_file("app.py", default_timeout=35).run()) for _ in range(2)]
    assert not a.exception and not b.exception

    def storage(app: AppTest) -> Store:
        return Store(Path(app.session_state["_private_dir"].name) / "private.sqlite3")

    first, second = storage(a), storage(b)
    assert first.path != second.path
    a.text_input(key="tmp_GEMINI_API_KEY").input("fake-session-only").run()
    assert b.text_input(key="tmp_GEMINI_API_KEY").value == ""
    next(x for x in a.button if x.label == "Lưu phân tích").click().run()
    assert not a.exception
    body = export_data(first)
    assert b"fake-session-only" not in body
    assert not second.history("HPG", FROZEN)
    broken = json.loads(body)
    broken["records"].append(dict(broken["records"][0], symbol="ERR"))
    with pytest.raises(Block):
        import_data(second, json.dumps(broken).encode())
    assert not second.history("HPG", FROZEN)
    assert import_data(second, body) == 1
    assert import_data(second, body) == 0
    assert export_data(second) == body
    assert not (tmp_path / "other.db").exists()
    next(x for x in a.button if x.label == "Xóa khóa tạm").click().run()
    assert a.text_input(key="tmp_GEMINI_API_KEY").value == ""


def test_priority(monkeypatch: pytest.MonkeyPatch) -> None:
    import cloud_session as cs
    from news import read_key

    key = "OPENROUTER_API_KEY"
    monkeypatch.delenv("HOSE_OFFLINE_TEST", raising=False)
    monkeypatch.setenv(key, "process")
    monkeypatch.setattr(cs, "get_script_run_ctx", lambda **kw: True)
    monkeypatch.setattr(st, "session_state", {"tmp_" + key: "session"})
    monkeypatch.setattr(st, "secrets", {key: "server"})
    assert read_key(key) == "session"
    monkeypatch.setattr(st, "session_state", {})
    assert read_key(key) == "server"
    monkeypatch.setattr(st, "secrets", {})
    assert read_key(key) == "process"


def test_manual_conflict(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from dataclasses import replace

    from cafef_v3 import Overview
    from ui import market

    monkeypatch.setenv("HOSE_DB", str(tmp_path / "manual.db"))
    original = overview_data

    def disagree(feed: MarketFeed, s: str) -> Overview:
        return replace(original(feed, s), shares=111111111)

    monkeypatch.setattr(market, "overview_data", disagree)

    def open_gmd() -> AppTest:
        app = sign_in(AppTest.from_file("app.py", default_timeout=30).run())
        app.text_input(key="ticker").input("GMD")
        next(x for x in app.button if x.label == "Mở định giá").click().run()
        assert not app.exception
        return app

    a = open_gmd()
    assert not any(x.label == "Lưu phân tích" for x in a.button)
    a.number_input(key="sector_manual_GMD").set_value(649337392)
    a.text_input(key="sector_proof_GMD").input("Vietstock 25/12/2026").run()
    next(x for x in a.button if x.label == "Xác nhận và lưu").click().run()
    assert not a.exception
    b = open_gmd()
    assert b.session_state["data"].resolved == 649337392
    assert b.session_state["data"].decision.status == "MANUAL"
    assert any(x.label == "Lưu phân tích" for x in b.button)


@pytest.mark.parametrize("symbol", ["GMD", "MBB", "KDH"])
def test_incomplete_votes(symbol: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from types import SimpleNamespace

    from cafef_v3 import Decision
    from ui import dashboard, market

    monkeypatch.setenv("HOSE_DB", str(tmp_path / "limited.db"))
    original = market.load

    def limited(store: Store, mode: str, force: bool, s: str) -> SimpleNamespace:
        db: SimpleNamespace = original(store, mode, force, s)
        if s == symbol:
            db.resolved = None
            db.vote_count = 2
            db.decision = Decision(s, db.asof, None, (), "NO_CONSENSUS")
        return db

    monkeypatch.setattr(dashboard, "load", limited)
    app = sign_in(AppTest.from_file("app.py", default_timeout=35).run())
    app.text_input(key="ticker").input(symbol)
    next(b for b in app.button if b.label == "Mở định giá").click().run()
    assert not app.exception
    assert any("Chưa thể so sánh" in x.value for x in app.info)
    assert next(b for b in app.button if b.label == "Lưu phân tích").disabled
    assert any(b.label == "Dùng lại số đề xuất" for b in app.button)
