import copy
import http.client
import json
import socket
import unittest
from typing import Any
from unittest.mock import patch

import analyst as ai
from contract import OUTPUT, SECTOR, input_schema, packet
from normalizer import ROOT, Frozen
from valuation import RED, value


class Reviewer(unittest.TestCase):
    h: dict[str, Any]
    m: dict[str, Any]
    p: dict[str, Any]
    events: list[dict[str, Any]]

    @classmethod
    def setUpClass(cls):
        db = Frozen()
        with patch("engines.financials.deposits", return_value=None):
            cls.h = value(db, "HPG")
        cls.m = value(db, "MWG")
        cls.p = value(db, "PNJ")
        cls.events = json.loads((ROOT / "replay/events.json").read_text(encoding="utf8"))

    def setUp(self):
        self.base = copy.deepcopy(self.h)
        self.net = patch.object(socket.socket, "connect", side_effect=AssertionError("NETWORK"))
        self.socket = self.net.start()
        self.transport = ai.Replay()
        self.raw = self.transport.fixture("HPG")
        self.answer = json.loads(self.raw["choices"][0]["message"]["content"])

    def tearDown(self):
        self.socket.assert_not_called()
        self.net.stop()
        self.assertEqual(self.base, self.h)

    def review(self, transport=None, events=None, q=None):
        r = ai.review(
            q or self.h,
            self.events if events is None else events,
            transport or self.transport,
            sleep=lambda n: None,
        )
        self.assertEqual(r["quant"], q or self.h)
        self.assertEqual(r["network_requests"], 0)
        self.assertEqual(r["cost_usd"], 0)
        return r

    def fallback(self, r):
        self.assertEqual(r["mode"], "quant_only")
        self.assertIsNone(r["critique"])

    def bad(self, mutate):
        mutate(self.answer)
        self.raw["choices"][0]["message"]["content"] = json.dumps(self.answer)
        r = self.review(ai.Mock([("reply", self.raw)] * 5))
        self.fallback(r)
        self.assertEqual(len(r["attempts"]), len(ai.ROUTES))
        for e in r["attempts"]:
            self.assertIn(
                e["status"],
                ("SCHEMA_KEYS", "SCHEMA_STRING", "EVENT_REF", "BAND_REF", "WARNING_REF"),
            )

    def test_replay_industry(self):
        r = self.review()
        self.assertEqual(r["mode"], "reviewed")
        self.assertIn("hoaphat.com.vn", str(r["critique"]))
        self.assertIn("capex_da", str(r["critique"]))

    def test_replay_retail(self):
        r = self.review(q=self.m)
        self.assertEqual(r["mode"], "reviewed")
        self.assertIn("MWG_CORRECTION", str(r["critique"]))
        self.assertNotIn("MWG_GUARANTEE", str(r["critique"]))

    def test_no_news(self):
        r = self.review(q=self.p)
        self.fallback(r)
        self.assertFalse(r["attempts"])

    def test_stale_future(self):
        for day in ("2027-01-01", "2026-09-01"):
            self.fallback(self.review(events=[dict(self.events[0], published=day)]))

    def test_wrong_source(self):
        self.fallback(self.review(events=[dict(self.events[0], url="https://fake.example")]))

    def test_json_extra(self):
        self.bad(lambda a: a.update(fair_price=20000))

    def test_forged_claim(self):
        self.bad(lambda a: a["event"].update(summary="Tăng 900%"))

    def test_unseen_number(self):
        self.bad(lambda a: a["warning"].update(observed=9999))

    def test_wrong_evidence(self):
        self.bad(lambda a: a["event"].update(ref="MWG_CORRECTION"))

    def test_wrong_sector(self):
        self.bad(lambda a: a.update(symbol="PNJ"))

    def test_invented_band(self):
        self.bad(lambda a: a["growth"].update(band="UP_500"))

    def test_invented_value(self):
        self.bad(lambda a: a["growth"].update(high_bp=900))

    def test_unsupported_direction(self):
        self.bad(lambda a: a["growth"].update(band="UP"))

    def test_missing(self):
        self.bad(lambda a: a.pop("margin"))

    def test_unbound_metric(self):
        self.bad(lambda a: a["warning"].update(metric="PE"))

    def test_no_price_in_request(self):
        q = packet(self.h, self.events)
        self.assertFalse(
            {"market_cap", "scenarios", "price", "implied_growth", "per_share"} & q.keys()
        )
        self.assertNotIn("per_share", json.dumps(q))

    def test_wrong_type(self):
        self.bad(lambda a: a.update(event=1))

    def test_non_json(self):
        self.fallback(self.review(ai.Mock([b"bad"] * 5)))

    def test_dup(self):
        with self.assertRaises(ValueError):
            ai.parse('{"x":1,"x":2}')

    def test_nan(self):
        with self.assertRaises(ValueError):
            ai.parse('{"x":NaN}')

    def test_missing_cost(self):
        self.raw["usage"].pop("cost")
        self.fallback(self.review(ai.Mock([self.raw])))

    def test_positive_cost(self):
        self.raw["usage"]["cost"] = 1
        r = self.review(ai.Mock([self.raw]))
        self.fallback(r)
        self.assertEqual(len(r["attempts"]), 1)

    def test_byok(self):
        self.raw["usage"]["is_byok"] = True
        self.fallback(self.review(ai.Mock([self.raw])))

    def test_offline(self):
        self.fallback(self.review(ai.Mock([OSError("offline")])))

    def test_timeout(self):
        self.fallback(self.review(ai.Mock([TimeoutError()])))

    def test_429_global(self):
        r = self.review(ai.Mock([ai.HTTP(429, remaining="0")]))
        self.fallback(r)
        self.assertEqual(len(r["attempts"]), 1)

    def test_all_429(self):
        r = self.review(ai.Mock([ai.HTTP(429)] * 5))
        self.fallback(r)
        self.assertEqual(len(set(x["model"] for x in r["attempts"])), len(ai.ROUTES))

    def test_quota(self):
        self.fallback(self.review(ai.Mock([ai.HTTP(402)])))

    def test_rotate(self):
        r = self.review(ai.Mock([ai.HTTP(429, retry_after="8"), "valid"]))
        self.assertEqual(r["mode"], "reviewed")
        self.assertEqual(r["attempts"][0]["cooldown"], 8)
        self.assertNotEqual(r["attempts"][0]["model"], r["attempts"][1]["model"])

    def test_paid_route(self):
        with self.assertRaises(ValueError):
            ai.body("paid", packet(self.h, self.events))

    def test_policy(self):
        for model in ai.ROUTES:
            payload = ai.body(model, packet(self.h, self.events))
            self.assertTrue(model.endswith(":free"))
            self.assertTrue(payload["provider"]["allow_fallbacks"])
            self.assertEqual(set(payload["provider"]["max_price"].values()), {0})

    def test_isolation(self):
        r = self.review()
        r["quant"]["scenarios"].clear()
        self.assertEqual(self.base, self.h)

    def test_default_off(self):
        self.fallback(ai.review(self.h, self.events))

    def test_hash_replay(self):
        a, b = self.review(), self.review()
        self.assertEqual(a["attempts"], b["attempts"])

    def test_digest_consistency(self):
        self.assertEqual(self.review()["quant_sha256"], ai.digest(ai.encode(self.h)))

    def test_schema_files_match_runtime(self):
        for name, expected in [
            ("input_FCFF", input_schema("FCFF")),
            ("input_FCFE", input_schema("FCFE")),
            ("output", OUTPUT),
        ]:
            self.assertEqual(
                json.loads((ROOT / "schemas" / (name + ".json")).read_bytes()), expected
            )

    def test_missing_provider(self):
        self.raw["provider"] = ""
        self.fallback(self.review(ai.Mock([self.raw])))

    def test_stale_replay(self):
        q = copy.deepcopy(self.h)
        q["metrics"]["ROIC"] += 0.01
        self.fallback(self.review(q=q))

    def test_truncated(self):
        self.raw["choices"][0]["finish_reason"] = "length"
        self.fallback(self.review(ai.Mock([self.raw] * 5)))

    def test_stale_reports_stay_red(self):
        self.assertIn(RED, self.review()["critique"]["flags"])

    def test_schema_free_text_price(self):
        self.bad(lambda a: a.update(target_price="tăng mạnh"))

    def test_router_disabled_after_429(self):
        r = self.review(ai.Mock([ai.HTTP(429, retry_after="600")]))
        self.fallback(r)
        self.assertEqual(r["reason"], "COOLDOWN")

    def test_http_post_offline(self):

        with patch.object(http.client, "HTTPSConnection") as client:
            conn = client.return_value
            res = conn.getresponse.return_value
            res.status = 200
            res.read.return_value = ai.encode(self.raw)
            body = ai.post(next(iter(ai.ROUTES)), packet(self.h, self.events), "dummy")
            self.assertEqual(body, ai.encode(self.raw))
            conn.close.assert_called_once()
            req = json.loads(conn.request.call_args.kwargs["body"])
            self.assertEqual(req["provider"]["max_price"], dict(prompt=0, completion=0, request=0))
            self.assertNotIn("only", req["provider"])
            self.assertNotIn("dummy", json.dumps(req))

    def test_http_429_header(self):
        with patch.object(http.client, "HTTPSConnection") as client:
            res = client.return_value.getresponse.return_value
            res.status = 429
            res.getheader.side_effect = ["6", "0"]
            with self.assertRaises(ai.HTTP) as e:
                ai.post(next(iter(ai.ROUTES)), packet(self.h, self.events), "dummy")
            self.assertEqual(e.exception.scope, "limit_exhausted")
            self.assertEqual(ai.cooldown(e.exception), 6)

    def test_wrong_news_type(self):
        self.fallback(self.review(events=[dict(self.events[0], kind="INVENTORY")]))

    def test_offline_quant_output_byte_identity(self):
        for err in (ai.HTTP(429, remaining="0"), OSError(), ai.HTTP(402)):
            self.assertEqual(ai.encode(self.review(ai.Mock([err]))["quant"]), ai.encode(self.h))

    def test_no_root_metrics_to_llm(self):
        p = packet(self.m, self.events)
        self.assertEqual(set(p["metrics"]), set(SECTOR["FCFE"]))
        self.assertNotIn("FCFF_FY", p["metrics"])
