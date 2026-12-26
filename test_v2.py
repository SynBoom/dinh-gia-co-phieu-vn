"""Offline P2 acceptance. Inputs are authentic, rates and confirmations are test data."""

import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

from engines.bank_ri import bank
from engines.realestate_rnav import property_value
from engines.v2_common import VCB_REVISED, Confirmation, Shares
from normalizer import Block
from v2_replay import ROOT, frozen, vcb_version, verify


class GateTwo(unittest.TestCase):
    def test_freeze(self) -> None:
        verify()
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "inputs"
            copytree(ROOT, root)
            (root / "NLGCF.json").write_bytes(b"{}")
            with self.assertRaisesRegex(Block, "CHECKSUM"):
                verify(root)

    def test_history(self) -> None:
        old = vcb_version(date(2026, 10, 30))
        new = vcb_version(date(2026, 11, 2))
        self.assertEqual(old.income, 35177663000000)
        self.assertEqual(new.income, 35211411000000)
        self.assertEqual(new.version, VCB_REVISED)
        self.assertEqual(new.closing.parent - old.closing.parent, 29024000000)
        with self.assertRaises(Block):
            vcb_version(date(2026, 3, 1))
        v = frozen("VCB")
        with self.assertRaises(Block):
            bank(replace(v, day=date(2026, 9, 30)), 0.12, 0.02)
        with self.assertRaises(Block):
            bank(replace(v, annual=replace(new, published=date(2026, 3, 29))), 0.12, 0.02)

    def test_mixed_ttm_even_when_totals_match(self) -> None:
        v = frozen("VCB")
        self.assertEqual(sum(q.income for q in v.quarters[:4]), v.annual.income)
        r = bank(v, 0.12, 0.02, ttm=True)
        self.assertEqual(r.basis, "FY2025")
        self.assertIn("VERSION", r.warning)
        self.assertEqual(r.ri, bank(v, 0.12, 0.02).ri)

    def test_verified_ttm(self) -> None:
        v = frozen("MBB")
        qs = tuple(replace(q, version=v.annual.version) for q in v.quarters)
        r = bank(replace(v, quarters=qs), 0.12, 0.02, ttm=True)
        self.assertEqual(r.basis, "TTM Q3/2026")
        self.assertAlmostEqual(
            r.roe,
            sum(q.income for q in qs[-4:]) / ((qs[-1].closing.parent + qs[-5].closing.parent) / 2),
        )
        self.assertIsNone(r.ri_per_share)
        bad = replace(qs[-1], version="other")
        future = replace(qs[-1], published=date(2027, 1, 1))
        gap = replace(qs[0], income=qs[0].income + v.annual.income * 0.01)
        for rows in (
            qs[:-1] + (bad,),
            qs[:-1] + (future,),
            qs[:4] + qs[5:],
            qs + (qs[-1],),
            (gap,) + qs[1:],
            qs[:-1],
            (),
        ):
            with self.subTest(n=len(rows)):
                self.assertEqual(
                    bank(replace(v, quarters=rows), 0.12, 0.02, ttm=True).basis, "FY2025"
                )

    def test_share_limit(self) -> None:
        for n in (999, 1001):
            self.assertEqual(
                Shares(1000, n, date(2026, 9, 30)).resolve("KDH", date(2026, 12, 22), None), 1000
            )
        for invalid in (0, -1, 1.5, float("nan")):
            with self.assertRaises(Block):
                Shares(invalid, 1000, date(2026, 9, 30)).resolve("KDH", date(2026, 12, 22), None)

    def test_confirmations(self) -> None:
        for symbol in ("MBB", "KDH"):
            v = frozen(symbol)
            proof = Confirmation(symbol, v.day, 123456789, "TEST ONLY - confirmed outstanding")
            for wrong in (
                replace(proof, day=date(2025, 1, 1)),
                replace(proof, symbol="NLG"),
                replace(proof, source=""),
                replace(proof, number=0),
            ):
                with self.assertRaises(Block):
                    v.shares.resolve(symbol, v.day, wrong)
            if symbol == "MBB":
                self.assertIsNone(bank(v, 0.12, 0.02).bvps)
                self.assertIsNone(bank(v, 0.12, 0.02).ddm_per_share)
                self.assertIsNone(bank(v, 0.12, 0.02).pb_per_share)
                self.assertIsNotNone(bank(v, 0.12, 0.02, confirmation=proof).ri_per_share)
            else:
                self.assertIsNone(property_value(v, 0.12, 0.02, 10).per_share)
                self.assertIsNotNone(
                    property_value(v, 0.12, 0.02, 10, confirmation=proof).per_share
                )

    def test_domains(self) -> None:
        v = frozen("VCB")
        n = frozen("NLG")
        for ke, g in (
            (0.1, 0.1),
            (0.1, 0.11),
            (0, 0),
            (0.12, 0.11),
            (float("nan"), 0),
            (0.12, float("inf")),
        ):
            with self.assertRaises(Block):
                property_value(n, ke, g)
        for delta in (float("nan"), float("inf"), True):
            with self.assertRaises(Block):
                property_value(n, 0.12, 0.02, delta)
        with self.assertRaises(Block):
            bank(v, 0.1, 0.1)
        with self.assertRaises(Block):
            bank(n, 0.12, 0.02)
        with self.assertRaises(Block):
            property_value(v, 0.12, 0.02)
        with self.assertRaises(Block):
            bank(
                replace(
                    v,
                    annual=replace(
                        v.annual, closing=replace(v.annual.closing, nci=v.annual.closing.total)
                    ),
                ),
                0.12,
                0.02,
            )

    def test_relabelled_data(self) -> None:
        v = frozen("VCB")
        old = vcb_version(date(2026, 10, 29))
        forged = replace(v.annual, version=old.version, published=old.published)
        with self.assertRaises(Block):
            bank(replace(v, day=date(2026, 10, 29), annual=forged), 0.12, 0.02)
        qs = tuple(replace(q, version=v.annual.version) for q in v.quarters)
        self.assertIn("VERSION_DATE", bank(replace(v, quarters=qs), 0.12, 0.02, ttm=True).warning)

    def test_unusable_inputs(self) -> None:
        n = frozen("NLG")
        with self.assertRaises(Block):
            property_value(replace(n, metrics=None), 0.12, 0.02)
        bad = replace(n.annual.closing, total=0, nci=-100)
        with self.assertRaises(Block):
            property_value(replace(n, annual=replace(n.annual, closing=bad)), 0.12, 0.02)
        with self.assertRaises(Block):
            property_value(
                replace(n, shares=replace(n.shares, reported=date(2026, 12, 31))), 0.12, 0.02
            )
        with self.assertRaises(Block):
            vcb_version(date(2026, 3, 27))

    def test_frozen_outputs(self) -> None:
        for sym, expected in [("VCB", 330987653754287), ("MBB", 266433900616514)]:
            r = bank(frozen(sym), 0.12, 0.02, ttm=True)
            self.assertAlmostEqual(r.ri, expected, delta=1)
            self.assertIn("6 tháng", r.warning)
        for sym, expected in [("KDH", 7078528964233), ("NLG", 5419178733619)]:
            x = property_value(frozen(sym), 0.12, 0.02)
            self.assertAlmostEqual(x.equity, expected, delta=1)
            self.assertIn("6 tháng", x.warning)
