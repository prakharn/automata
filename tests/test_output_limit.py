"""Replies that stop at the model's output limit: continued in place, and kept for "continue"."""
import tempfile
import unittest
from unittest.mock import patch

from core import providers, server
from core.server import App

LOCAL = dict(name="Test", kind="ollama", model="mock", base_url="http://localhost:11434")
LIMIT = providers.ProviderError("Incomplete answer. The model reached its output limit.", "truncated")


class OutputLimit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = App(tmp.name, 0)
        self.store = self.app.store
        self.addCleanup(self.store.db.close)
        route = self.store.save_profile(LOCAL)
        self.store.set_setting("default_profile", route["id"])
        self.store.set_setting("auto_summary", False)
        self.calls = []

    def run_with(self, parts, text="Write a long essay.", cid=None):
        """Each part: (text, cut_off). The fake model answers with the next part per call."""
        queue = list(parts)

        def reply(profile, system, history, cancel=None, options=None):
            self.calls.append(dict(system=system, history=[dict(m) for m in history],
                                   thinking=(options or {}).get("thinking")))
            chunk, cut = queue.pop(0)
            if chunk.startswith("THINK:"):
                yield "thinking", chunk[6:]
            elif chunk:
                yield "text", chunk
            if cut:
                raise LIMIT

        cid = cid or self.store.create_chat()["id"]
        with patch.object(providers, "stream_chat", reply):
            gen = self.app.begin_reply(cid, text, local=False)
            gen.thread.join(10)
        self.assertTrue(gen.done)
        return cid, gen.final

    def test_continues_in_the_same_message(self):
        _, final = self.run_with([("Part one, ", True), ("part two.", False)])
        self.assertEqual(final["status"], "ok", final)
        self.assertEqual(final["content"], "Part one, part two.")
        self.assertIn("Continued once", final["context_note"])
        second = self.calls[1]["history"]
        self.assertEqual(second[-2], dict(role="assistant", content="Part one, "))
        self.assertEqual(second[-1], dict(role="user", content=server.CONTINUE))
        self.assertEqual(second[0]["content"], "Write a long essay.")

    def test_still_cut_off_is_kept_for_continue(self):
        parts = [(f"p{i} ", True) for i in range(server.MAX_CONTINUES + 1)]
        cid, final = self.run_with(parts)
        self.assertEqual(len(self.calls), server.MAX_CONTINUES + 1)
        self.assertEqual(final["status"], "stopped")
        self.assertIsNone(final["error"])
        self.assertEqual(final["content"], "p0 p1 p2 p3 p4 ")
        self.assertIn(server.CUT_OFF, final["context_note"])
        self.assertIn(f"Continued {server.MAX_CONTINUES} times", final["context_note"])
        # Asking to continue: the model sees the partial reply and where it stopped.
        self.calls.clear()
        _, final = self.run_with([("p5.", False)], text="Continue from where you stopped.", cid=cid)
        history = self.calls[0]["history"]
        self.assertEqual(final["status"], "ok")
        self.assertEqual(history[0]["content"], "Write a long essay.")
        self.assertTrue(history[1]["content"].startswith("p0 p1 p2 p3 p4"))
        self.assertIn("[This reply was cut off here by the output limit.]", history[1]["content"])
        self.assertEqual(history[2]["content"], "Continue from where you stopped.")

    def test_thinking_that_uses_up_the_limit_is_asked_again_without_it(self):
        _, final = self.run_with([("THINK:Let me think... " * 3, True), ("The answer.", False)])
        self.assertEqual(final["status"], "ok", final)
        self.assertEqual(final["content"], "The answer.")
        self.assertNotEqual(self.calls[0]["thinking"], False)
        self.assertIs(self.calls[1]["thinking"], False)

    def test_other_errors_still_fail(self):
        def reply(profile, system, history, cancel=None, options=None):
            yield "text", "Half"
            raise providers.ProviderError("Server error.")

        cid = self.store.create_chat()["id"]
        with patch.object(providers, "stream_chat", reply):
            gen = self.app.begin_reply(cid, "Hello", local=False)
            gen.thread.join(10)
        self.assertEqual(gen.final["status"], "error")
        self.assertNotIn(server.CUT_OFF, gen.final["context_note"] or "")


if __name__ == "__main__":
    unittest.main()
