import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

import analyst
from evidence import figures
from news import headlines, safe_review
from no_comments import violations
from normalizer import Block
from sources import FROZEN, ONLINE, Feed
from store import Store
from v2_data import flags, snapshot
from v2_replay import frozen


class Release(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "hose.sqlite3")
        self.feed = Feed(self.store, FROZEN)

    def context(self, s: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        db = self.feed.detail(s)
        v, _, m = snapshot(db)
        events = headlines(self.feed, db)
        self.assertTrue(events)
        return dict(
            symbol=s,
            method=db.book,
            as_of=str(v.day),
            report_end="2025-12-31",
            flags=flags(m),
            metrics=m,
            icb=v.icb,
        ), events

    def test_new_gateway_fallback(self) -> None:
        for s in ("VCB", "MBB", "KDH", "NLG"):
            q, events = self.context(s)
            reply = json.dumps(dict(symbol=s, ref=events[0]["id"], code=q["flags"][0], test="HOLD"))
            if figures(events[0]):
                reply = json.dumps(dict(json.loads(reply), figure="N1", category="Chưa rõ"))
            keys = dict.fromkeys(analyst.GATES, "dummy")
            for first in ([reply], [analyst.HTTP(429), reply]):
                with (
                    patch("analyst.external", side_effect=first),
                    patch("analyst.post", side_effect=TimeoutError()),
                ):
                    out = analyst.cascade(q, events, keys)
                    self.assertEqual(out["source"], "Gemini" if len(first) == 1 else "LLMAPI")
                    self.assertEqual(out["quant"], q)
                    self.assertEqual(out["critique"]["event"]["summary"], events[0]["summary"])
            raw = json.loads(Path("replay/HPG.json").read_bytes())
            raw.update(model=analyst.ROUTES[0], provider="test")
            raw["choices"][0]["message"]["content"] = reply
            with (
                patch("analyst.external", side_effect=TimeoutError()),
                patch("analyst.post", return_value=json.dumps(raw).encode()),
            ):
                self.assertEqual(analyst.cascade(q, events, keys)["source"], "OpenRouter")

    def test_bad_ai(self) -> None:
        for s in ("VCB", "NLG"):
            q, events = self.context(s)
            with (
                patch("news.credentials", return_value=dict.fromkeys(analyst.GATES, "dummy")),
                patch("analyst.external", return_value='{"price":70000}'),
                patch("analyst.post", side_effect=TimeoutError()),
            ):
                self.assertEqual(safe_review(q, events, True)["mode"], "quant_only")
            with patch("analyst.external") as api:
                for event in (
                    dict(events[0], symbol="XYZ"),
                    dict(events[0], published="2026-12-31"),
                    dict(events[0], url="https://example.org"),
                ):
                    out = analyst.cascade(q, [event], dict.fromkeys(analyst.GATES, "dummy"))
                    self.assertEqual(out["mode"], "quant_only")
                api.assert_not_called()

    def test_v2_online_replay(self) -> None:
        for s in ("NLG", "KDH", "VCB", "MBB"):
            db = self.feed.detail(s)
            v, price, m = snapshot(db)
            reference = frozen(s)
            self.assertEqual(v.annual.closing, reference.annual.closing)
            self.assertEqual(v.shares, reference.shares)
            if s == "VCB":
                self.assertAlmostEqual(m["nim"], 0.027179053887075515)
                self.assertAlmostEqual(m["provision"], 3196898 / 72514235)
            by_url = {
                record["url"].removeprefix("fixture:"): self.feed.memo[key]
                for key, record in self.feed.meta.items()
            }

            def replay(url: str, by_url: dict[str, bytes] = by_url, s: str = s) -> bytes:
                if "stocks?" in url:
                    return by_url["stocks"]
                if "industry_classification" in url:
                    return by_url["icb"]
                for marker, part in [
                    ("INCOME_STATEMENT", "IS"),
                    ("BALANCE_SHEET", "BS"),
                    ("CASH_FLOW", "CF"),
                    ("ratios?", "shares"),
                    ("stock_prices", "price"),
                    ("PriceHistory", "cafe"),
                    ("vietstock", "vs"),
                    ("Events_Related", "news"),
                ]:
                    if marker in url:
                        return by_url[s + ":" + part]
                raise AssertionError(url)

            online = Feed(self.store, ONLINE, True, replay)
            online.limit = v.day
            actual = online.detail(s)
            self.assertEqual(snapshot(actual), (v, price, m))
            actual.fallback = ["cache"]
            with self.assertRaises(Block):
                snapshot(actual)

    def test_comment_check(self) -> None:
        self.assertEqual(violations(b'x = "#abc"'), [])
        self.assertEqual(violations(b"x = 1 # note"), [1])
