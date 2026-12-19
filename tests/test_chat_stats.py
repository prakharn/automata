"""The chat stats panel: token counts from each provider, timings per reply, and the stats API."""
import json
import tempfile
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from core import providers, server
from core.server import App

LOCAL = dict(name="Test", kind="ollama", model="mock", base_url="http://localhost:11434")
OPENAI = dict(name="Cloud", kind="openai", model="gpt-x", base_url="https://api.example.com/v1", api_key="k")


class ProviderUsage(unittest.TestCase):
    def test_openai_usage_with_cache(self):
        lines = (b'data: {"choices":[{"delta":{"content":"Hi"}}]}\n'
                 b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n'
                 b'data: {"choices":[],"usage":{"prompt_tokens":1000,"completion_tokens":40,'
                 b'"prompt_tokens_details":{"cached_tokens":750},'
                 b'"completion_tokens_details":{"reasoning_tokens":10}}}\n'
                 b'data: [DONE]\n')
        meter = providers.Meter()
        with patch.object(providers, "_request", return_value=BytesIO(lines)) as send:
            out = list(providers.stream_chat(OPENAI, "", [dict(role="user", content="x")], options={"meter": meter}))
        self.assertEqual(out, [("text", "Hi")])
        self.assertEqual(send.call_args.args[1]["stream_options"], {"include_usage": True})
        self.assertNotIn("meter", send.call_args.args[1])
        s = meter.summary()
        self.assertEqual((s["input"], s["cache_read"], s["uncached"], s["output"], s["reasoning"]), (1000, 750, 250, 40, 10))
        self.assertEqual((s["calls"], s["chars"], s["reported"]), (1, 2, 1))
        self.assertIsNotNone(s["first_s"])

    def test_deepseek_cache_hit_field(self):
        line = (b'data: {"choices":[{"delta":{"content":"a"},"finish_reason":"stop"}],'
                b'"usage":{"prompt_tokens":500,"completion_tokens":3,"prompt_cache_hit_tokens":400}}\n'
                b'data: [DONE]\n')
        meter = providers.Meter()
        with patch.object(providers, "_request", return_value=BytesIO(line)):
            list(providers._openai_stream(OPENAI, "", [], None, {"meter": meter}))
        self.assertEqual((meter.tokens["cache_read"], meter.tokens["uncached"]), (400, 100))

    def test_server_without_stream_options_is_retried_without_it(self):
        bodies = []

        def request(url, body, headers, **kw):
            bodies.append(dict(body))
            if "stream_options" in body:
                raise providers.ProviderError("HTTP 400: Unrecognized field stream_options")
            return BytesIO(b'data: {"choices":[{"delta":{"content":"ok"},"finish_reason":"stop"}]}\ndata: [DONE]\n')
        with patch.object(providers, "_request", request):
            self.assertEqual(list(providers.stream_chat(OPENAI, "", [])), [("text", "ok")])
        self.assertNotIn("stream_options", bodies[-1])

    def test_ollama_counts(self):
        line = b'{"message":{"content":"a"},"done":true,"done_reason":"stop","prompt_eval_count":321,"eval_count":12}\n'
        meter = providers.Meter()
        with patch.object(providers, "_request", return_value=BytesIO(line)):
            list(providers._ollama_stream(LOCAL, "", [], None, {"meter": meter}))
        self.assertEqual(meter.tokens, {"uncached": 321, "output": 12})

    def test_claude_counts(self):
        usage = SimpleNamespace(input_tokens=100, cache_read_input_tokens=900, cache_creation_input_tokens=50,
                                output_tokens=30)
        meter = providers.Meter()
        providers._report({"meter": meter}, input=usage.input_tokens + 950, uncached=100, cache_read=900,
                          cache_write=50, output=30)
        self.assertEqual(meter.tokens["input"], 1050)
        providers._report({}, output=5)  # no meter: ignored
        providers._report({"meter": meter}, output=None, reasoning=True)  # nothing usable
        self.assertEqual(meter.reported, 1)


class ChatStats(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = App(tmp.name, 0)
        self.store = self.app.store
        self.addCleanup(self.store.db.close)
        route = self.store.save_profile(LOCAL)
        self.store.set_setting("default_profile", route["id"])
        self.store.set_setting("auto_summary", False)

    def reply(self, cid, text, usage=None):
        def fake(profile, system, history, cancel=None, options=None):
            meter = (options or {}).get("meter")
            if meter is not None:
                meter.call(0.0, 0.5, 2.5, len(text))
                if usage:
                    meter.add(usage)
            yield "text", text
        with patch.object(providers, "stream_chat", fake):
            gen = self.app.begin_reply(cid, "Question?", local=True)
            gen.thread.join(10)
        return gen.final

    def test_reply_records_stats_and_api_adds_them_up(self):
        cid = self.store.create_chat()["id"]
        final = self.reply(cid, "Answer one.", dict(input=1000, uncached=200, cache_read=800, output=50))
        saved = json.loads(self.store.message(final["id"])["stats"])
        self.assertEqual((saved["calls"], saved["output"], saved["first_s"]), (1, 50, 0.5))
        self.reply(cid, "Answer two.", dict(input=1200, uncached=100, cache_read=1100, output=70))
        stats = server.chat_stats(self.store, cid, self.store.chat(cid), True)
        s, t = stats["session"], stats["tokens"]
        self.assertEqual((s["turns"], s["steps"], s["recorded"]), (2, 2, 2))
        self.assertEqual(s["speed"], 30.0)  # 120 tokens over 4 s of writing
        self.assertFalse(s["speed_estimated"])
        self.assertEqual((t["cache_read"], t["uncached"], t["output"], t["hit_rate"], t["last_input"]),
                         (1900, 300, 120, 86, 1200))
        env = stats["environment"]
        self.assertEqual((env["where"], env["mode"], env["model"]), ("This computer", "Chat", "mock"))
        c = stats["context"]
        self.assertEqual(c["used"], sum(p["tokens"] for p in c["parts"]))
        self.assertGreater(next(p["tokens"] for p in c["parts"] if p["key"] == "conversation"), 0)
        self.assertGreater(next(p["tokens"] for p in c["parts"] if p["key"] == "system"), 0)
        self.assertLessEqual(c["used"], c["window"])

    def test_without_reported_tokens_speed_is_estimated(self):
        cid = self.store.create_chat()["id"]
        self.reply(cid, "x" * 400)
        stats = server.chat_stats(self.store, cid, self.store.chat(cid), True)
        self.assertTrue(stats["session"]["speed_estimated"])
        self.assertEqual(stats["session"]["speed"], 50.0)  # ≈100 tokens over 2 s
        self.assertEqual(stats["tokens"]["output_estimate"], 100)
        self.assertEqual(stats["tokens"]["reported"], 0)
        self.assertNotIn("hit_rate", stats["tokens"])

    def test_notepad_counts_as_context(self):
        cid = self.store.create_chat()["id"]
        before = server.chat_stats(self.store, cid, self.store.chat(cid), True)["context"]
        self.store.save_note(cid, "remember this " * 200, None)
        after = server.chat_stats(self.store, cid, self.store.chat(cid), True)["context"]
        part = lambda c: next(p["tokens"] for p in c["parts"] if p["key"] == "context")  # noqa: E731
        self.assertGreater(part(after) - part(before), 400)


if __name__ == "__main__":
    unittest.main()
