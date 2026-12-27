from dataclasses import replace
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from engines.bank_ri import bank
from engines.v3_registry import evaluate
from market_v3 import MarketFeed, overview_data
from normalizer import Block, pair, raw
from sector_rates import propose
from sources import FROZEN
from store import Store
from ui.market import resolve
from v2_replay import frozen
from v3_replay import sample


@pytest.mark.parametrize("roe", [-0.1, 0, 0.01, 0.03])
def test_bank_guard(roe: float) -> None:
    with pytest.raises(Block, match="GROWTH_DOMAIN"):
        bank(frozen("VCB"), 0.12, 0.03, target_roe=roe)


def test_broker_sign() -> None:
    case = sample("SSI")
    before = evaluate(case)
    case.db.get("IS", 2025)["iss124"] = 10**15
    result = evaluate(case)
    assert (
        result.values == before.values
        and result.metrics["iss124"] > 0
        and "FVTPL_SIGN" in result.warnings
    )


@pytest.mark.parametrize("s", ["ACV", "MCH", "VEA"])
@pytest.mark.parametrize("reverse", [True, False])
def test_scale(s: str, reverse: bool) -> None:
    a, b = (33300, 33.3) if reverse else (33.3, 33300)
    day = date(2026, 12, 25)
    x = dict(
        date=str(day),
        floor="UPCOM",
        code=s,
        close=a,
        low=a * 0.9,
        high=a * 1.1,
        nmVolume=10,
        nmValue=333000,
        average=a,
    )
    y = dict(Ngay="25/12/2026", Symbol=s, GiaDongCua=b, GiaThapNhat=b * 0.9, GiaCaoNhat=b * 1.1)
    db = SimpleNamespace(
        asof=day,
        info={"floor": "UPCOM"},
        files={s + "_price.json": {"data": [x]}, s + "_cafe.json": {"Data": {"Data": [y]}}},
    )
    assert raw(db, s, str(day)) == 33300
    x["nmValue"] = 1
    with pytest.raises(Block, match="PRICE_SCALE"):
        raw(db, s, str(day))
    with pytest.raises(Block, match="PRICE_MISMATCH"):
        pair(33.3, 32, 34, 33301, 32000, 34000)
    with pytest.raises(Block, match="PRICE_RANGE"):
        pair(33.3, 32, 34, 33300, 33400, 34000)


@pytest.mark.parametrize("symbol", "SSI SHS BVH REE GMD PVS ACV FPT CTD".split())
def test_suggestions(symbol: str, tmp_path: Path) -> None:
    store = Store(tmp_path / "test.db")
    f = MarketFeed(store, FROZEN)
    f.limit = date(2026, 12, 26)
    db = f.detail(symbol)
    db.cafe = overview_data(f, symbol)
    resolve(db, store)
    a = propose(f, db)
    assert "Beta 2 năm" in a["ke"][1] and a["ke"][0] >= 9.5
    assert 2.5 <= a["t"][0] <= 3
    if db.book in ("BROKER", "INSURER"):
        assert not {"w", "m", "g", "tax"}.intersection(a)
    else:
        assert a["w"][0] >= 8 and "Kd" in a["w"][1]
    if db.book in ("INSURER", "INFRA"):
        assert "VNDIRECT" in a["payout"][1]
        if symbol == "ACV":
            assert 0 < a["payout"][0] < 0.005 and round(a["payout"][0], 2) == 0
    if db.book in ("BUILD", "TECH"):
        assert "50%" in a["m"][1]
        assert a["g"][0] <= 8 if symbol == "CTD" else 3 <= a["g"][0] <= 15
        case = sample(symbol)
        changed = evaluate(replace(case, plan=replace(case.plan, margin_delta=0.01)))
        assert changed.values["FCFF"] > evaluate(case).values["FCFF"]
    if db.book == "INFRA":
        assert -2 <= a["g"][0] <= 10 and "m" not in a
