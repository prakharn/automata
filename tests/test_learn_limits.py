"""Learn on a local model: no output cap, and a second try without thinking when the context fills up."""
import unittest
from unittest.mock import patch

from core import course_import, learn, providers

LOCAL = dict(kind="openai", name="l", model="unbound-1.4", base_url="http://127.0.0.1:9/v1")
CLOUD = dict(LOCAL, base_url="https://api.example.com/v1", model="big", api_key="k")
SCHEMA = {"type": "object", "properties": {"topics": {}}}
CUT = providers.ProviderError("cut", "truncated")


class Limits(unittest.TestCase):
    def ask(self, profile, *replies, options=None):
        """Replies are text, or an error raised after some text arrived."""
        self.sent, waiting = [], list(replies)

        def stream(profile, system, messages, cancel, opts):
            self.sent.append(opts)
            reply = waiting.pop(0)
            yield "text", '{"topics": [' if isinstance(reply, Exception) else reply
            if isinstance(reply, Exception):
                raise reply
        with patch.object(providers, "_bounded", stream):
            return providers.complete_json(profile, "s", "p", SCHEMA, options)

    def test_only_cloud_routes_are_capped(self):
        self.ask(LOCAL, '{"topics": []}')
        self.assertNotIn("max_tokens", self.sent[0])
        self.ask(CLOUD, '{"topics": []}')
        self.assertEqual(self.sent[0]["max_tokens"], providers.JSON_MAX_TOKENS)
        self.assertNotIn("max_tokens", learn.reply_options(LOCAL, 2048))
        self.assertEqual(learn.reply_options(CLOUD, 2048)["max_tokens"], 2048)

    def test_a_cut_off_answer_is_asked_again_without_thinking(self):
        shown = []
        self.assertEqual(self.ask(LOCAL, CUT, '{"topics": [1]}', options=dict(preview=shown.append)), {"topics": [1]})
        self.assertEqual((self.sent[1]["no_think"], self.sent[1]["effort"]), (True, "none"))
        self.assertIn(None, shown)  # the half-finished preview was cleared

    def test_a_second_cut_explains_itself_and_cloud_is_not_repeated(self):
        with self.assertRaisesRegex(providers.ProviderError, "larger context window"):
            self.ask(LOCAL, CUT, CUT)
        self.assertEqual(len(self.sent), 2)
        with self.assertRaises(providers.ProviderError):
            self.ask(CLOUD, CUT)
        self.assertEqual(len(self.sent), 1)

    def test_scans_refused_by_older_versions_are_offered_again(self):
        class Hub:
            def materials(self, *a):
                return dict(files=[dict(id="a", name="DG Notes.pdf", modified=1), dict(id="b", name="bad.pdf", modified=1)])
        old = dict(a=dict(modified=1, materials=[], error="72 of 72 pages have no text layer. Run OCR on it first (x)"),
                   b=dict(modified=1, materials=[], error="damaged"))
        course = dict(links=[dict(connector="c", course="1", files=old)], materials=[])
        self.assertEqual([r["state"] for r in course_import.files(Hub(), None, course, "c", "1")], ["new", "skipped"])


if __name__ == "__main__":
    unittest.main()
