from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from cafef_v3 import Decision
from engines.midcycle import normalized
from market_v3 import MarketFeed
from sector_rates import reports_for
from share_policy import synchronize
from sources import FROZEN, ONLINE
from store import Store, pack
from v3_data import SAMPLE_DAY


def state(x: int, y: int, z: int, n: int | None = None) -> SimpleNamespace:
    day = date(2027, 1, 6)
    evidence = pack(dict(votes={"VNDIRECT": [str(day), x], "Vietstock": [str(day), y]}, CafeF=z))
    return SimpleNamespace(
        mode=ONLINE,
        symbol="MBB",
        asof=day,
        evidence=evidence,
        resolved=n,
        decision=Decision("MBB", day, n, (), "MATCH" if n else "NO_CONSENSUS"),
    )


def test_cancel(tmp_path: Path) -> None:
    path = tmp_path / "test.db"
    a, b, c = 100000000, 99000000, 97000000
    synchronize(Store(path), state(a, b, c), "HOSE", a)
    db = state(a, b, c)
    synchronize(Store(path), db)
    assert db.resolved == a
    for _ in range(2):
        db = state(a, a, a + 100001, a)
        synchronize(Store(path), db)
        assert db.resolved is None and db.decision.status == "REVIEW"
    db = state(a + 200000, a + 200000, a, a + 200000)
    synchronize(Store(path), db)
    assert db.resolved == a + 200000 and db.decision.status == "MATCH"
    db = state(a, b, c)
    synchronize(Store(path), db)
    assert db.resolved is None


def test_equal_consensus(tmp_path: Path) -> None:
    store = Store(tmp_path / "test.db")
    n = 100000000
    synchronize(store, state(n, n - 200000, n - 400000), "HOSE", n)
    db = state(n, n, n, n)
    synchronize(store, db)
    assert db.resolved == n and db.decision.status == "MATCH"


def test_rollover(tmp_path: Path) -> None:
    feed = MarketFeed(Store(tmp_path / "test.db"), FROZEN)
    data = {}
    for k in ("IS", "BS", "CF"):
        obj = feed.source("HPG", k)
        for group in ("years", "quarters"):
            for row in obj["data"][group]:
                row["yearReport"] += 1
                for attr in ("publicDate", "updateDate", "availableFor"):
                    if row.get(attr):
                        val = row[attr]
                        row[attr] = str(int(val[:4]) + 1) + val[4:]
        data[k] = obj
    with patch.object(feed, "source", side_effect=lambda s, k: data[k]):
        db = feed.reports("HPG", "FCFF", date(2027, 12, 27))
    assert db.fy == 2026 and db.latest_quarter == (2027, 3)


def test_cycle(tmp_path: Path) -> None:
    feed = MarketFeed(Store(tmp_path / "test.db"), FROZEN)
    feed.limit = SAMPLE_DAY
    db = feed.detail("ACV")
    r = reports_for(db)
    result = normalized(r, date(2026, 9, 30), db.fy, 3582324023, 0.05, 0.1, 0.0275, 0.2)
    assert result and result["observed"] < 0 < result["core"]
    assert result["maintenance"] == pytest.approx(1.1 * result["da"])
    y = db.fy
    rows = r.rows["IS"]
    rows["years"] = [row for row in rows["years"] if row["yearReport"] != y]
    flags: set[str] = set()
    end = date(y, 12, 31)
    assert r.flow("IS", "isa3", end, flags) > 0 and flags
    r.get("IS", y, 2)["isYTD"] = True
    with pytest.raises(ValueError, match="DISCRETE"):
        r.flow("IS", "isa3", end, flags)


def test_refresh(tmp_path: Path) -> None:
    from market_v3 import overview_data

    store = Store(tmp_path / "test.db")
    calls: list[str] = []

    def load(url: str) -> bytes:
        calls.append(url)
        if "vietstock" in url:
            return b"<title>MBB:</title>"
        if "ratios" in url:
            return b'{"data":[{"value":130000000}]}'
        return b'{"Success":true,"Data":[{"Code":"KlcpLuuHanh","Text":"KLCP l\xc6\xb0u h\xc3\xa0nh","Value":"120000000"}]}'

    for _ in range(2):
        feed = MarketFeed(store, ONLINE, loader=load)
        feed.source("MBB", "shares")
        feed.source("MBB", "vs")
        assert overview_data(feed, "MBB").shares == 120000000
    for route in ("ratios", "vietstock", "ChiSoTaiChinh"):
        assert sum(route in url for url in calls) == 2

    def offline(url: str) -> bytes:
        raise OSError("offline")

    feed = MarketFeed(store, ONLINE, loader=offline)
    for k in ("shares", "vs"):
        with pytest.raises(ValueError):
            feed.source("MBB", k)
    assert overview_data(feed, "MBB").shares is None


def test_cafe_no_value() -> None:
    import json

    from cafef_v3 import decide, read
    from v3_data import replay

    docs = replay()

    def fetch(url: str) -> bytes:
        k = url.split("/")[-1].split(".")[0]
        data = docs["GMD_" + k + ".json"]
        if k == "ChiSoTaiChinh":
            obj = json.loads(data)
            for item in obj["Data"]:
                if item["Code"] == "KlcpLuuHanh":
                    item["Value"] = "n/a"
            return json.dumps(obj).encode()
        return data

    o = read("GMD", SAMPLE_DAY, fetch)
    assert o.shares is None and o.errors == ("ChiSoTaiChinh:KlcpLuuHanh=n/a",)
    quotes = {"VNDIRECT": ("GMD", SAMPLE_DAY, 1000000), "Vietstock": ("GMD", SAMPLE_DAY, 1200000)}
    assert decide("GMD", SAMPLE_DAY, quotes, o).shares is None
    quotes["VNDIRECT"] = quotes["Vietstock"]
    assert decide("GMD", SAMPLE_DAY, quotes, o).shares == 1200000
