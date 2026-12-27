import csv
import json
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pytest

from cafef_v3 import ENDPOINTS, Overview, decide, read
from engines.v3_registry import evaluate
from normalizer import Block
from v3_data import fiscal, votes
from v3_replay import DAY, END, PLAN, PROOF, RAW, SAMPLES, sample


def test_audit() -> None:
    with (Path(__file__).parent / "fixtures/v3/audit.csv").open(encoding="utf8") as f:
        lines = list(csv.DictReader(f))
    assert len({(x["symbol"], x["field"]) for x in lines}) == 29
    for x in lines:
        r = sample(x["symbol"]).db.get(x["statement"], 2025)
        assert r[x["field"]] == int(x["vnd"])


@pytest.mark.parametrize("s", SAMPLES)
def test_repeat(s: str) -> None:
    decision, overview = votes(RAW(), s, DAY)
    assert not overview.errors and decision.shares
    for k in ENDPOINTS:
        p = f"{s}_{k}.json"
        assert RAW()[p] == RAW()["repeat/" + p]
    assert overview.reference["latest"]
    assert set(overview.reference) == {
        "latest",
        "issues90",
        "RoomConLai",
        "KhoiLuongNNMua",
        "KhoiLuongNNBan",
        "GiaTriNNMua",
        "GiaTriNNBan",
        "header_time",
    }


def test_cutoff_and_sources() -> None:
    assert votes(RAW(), "GMD", DAY)[0].sources == ("CafeF", "Vietstock")
    assert sample("GMD").decision.shares == 649337392
    assert votes(RAW(), "SSI", DAY)[0].status == "WITHIN_TOLERANCE_CHECK_DATE"
    assert sample("SSI").decision.shares == 3000500833
    assert votes(RAW(), "SSI", DAY, replace(PROOF, shares=123))[0].shares is None
    assert votes(RAW(), "REE", DAY)[1].reference["RoomConLai"] == 0
    with pytest.raises(Block):
        votes(RAW(), "REE", END)
    with pytest.raises(Block):
        votes(RAW(), "REE", DAY, PROOF)


@pytest.mark.parametrize(
    ("a", "b", "c", "ok"),
    [
        (1000, 1001, None, False),
        (10000, 10009, None, True),
        (10000, 10009, 10018, False),
        (1000, 2000, 2000, True),
        (1000, 1500, 3000, False),
    ],
)
def test_boundary(a: int, b: int, c: int | None, ok: bool) -> None:
    page = Overview("GMD", DAY, c, {}, ())
    assert (
        bool(
            decide(
                "GMD", DAY, {"VNDIRECT": ("GMD", DAY, a), "Vietstock": ("GMD", DAY, b)}, page
            ).shares
        )
        == ok
    )


@pytest.mark.parametrize("s", SAMPLES)
def test_news_never_controls_math(s: str) -> None:
    raw = RAW().copy()
    baseline = sample(s)
    for k in ENDPOINTS[1:]:
        raw[s + "_" + k + ".json"] = b"HTTP 503"
    d, info = votes(raw, s, DAY, PROOF if s == "SSI" else None)
    assert len(info.errors) == 3
    assert evaluate(replace(baseline, decision=d)) == evaluate(baseline)
    raw[s + "_LichSuKien.json"] = json.dumps(
        {"Success": True, "Data": [{"Time": "/Date(2100000000000)/", "type": 1, "Text": ["X"]}]}
    ).encode()
    assert votes(raw, s, DAY)[1].reference["latest"] is None


def test_unavailable() -> None:
    fetch = Mock(side_effect=TimeoutError)
    o = read("GMD", DAY, fetch)
    assert fetch.call_count == 4 and not o.shares and len(o.errors) == 4
    raw = RAW().copy()
    raw.pop("GMD_ChiSoTaiChinh.json")
    c = sample("GMD")
    result = evaluate(replace(c, decision=votes(raw, "GMD", DAY)[0]))
    assert result.per_share is None and result.values


def test_calendar() -> None:
    c = sample("CTD")
    assert fiscal(END, 6) == "Q1 FY2027" and fiscal(date(2026, 6, 30), 6) == "Q4 FY2026"
    for section in ("BS", "CF", "IS"):
        with pytest.raises(Block, match="PUBLICATION"):
            c.db.get(section, 2024, 3)
        with pytest.raises(Block, match="NON_CALENDAR"):
            c.db.get(section, 2025)
    assert evaluate(c).metrics["CFO"] == 892484692956
    c.db.get("CF", 2025, 2)["cfa18"] += 1e12
    with pytest.raises(Block, match="UNVERIFIED"):
        evaluate(c)


@pytest.mark.parametrize("s", SAMPLES)
def test_guard(s: str) -> None:
    c = sample(s)
    with pytest.raises(Block):
        evaluate(replace(c, plan=replace(PLAN, terminal=PLAN.ke)))
    with pytest.raises(Block):
        evaluate(replace(c, decision=replace(c.decision, day=END)))
    with pytest.raises(Block):
        evaluate(replace(c, end=date(2026, 12, 31)))
    assert evaluate(c).per_share


def test_poisoned_calendar_has_no_effect() -> None:
    raw = RAW().copy()
    item = json.loads(raw["GMD_LichSuKien.json"])
    item["Data"][0]["Time"] = "/Date(1798184702000)/"
    raw["GMD_LichSuKien.json"] = json.dumps(item).encode()
    d, overview = votes(raw, "GMD", DAY)
    assert overview.reference["latest"]["day"] == "2026-12-25"
    c = sample("GMD")
    assert evaluate(c) == evaluate(replace(c, decision=d))


def test_no_cafef_ratios() -> None:
    raw = RAW().copy()
    item = json.loads(raw["FPT_ChiSoTaiChinh.json"])
    for x in item["Data"]:
        if x["Code"] != "KlcpLuuHanh":
            x["Value"] = "999999999"
    raw["FPT_ChiSoTaiChinh.json"] = json.dumps(item).encode()
    assert votes(raw, "FPT", DAY) == votes(RAW(), "FPT", DAY)
