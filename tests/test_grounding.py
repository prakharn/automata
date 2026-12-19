"""General subject routing, reference checks, approval and follow-up regressions."""
import tempfile
import unittest
from unittest.mock import patch

from core import grounding, providers, workspace
from core.server import App, Generation

SEARCH = """Search results
1. Hypallage handbook
   https://first.test/intro
2. Hypallage examples
   https://first.test/examples
3. Hypallage dictionary
   https://second.test/entry
4. A shop
   https://store.test/"""
TOPIC = "How does hypallage differ from enallage?"
PLAN = '{"query":"hypallage enallage definitions"}'


def conversation(*items):
    return [dict(role="assistant" if n % 2 else "user", content=text) for n, text in enumerate(items)]


class Grounding(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = App(folder.name, 0)
        self.store = self.app.store
        self.addCleanup(self.store.db.close)
        self.store.save_profile(dict(name="Test", kind="openai", model="mock",
                                     base_url="http://127.0.0.1:8080/v1"))
        self.store.set_setting("auto_summary", False)
        self.store.set_setting("workspace", workspace.validate(dict(web=True, guard="auto")))
        self.calls = []
        self.requests = []

    def reply(self, *outputs, question=TOPIC, private=False, cid=None):
        def fake(profile, system, history, cancel, opts):
            self.calls.append((system, list(history), opts))
            yield "text", outputs[len(self.calls)-1]

        def execute(cfg, req, private):
            self.requests.append(req)
            if req["tool"] == "search":
                return SEARCH
            return req["arg"] + "\nHandbook\n\nThe adjective is transferred."

        with patch.object(providers, "stream_chat", fake), patch.object(workspace, "execute", execute):
            gen = self.app.begin_reply(cid or self.store.create_chat(stay_local=private)["id"], question, local=True)
            gen.thread.join(4)
        self.assertTrue(gen.done)
        self.assertEqual(gen.final["status"], "ok", gen.final)
        self.assertEqual(len(self.calls), len(outputs))
        return gen

    def test_routing(self):
        for q in (TOPIC, "What is a clepsydra?", "Explain usucapion", "Which convention applies?",
                  "12:12:04 at the observatory in 1985", "What is a quincunx?"):
            self.assertTrue(grounding.needed(conversation(q)), q)
        for q in ("hello", "How are you?", "What is the capital of France?", "What is Python?",
                  "Write a poem about palimpsests", "Summarize this: how does kintsugi work?",
                  "Give me a title.\n\n[notes.txt]\nWhat is cuneiform?"):
            self.assertFalse(grounding.needed(conversation(q)), q)
        self.assertTrue(grounding.needed(conversation(TOPIC, "A", "Which one?", "B", "Why?")))
        self.assertTrue(grounding.needed(conversation("How far?", "I estimated this.", "Which unit?")))
        self.assertFalse(grounding.needed(conversation(TOPIC, "A", "What is the capital of France?")))

    def test_sources_reach_answer_and_review(self):
        corrected = "See [definition](https://first.test/intro)"
        gen = self.reply(PLAN, "First draft", corrected)
        self.assertEqual(gen.final["content"], corrected)
        self.assertEqual([a["tool"] for a in gen.activity], ["search", "web", "web"])
        self.assertEqual(self.requests[2]["arg"], "https://second.test/entry")
        for _, messages, _ in self.calls[1:]:
            self.assertIn("The adjective is transferred.", str(messages))
        self.assertIn(grounding.REVIEW, self.calls[-1][1][-1]["content"])
        self.assertFalse(self.calls[0][2]["thinking"])

    def test_followup_checks_the_actual_inputs(self):
        cid = self.store.create_chat()["id"]
        self.store.add_message(cid, "user", "I measured 42 volts.")
        self.store.add_message(cid, "assistant", "I assumed 24 volts. The result is uncertain.")
        gen = self.reply('{"query":""}', "24", "42, correcting my earlier assumption.",
                         question="Which value?", cid=cid)
        self.assertTrue(gen.specialist)
        self.assertIn("42 volts", str(self.calls[1][1]))
        self.assertIn("No page was opened", self.calls[-1][1][-1]["content"])
        self.assertFalse(self.requests)

    def test_permissions_and_private_inputs(self):
        for q, private in [(TOPIC, True), ("Don't search. " + TOPIC, False)]:
            self.calls.clear()
            self.reply("Local", "KEEP", question=q, private=private)
            self.assertNotIn("- search: search the web", self.calls[0][0])
        self.store.set_setting("workspace", workspace.validate(dict(web=True, guard="locked")))
        self.calls.clear()
        self.reply("Local", "KEEP")
        self.assertFalse(self.requests)

    def test_untrusted_planner_output_and_fast_mode(self):
        for output in ('{"query":"account 123456789"}', '{"query":"https://bad.test/"}',
                       '@tool {"tool":"shell","arg":"anything"}'):
            self.calls.clear()
            self.reply(output, "No reference", "KEEP")
        self.store.set_setting("answer_quality", "fast")
        self.calls.clear()
        self.reply("Direct")
        self.assertFalse(self.requests)

    def test_decline(self):
        with patch.object(Generation, "approve", return_value=False):
            gen = self.reply(PLAN)
        self.assertIn("declined", gen.text)
        self.assertFalse(self.requests)

    def test_web_failure_is_not_evidence(self):
        with patch.object(workspace, "execute", side_effect=ValueError("offline")):
            self.calls.clear()
            def fake(profile, system, history, cancel, opts):
                self.calls.append(list(history))
                yield "text", [PLAN, "I cannot verify this.", "KEEP"][len(self.calls)-1]
            with patch.object(providers, "stream_chat", fake):
                gen = self.app.begin_reply(self.store.create_chat()["id"], TOPIC, local=True)
                gen.thread.join(4)
        self.assertTrue(gen.done)
        self.assertIn("No page was opened", self.calls[-1][-1]["content"])
        self.assertIn("did not retrieve", gen.final["context_note"])
        self.assertFalse(gen.activity[0]["ok"])
