import unittest
from datetime import date

from normalizer import Frozen
from valuation import RED, cash_dcf, implied_cash, stale, value


class Corrections(unittest.TestCase):
    def test_six_months(self):
        self.assertFalse(stale(date(2025, 12, 31), date(2026, 6, 30)))
        self.assertTrue(stale(date(2025, 12, 31), date(2026, 7, 1)))

    def test_direct_cash(self):

        self.assertAlmostEqual(cash_dcf(100, 0, 0.1, 0, 0, 0.15), 1000)

    def test_reverse_direct_cash(self):
        target = cash_dcf(77, 0.11, 0.12, 0.03, 0.3, 0.18)
        self.assertAlmostEqual(implied_cash(target, 77, 0.12, 0.03, 0.3, 0.18), 0.11)

    def test_snapshot(self):
        d = Frozen()
        for s in ("HPG", "MWG", "PNJ"):
            r = value(d, s)
            self.assertIn(RED, r["flags"])
            self.assertEqual(r["report_age_days"], 356)
            self.assertEqual(r["reverse_variable"], r["method"])
            for row in r["scenarios"]:
                prev = r["core_cash0"]
                for item in row["years"]:
                    self.assertAlmostEqual(item["cash"] / prev - 1, row["growth"])
                    prev = item["cash"]
                p = r["assumptions"]
                g = implied_cash(
                    row["equity"] - r["bridge"],
                    r["core_cash0"],
                    row["rate"],
                    row["terminal_growth"],
                    p["reinvest"],
                    p["stable_return"],
                )
                self.assertAlmostEqual(g, row["growth"])

    def test_actual_negative_not_used_as_cash(self):
        r = value(Frozen(), "HPG")
        self.assertLess(r["metrics"]["FCFF_FY"], 0)
        self.assertGreater(r["core_cash0"], 0)
