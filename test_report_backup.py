import hashlib
import json
from datetime import date, datetime
from email.message import Message
from pathlib import Path
from typing import Any
from unittest.mock import patch
from urllib.error import HTTPError
from zipfile import ZipFile

import pytest

import sources
from cafef_reports import endpoint
from engines.financials import inputs, select_basis
from market_v3 import MarketFeed
from normalizer import Block, annual
from sources import ONLINE, SECTIONS, VC, VND, Feed, fetch
from store import Store
from v2_data import accounts

FILE = Path(__file__).parent / "fixtures/v3/backup.zip"
DAY = date(2026, 12, 25)


def response(k: str) -> bytes:
    with ZipFile(FILE) as z:
        return z.read(k)


def test_digest_backup() -> None:
    assert (
        hashlib.sha256(FILE.read_bytes()).hexdigest()
        == "ff3c66ecac6b08c39573e6d56b5c40d1f31b75fcd8c33e89fecd354d6a9fdb6c"
    )


@pytest.mark.parametrize(
    "url",
    [
        VC + "HPG/financial-statement",
        VND + "financial_statements",
        endpoint("HPG", "FCFF", "IS", "NAM"),
        "https://finance.vietstock.vn/HPG-ctcp.htm",
    ],
)
def test_headers(url: str) -> None:
    with patch("sources.urlopen") as get:
        get.return_value.__enter__.return_value.read.return_value = b"{}"
        fetch(url)
        h = dict(get.call_args.args[0].header_items())
        assert all(h[k] for k in ("Origin", "Referer", "User-agent", "Accept"))
        assert h["Referer"] == h["Origin"] + "/"


def exercise(path: Path, s: str, b: str, code: int, cafe: bool, late: bool = False) -> Any:
    log = []

    def load(url: str) -> bytes:
        log.append(url)
        if url.startswith(VC):
            if late and "INCOME_STATEMENT" in url:
                return json.dumps({"data": {"years": [{"ticker": s, "yearReport": 1999}]}}).encode()
            raise HTTPError(url, code, "Denied", Message(), None)
        if url.startswith(VND):
            if cafe:
                raise HTTPError(url, 429, "Limit", Message(), None)
            return response(s + ("A" if "ANNUAL" in url else "Q"))
        return next(
            response(s + k + t)
            for k in SECTIONS
            for t in ("NAM", "QUY")
            if url == endpoint(s, b, k, t)
        )

    with patch.object(sources, "now", return_value=datetime(2026, 12, 27, 12, tzinfo=sources.VN)):
        f = MarketFeed(Store(path / "db"), ONLINE, loader=load)
        db = f.reports(s, b, DAY)
        assert db.provider == ("CafeF" if cafe else "VNDIRECT")
        assert all(
            annual(db, s, k, db.fy)["provider"] == db.provider
            for k in SECTIONS
            if k != "CF" or b != "BANK"
        )
        assert db.fy == 2025 and db.latest_quarter == (2026, 3)
        assert len(log) == (2 if late else 1) + (7 if cafe else 2)
        assert f.meta[s + ":provider"]["vietcap_status"] == code
        return db


@pytest.mark.parametrize(
    ("s", "b"),
    [
        ("HPG", "FCFF"),
        ("MWG", "FCFE"),
        ("NLG", "REAL_ESTATE"),
        ("VCB", "BANK"),
        ("BVH", "INSURER"),
        ("PVS", "INFRA"),
        ("ACV", "INFRA"),
        ("FPT", "TECH"),
        ("CTD", "BUILD"),
    ],
)
def test_vnd(tmp_path: Path, s: str, b: str) -> None:
    db = exercise(tmp_path, s, b, 403, False)
    if b in ("BANK", "REAL_ESTATE"):
        accounts(db)
    if b in ("FCFF", "FCFE"):
        assert inputs(select_basis(db, "TTM"), s)["sales"] > 0
    if s == "HPG":
        assert annual(db, s, "IS", 2025)["isa8"] == -3114855868974


@pytest.mark.parametrize(
    ("s", "b"),
    [
        ("HPG", "FCFF"),
        ("MWG", "FCFE"),
        ("VCB", "BANK"),
        ("NLG", "REAL_ESTATE"),
        ("SSI", "BROKER"),
        ("BVH", "INSURER"),
        ("PVS", "INFRA"),
        ("ACV", "INFRA"),
        ("FPT", "TECH"),
    ],
)
def test_cafe(tmp_path: Path, s: str, b: str) -> None:
    db = exercise(tmp_path, s, b, 403, True)
    if s == "HPG":
        base = annual(db, s, "IS", 2025)
        assert "publicDate" not in base
        assert base["isa8"] == -3114855868974
        t = select_basis(db, "TTM")
        assert t.basis == "TTM"
        assert inputs(t, s)["sales"] == 216450421388301
        assert (
            db.files["HPG_CF.json"]["data"]["quarters"][0]["cfa18"]
            == 20936329304403 - 12070435627786
        )
    if s == "VCB":
        with pytest.raises(Block, match="phiên bản"):
            accounts(db)
    if s == "SSI":
        assert annual(db, s, "IS", 2025)["isa22"] == 4106090416749
    if s == "BVH":
        assert annual(db, s, "IS", 2025)["isi65"] == -21643536263137


def test_late_429(tmp_path: Path) -> None:
    exercise(tmp_path, "HPG", "FCFF", 429, False, True)


def test_all_fail(tmp_path: Path) -> None:
    def denied(url: str) -> bytes:
        raise HTTPError(url, 403, "Denied", Message(), None)

    with pytest.raises(Block, match="Vietcap HTTP 403.*VNDIRECT.*CafeF"):
        Feed(Store(tmp_path / "db"), ONLINE, loader=denied).reports("HPG", "FCFF", DAY)
