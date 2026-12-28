"""/ commands and "ultrathink" in ordinary chats: what the model gets, and the menu in a real browser."""
import base64
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core import commands, providers, workspace
from core.chromium import executable
from test_automata import Base, wait_for


class Reading(unittest.TestCase):
    def test_commands_and_files(self):
        self.assertEqual(commands.read("/plan a trip"), ("plan", False))
        self.assertEqual(commands.read("/PLAN\nUltrathink this"), ("plan", True))
        for text in ("/planning notes", "make a /plan", "/etc/hosts what is this", "ultrathinking"):
            self.assertEqual(commands.read(text), (None, False), text)
        self.assertEqual(commands.typed("look at this\n\n[notes.txt · 1 KB]\nultrathink"), "look at this")
        self.assertEqual(commands.typed("[notes.txt]\nultrathink"), "")
        self.assertEqual(commands.typed("ultrathink\n\nabout this"), "ultrathink\n\nabout this")


class Effort(unittest.TestCase):
    def test_claude_models_without_the_top_level_get_high(self):
        tried = []

        class Client:
            @property
            def beta(self):
                return self
            messages = beta

            def stream(self, **request):
                tried.append(request.get("output_config"))
                error = providers.anthropic.BadRequestError.__new__(providers.anthropic.BadRequestError)
                error.message = "this effort level is not supported" if len(tried) < 3 else "other"
                error.status_code, error.body = 400, None
                raise error
        with patch.object(providers, "_claude_client", lambda profile: Client()), self.assertRaises(providers.ProviderError):
            list(providers._claude_stream(dict(model="claude-x", name="C", kind="anthropic", base_url=""), "s",
                                          [dict(role="user", content="hi")], None, dict(effort="max")))
        self.assertEqual(tried, [{"effort": "max"}, {"effort": "high"}, None])


class Served(Base):
    def setUp(self):
        super().setUp()
        self.calls, self.script = [], []
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()

        def reply(profile, system, history, cancel=None, options=None):
            self.calls.append((system, history, options or {}))
            yield "text", self.script.pop(0) if self.script else "Fine."
        patcher = patch.object(providers, "stream_chat", reply)
        patcher.start()
        self.addCleanup(patcher.stop)
        store = self.app.store
        store.set_setting("auto_summary", False)
        store.set_setting("workspace", workspace.validate(dict(folder=str(self.folder), files="write", shell=True, terminal=True)))
        self.cid = self.chat(self.route()["id"])

    def ask(self, text, **body):
        self.calls.clear()
        status, events = self.c.sse(f"/api/chats/{self.cid}/send", {"content": text, **body})
        self.assertEqual(status, 200, events)
        wait_for(lambda: not self.app.generations)
        return events[-1][1]["message"]

    def test_plan_changes_nothing_and_build_can(self):
        self.script = ['@tool {"tool":"shell","arg":"touch made"}', "1. Step"]
        reply = self.ask("/plan tidy the folder")
        self.assertIn("Only plan", self.calls[0][0])
        self.assertNotIn("- shell: run", self.calls[0][0])
        self.assertNotIn("- create:", self.calls[0][0].split("Not available")[0])
        self.assertEqual(reply["content"], "1. Step")
        self.assertFalse((self.folder/"made").exists())
        self.script = ['@tool {"tool":"shell","arg":"touch made && echo hello"}', "Done."]
        reply = self.ask("/build Carry out the plan above.")
        self.assertIn("carry out the plan", self.calls[0][0])
        self.assertTrue((self.folder/"made").exists())
        entry = json.loads(reply["activity"])[0] if isinstance(reply["activity"], str) else reply["activity"][0]
        self.assertIn("hello", entry["output"])  # what /diff shows
        self.ask("thanks")
        self.assertNotIn("carry out the plan", self.calls[0][0])

    def test_review_and_retry_keep_the_limits(self):
        self.ask("/review")
        self.assertNotIn("- shell: run", self.calls[0][0])
        self.calls.clear()
        status, _ = self.c.sse(f"/api/chats/{self.cid}/retry", {})
        self.assertEqual(status, 200)
        self.assertIn("critically", self.calls[0][0])
        self.assertNotIn("- shell: run", self.calls[0][0])

    def test_ultrathink_lasts_one_message_and_ignores_files(self):
        self.app.store.set_setting("show_thinking", False)
        self.ask("ultrathink: is this right?")
        system, _, options = self.calls[-1]  # a search may be planned first, with a small call of its own
        self.assertEqual((options["effort"], options["thinking"]), ("max", True))
        self.assertIn("most careful thinking", system)
        self.ask("and this?", files=[dict(name="a.txt", detail="", text="ultrathink")])
        system, _, options = self.calls[-1]
        self.assertIsNone(options.get("effort"))
        self.assertFalse(options["thinking"])
        self.assertNotIn("most careful thinking", system)

    def test_ultrathink_in_code(self):
        _, made = self.c.post("/api/chats", dict(project=str(self.folder), profile_id=self.app.store.chat(self.cid)["profile_id"]))
        self.cid = made["chat"]["id"]
        self.ask("ultrathink about the bug")
        self.assertEqual(self.calls[0][2]["effort"], "max")


@unittest.skipUnless(executable(), "No system Chromium")
class Menu(Served):
    def setUp(self):
        super().setUp()
        from playwright.sync_api import sync_playwright
        self.app.store.set_setting("default_profile", self.app.store.chat(self.cid)["profile_id"])
        engine = sync_playwright().start()
        self.addCleanup(engine.stop)
        browser = engine.chromium.launch(executable_path=executable(), args=["--disable-gpu"])
        self.addCleanup(browser.close)
        self.page = browser.new_page(viewport=dict(width=1300, height=800))
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.open("#/")

    def tearDown(self):
        self.assertEqual(self.errors, [])
        super().tearDown()

    def open(self, where):
        self.page.goto(f"http://127.0.0.1:{self.app.port}/{where}")
        self.page.wait_for_selector("#composer")

    def enter(self, text):
        self.page.fill("#composer", text)
        self.page.press("#composer", "Escape")  # close the menu, as someone typing it all would not need it
        self.page.press("#composer", "Enter")

    def test_menu_plan_goal_and_the_rest(self):
        page = self.page
        page.fill("#composer", "/")
        names = page.locator("#slash-list b").all_inner_texts()
        for name in ("/goal", "/plan", "/build", "/review", "/use", "/map", "/test", "/diff", "/new", "/project",
                     "/stop", "/model", "/permissions", "/compact", "/help"):
            self.assertIn(name, names)
        box = page.locator("#slash-list").bounding_box()
        self.assertGreaterEqual(box["y"], 0)
        covered = page.evaluate("""() => [...document.querySelectorAll('#slash-list button')].slice(0, 5).filter(b => {
            const r = b.getBoundingClientRect();
            return [.1, .5, .9].some(x => !document.elementsFromPoint(r.left + r.width * x, r.top + r.height / 2)[0].closest('#slash-list'));
        }).length""")
        self.assertEqual(covered, 0)
        # The title ignores the mouse, so also compare what is painted on top.
        self.assertEqual(page.evaluate("getComputedStyle(document.querySelector('.home .composer')).zIndex"), "2")
        page.fill("#composer", "/pl")
        page.press("#composer", "Enter")
        self.assertEqual(page.input_value("#composer"), "/plan ")
        page.keyboard.type("a picnic, ultrathink")
        self.assertTrue(page.locator("#think-note").is_visible())
        page.press("#composer", "Enter")
        page.wait_for_function("() => !S.stream && S.data?.messages.at(-1)?.status === 'ok'")
        self.assertEqual(self.calls[0][2]["effort"], "max")
        self.assertIn("Only plan", self.calls[0][0])
        self.assertFalse(page.locator("#think-note").is_visible())
        cid = page.evaluate("S.chatId")

        self.enter("/goal Keep it under 500 rupees")
        page.wait_for_function("() => !S.stream && S.data?.messages.length === 4 && S.data.messages.at(-1).status === 'ok'")
        self.assertEqual(self.app.store.note(cid)["body"], "Goal: Keep it under 500 rupees")
        page.wait_for_function("() => S.notes[S.chatId].value === 'Goal: Keep it under 500 rupees'")
        self.enter("/goal")  # change it in the dialog, with a draft waiting in the message box
        self.assertEqual(page.input_value("#task-text"), "Keep it under 500 rupees")
        page.fill("#task-text", "Keep it under 300 rupees")
        page.locator("#code-form .hot").click()
        page.wait_for_function("() => !S.stream && S.data?.messages.length === 6 && S.data.messages.at(-1).status === 'ok'")
        self.assertEqual(self.app.store.note(cid)["body"], "Goal: Keep it under 300 rupees")
        self.enter("what should we buy?")
        page.wait_for_function("() => !S.stream && S.data?.messages.length === 8 && S.data.messages.at(-1).status === 'ok'")
        self.assertIn("Goal: Keep it under 300", self.calls[-1][0])

        self.enter("/etc/hosts what is this file?")  # a path, not a command
        page.wait_for_function("() => !S.stream && S.data?.messages.length === 10 && S.data.messages.at(-1).status === 'ok'")
        self.assertIn("/etc/hosts what", self.calls[-1][1][-1]["content"])
        self.enter("/diff")
        self.assertIn("No commands run", page.locator("dialog").first.inner_text())
        page.keyboard.press("Escape")
        self.enter("/help")
        self.assertIn("ultrathink", page.locator("dialog").first.inner_text())
        page.keyboard.press("Escape")
        self.enter("/new who won?")
        page.wait_for_function("() => S.view !== 'chat'")
        page.wait_for_function("() => document.getElementById('composer')?.value === 'who won?'")

    def test_from_the_home_page(self):
        page = self.page
        self.enter("/plan")
        self.assertEqual(page.evaluate("S.view === 'chat'"), False)
        self.enter("/goal Learn to juggle")
        page.wait_for_function("() => S.view === 'chat' && S.notes[S.chatId]?.value === 'Goal: Learn to juggle'")
        self.enter("/test")
        page.wait_for_function("() => S.coding && document.getElementById('composer')?.value === '/test '")

    def test_ultrathink_colours_line_up_with_the_text_box(self):
        """Without its colours, the coloured copy must look like the text box it covers."""
        page = self.page
        reader = page.context.browser.new_page()  # compares two screenshots; the app's page may not load data: images

        def difference(one, two):
            """The largest change in any colour of any pixel, 0 to 255. Edge smoothing alone stays small."""
            return reader.evaluate("""async pair => {
                const [a, b] = await Promise.all(pair.map(async data => {
                    const img = new Image(); img.src = 'data:image/png;base64,' + data; await img.decode();
                    const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
                    const x = c.getContext('2d'); x.drawImage(img, 0, 0);
                    return x.getImageData(0, 0, c.width, c.height).data;
                }));
                if (a.length !== b.length) return 999;
                let most = 0;
                for (let i = 0; i < a.length; i++) most = Math.max(most, Math.abs(a[i] - b[i]));
                return most;
            }""", [base64.b64encode(shot).decode() for shot in (one, two)])
        _, made = self.c.post("/api/chats", dict(project=str(self.folder)))
        long = "Please ultrathink about this: " + "wrapping words of several lengths, " * 30 + "\n\nULTRATHINK again\n"
        for width in (1300, 375):
            page.set_viewport_size(dict(width=width, height=800))
            for where in ("#/", f"#/chat/{self.cid}/transcript", "#/code/" + made["chat"]["id"]):
                self.open(where)
                page.reload()
                page.wait_for_selector("#composer")
                page.wait_for_timeout(1200)  # the entrance animation
                for text in ("ultrathink", long):
                    page.fill("#composer", text)
                    for top in (0, 60):
                        page.evaluate("top => { const c = $('composer'); c.style.transition = 'none'; c.scrollTop = top }", top)
                        page.wait_for_timeout(60)
                        self.assertEqual(page.locator("#composer-ink .ultra").count(), 2 if text == long else 1)
                        box = page.locator("#composer")
                        page.add_style_tag(content="#composer-ink .ultra{background:none!important;color:inherit!important;"
                                                   "-webkit-text-fill-color:currentColor!important;animation:none!important}")
                        copy = box.screenshot()
                        page.evaluate("$('composer-ink').style.marginLeft = '1px'")
                        shifted = box.screenshot()
                        page.evaluate("$('composer-ink').style.marginLeft = ''; document.head.lastElementChild.remove(); $('composer-ink').hidden = true; $('composer').classList.remove('inked')")
                        real = box.screenshot()
                        self.assertLess(difference(copy, real), 75, (width, where, text[:12], top))
                        self.assertGreater(difference(shifted, real), 100, (width, where, text[:12], top))
                        page.evaluate("autosize($('composer'))")
        page.fill("#composer", "ultrathink")
        page.evaluate("document.querySelector('.ink-wrap').style.width = '200px'")
        page.wait_for_function("() => $('composer-ink').clientWidth === $('composer').clientWidth && $('composer').clientWidth <= 200")
        page.fill("#composer", "ultrathin")
        self.assertFalse(page.evaluate("$('composer').classList.contains('inked')"))
        self.assertTrue(page.evaluate("$('composer-ink').hidden"))

    def test_sent_message_and_shimmer(self):
        page = self.page
        page.fill("#composer", "ultrathink")
        moving = "getComputedStyle(document.querySelector('#composer-ink .ultra')).backgroundPosition"
        first = page.evaluate(moving)
        page.wait_for_timeout(300)
        page.keyboard.type(" now")
        self.assertNotEqual(first, page.evaluate(moving))
        clock = page.evaluate("[document.querySelector('#composer-ink .ultra').getAnimations()[0].currentTime, document.timeline.currentTime]")
        self.assertAlmostEqual(clock[0], clock[1], delta=1)  # typing doesn't restart it
        page.fill("#composer", "ultrathink <b>now</b>")
        page.press("#composer", "Enter")
        page.wait_for_function("() => !S.stream && S.data?.messages.at(-1)?.status === 'ok'")
        self.assertEqual(page.locator(".message.question .ultra").all_inner_texts(), ["ultrathink"])
        self.assertIn("ultrathink <b>now</b>", page.locator(".message.question .body").inner_text())
        self.assertEqual(page.evaluate("getComputedStyle(document.querySelector('.question .ultra')).animationPlayState"), "paused")
        self.assertEqual(page.evaluate("userText('hi\\n\\n[a.txt]\\nultrathink')"), "hi\n\n[a.txt]\nultrathink")
        page.emulate_media(reduced_motion="reduce")
        page.fill("#composer", "ultrathink")
        self.assertEqual(page.evaluate("document.querySelector('#composer-ink .ultra').getAnimations().length"), 0)

    def test_phone_width(self):
        self.page.set_viewport_size(dict(width=375, height=800))
        self.open("#/chat/" + self.cid + "/transcript")
        self.page.fill("#composer", "/")
        box = self.page.locator("#slash-list").bounding_box()
        self.assertGreaterEqual(box["x"], 0)
        self.assertLessEqual(box["x"] + box["width"], 375)
        self.assertGreaterEqual(box["y"], 0)
        self.assertFalse(self.page.evaluate("document.documentElement.scrollWidth > innerWidth"))


for name in [n for n in vars(Served) if n.startswith("test_")]:
    setattr(Menu, name, None)  # those run once, in Served

if __name__ == "__main__":
    unittest.main()
