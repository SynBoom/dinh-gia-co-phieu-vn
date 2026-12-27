import copy
import socket
import unittest
from dataclasses import replace
from datetime import date
from typing import Any
from unittest.mock import patch

from normalizer import (
    Block,
    Frozen,
    annual,
    count,
    eligible,
    market,
    pair,
    quarters,
    raw,
    verify,
)
from valuation import CASES, dcf, implied, inputs, route, validate, value


class Gate(unittest.TestCase):
    db: Frozen

    @classmethod
    def setUpClass(cls):
        p = patch.object(socket.socket, "connect", side_effect=AssertionError("NETWORK"))
        p.start()
        cls.addClassCleanup(p.stop)
        cls.db = Frozen()

    def test_integrity(self):
        self.assertEqual(len(self.db.files), 48)
        with self.assertRaisesRegex(Block, "ZIP_HASH"):
            verify(b"changed")

    def test_manifest(self):
        self.assertEqual(self.db.checked, 47)
        self.assertEqual(self.db.responses, 44)

    def test_all_future_rows_excluded(self):
        for s in ("DGW", "MWG", "FRT", "PNJ", "VNM", "HPG"):
            r = eligible(self.db, s)
            self.assertEqual(r["reportDate"], "2026-09-30")
            self.assertNotIn("2026-12-31", str(r))

    def test_future_only(self):
        with self.assertRaisesRegex(Block, "NO_SHARES"):
            eligible(self.db, "HPG", date(2010, 1, 1))

    def test_vnm_before_ex(self):
        with self.assertRaisesRegex(Block, "PRICE_RANGE"):
            market(self.db, "VNM", "2025-05-13")

    def test_vnm_ex(self):
        self.assertEqual(raw(self.db, "VNM", "2025-05-14"), 56200)

    def test_vnm_after(self):
        self.assertEqual(raw(self.db, "VNM", "2025-05-15"), 56800)

    def test_old_market_no_lookahead(self):
        with self.assertRaisesRegex(Block, "NO_SHARES|AS_OF"):
            market(self.db, "MWG", "2026-12-21")

    def test_bad_high(self):
        with self.assertRaisesRegex(Block, "PRICE_RANGE"):
            pair(15, 10, 14, 15, 10, 16)

    def test_bad_cafe(self):
        with self.assertRaisesRegex(Block, "PRICE_RANGE"):
            pair(12, 10, 14, 12, 13, 15)

    def test_mismatch_inside(self):
        with self.assertRaisesRegex(Block, "PRICE_MISMATCH"):
            pair(12, 10, 14, 13, 10, 14)

    def test_dgw_share_lock(self):
        self.assertEqual(eligible(self.db, "DGW")["value"], 221161000)
        with self.assertRaisesRegex(Block, "MANUAL_SHARES"):
            value(self.db, "DGW")

    def test_threshold(self):
        self.assertEqual(count(100000, 100100), 100000)
        with self.assertRaises(Block):
            count(100000, 100101)

    def test_split(self):
        self.assertEqual(1000 / count(100, 100), 2 * 1000 / count(200, 200))
        with self.assertRaises(Block):
            count(200, 100)

    def test_dgw_9m(self):
        with self.assertRaisesRegex(Block, "346608372"):
            quarters(self.db, "DGW", 2026, 3, "cfa19")

    def test_dgw_full(self):
        with self.assertRaisesRegex(Block, "QUARTER_GAP"):
            quarters(self.db, "DGW", 2025, 4, "cfa18")

    def test_no_synthetic_annual(self):
        with self.assertRaisesRegex(Block, "ANNUAL_ONLY"):
            quarters(self.db, "HPG", 2025, 4, "cfa19")

    def test_no_future_annual(self):
        with self.assertRaises(Block):
            annual(self.db, "MWG", "CF", 2026)

    def test_missing(self):
        d = copy.deepcopy(self.db)
        d.files["MWG_CF.json"]["data"]["years"][-1]["cfa18"] = None
        with self.assertRaisesRegex(Block, "MISSING"):
            value(d, "MWG")

    def test_no_quarter_fallback(self):
        d = copy.deepcopy(self.db)
        d.files["MWG_CF.json"]["data"]["years"].pop()
        with self.assertRaisesRegex(Block, "ANNUAL"):
            value(d, "MWG")

    def test_publication_future(self):
        d = copy.deepcopy(self.db)
        d.files["MWG_IS.json"]["data"]["years"][-1]["publicDate"] = "2026-12-31"
        with self.assertRaises(Block):
            value(d, "MWG")

    def test_signs(self):
        a = inputs(self.db, "HPG")
        self.assertEqual(
            [a[k] for k in ("isa8", "cfa18", "cfa19")],
            [-3114855868974, 17365859056591, -25748320476719],
        )
        self.assertLess(a["FCFF_FY"], 0)
        self.assertEqual(inputs(self.db, "DGW")["cfa18"], -42388528779)

    def test_positive_annual_capex(self):
        d = copy.deepcopy(self.db)
        d.files["MWG_CF.json"]["data"]["years"][-1]["cfa19"] = 12
        with self.assertRaisesRegex(Block, "CAPEX"):
            inputs(d, "MWG")

    def test_terminal_bound(self):
        for v in (0.12, 0.14):
            with self.assertRaisesRegex(Block, "TERMINAL"):
                dcf(100, 0.05, 0.12, v, 0.2, 0.2)

    def test_ke_bound(self):
        with self.assertRaisesRegex(Block, "TERMINAL"):
            validate([replace(CASES[0], ke=0.02), *CASES[1:]])

    def test_wacc_order(self):
        with self.assertRaisesRegex(Block, "ORDER"):
            validate([replace(CASES[0], wacc=0.09), *CASES[1:]])

    def test_flat_perpetuity(self):
        self.assertAlmostEqual(dcf(100, 0, 0.10, 0, 0, 0.15), 1000)

    def test_return_on_reinvestment(self):
        self.assertAlmostEqual(dcf(100, 0.03, 0.1, 0.03, 0.2, 0.15), 100 * 0.8 * 1.03 / 0.07)

    def test_reverse_outside(self):
        with self.assertRaisesRegex(Block, "NO_ROOT"):
            implied(1e20, 100, 0.1, 0.025, 0.35, 0.15)

    def test_invalid(self):
        n: Any
        for n in (None, float("nan"), float("inf"), True):
            with self.assertRaises(Block):
                dcf(n, 0.07, 0.1, 0.02, 0.2, 0.15)

    def test_reverse_round_trip(self):
        for g in [-0.35, 0, 0.09, 0.42]:
            v = dcf(100, g, 0.12, 0.03, 0.35, 0.15)
            self.assertAlmostEqual(implied(v, 100, 0.12, 0.03, 0.35, 0.15), g, places=8)

    def test_router(self):
        for s in ["VCB", "VHM", "XXZ"]:
            with self.assertRaisesRegex(Block, "SKIP"):
                value(self.db, s)
        self.assertEqual(route("VNM"), "FCFF")
        self.assertEqual(route("FRT"), "FCFE")

    def test_samples(self):
        for s, price, n in [
            ("HPG", 19250, 8442964520),
            ("MWG", 68000, 1475694086),
            ("PNJ", 13700, 511721959),
        ]:
            r = value(self.db, s)
            self.assertEqual(r["market_cap"], price * n)
            v = [x["per_share"] for x in r["scenarios"]]
            self.assertTrue(0 < v[0] < v[1] < v[2])
            self.assertLess(abs(r["reverse_error_vnd"]), 1)

    def test_retail(self):
        x = value(self.db, "MWG")
        self.assertAlmostEqual(x["metrics"]["PE"], 68000 * 1475694086 / 7033730770169)
        self.assertAlmostEqual(
            x["metrics"]["inventory_turns"],
            124926268219546 / ((22244676326705 + 27266851974258) / 2),
            places=8,
        )
        self.assertEqual(x["bridge"], 0)

    def test_firm(self):
        x = value(self.db, "HPG")
        self.assertEqual(
            x["bridge"],
            8300890304205 + 19484412761405 - 64694957245143 - 27479194057074 - 2039012776403,
        )
        self.assertGreater(x["metrics"]["ROIC"], 0)

    def test_fy_fcfe(self):
        m = inputs(self.db, "MWG")
        self.assertEqual(
            m["FCFE_FY"], 6096140690215 - 888461890189 + 98550109184689 - 95872137944800
        )

    def test_sector_rates(self):
        for s in ["HPG", "MWG"]:
            x = value(self.db, s)
            self.assertEqual(
                x["scenarios"][1]["rate"], CASES[1].wacc if s == "HPG" else CASES[1].ke
            )
            self.assertEqual(len(x["scenarios"]), 3)

    def test_full_replay(self):
        for s in ("DGW", "MWG", "FRT", "PNJ", "VNM", "HPG"):
            for row in self.db.files[s + "_price.json"]["data"][:20]:
                self.assertEqual(raw(self.db, s, row["date"]), round(row["close"] * 1000))

    def test_invalid_market_stops_full_pipeline(self):
        d = copy.deepcopy(self.db)
        d.files["HPG_price.json"]["data"][0]["close"] = 17
        with self.assertRaisesRegex(Block, "PRICE_RANGE"):
            value(d, "HPG")

    def test_mismatch_stops_full_pipeline(self):
        d = copy.deepcopy(self.db)
        d.files["MWG_cafe.json"]["Data"]["Data"][0]["GiaDongCua"] = 67.9
        with self.assertRaisesRegex(Block, "PRICE_MISMATCH"):
            value(d, "MWG")

    def test_duplicate_year(self):
        d = copy.deepcopy(self.db)
        a = d.files["PNJ_IS.json"]["data"]["years"]
        a.append(a[-1])
        with self.assertRaisesRegex(Block, "ANNUAL"):
            value(d, "PNJ")

    def test_no_weighted_average(self):
        d = copy.deepcopy(self.db)
        for r in d.files["HPG_shares.json"]["data"]:
            r["ratioCode"] = "WEIGHTED_AVG_VOLUME"
        with self.assertRaisesRegex(Block, "SHARE_TYPE"):
            value(d, "HPG")

    def test_future_quote(self):
        with self.assertRaisesRegex(Block, "AS_OF"):
            raw(self.db, "MWG", "2026-12-31")

    def test_fy_unaffected_by_quarter(self):
        d = copy.deepcopy(self.db)
        d.files["HPG_CF.json"]["data"]["quarters"][-4]["cfa18"] = 999
        self.assertEqual(value(d, "HPG"), value(self.db, "HPG"))

    def test_no_terminal_breach_in_full_run(self):
        with self.assertRaisesRegex(Block, "TERMINAL"):
            value(self.db, "HPG", [CASES[0], replace(CASES[1], terminal_growth=0.11), CASES[2]])

    def test_firm_fcff_and_oe(self):
        a = inputs(self.db, "HPG")
        self.assertAlmostEqual(a["FCFF_FY"] / 1e9, -6075.1286385936)
        self.assertEqual(a["owner_earnings_proxy"], 8895175796435)

    def test_book_checks(self):
        a = value(self.db, "PNJ")["metrics"]
        self.assertAlmostEqual(a["CFO_NI"], 18890403841 / 2828497462890)
        self.assertAlmostEqual(a["PS"], 13700 * 511721959 / 34976042929392)
        self.assertAlmostEqual(
            a["EV_EBITDA"], (13700 * 511721959 + 4223385635653 - 522025257031) / 3622041940045
        )

    def test_two_for_one_split(self):
        d = copy.deepcopy(self.db)
        for r in d.files["MWG_shares.json"]["data"]:
            if r["reportDate"] == "2026-09-30":
                r["value"] *= 2
        d.files["MWG_vs.html"] = d.files["MWG_vs.html"].replace("1,475,694,086", "2,951,388,172")
        x = d.files["MWG_price.json"]["data"][0]
        for k in ["low", "high", "close", "average"]:
            x[k] /= 2
        x["nmVolume"] *= 2
        y = d.files["MWG_cafe.json"]["Data"]["Data"][0]
        for k in ["GiaDongCua", "GiaThapNhat", "GiaCaoNhat"]:
            y[k] /= 2
        old, new = value(self.db, "MWG"), value(d, "MWG")
        self.assertEqual(old["market_cap"], new["market_cap"])
        self.assertEqual(old["scenarios"][1]["per_share"], 2 * new["scenarios"][1]["per_share"])
        self.assertEqual(old["implied_growth"], new["implied_growth"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
