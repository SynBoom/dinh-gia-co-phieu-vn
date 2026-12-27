"""Offline adversarial cases and immutable regression fingerprints."""

import hashlib
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from hypothesis import given, settings
from hypothesis import strategies as st

from analyst import Mock, review
from normalizer import Block, D, Frozen, annual, count, num, pair, report
from valuation import cash_dcf, implied_cash, route, select_basis, value

ROOT = Path(__file__).resolve().parent
settings.register_profile("hose_v1", derandomize=True, deadline=None, max_examples=100)
settings.load_profile("hose_v1")


class BoundaryTests(unittest.TestCase):
    @given(st.integers(min_value=1, max_value=10**10), st.integers(-1500, 1500))
    def test_exact_share_boundary(self, scale: int, delta: int) -> None:
        shares = scale * 1000000
        other = shares + scale * delta
        if abs(delta) <= 1000:
            self.assertEqual(count(shares, other), shares)
        else:
            with self.assertRaisesRegex(Block, "MANUAL_SHARES"):
                count(shares, other)

    @given(st.integers(2, 1000000))
    def test_invalid_quotes(self, p: int) -> None:
        for bad in (p - 1, p + 1, 0, -p):
            with self.assertRaises(Block):
                pair(p, p, p, bad, p, p)
            with self.assertRaises(Block):
                pair(bad, p, p, p, p, p)
        with self.assertRaisesRegex(Block, "PRICE_MISMATCH"):
            pair(p, 1, p + 1, p + 1, 1, p + 1)

    @given(st.text(max_size=64))
    def test_untrusted_text(self, raw: str) -> None:
        with self.assertRaises(Block):
            num(raw, "bad numeric field")
        with self.assertRaisesRegex(Block, "SKIP"):
            route(raw + "#")

    @given(st.integers(max_value=0, min_value=-(10**18)))
    def test_nonpositive_capital(self, cap: int) -> None:
        with self.assertRaisesRegex(Block, "NO_ROOT"):
            implied_cash(cap, 100, 0.10, 0.02, 0.2, 0.15)
        with self.assertRaises(Block):
            count(cap, cap)

    @given(st.integers(0, 10000))
    def test_singular_terminal(self, bps: int) -> None:
        rate = bps / 10000
        with self.assertRaisesRegex(Block, "TERMINAL_LIMIT"):
            cash_dcf(100, 0.05, rate, rate, 0.3, 0.2)
        with self.assertRaisesRegex(Block, "DCF_DOMAIN"):
            cash_dcf(100, 0.05, 0.10, 0.02, 1, 0.2)

    @given(st.integers(-45, 50), st.integers(400, 2500), st.integers(1, 10**12))
    def test_reverse_identity(self, g: int, rate: int, cash: int) -> None:
        args = (rate / 10000, 0.02, 0.30, 0.16)
        target = cash_dcf(cash, g / 100, *args)
        self.assertAlmostEqual(implied_cash(target, cash, *args), g / 100, places=9)

    def test_bad_numeric_types(self) -> None:
        item: object
        for item in [float("nan"), float("inf"), float("-inf"), None, False, {}, []]:
            with self.assertRaises(Block):
                num(item, "invalid")

    def test_dropped_network(self) -> None:
        q = value(Frozen(), "HPG")
        before = json.dumps(q, sort_keys=True)
        events = json.loads((ROOT / "replay/events.json").read_bytes())
        for exc in (ConnectionResetError(), TimeoutError(), BrokenPipeError()):
            result = review(q, events, Mock([exc]))
            self.assertEqual((result["mode"], result["reason"]), ("quant_only", "OFFLINE"))
            self.assertEqual(result["quant"], q)
            self.assertEqual(json.dumps(q, sort_keys=True), before)
            self.assertEqual(result["network_requests"], 0)

    def test_annual_reconciliation(self) -> None:
        db = Frozen()
        view = SimpleNamespace(
            files=db.files, symbol="HPG", fy=2025, latest_quarter=(2026, 3), asof=D
        )
        self.assertEqual(select_basis(view, "TTM").basis, "TTM")
        fy = annual(view, "HPG", "CF", 2025)
        last = report(view, "HPG", "CF", 2025, 4)
        first = sum(report(view, "HPG", "CF", 2025, i)["cfa18"] for i in (1, 2, 3))
        for ref in (10000, -10000, 0):
            for gap in (-101, -100, -99, 0, 99, 100, 101):
                with patch.dict(fy, cfa18=ref), patch.dict(last, cfa18=ref + gap - first):
                    result = select_basis(view, "TTM")
                    self.assertEqual(result.basis, "TTM")
                    self.assertEqual(
                        any("cfa18" in x for x in result.period_warnings),
                        gap != 0 and abs(gap) * 100 >= abs(ref),
                    )
        rows = view.files["HPG_CF.json"]["data"]["quarters"]
        latest = report(view, "HPG", "CF", 2026, 3)
        rows.append(latest)
        self.assertEqual(select_basis(view, "TTM").basis, "FY")
        rows.pop()
        rows.remove(latest)
        fallback = select_basis(view, "TTM")
        self.assertEqual(fallback.basis, "FY")
        self.assertEqual(value(fallback, "HPG")["scenarios"], value(db, "HPG")["scenarios"])

    def test_v1_equivalence(self) -> None:
        db = Frozen()
        expected = json.loads((ROOT / "fixtures/v1_regression.json").read_bytes())
        from funnel import calculate
        from funnel import settings as assumptions
        from store import pack

        for sample in expected:
            s = sample["ticker"]
            view = SimpleNamespace(
                files=db.files, symbol=s, book=route(s), fy=2025, latest_quarter=(2026, 3), asof=D
            )
            selected = select_basis(view, sample["basis"])
            params = assumptions(selected, *sample["settings"])
            try:
                with patch("engines.financials.deposits", return_value=None):
                    historic = calculate(selected, params)
                payload = pack(historic)
                updated = calculate(selected, params)
                if selected.book == "FCFF":
                    delta = updated["metrics"]["bsa5"]
                    for new, old in zip(updated["scenarios"], historic["scenarios"], strict=True):
                        self.assertAlmostEqual(
                            new["per_share"] - old["per_share"], delta / updated["shares"], places=6
                        )
                else:
                    self.assertEqual(updated, historic)
            except Block as e:
                payload = str(e)
            self.assertEqual(hashlib.sha256(payload.encode()).hexdigest(), sample["sha256"], sample)
        self.assertEqual(len(expected), 36)
