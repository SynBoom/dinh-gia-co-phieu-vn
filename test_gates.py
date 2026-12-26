import json
import unittest
from typing import Any
from unittest.mock import patch

import analyst as ai
from news import ping
from normalizer import ROOT, Frozen
from valuation import value


class GateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.q = value(Frozen(), "HPG")
        self.events = json.loads((ROOT / "replay/events.json").read_bytes())
        self.env = json.loads((ROOT / "replay/HPG.json").read_bytes())
        self.env.update(model=next(iter(ai.ROUTES)), provider="Alternate provider")
        self.answer = self.env["choices"][0]["message"]["content"]
        self.keys = {k: "dummy" for k in ai.GATES}

    def run_case(self, steps: list[Any], router: Any) -> dict[str, Any]:
        with (
            patch("analyst.external", side_effect=steps),
            patch("analyst.post", side_effect=[router]),
        ):
            result = ai.cascade(self.q, self.events, self.keys)
            self.assertEqual(result["quant"], self.q)
            return result

    def test_skip(self) -> None:
        self.keys.pop("Gemini")
        r = self.run_case([], json.dumps(self.env).encode())
        self.assertEqual(r["source"], "OpenRouter")
        self.assertEqual(r["attempts"][0]["status"], "NO_KEY")

    def test_rate_limit(self) -> None:
        for e in (ai.HTTP(429), TimeoutError(), ai.HTTP(503), "{}", "bad"):
            r = self.run_case([e], json.dumps(self.env).encode())
            self.assertEqual(r["source"], "OpenRouter")
            self.assertEqual(r["network_requests"], 2)

    def test_last(self) -> None:
        for error in [b"not-json", ai.HTTP(429), ai.HTTP(503), TimeoutError()]:
            r = self.run_case([ai.HTTP(429), self.answer], error)
            self.assertEqual(r["source"], "LLMAPI")
            self.assertEqual(r["network_requests"], 3)

    def test_down(self) -> None:
        r = self.run_case([TimeoutError(), "{}"], ai.HTTP(503))
        self.assertEqual((r["mode"], len(r["attempts"]), r["ai_flags"]), ("quant_only", 3, []))
        self.keys.clear()
        self.assertEqual(self.run_case([], None)["network_requests"], 0)

    def test_real_wire_mock_servers(self) -> None:
        with (
            patch("http.client.HTTPSConnection") as remote,
            patch("http.client.HTTPConnection") as local,
        ):
            g = remote.return_value.getresponse.return_value
            g.status = 200
            g.read.return_value = json.dumps(
                {
                    "candidates": [
                        {"finishReason": "STOP", "content": {"parts": [{"text": self.answer}]}}
                    ]
                }
            ).encode()
            self.assertEqual(ai.cascade(self.q, self.events, self.keys)["source"], "Gemini")
            self.assertIn(":generateContent", remote.return_value.request.call_args.args[1])
            self.assertFalse(local.called)
            h = local.return_value.getresponse.return_value
            h.status = 200
            self.env.update(model=ai.LOCAL)
            h.read.return_value = json.dumps(self.env).encode()
            h.getheader.side_effect = lambda k, *args: (
                "ovh/" + ai.LOCAL if k == "X-Routed-Via" else "0"
            )
            r = ai.cascade(self.q, self.events, {"LLMAPI": "dummy"})
            self.assertEqual(r["source"], "LLMAPI")
            h.getheader.side_effect = lambda *args: "wrong"
            self.assertEqual(
                ai.cascade(self.q, self.events, {"LLMAPI": "dummy"})["mode"], "quant_only"
            )

    def test_probe(self) -> None:
        with (
            patch("news.credentials", return_value=self.keys),
            patch("news.router_ping", return_value=(True, "OK")),
            patch("analyst.external", side_effect=[ai.HTTP(429), '{"ok":true}']),
        ):
            ok, report = ping()
            self.assertTrue(ok)
            self.assertIn("LLMAPI MODEL_OK", report)
            self.assertIn("Gemini HTTP_429", report)

    def test_sidebar_generation(self) -> None:
        self.env["choices"][0]["message"]["content"] = '{"ok":true}'
        with (
            patch("news.credentials", return_value={"OpenRouter": "dummy"}),
            patch("news.router_ping", return_value=(True, "OK")),
            patch("analyst.router_request", return_value=json.dumps(self.env).encode()) as send,
        ):
            self.assertEqual(ping(probe_model=True), (True, "OpenRouter MODEL_OK"))
            payload = json.loads(send.call_args.args[0])
            self.assertNotIn("only", payload["provider"])
            self.assertTrue(payload["provider"]["allow_fallbacks"])
