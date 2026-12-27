"""Offline acceptance tests. Everything is written to a disposable database."""

import copy
import json
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contract import packet
from funnel import (
    FLAGS,
    calculate,
    evaluate,
    from_csv,
    history_growth,
    scan,
    screen,
    settings,
    symbols,
)
from news import headlines, ping, safe_review
from normalizer import ROOT, Block
from sources import FROZEN, ONLINE, Feed, now, sector
from store import Store, diff
from test_access import sign_in


class Integration(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.sqlite3"
        self.store = Store(self.path)
        self.feed = Feed(self.store, FROZEN)
        env = patch.dict(os.environ, {"HOSE_DB": str(self.path)})
        env.start()
        self.addCleanup(env.stop)
        guard = patch.object(
            socket.socket, "connect", side_effect=AssertionError("Network forbidden")
        )
        self.net = guard.start()
        self.addCleanup(guard.stop)

    def tearDown(self):
        self.net.assert_not_called()

    def test_catalog(self):
        self.assertEqual(len(self.feed.catalog()), 412)
        for s in ["VCB", "VHM"]:
            self.assertEqual(
                self.feed.catalog()[s]["book"], "BANK" if s == "VCB" else "REAL_ESTATE"
            )
        for s in ["DPM", "BMP"]:
            self.assertEqual(self.feed.catalog()[s]["book"], "FCFF")
        self.assertEqual(sector("ABC", "5379"), "FCFE")
        self.assertEqual(sector("ABC", "9999"), "SKIP")

    def test_filter(self):
        day, rows = scan(self.feed, None, 5, 5000)
        self.assertEqual(day, "2026-12-22")
        self.assertEqual(len(rows), 412)
        self.assertEqual(
            sum(x["Trạng thái"] == "Đạt" and x["Phương pháp"] in ("FCFF", "FCFE") for x in rows), 39
        )
        self.assertEqual(sum(x["Trạng thái"] == "Đạt" for x in rows), 87)
        self.assertAlmostEqual(
            next(x for x in rows if x["Phương pháp"] in ("FCFF", "FCFE"))["GTKL 20 (tỷ)"],
            278.8540775,
        )

    def test_csv(self):
        for b in [
            "STT;Mã CK;Giá\n1;HPG;123\n2;MWG;345\n3;HPG;0",
            "Ticker,Name\nHOSE:HPG,X\nMWG.VN,Y",
        ]:
            self.assertEqual(from_csv(b.encode("utf-8-sig")), ["HPG", "MWG"])
        self.assertEqual(symbols("HPG,MWG;pnj HPG"), ["HPG", "MWG", "PNJ"])

    def test_guard(self):
        with self.assertRaisesRegex(Block, "SKIP"):
            calculate(
                self.feed.detail("VCB"),
                dict.fromkeys(("g", "WACC", "Ke", "Δ biên", "g dài hạn"), 1.0),
            )
        db = self.feed.detail("DGW")
        with self.assertRaisesRegex(Block, "MANUAL_SHARES"):
            calculate(db, settings(db, 7, 11, 13, 0, 3))

    def test_severe(self):
        db = self.feed.detail("MWG")
        db.files["MWG_BS.json"]["data"]["years"][-1]["bsa78"] = -1
        self.assertTrue(evaluate(db)["severe"])
        self.assertEqual(len(FLAGS), 12)

    def test_e2e(self):
        tickers = ["HPG", "MWG", "PNJ"]
        day, rows = scan(self.feed, tickers, 5, 5000)
        stage = screen(self.feed, rows, day, 10)
        self.assertEqual({r["Mã"] for r in stage if r["Kết quả"] == "Ứng viên"}, set(tickers))
        for s, ref in zip(
            tickers, [10590 + round(19484412761405 / 8442964520), 43089, 49969], strict=True
        ):
            db = self.feed.detail(s)
            p = settings(db, 7.0, 11.0, 13.0, 0.0, 3.0)
            q = calculate(db, p)
            self.assertEqual(round(q["scenarios"][1]["per_share"]), ref)
            self.assertEqual(len(history_growth(db)), 5)
            events = headlines(self.feed, db)
            self.assertGreater(len(events), 0)
            self.assertEqual(packet(q, events)["event"], events[0])
            self.assertEqual(safe_review(q, [], True)["mode"], "quant_only")
            self.store.save(now().isoformat(), FROZEN, p, q, events, db.provenance)
            changed = {**p, "Δ biên": 0.5}
            new = calculate(db, changed)
            self.assertGreater(new["scenarios"][1]["per_share"], q["scenarios"][1]["per_share"])
            self.store.save(now().isoformat(), FROZEN, changed, new, events, db.provenance)
            history = Store(self.path).history(s, FROZEN)
            self.assertEqual(history[-1]["detail"], q)
            self.assertEqual(diff(history[-1]["inputs"], changed), [("Δ biên", 0.0, 0.5)])
            self.assertEqual(self.store.history(s, ONLINE), [])
        with self.store.conn() as c:
            self.assertEqual(c.execute("select count(*) from annual").fetchone()[0], 72)

    def test_cache_and_network_failure(self):
        old = copy.deepcopy(self.feed.source("HPG", "IS"))
        calls = []

        def loader(url):
            calls.append(url)
            return json.dumps(old).encode()

        for _ in range(2):
            Feed(self.store, ONLINE, loader=loader).source("HPG", "IS")
        self.assertEqual(len(calls), 1)
        old["data"]["years"][0]["isa3"] += 10000
        Feed(self.store, ONLINE, True, loader).source("HPG", "IS")
        with self.store.conn() as c:
            self.assertEqual(c.execute("select count(*) from annual").fetchone()[0], 9)

        def broken(url):
            raise OSError("offline")

        f = Feed(self.store, ONLINE, True, broken)
        self.assertEqual(f.source("HPG", "IS"), old)
        self.assertEqual(f.stale, ["HPG:IS"])

    def test_incremental(self):
        calls = []

        def load(url):
            calls.append(url)
            return self.feed.extra("hose")

        with patch("sources.now", return_value=now().replace(year=2026, month=12, day=22, hour=18)):
            for _ in range(2):
                Feed(self.store, ONLINE, loader=load).tape()
            self.assertEqual(len(calls), 1)
            with self.store.conn() as c:
                c.execute("update cache set ts=0")
            Feed(self.store, ONLINE, loader=load).tape()
            self.assertIn("2026-12-21", calls[-1])

    def test_key(self):
        with patch("news.api_key", return_value=""):
            self.assertFalse(ping()[0])
        with (
            patch("news.api_key", return_value="dummy"),
            patch("news.http.client.HTTPSConnection") as client,
        ):
            c = client.return_value
            c.getresponse.return_value.status = 200
            c.getresponse.return_value.read.return_value = b'{"data":{"limit_remaining":1}}'
            self.assertTrue(ping()[0])
            self.assertEqual(c.request.call_args.args, ("GET", "/api/v1/key"))

    def test_ui(self):
        from streamlit.testing.v1 import AppTest

        a = sign_in(AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run())

        def hit(label):
            next(b for b in a.button if b.label == label).click().run()
            self.assertFalse(a.exception)

        for s in ["HPG", "MWG", "PNJ"]:
            a.text_input(key="ticker").input(s)
            hit("Mở định giá")
            self.assertEqual(a.session_state["data"].symbol, s)
            hit("Lưu phân tích")
            a.slider(key=f"auto_{s}_m").set_value(0.5).run()
            self.assertFalse(a.exception)
            self.assertTrue(any("Thay đổi so với" in x.value for x in a.markdown))
            hit("Lưu phân tích")
            self.assertEqual(len(self.store.history(s, FROZEN)), 2)
        a.number_input[0].set_value(1000.0).run()
        self.assertTrue(any("Thanh khoản dưới chuẩn giao dịch" in x.value for x in a.error))
        a.number_input[0].set_value(5.0).run()
        a.segmented_control[0].set_value("Bộ lọc HOSE").run()
        hit("Quét thanh khoản")
        hit("Sàng lọc báo cáo tài chính")
        self.assertEqual(
            {r["Mã"] for r in a.session_state["stage"][1]},
            set("HPG MWG PNJ DGW FRT VNM VCB MBB KDH NLG TCB ACB GVR NKG".split()),
        )
        choice = next(x.value for x in a.selectbox if x.label == "Ứng viên để phân tích")
        self.assertIsInstance(choice, str)
        hit("Xem định giá " + str(choice))
        self.assertEqual(a.session_state["page"], "Định giá")
        a.segmented_control[0].set_value("Lịch sử").run()
        self.assertTrue(a.dataframe)
        self.assertFalse(a.exception)

    def test_live_review_mock_with_real_news(self):
        import analyst

        db = self.feed.detail("MWG")
        q = calculate(db, settings(db, 7, 11, 13, 0, 3))
        before = copy.deepcopy(q)
        events = headlines(self.feed, db)

        def fake_post(model, p, key):
            env = analyst.Replay().fixture("MWG")
            out = analyst.parse(env["choices"][0]["message"]["content"])
            for k in ("event", "growth", "margin"):
                out[k]["ref"] = p["event"]["id"]
            out["event"]["impact"] = p["event"]["kind"]
            out["growth"]["band"] = "HOLD"
            env["choices"][0]["message"]["content"] = json.dumps(out)
            return analyst.encode(env)

        with (
            patch("news.api_key", return_value="dummy"),
            patch("analyst.post", side_effect=fake_post),
        ):
            result = safe_review(q, events, True)
            self.assertEqual(result["mode"], "reviewed")
            self.assertEqual(result["critique"]["event"]["url"], events[0]["url"])
            self.assertEqual(q, before)
        with (
            patch("news.api_key", return_value="dummy"),
            patch("analyst.post", side_effect=OSError()),
        ):
            self.assertEqual(safe_review(q, events, True)["mode"], "quant_only")
            self.assertEqual(q, before)
