import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import analyst
from contract import diagnostic
from funnel import evaluate, scan, screen
from news import headlines, safe_review
from normalizer import Block
from sources import FROZEN, Feed
from store import Store
from valuation import value


class FinalTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.feed = Feed(Store(Path(td.name) / "qa.sqlite"), FROZEN)
        self.db = self.feed.detail("HPG")
        self.news = headlines(self.feed, self.db)
        self.q = value(self.db, "HPG")

    def accepted(self, q, code, metric, invalid=False):
        def post(model, p, key):
            env = analyst.Replay().fixture("HPG")
            a = json.loads(env["choices"][0]["message"]["content"])
            e = p["event"]
            a["event"] = {"impact": e["kind"], "ref": "BAD" if invalid else e["id"]}
            a["warning"] = {"code": code, "metric": metric}
            if "figures" in p:
                a.update(figure="N1", category="Chưa rõ")
            if q.get("diagnostic"):
                del a["growth"], a["margin"]
            else:
                for k in ("growth", "margin"):
                    a[k].update(ref=e["id"], band="HOLD")
            env["choices"][0]["message"]["content"] = json.dumps(a)
            env.update(model=model, provider="Alternate")
            return analyst.encode(env)

        with patch("news.api_key", return_value="dummy"), patch("analyst.post", side_effect=post):
            return safe_review(q, self.news, True)

    def test_hpg_before_review(self):
        self.assertGreater(self.q["metrics"]["capex_da"], 1.5)
        self.assertEqual(evaluate(self.db)["flags"], [])
        day, rows = scan(self.feed, ["HPG", "MWG", "PNJ"], 5, 5000)
        actual = {r["Mã"]: r["Cờ"] for r in screen(self.feed, rows, day, 10)}
        self.assertEqual(actual, {"HPG": "—", "MWG": "—", "PNJ": "F04, F05"})

    def test_no_flags_on_no_review(self):
        with patch("news.api_key", return_value=""):
            events: list[dict[str, object]]
            for events in ([], self.news):
                self.assertEqual(safe_review(self.q, events, True)["ai_flags"], [])
        with (
            patch("news.api_key", return_value="dummy"),
            patch("analyst.post", side_effect=analyst.HTTP(429, remaining="0")),
        ):
            self.assertEqual(safe_review(self.q, self.news, True)["ai_flags"], [])

    def test_valid_hpg_review(self):
        original = copy.deepcopy(self.q)
        self.assertEqual(self.accepted(self.q, "HEAVY_CAPEX", "capex_da")["ai_flags"], ["F09"])
        self.assertEqual(self.q, original)

    def test_wrong_evidence_or_other_warning(self):
        self.assertEqual(self.accepted(self.q, "HEAVY_CAPEX", "capex_da", True)["ai_flags"], [])
        self.assertEqual(self.accepted(self.q, "STALE", "report_end")["ai_flags"], [])

    def test_threshold(self):
        self.q["metrics"]["capex_da"] = 1.5
        self.assertEqual(self.accepted(self.q, "HEAVY_CAPEX", "capex_da")["ai_flags"], [])

    def test_f12_only_after_valid_diagnostic(self):
        for key, code in [("cfa19", "CAPEX_SIGN"), ("cfa2", "DA_SIGN")]:
            with self.subTest(key=key):
                d = copy.deepcopy(self.db)
                d.files["HPG_CF.json"]["data"]["years"][-1][key] = 0
                self.assertNotIn("F12", evaluate(d)["flags"])
                with self.assertRaises(Block):
                    value(d, "HPG")
                q = diagnostic(d)
                self.assertNotIn("scenarios", q)
                self.assertEqual(safe_review(q, [], True)["ai_flags"], [])
                self.assertEqual(self.accepted(q, code, key, True)["ai_flags"], [])
                self.assertEqual(self.accepted(q, code, key)["ai_flags"], ["F12"])
                with self.assertRaises(Block):
                    value(d, "HPG")

    def test_replay_is_not_live(self):
        events = json.loads((analyst.ROOT / "replay/events.json").read_bytes())
        self.assertEqual(analyst.review(self.q, events, analyst.Replay())["mode"], "quant_only")
        with patch("engines.financials.deposits", return_value=None):
            legacy = value(self.db, "HPG")
        r = analyst.review(legacy, events, analyst.Replay())
        self.assertEqual(r["mode"], "reviewed")
        self.assertEqual(r["ai_flags"], [])
