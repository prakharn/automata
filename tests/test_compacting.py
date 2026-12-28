"""Compacting a chat with words about what must not be lost (core/compacting.py)."""
import re
import sqlite3
import threading
import unittest
from unittest import mock

from core import compacting, providers, server, workspace
from core.store import Store
from test_automata import Base, wait_for

ANSWER = "KEEP\n- The budget is ₹40,000.\n\nSUMMARY\nA laptop is being chosen."


class Reading(unittest.TestCase):
    def test_answers_in_every_shape(self):
        for text, want in (
                (ANSWER, (["The budget is ₹40,000."], "A laptop is being chosen.")),
                ("<think>KEEP\n- no\nSUMMARY\nno</think>" + ANSWER, (["The budget is ₹40,000."], "A laptop is being chosen.")),
                ("## KEEP\n* one\n* two\n\n**SUMMARY:**\n- point", (["one", "two"], "- point")),
                ("KEEP\nNONE\n\nSUMMARY\nx", ([], "x")), ("KEEP\n- NONE\nSUMMARY:\nx", ([], "x")),
                ("Just a summary.", ([], "Just a summary.")), ("KEEP\n- only this", (["only this"], "")),
                ("KEEP\n- code:\nx = 1\ny = 2\n\nSUMMARY\ns", (["code:\n  x = 1\n  y = 2"], "s")), ("", ([], ""))):
            self.assertEqual(compacting.read(text), want, text)

    def test_a_changed_number_is_pointed_out(self):
        self.assertEqual(compacting.checked("It costs 40,000 by 12:30", "It costs 40,000 by 12:30."), "It costs 40,000 by 12:30")
        self.assertIn("not worded like this in the chat: 45,000", compacting.checked("It costs 45,000", "It costs 40,000"))

    def test_every_character_is_read_once(self):
        messages = [dict(role="user" if i % 2 else "assistant", content=f"<{i}>" + "x" * (i * 700)) for i in range(12)]
        pieces = compacting.parts(messages, 3000)
        self.assertLessEqual(max(map(len, pieces)), 3000)
        self.assertEqual("".join(pieces).count("x"), sum(i * 700 for i in range(12)))
        self.assertEqual(re.findall(r"<\d+>", "".join(pieces)), [f"<{i}>" for i in range(12)])


class Requests(unittest.TestCase):
    """What the model gets once a chat is compacted."""

    def setUp(self):
        self.brief = compacting.text(dict(keep="the port", kept="- It is 8443.", summary="We set up a server."))
        self.history = [dict(role="assistant" if i % 2 else "user", content=f"Message {i}. " + "filler " * 60) for i in range(40)]

    def test_the_summary_stands_in_for_the_older_messages(self):
        cfg = workspace.validate(dict(window=32768))
        short, count = workspace.compact("s", self.history, cfg, {}, 38, self.brief)
        self.assertEqual((count, len(short)), (38, 3))
        self.assertTrue(short[0]["content"].startswith(self.brief))
        self.assertEqual(short[1:], self.history[38:])
        again, _ = workspace.compact("s", [*self.history, dict(role="user", content="?!")], cfg, {}, 38, self.brief)
        self.assertTrue(again[0]["content"].startswith(self.brief))   # the same start, so a local model need not read it again

    def test_a_full_window_never_drops_what_was_kept(self):
        for window in (2048, 4096, 8192):
            for auto in (True, False):
                cfg = workspace.validate(dict(window=window, auto=auto))
                short, count = workspace.compact("s", self.history, cfg, {}, 4, self.brief, "Message 9")
                self.assertTrue(short[0]["content"].startswith(self.brief), (window, auto))
                self.assertEqual(short[-1], self.history[-1])
                if auto:
                    self.assertLessEqual(workspace.estimate("s", short), workspace.budget(cfg, {}))
        cfg = workspace.validate(dict(window=4096, auto=True))
        short, count = workspace.compact("s", self.history, cfg, {}, 4, self.brief, "Message 9")
        self.assertGreater(count, 10)
        self.assertIn("Message 9.", short[0]["content"])              # left out later, but it is about what must stay


class Compacting(Base):
    def setUp(self):
        super().setUp()
        store = self.app.store
        store.set_setting("auto_summary", False)
        store.set_setting("answer_quality", "fast")
        self.rid = self.route()["id"]
        self.cid = self.chat(self.rid)
        self.rows = []
        for i, text in enumerate(("The budget is ₹40,000.", "Noted.", "I like blue.", "Fine.", "Server port 8443, always.", "OK.", "Newest question", "Newest answer")):
            self.rows.append(store.add_message(self.cid, "assistant" if i % 2 else "user", text)["id"])
        self.calls, self.script = [], [ANSWER]

        def stream(profile, system, messages, cancel=None, options=None):
            self.calls.append((system, messages, options))
            answer = self.script.pop(0) if self.script else ANSWER
            if isinstance(answer, Exception):
                raise answer
            if callable(answer):
                answer = answer(cancel)
            yield "text", answer
        patcher = mock.patch.object(providers, "stream_chat", stream)
        patcher.start()
        self.addCleanup(patcher.stop)

    def do(self, action, **body):
        return self.c.post(f"/api/chats/{self.cid}/context", dict(action=action, **body))

    def compact(self, **body):
        status, out = self.do("compact", **body)
        self.assertEqual(status, 200, out)
        wait_for(lambda: self.cid not in self.app.compacting.now)
        return self.stats()

    def stats(self):
        return self.c.get(f"/api/chats/{self.cid}/stats")[1]["context"]

    def sent(self):
        store, profile = self.app.store, self.app.store.profile(self.rid)
        ctx = server.analysis.request_context(store, self.cid, profile)
        return server.prompt(store, self.cid, ctx, store.settings(), workspace.config(store.settings()))[1]

    def test_what_must_stay_is_there_even_if_the_model_forgets_it(self):
        self.script = ["KEEP\nNONE\n\nSUMMARY\nThey talked."]
        now = self.compact(keep="the server port")
        self.assertIn("What must not be lost, in the user's words:\nthe server port", self.calls[0][1][0]["content"])
        self.assertNotIn("Newest", self.calls[0][1][0]["content"])
        self.assertIn("Server port 8443, always.", now["brief"]["kept"])
        history = self.sent()
        self.assertEqual([m["content"] for m in history[1:]], ["Newest question", "Newest answer"])
        for words in ("the server port", "Server port 8443, always.", "They talked."):
            self.assertIn(words, history[0]["content"])
        self.assertEqual(len(self.app.store.messages(self.cid)), 8)       # the transcript is untouched

    def test_kept_lines_survive_every_later_compacting(self):
        self.compact(keep="the budget")
        for i in range(3):
            self.app.store.add_message(self.cid, "user", f"More {i}")
            self.app.store.add_message(self.cid, "assistant", f"Yes {i}")
            self.script = [f"SUMMARY\nVersion {i}"]
            now = self.compact()
            self.assertIn("The budget is ₹40,000.", now["brief"]["kept"])
            self.assertEqual((now["brief"]["keep"], now["brief"]["summary"]), ("the budget", f"Version {i}"))
        self.assertIn("The summary so far:\nVersion 1", self.calls[-1][1][0]["content"])
        self.assertNotIn("I like blue", self.calls[-1][1][0]["content"])  # only what is new is read again
        now = self.compact(keep="my favourite colour")                    # something new to keep: look in everything
        self.assertIn("I like blue", self.calls[-1][1][0]["content"])
        self.assertEqual(now["brief"]["keep"], "the budget\nmy favourite colour")
        self.assertIn("The budget is ₹40,000.", now["brief"]["kept"])

    def test_a_limit_on_history_keeps_the_summary(self):
        self.compact(keep="the budget")
        self.app.store.set_setting("context_messages", 1)
        self.assertIn("₹40,000", self.sent()[0]["content"])

    def test_long_chats_are_read_in_parts(self):
        self.app.store.set_setting("workspace", workspace.validate(dict(window=4096)))
        for i in range(8):
            self.app.store.add_message(self.cid, "assistant" if i % 2 else "user", f"Item {i} " + "word " * 500)
        self.script = [f"KEEP\n- fact {n}x\n\nSUMMARY\nUp to {n}" for n in "abcdefghijklmnop"]
        now = self.compact(keep="facts")
        self.assertGreater(len(self.calls), 2)
        self.assertIn("part 1 of", self.calls[0][1][0]["content"])
        self.assertIn("The summary so far:\nUp to a", self.calls[1][1][0]["content"])
        for n in "abc"[:len(self.calls)]:
            self.assertIn(f"fact {n}x", now["brief"]["kept"])

    def test_edit_and_undo(self):
        self.assertEqual(self.do("save", kept="", summary="x")[0], 409)
        self.compact(keep="the budget")
        self.assertEqual(self.do("save", kept="- Mine", summary="Also mine")[0], 200)
        self.assertIn("- Mine", self.sent()[0]["content"])
        for body in (dict(kept="", summary=" "), dict(kept="x" * 20000, summary="x"), dict(kept=4, summary="x")):
            self.assertEqual(self.do("save", **body)[0], 400)
        self.assertEqual(self.do("restore")[0], 200)
        self.assertEqual(len(self.sent()), 8)
        self.assertIsNone(self.stats()["brief"])

    def test_nothing_changes_when_it_goes_wrong(self):
        for bad in ("", providers.ProviderError("The model is not running.")):
            self.script = [bad]
            now = self.compact(keep="the budget")
            self.assertIsNone(now["brief"])
            self.assertTrue(now["compact_error"])
        self.assertIsNone(self.compact()["compact_error"])
        kept = self.stats()["brief"]
        started = threading.Event()

        def wait(cancel):
            started.set()
            cancel.wait(5)
            return "SUMMARY\nToo late"
        self.app.store.add_message(self.cid, "user", "one")
        self.app.store.add_message(self.cid, "assistant", "two")
        self.script = [wait]
        self.assertEqual(self.do("compact")[1]["compacting"], dict(part=1, of=1) if started.wait(3) else None)
        self.assertEqual(self.do("compact")[0], 409)                      # one at a time
        self.assertIn(self.cid, self.c.get("/api/state")[1]["compacting"])
        self.do("stop")
        wait_for(lambda: self.cid not in self.app.compacting.now)
        self.assertEqual((self.stats()["brief"], self.stats()["compact_error"]), (kept, None))

    def test_too_early_and_too_much(self):
        self.assertEqual(self.do("compact", recent=12)[0], 400)
        self.assertEqual(self.do("compact", keep="x" * 2001)[0], 400)
        self.app.store.set_setting("workspace", workspace.validate(dict(window=2048)))
        self.script = ["KEEP\n- " + "long " * 900 + "\n\nSUMMARY\ns"]
        self.assertIn("too much to keep", self.compact(keep="everything")["compact_error"])

    def test_local_only_material_stays_local(self):
        secret = self.chat(self.rid)
        self.app.store._exec("UPDATE chats SET stay_local=1 WHERE id=?", (secret,))
        self.app.store._exec("UPDATE messages SET derived_from=? WHERE id=?", (secret, self.rows[1]))
        self.script = ["SUMMARY\nSecret inside"]
        self.compact()
        self.assertIn("Secret inside", self.sent()[0]["content"])
        with mock.patch.object(providers, "trusted_local", lambda p: False):
            self.assertNotIn("Secret inside", str(self.sent()))
            self.app.store.add_message(self.cid, "user", "one")
            self.app.store.add_message(self.cid, "assistant", "two")
            self.script = ["SUMMARY\nPublic only"]
            self.compact()
        self.assertNotIn("Secret inside", str(self.calls[-1][1]))
        self.assertNotIn("Noted.", str(self.calls[-1][1]))
        self.app.store._exec("UPDATE chats SET stay_local=1 WHERE id=?", (self.cid,))
        with mock.patch.object(providers, "trusted_local", lambda p: False):
            self.assertEqual(self.do("compact")[0], 400)


class OldName(unittest.TestCase):
    def test_saved_summaries_and_the_picture_are_renamed_once(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.db")
            store = Store(path)
            cid = store.create_chat("Chat")["id"]
            mid = store.add_message(cid, "assistant", "I am Clanker.")["id"]
            store.db.execute("UPDATE chats SET summary='Clanker answered.'")
            store.db.execute("INSERT INTO pictures VALUES('clanker', x'01', 5)")
            store.set_setting("user_profile", dict(text="Asked Clanker for help"))
            store.db.execute("PRAGMA user_version=0")
            store.db.close()
            store = Store(path)
            self.assertEqual(store.chat(cid)["summary"], "Automata answered.")
            self.assertEqual([r["id"] for r in store._rows("SELECT id FROM pictures")], ["automata"])
            self.assertEqual(store.settings()["user_profile"]["text"], "Asked Automata for help")
            self.assertEqual(store.message(mid)["content"] if hasattr(store, "message") else store.messages(cid)[0]["content"], "I am Clanker.")
            store.db.execute("UPDATE chats SET summary='A chat about Clanker.'")
            store.db.close()
            store = Store(path)
            self.assertEqual(store.chat(cid)["summary"], "A chat about Clanker.")
            store.db.close()


if __name__ == "__main__":
    unittest.main()
