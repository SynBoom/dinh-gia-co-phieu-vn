from dataclasses import replace
from datetime import date
from functools import lru_cache
from itertools import combinations
from math import isclose

import pytest
import sympy as sp
from hypothesis import given, settings
from hypothesis import strategies as st

from cafef_v3 import Decision
from coverage_sample import sample_data
from device_cookie import issue, valid
from engines.bank_ri import bank
from engines.dcf import cash_dcf
from engines.midcycle import normalized
from engines.models import YEARS
from engines.realestate_rnav import property_value
from engines.retail_fcfe import dividend_value
from engines.v3_common import Case, Plan
from engines.v3_registry import evaluate
from normalizer import Block, Frozen
from share_sources import NAMES, consensus
from v2_replay import frozen
from v3_data import Reports
from v3_replay import sample
from valuation import CASES, value


def test_clean_surplus_identity() -> None:
    b, r, k, g = sp.symbols("B ROE Ke g", positive=True)
    dividend = b * r * (1 - g / r)
    ri = b + (r - k) * b / (k - g)
    assert sp.cancel(ri - dividend / (k - g)) == 0
    n = 5
    residual = b + sum((r - k) * b * (1 + g) ** i / (1 + k) ** (i + 1) for i in range(n))
    residual += (r - k) * b * (1 + g) ** n / ((k - g) * (1 + k) ** n)
    dividends = sum(dividend * (1 + g) ** i / (1 + k) ** (i + 1) for i in range(n))
    dividends += dividend * (1 + g) ** n / ((k - g) * (1 + k) ** n)
    assert sp.cancel(residual - dividends) == 0
    assert sp.cancel(residual - b * (r - g) / (k - g)) == 0


def test_growth_derivative() -> None:
    x, c, d, t, spread, retained, excess = sp.symbols(
        "one_plus_g cash discount terminal_plus_one spread retained excess", positive=True
    )
    terminal_factor = t * excess / (retained * spread)
    value = (
        sum(c * x**i / d**i for i in range(1, YEARS + 1))
        + c * x**YEARS * terminal_factor / d**YEARS
    )
    derivative = sp.diff(value, x)
    assert derivative.is_positive is True
    assert (
        sp.simplify(
            derivative
            - sum(i * c * x ** (i - 1) / d**i for i in range(1, YEARS + 1))
            - YEARS * c * x ** (YEARS - 1) * terminal_factor / d**YEARS
        )
        == 0
    )


def test_real_airline_no_positive_extrapolation() -> None:
    from engines.v3_common import Plan

    data = sample_data("VJC")
    day = date.fromisoformat(data["observed"])
    r = Reports("VJC", day, {k: data[k]["data"] for k in ("IS", "BS", "CF")}, 12, "INFRA")
    d = Decision("VJC", day, 769092961, ("Vietcap", "Vietstock"), "MATCH")
    with pytest.raises(Block, match="FCFF chuẩn hóa"):
        evaluate(Case(r, date(2026, 9, 30), d, Plan(0.12, 0.02, 0.10, 0.05, 0.20)))


@lru_cache
def coverage_case(s: str) -> Case:
    data = sample_data(s)
    day = date.fromisoformat(data["observed"])
    reports = Reports(
        s,
        day,
        {k: data[k]["data"] for k in ("IS", "BS", "CF")},
        12,
        "HOLDING" if s == "VIC" else "FCFF",
    )
    shares = int(data["vc"]["data"]["numberOfSharesMktCap"])
    return Case(
        reports,
        date(2026, 9, 30),
        Decision(s, day, shares, ("Vietcap", "Vietstock"), "MATCH"),
        Plan(0.12, 0.02),
    )


V1 = lru_cache(maxsize=1)(Frozen)
V2 = lru_cache(maxsize=2)(frozen)
V3 = lru_cache(maxsize=5)(sample)


@settings(max_examples=500, deadline=None, derandomize=True)
@given(
    rate=st.integers(500, 4000),
    term=st.integers(0, 350),
    growth=st.integers(-9900, 9000),
    adjust=st.integers(-100000, 100000),
    cash=st.integers(1, 10**15),
)
def test_all_engines(rate: int, term: int, growth: int, adjust: int, cash: int) -> None:
    k, t, g = rate / 10000, term / 10000, growth / 10000
    with pytest.raises(Block):
        cash_dcf(cash, g, k, k, 0.2, 0.6)
    assert cash_dcf(cash, g, k, t, 0.2, 0.6) < cash_dcf(cash, g + 0.0001, k, t, 0.2, 0.6)
    ratio = (1 + g) / (1 + k)
    independent = cash * (
        sum(ratio**i for i in range(1, YEARS + 1))
        + ratio**YEARS * (1 + t) * (1 - t / 0.6) / (0.8 * (k - t))
    )
    assert isclose(cash_dcf(cash, g, k, t, 0.2, 0.6), independent)
    scenarios = [replace(c, wacc=k, ke=k + 0.01, growth=g, terminal_growth=t) for c in CASES]
    for s, rate_used in (("HPG", k), ("MWG", k + 0.01)):
        q = value(V1(), s, scenarios)
        m = q["metrics"]
        expected = m["bsa2"] + m["bsa5"] - m["debt"] - m["NCI"] if s == "HPG" else 0
        assert q["bridge"] == expected
        row = q["scenarios"][1]
        assert row["rate"] == rate_used and row["equity"] == row["pv"] + expected
    assert dividend_value(cash, 100, 0.5, k, t) == pytest.approx(
        cash * 0.5 * (1 + t) / (k - t) / 100
    )
    b = bank(V2("VCB"), k, t, target_roe=0.15)
    assert isclose(b.ri, b.ddm) and isclose(b.ri, b.parent_book * b.pb)
    p = property_value(V2("NLG"), k, t, adjust, target_roe=0.15)
    assert p.equity == p.base + adjust * 1e9
    plan = Plan(k, t, k, g, 0.2, float(cash), sotp_billion=adjust)
    floor_plan = replace(plan, pb_history=(1.3, 1.8, 2.6, 3.9, 5.1))
    h = evaluate(replace(coverage_case("VIC"), plan=floor_plan))
    base = evaluate(replace(coverage_case("VIC"), plan=replace(floor_plan, sotp_billion=0)))
    assert h.values["PB"] == base.values["SOTP"]
    assert h.metrics["PB"] >= 2.6
    if adjust > 0:
        assert h.values["SOTP"] > base.values["SOTP"]
    assert h.values["SOTP"] == h.values["PB"] + adjust * 1e9
    assert h.metrics["parent"] == coverage_case("VIC").parent()
    for s in ("SSI", "BVH", "REE", "FPT", "CTD"):
        case = replace(V3(s), plan=plan)
        r = evaluate(case)
        if s == "SSI":
            assert isclose(r.values["RI"], case.parent() * (r.metrics["ROE_5Y"] - t) / (k - t))
        elif s == "BVH":
            assert isclose(r.values["DDM"], cash / (k - t))
        else:
            assert r.metrics["bridge"] == case.bs("bsa2") - case.bs("bsa56") - case.bs(
                "bsa71"
            ) - case.bs("bsa210")
            assert r.values["FCFF"] > r.metrics["bridge"] or isclose(
                r.values["FCFF"], r.metrics["bridge"]
            )
    v = coverage_case("VHC")
    z = normalized(v.db, v.end, v.end.year - 1, cash, g, k, t, 0.2, True)
    assert z and z["maintenance"] == 1.1 * z["da"] and z["per_share"] == z["equity"] / cash


@pytest.mark.parametrize(("a", "b"), list(combinations(NAMES, 2)))
def test_each_pair(a: str, b: str) -> None:
    day = date.today()
    for d, ok in [(999, True), (1000, False), (1001, False)]:
        decision, _ = consensus("MBB", day, {a: 1000000, b: 1000000 + d}, [])
        assert (decision.shares is not None) == ok


def test_event_and_conflict() -> None:
    day = date.today()
    quotes = dict(zip(NAMES, [1000, 1000, 1000, 1200, 1200], strict=True))
    assert consensus("MBB", day, quotes, [])[0].shares == 1000
    d, notice = consensus("MBB", day, quotes, ["Cổ tức bằng Cổ phiếu, tỷ lệ 10:2"])
    assert d.shares == 1200 and "90 ngày" in notice
    assert consensus("MBB", day, dict(zip(NAMES, range(10, 15), strict=True)), [])[0].shares is None


def test_rotation(monkeypatch: pytest.MonkeyPatch) -> None:
    import secrets

    version = secrets.token_bytes(32)
    token = issue(version)
    assert valid(token, version)
    assert not valid(token, secrets.token_bytes(32))
    assert not valid(token[:-1] + ("a" if token[-1] != "a" else "b"), version)
    monkeypatch.setattr("device_cookie.time.time", lambda: 9999999999)
    assert not valid(token, version)


def test_real_five_sources() -> None:
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from unittest.mock import patch

    from coverage_sample import Replay, clock
    from market_v3 import overview_data
    from share_sources import profiles
    from sources import ONLINE
    from store import Store
    from ui.market import resolve

    with TemporaryDirectory() as d, patch("market_v3.now", clock):
        store = Store(Path(d) / "test.db")
        feed = Replay(store, ONLINE)
        db = feed.detail("MBB")
        db.cafe = overview_data(feed, "MBB")
        db.profiles = profiles("MBB", db.cafe.observed, feed.loader)
        resolve(db, store)
        assert db.resolved == 10268630600
        assert set(db.decision.sources) == {"Vietstock", "Vietcap", "Simplize"}
        assert "90 ngày" in db.issue_notice


def test_invalid_profiles() -> None:
    from share_sources import profiles

    def unavailable(url: str) -> bytes:
        if "vietcap" in url:
            return b'{"data":{"ticker":"MSN","numberOfSharesMktCap":10000}}'
        raise TimeoutError

    assert not profiles("VIC", date.today(), unavailable)


def test_rate_floor_for_zero_earnings() -> None:
    with pytest.raises(Block):
        bank(V2("VCB"), 0.12, 0.03, target_roe=0.03)
    with pytest.raises(Block):
        cash_dcf(0, 0.05, 0.12, 0.03, 0.4, 0.1)
