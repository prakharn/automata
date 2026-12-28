"""The guess at the user's next message: when it is made, what is thrown away, and how it looks."""
import threading
import unittest
from unittest.mock import patch

from core import next_message, providers
from core.chromium import executable
from test_automata import wait_for
from test_chat_commands import Menu as Browser, Served as Commands


def said(*pairs):
    return [dict(role=r, content=c) for r, c in pairs]


class Reading(unittest.TestCase):
    CHAT = said(("user", "Plan a trip"), ("assistant", "Goa or Kerala?"))

    def test_only_a_usable_guess_is_shown(self):
        for raw, want in (("kerala, 4 days", "kerala, 4 days"), ('User: "kerala"\nextra', "kerala"), ("NONE", ""), ("none.", ""), ("", ""),
                          ("plan a  trip", ""), ("I can help with that", ""), ("Would you like more?", ""), ("x" * 200, ""),
                          ('@tool {"tool":"list"}', ""), ("**go with goa**", "go with goa")):
            self.assertEqual(next_message.clean(raw, self.CHAT), want, raw)

    def test_long_chats_stay_small(self):
        chat = said(*[("user", "q " * 5000), ("assistant", "a " * 5000)] * 20, ("user", "last"), ("assistant", "START" + "b" * 9000 + "Shall I go on?"))
        text = next_message.prompt(chat)
        self.assertLess(len(text), 8000)
        self.assertIn("Shall I go on?", text)
        self.assertNotIn("secret", next_message.prompt(said(("user", "read this\n\n[a.txt · 1 KB]\nsecret"), ("assistant", "ok"))))


class Work(Commands):
    def setUp(self):
        super().setUp()
        self.app.store.set_setting("predict_next", True)

    def guess(self):
        status, found = self.c.post(f"/api/chats/{self.cid}/next", {})
        self.assertEqual(status, 200, found)
        return found["text"]

    def test_after_a_finished_reply(self):
        self.assertEqual(self.guess(), "")  # nothing to follow yet
        self.ask("plan a trip")
        self.script = ["kerala please"]
        self.assertEqual(self.guess(), "kerala please")
        self.assertEqual(self.calls[-1][0], next_message.GUIDE)
        self.assertEqual(self.calls[-1][2]["max_tokens"], 60)
        self.assertEqual(len(self.app.store.messages(self.cid)), 2)  # nothing is sent or saved

        self.app.store.set_setting("predict_next", False)
        self.calls.clear()
        self.assertEqual((self.guess(), self.calls), ("", []))
        self.app.store.set_setting("predict_next", True)
        self.app.store.update_chat(self.cid, stay_local=1)
        with patch.object(providers, "trusted_local", lambda p: False):
            self.assertEqual((self.guess(), self.calls), ("", []))

    def test_errors_stay_quiet_and_a_message_calls_it_off(self):
        self.ask("plan a trip")
        started, results = threading.Event(), []

        def reply(profile, system, history, cancel=None, options=None):
            if system != next_message.GUIDE:
                yield "text", "The real answer."
                return
            started.set()
            results.append(cancel.wait(10))
            yield "text", "too late"
        with patch.object(providers, "stream_chat", reply):
            thread = threading.Thread(target=lambda: results.append(self.guess()))
            thread.start()
            self.assertTrue(started.wait(10))
            self.ask("kerala")
            thread.join(10)
        self.assertEqual(results, [True, ""])

        def broken(*a, **k):
            raise providers.ProviderError("down", "network")
            yield
        with patch.object(providers, "stream_chat", broken):
            self.assertEqual(self.guess(), "")


@unittest.skipUnless(executable(), "needs Chromium")
class Screen(Browser):
    def setUp(self):
        super().setUp()
        self.app.store.set_setting("predict_next", True)

    def test_the_guess_in_the_message_box(self):
        page, guesses = self.page, ["kerala for four days, leaving on friday with my parents and two small children", "how much will it cost?", "third one"]

        def reply(profile, system, history, cancel=None, options=None):
            yield "text", guesses.pop(0) if system == next_message.GUIDE else "Goa or Kerala?"
        with patch.object(providers, "stream_chat", reply):
            page.fill("#composer", "")
            self.enter("plan a trip")
            page.wait_for_selector("#guess >> text=kerala for four days")
            self.assertEqual(page.input_value("#composer"), "")
            page.set_viewport_size(dict(width=375, height=800))
            page.wait_for_timeout(200)
            inside = page.evaluate("""() => { const g = document.querySelector('#guess').getBoundingClientRect(), t = document.querySelector('#composer').getBoundingClientRect();
                return g.bottom <= t.bottom + 1 && g.right <= t.right + 1 && document.documentElement.scrollWidth <= innerWidth }""")
            self.assertTrue(inside)
            page.set_viewport_size(dict(width=1280, height=800))
            page.focus("#composer")
            page.keyboard.type("x")
            self.assertEqual(page.locator("#guess").count(), 0)
            page.keyboard.press("Backspace")
            self.assertTrue(page.locator("#guess").is_visible())
            page.keyboard.press("Tab")
            self.assertEqual(page.input_value("#composer"), "kerala for four days, leaving on friday with my parents and two small children")
            self.assertEqual(page.locator("#guess").count(), 0)
            self.assertEqual(page.evaluate("document.activeElement.id"), "composer")
            page.keyboard.press("Enter")
            page.wait_for_selector("#guess >> text=how much will it cost?")
            page.locator("#guess button").click()
            self.assertEqual(page.input_value("#composer"), "how much will it cost?")
            page.fill("#composer", "ok")
            page.press("#composer", "Enter")
            page.wait_for_selector("#guess >> text=third one")
            page.focus("#composer")
            page.keyboard.press("Escape")
            self.assertEqual(page.locator("#guess").count(), 0)
            page.keyboard.press("Tab")  # with no guess, Tab moves on as usual
            self.assertNotEqual(page.evaluate("document.activeElement.id"), "composer")
        wait_for(lambda: not self.app.generations)


for name in [n for n in vars(Commands) if n.startswith("test_")]:
    setattr(Work, name, None)  # those run in their own file
for name in [n for n in vars(Browser) if n.startswith("test_")]:
    setattr(Screen, name, None)

if __name__ == "__main__":
    unittest.main()
