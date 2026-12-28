"""The + menu of the message box, and compacting from Stats, /compact and plain words, in a real Chromium."""
import threading
import unittest
from unittest import mock

from core import providers
from core.chromium import executable
from test_automata import Base

ANSWER = "KEEP\n- The budget is ₹40,000.\n\nSUMMARY\nA laptop is being chosen."


@unittest.skipUnless(executable(), "No system Chromium")
class Page(Base):
    def setUp(self):
        super().setUp()
        from playwright.sync_api import sync_playwright
        store = self.app.store
        store.set_setting("auto_summary", False)
        store.set_setting("answer_quality", "fast")
        rid = self.route()["id"]
        store.set_setting("default_profile", rid)
        self.cid = self.chat(rid)
        for i in range(10):
            store.add_message(self.cid, "assistant" if i % 2 else "user", "The budget is ₹40,000." if i == 2 else f"Message {i} " + "word " * 300)
        self.asked, self.go = [], threading.Event()
        self.go.set()

        def stream(profile, system, messages, cancel=None, options=None):
            self.asked.append((system, messages))
            while not self.go.wait(.05):
                if cancel.is_set():
                    return
            yield "text", ANSWER if "compact a long chat" in system else "Fine."
        patcher = mock.patch.object(providers, "stream_chat", stream)
        patcher.start()
        self.addCleanup(patcher.stop)
        engine = sync_playwright().start()
        self.addCleanup(engine.stop)
        browser = engine.chromium.launch(executable_path=executable(), args=["--disable-gpu"])
        self.addCleanup(browser.close)
        self.page = browser.new_page(viewport=dict(width=1440, height=900))
        self.page.set_default_timeout(8000)
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.goto(f"http://127.0.0.1:{self.app.port}/#/chat/{self.cid}/transcript")
        self.page.wait_for_selector(".composer-bar .send")

    def tearDown(self):
        self.assertEqual(self.errors, [])
        super().tearDown()

    def say_it(self, text):
        self.page.fill("#composer", text)
        self.page.press("#composer", "Enter")

    def test_one_menu_and_little_else(self):
        page = self.page
        shown = lambda: page.evaluate("[...document.querySelectorAll('.composer-bar > *')].filter(e => e.type !== 'file' && e.checkVisibility() && e.offsetWidth && !e.matches('.bar-gap')).map(e => e.getAttribute('aria-label').split(':')[0])")
        self.assertEqual(shown(), ["Add files and tools", "Model", "Voice conversation", "Send"])
        page.click(".plus-btn")
        names = page.locator("#popover button").all_inner_texts()
        for name in ("Attach files", "Web research", "Who answers", "Context window", "Skills & add-ons", "Commands"):
            self.assertIn(name, names)
        menu, button = page.locator("#popover").bounding_box(), page.locator(".plus-btn").bounding_box()
        self.assertLessEqual(menu["y"] + menu["height"], button["y"])
        page.click(".plus-btn")                                       # again closes it
        self.assertFalse(page.locator("#popover").is_visible())
        page.click(".plus-btn")
        page.locator("#popover button", has_text="Web research").click()
        self.assertIn("Web research", page.locator(".research-btn").inner_text())
        page.click(".plus-btn")
        self.assertEqual(page.locator("#popover button[aria-pressed=true]").inner_text(), "Web research")
        page.keyboard.press("Escape")
        page.click(".research-btn")
        self.assertFalse(page.locator(".research-btn").is_visible())
        page.click(".plus-btn")
        page.locator("#popover button", has_text="Commands").click()
        page.wait_for_selector("#slash-list button")

    def test_compact_from_stats_check_and_undo(self):
        page = self.page
        page.click("#stats-toggle")
        page.click("[data-compact=open]")
        page.fill("#compact-form [name=keep]", "the budget")
        self.go.clear()
        page.click("#compact-form .hot")
        page.wait_for_selector("#compact-line:not([hidden])")
        self.assertIn("Compacting", page.locator(".compact-box").inner_text())
        self.go.set()
        page.wait_for_selector("#compact-form [name=kept]")            # shown, so it can be checked
        self.assertIn("The budget is ₹40,000.", page.input_value("#compact-form [name=kept]"))
        page.fill("#compact-form [name=summary]", "My own words.")
        page.click("#compact-form .hot")
        page.wait_for_selector("#compact-form", state="hidden")
        page.wait_for_selector("text=8 older messages compacted")
        self.assertIn("the budget", page.locator(".stat-note.keep").inner_text())
        self.assertFalse(page.locator("#compact-line").is_visible())
        self.say_it("Go on")
        page.wait_for_function("() => !S.stream && S.data?.messages.length === 12")
        first = self.asked[-1][1][0]["content"]
        self.assertIn("The budget is ₹40,000.", first)
        self.assertIn("My own words.", first)
        self.assertNotIn("Message 1 ", first)
        page.click("[data-compact=undo]")
        page.wait_for_selector("[data-compact=undo]", state="detached")
        self.assertEqual(self.app.store._rows("SELECT * FROM compacted"), [])

    def test_news_while_the_request_is_on_its_way(self):
        page = self.page
        page.evaluate('''() => { const real = window.fetch; window.fetch = async (url, o) => {
            if (!String(o?.body).includes('"compact"')) return real(url, o);
            Stats.notice(); await new Promise(r => setTimeout(r, 300)); Stats.notice();
            const old = {...S.state, compacting: {}}, res = await real(url, o);
            setTimeout(() => { S.state = old; Stats.notice(); }, 20);
            return res; } }''')
        self.go.clear()
        self.say_it("/compact keep the budget")
        page.wait_for_timeout(1200)
        self.go.set()
        page.wait_for_selector("#compact-form [name=kept]")
        self.assertEqual(page.input_value("#composer"), "")

    def test_compact_in_words(self):
        page = self.page
        for text, keep in (("/compact keep the budget", "the budget"), ("Compact this chat, but keep the first numbers", "the first numbers")):
            self.say_it(text)
            page.wait_for_selector("#compact-form [name=kept]")
            self.assertIn(f"in the user's words:\n{keep}\n", self.asked[-1][1][0]["content"])
            page.click("#compact-form .flat")
        self.assertEqual(len(self.app.store.messages(self.cid)), 10)   # neither was sent as a message
        self.say_it("/compact")
        page.wait_for_selector("#compact-form [name=keep]")
        self.assertIn("the budget", page.locator("#compact-form small").inner_text())


for name in [n for n in vars(Base) if n.startswith("test_")]:
    setattr(Page, name, None)

if __name__ == "__main__":
    unittest.main()
