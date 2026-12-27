from pathlib import Path
from unittest.mock import patch

import pytest

from funnel import calculate, settings
from recommendations import cost, cycle, suggest
from sources import FROZEN, Feed
from store import Store
from valuation import select_basis


@pytest.fixture
def feed(tmp_path: Path) -> Feed:
    return Feed(Store(tmp_path / "auto.sqlite3"), FROZEN)


@pytest.mark.parametrize(
    "s,b,k",
    [
        ("HPG", 0.724092, 9.7844),
        ("NKG", 0.919042, 10.6292),
        ("MWG", 0.988925, 10.932),
        ("PNJ", 1.247078, 12.0507),
        ("VCB", 0.787431, 10.0589),
        ("MBB", 0.867245, 10.4047),
        ("NLG", 1.01182, 11.0312),
        ("KDH", 0.884552, 10.4797),
        ("ACB", 0.622926, 9.5),
        ("TCB", 1.049443, 11.1943),
        ("GVR", 1.188624, 11.7974),
    ],
)
def test_beta(feed: Feed, s: str, b: float, k: float) -> None:
    d = feed.detail(s)
    r = suggest(feed, d)
    assert abs(r["beta"] - b) < 0.000001
    assert abs(r["ke"] - k) < 0.0001
    assert r["n"] == (91 if s == "HPG" else 93)
    if d.book == "BANK":
        assert r["roe"] == r["now"]
    if d.book == "REAL_ESTATE":
        assert r["roe"] == pytest.approx((r["mid"] + r["now"]) / 2)
    if s in ("HPG", "NKG"):
        assert r["raw_w"] < 8 == r["w"]
    if s == "NKG":
        assert r["raw_g"] < -2 == r["g"]
    if s == "MWG":
        assert r["m"] == pytest.approx(-1.4032, abs=0.0001)


@pytest.mark.parametrize("s", ["HPG", "NKG", "MWG", "PNJ"])
def test_cycle(feed: Feed, s: str) -> None:
    d = feed.detail(s)
    d.auto = suggest(feed, d)
    p = settings(d, 7, 11, 13, 0, 3)
    t = select_basis(d, "TTM")
    original = calculate(t, p)
    c = cycle(d, p)
    assert original == calculate(t, p)
    if s == "HPG":
        assert c is None
    else:
        assert c and c["observed"] < 0
        assert cycle(d, p | {"Δ biên": 1.0}) == c
        if s == "NKG":
            assert c["core"] / 1e9 == pytest.approx(154.177, abs=0.001)
            assert c["equity"] / 1e9 == pytest.approx(-5310.767 + 2460563413819 / 1e9, abs=0.001)


def test_missing(feed: Feed) -> None:
    with patch("recommendations.history", side_effect=TimeoutError()):
        r = suggest(feed, feed.detail("NLG"))
        assert r["missing_beta"] and r["roe"] > 5
    assert cost(0)["ke"] == 9.5
