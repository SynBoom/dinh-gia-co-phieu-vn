import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from engines.bank_ri import bank
from engines.realestate_rnav import property_value
from engines.v2_common import Confirmation
from funnel import calculate, settings
from sources import FROZEN, Feed
from store import Store
from v2_data import latest_view, snapshot
from valuation import select_basis


class Latest(unittest.TestCase):
    def setUp(self) -> None:
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name) / "hose.sqlite3"
        self.store = Store(self.path)
        self.feed = Feed(self.store, FROZEN)

    def periods(self, s: str) -> Any:
        db = self.feed.detail(s)
        v, _, metrics = snapshot(db)
        return latest_view(db, v), v, metrics

    def test_banks(self) -> None:
        for s, profit, book in [
            ("TCB", 28639634, 187086971),
            ("ACB", 16096388, 104013132),
            ("VCB", 41694942, 224516229),
        ]:
            (v, m), fy, _ = self.periods(s)
            b = bank(v, 0.12, 0.02, ttm=True)
            self.assertEqual(b.basis, "TTM Q3/2026")
            self.assertEqual(v.trailing.income, profit * 10**6)
            self.assertAlmostEqual(b.roe, m["ROE"])
            self.assertNotEqual(b.parent_book, bank(fy, 0.12, 0.02).parent_book)
            if s == "VCB":
                self.assertIn("hồi tố", b.warning)
            else:
                self.assertEqual(b.parent_book, book * 10**6)

    def test_housing(self) -> None:
        for s in ("KDH", "NLG"):
            (v, m), fy, _ = self.periods(s)
            t = property_value(v, 0.12, 0.02, 10, ttm=True)
            self.assertEqual(t.basis, "TTM Q3/2026")
            self.assertEqual(t.cfo, m["cfo"])
            self.assertNotEqual(t.cfo, property_value(fy, 0.12, 0.02).cfo)
            self.assertEqual(t.adjustment, 1e10)
            self.assertEqual(t.per_share is None, s == "KDH")

    def test_gvr(self) -> None:
        db = select_basis(self.feed.detail("GVR"), "TTM")
        self.assertEqual(db.basis, "TTM")
        self.assertIn("isa3", " ".join(db.period_warnings))
        q = calculate(db, settings(db, 7, 11, 13, 0, 3))
        self.assertAlmostEqual(q["metrics"]["EBIT"] / 1e9, 5615.764465995, places=5)

    def test_reuse(self) -> None:
        for s in ("TCB", "MBB", "KDH"):
            _, v, _ = self.periods(s)
            proof = Confirmation(s, v.day, int(v.shares.vietstock), "Vietstock")
            self.store.confirm(FROZEN, v, proof)
            later = replace(v, day=v.day + timedelta(days=1))
            db = Store(self.path)
            self.assertEqual(
                db.recall(FROZEN, later), replace(proof, day=later.day, confirmed_on=str(v.day))
            )
            self.assertIsNone(db.recall("online", later))
            self.assertIsNone(db.recall(FROZEN, replace(v, day=v.day - timedelta(days=1))))
            self.assertIsNone(
                db.recall(
                    FROZEN, replace(v, shares=replace(v.shares, vietstock=v.shares.vietstock + 100))
                )
            )

    def test_news_window(self) -> None:
        from datetime import date
        from types import SimpleNamespace
        from unittest.mock import Mock

        from news import headlines

        def li(d: str, k: str, t: str) -> str:
            return f'<li><span class="timeTitle">{d}</span><a href="/{k}">TCB {t}</a></li>'

        feed = Mock(demo=False, stale=[])
        feed.source.return_value = (
            li("22/12/2026", "a", "Kế hoạch 10%")
            + li("20/12/2026", "b", "kế hoạch 10%")
            + li("23/12/2026", "c", "Tương lai")
        )
        feed.news_page.return_value = (
            li("23/09/2026", "d", "Doanh thu 11 tỷ")
            + li("22/09/2026", "z", "Cũ")
            + li("12/12/2026", "a", "Tin lặp")
        )
        db = SimpleNamespace(
            symbol="TCB", fy=2025, book="BANK", asof=date(2026, 12, 22), latest_quarter=(2026, 2)
        )
        self.assertEqual(
            [r["published"] for r in headlines(feed, db)], ["2026-12-22", "2026-09-23"]
        )
        db.latest_quarter = (2026, 3)
        self.assertEqual(len(headlines(feed, db)), 1)

    def test_news_contract(self) -> None:
        import copy
        import json
        from unittest.mock import patch

        import analyst
        from v2_data import flags

        (v, m), _, _ = self.periods("ACB")
        q = dict(
            symbol="ACB",
            method="BANK",
            icb=v.icb,
            report_end="2026-09-30",
            as_of=str(v.day),
            metrics=m,
            flags=flags(m),
        )
        saved = copy.deepcopy(q)
        ev = dict(
            id="NEWS_TEST",
            symbol="ACB",
            published="2026-11-01",
            summary="ACB ước tính lợi nhuận 1.234 tỷ đồng, tăng 12%",
            url="https://cafef.vn/a",
            kind="NOTICE_BANK",
        )
        response = dict(
            symbol="ACB",
            ref="NEWS_TEST",
            code=q["flags"][0],
            test="HOLD",
            figure="N1",
            category="Ước tính",
        )
        with patch("analyst.external", return_value=json.dumps(response)):
            result = analyst.cascade(q, [ev], {"Gemini": "dummy"})
            self.assertEqual(result["critique"]["figure"]["value"], "1.234 tỷ đồng")
            self.assertEqual(result["critique"]["figure"]["url"], ev["url"])
        for fake in ("N3", "999 tỷ"):
            with patch("analyst.external", return_value=json.dumps(dict(response, figure=fake))):
                self.assertEqual(
                    analyst.cascade(q, [ev], {"Gemini": "dummy"})["mode"], "quant_only"
                )
        self.assertEqual(q, saved)

    def test_old_database(self) -> None:
        import sqlite3

        path = self.path.with_name("legacy.sqlite3")
        c = sqlite3.connect(path)
        c.execute(
            "CREATE TABLE snapshots(id INTEGER PRIMARY KEY,t TEXT,symbol TEXT,mode TEXT,inputs TEXT,detail TEXT,news TEXT,provenance TEXT)"
        )
        c.execute(
            """INSERT INTO snapshots VALUES(1,'2025','HPG',?,'{}','{"basis":"FY"}','{}','{}')""",
            (FROZEN,),
        )
        c.commit()
        c.close()
        store = Store(path)
        self.assertEqual(store.history("HPG", FROZEN)[0]["detail"], {"basis": "FY"})
        _, v, _ = self.periods("TCB")
        store.confirm(FROZEN, v, Confirmation(v.symbol, v.day, 123, "HOSE"))
        store.forget(FROZEN, "TCB")
        self.assertIsNone(Store(path).recall(FROZEN, v))

    def test_bank_without_cashflow_feed(self) -> None:
        db = self.feed.detail("TCB")
        self.assertNotIn("TCB_CF.json", db.files)
        v, _, _ = snapshot(db)
        t, _ = latest_view(db, v)
        self.assertEqual(bank(t, 0.12, 0.02, ttm=True).basis, "TTM Q3/2026")

    def test_q4_uses_current_year_without_prior_gap(self) -> None:
        from datetime import date

        from normalizer import Block, report
        from periods import flows

        db = self.feed.detail("GVR")
        db.asof = date(2027, 2, 1)
        db.latest_quarter = (2026, 4)
        rows = db.files["GVR_IS.json"]["data"]["quarters"]
        first = report(db, "GVR", "IS", 2026, 1)
        last = dict(first, lengthReport=4, publicDate="2027-01-20", updateDate=None, isa3=100)
        rows.append(last)
        notes: list[str] = []
        actual = flows(db, "IS", ("isa3",), notes)
        self.assertEqual(
            actual["isa3"], 100 + sum(report(db, "GVR", "IS", 2026, q)["isa3"] for q in (1, 2, 3))
        )
        self.assertTrue(notes)
        last["isYTD"] = True
        with self.assertRaises(Block):
            flows(db, "IS", ("isa3",), [])
