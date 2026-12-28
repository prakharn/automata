"""Reverse image search: which picture, what is asked first, and what the model gets back. Bing is a stand-in here."""
import base64
import json
import threading
import unittest
from unittest.mock import patch

from core import image_search, providers
from core.chromium import executable
from test_automata import Base, wait_for

ONE, TWO = "/9j/AAAA", "/9j/BBBB"
FOUND = image_search.report(1, "A lighthouse", [("Harbour at dusk", "https://example.org/harbour", "Size: 300 x 300")], [])


def bing(url):
    return "https://www.bing.com/ck/a?!&&p=1&u=a1" + base64.urlsafe_b64encode(url.encode()).decode().rstrip("=") + "&ntb=1"


class Parts(unittest.TestCase):
    def test_links_are_unwrapped(self):
        self.assertEqual(image_search.target(bing("https://example.org/a?b=1&c=ü")), "https://example.org/a?b=1&c=ü")
        self.assertEqual(image_search.target("https://example.org/x"), "https://example.org/x")
        for bad in (bing("/images/search?q=x"), bing("javascript:alert(1)"), bing("https://www.bing.com/x"), "", "javascript:x",
                    "https://www.bing.com/ck/a?u=a1%FF", "https://www.bing.com/ck/a?u=zz", "https://www.bing.com/search?q=1"):
            self.assertIsNone(image_search.target(bad), bad)
        cards = [dict(href=bing("https://e.org/"), title=" A \n page ", facts="Size: 3 x 3·19 KB")] * 2 + [dict(href="x")]
        self.assertEqual(image_search._listed(cards, 5), [("A page", "https://e.org/", "Size: 3 x 3 · 19 KB")])

    def test_only_bing_is_reachable(self):
        for url, ok in (("https://www.bing.com/a", True), ("https://th.bing.com/a", True), ("http://www.bing.com/a", False),
                        ("https://notbing.com/", False), ("https://bing.com.evil.org/", False), ("https://127.0.0.1/", False)):
            self.assertEqual(image_search._on_bing(url), ok, url)

    def test_which_requests_ask_for_it(self):
        for text in ("reverse image search this", "Reverse search it", "google this image", "search the web for this photo",
                     "find the original source of this", "find the source of this picture", "where is this image from?",
                     "where did this photo come from", "try google lens", "look up this picture"):
            self.assertEqual(bool(image_search.WANTED.search(text)), text != "find the original source of this", text)
        for text in ("find the text in this image", "describe this picture", "search for image formats", "what is in this photo?",
                     "reverse this string", "where is the cat in this picture"):
            self.assertFalse(image_search.WANTED.search(text), text)

    def test_picture_numbers(self):
        self.assertEqual([image_search.pick([ONE, TWO], a) for a in ("newest", "1", "Picture 2", "")], [2, 1, 2, 2])
        for bad in ("3", "0"):
            with self.assertRaises(ValueError):
                image_search.pick([ONE, TWO], bad)

    def test_nothing_found_is_said(self):
        self.assertIn("no matches found", image_search.report(1, "", [], []))


class Chats(Base):
    def setUp(self):
        super().setUp()
        self.calls, self.sent, self.script = [], [], []

        def reply(profile, system, history, cancel=None, options=None):
            self.calls.append(dict(system=system, last=history[-1]["content"]))
            yield "text", self.script.pop(0) if self.script else "Done."

        def find(image, number=1, cancel=None):
            self.sent.append((image, number))
            return FOUND
        for target, name, value in ((providers, "stream_chat", reply), (image_search, "find", find)):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.store = self.app.store
        self.store.set_setting("auto_summary", False)
        self.store.set_setting("answer_quality", "fast")
        self.main = self.route()
        self.store.set_setting("default_profile", self.main["id"])
        self.cid = self.chat(self.main["id"])
        self.assertEqual(self.store.settings()["workspace"].get("guard", "auto"), "auto")

    def ask(self, text, allow=None, **body):
        self.calls.clear()
        asked, over = [], threading.Event()

        def answer():
            while not asked and not over.wait(.02):
                gen = self.app.generations.get(self.cid)
                if gen and (pending := gen.pending):
                    asked.append(pending["request"])
                    self.c.post("/api/approval", dict(id=pending["id"], chat=self.cid, allow=allow))
        thread = threading.Thread(target=answer)
        thread.start()
        status, events = self.c.sse(f"/api/chats/{self.cid}/send", {"content": text, **body})
        over.set()
        thread.join()
        self.assertEqual(status, 200, events)
        wait_for(lambda: not self.app.generations)
        return events[-1][1]["message"], asked

    def test_a_plain_request_asks_then_searches(self):
        reply, asked = self.ask("reverse image search this", True, images=[ONE])
        self.assertEqual([(a["tool"], a["arg"], a["picture"]) for a in asked], [("image_search", "Picture 1", ONE)])
        self.assertEqual(self.sent, [(ONE, 1)])
        self.assertIn("https://example.org/harbour", self.calls[0]["last"])
        log = json.loads(reply["activity"])
        self.assertEqual([(a["tool"], a["arg"], a["detail"]) for a in log], [("image_search", "Picture 1", "1 pages show it, from Bing")])
        self.assertNotIn(ONE, reply["activity"])

    def test_no_means_nothing_is_sent(self):
        reply, asked = self.ask("reverse image search this", False, images=[ONE])
        self.assertEqual((len(asked), self.sent), (1, []))
        self.assertIn("declined", reply["content"])

    def test_the_model_can_pick_an_earlier_picture(self):
        _, asked = self.ask("Look at these", images=[ONE, TWO])
        self.assertEqual(asked, [])  # looking at a picture sends nothing anywhere
        self.script = ['@tool {"tool": "reverse_image_search", "arg": "1"}']
        self.ask("Who painted the first one?", True)
        self.assertEqual(self.sent, [(ONE, 1)])
        self.assertIn("numbered 1 to 2", self.calls[0]["system"])
        self.script = ['@tool {"tool": "image_search", "arg": "9"}']
        _, asked = self.ask("And that one?", True)
        self.assertEqual((asked, len(self.sent)), ([], 1))
        self.assertIn("this chat has 2", self.calls[-1]["last"])

    def test_not_offered_without_pictures_or_in_a_chat_that_stays_local(self):
        self.ask("hello")
        self.assertNotIn("image_search", self.calls[0]["system"])
        self.c.req("PATCH", f"/api/chats/{self.cid}", dict(stay_local=True))
        self.assertTrue(self.store.chat(self.cid)["stay_local"])
        _, asked = self.ask("reverse image search this", images=[ONE])
        self.assertEqual((asked, self.sent), ([], []))
        self.assertIn("stays local", self.calls[0]["system"])

    @unittest.skipUnless(executable(), "No system Chromium")
    def test_the_dialog_shows_the_picture(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as engine:
            browser = engine.chromium.launch(executable_path=executable(), args=["--disable-gpu"])
            page = browser.new_page(viewport=dict(width=390, height=800))
            page.set_default_timeout(8000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{self.app.port}/#/chat/{self.cid}/transcript")
            page.wait_for_selector("#composer")
            picture = page.evaluate("""() => { const c = document.createElement('canvas'); c.width = 300; c.height = 900;
                const x = c.getContext('2d'); x.fillStyle = '#48c'; x.fillRect(0, 0, 300, 900); return c.toDataURL('image/jpeg').split(',')[1] }""")
            page.evaluate("p => { const real = Workspace.payload; Workspace.payload = d => ({...real(d), images: [p]}) }", picture)
            page.fill("#composer", "google this image")
            page.press("#composer", "Enter")
            page.wait_for_function("() => document.querySelector('.ask-picture')?.naturalWidth === 300")
            self.assertIn("Bing (Microsoft)", page.locator(".tool-request").inner_text())
            self.assertEqual(self.sent, [])
            page.locator(".tool-request .hot").scroll_into_view_if_needed()
            box = page.locator(".tool-request .hot").bounding_box()
            self.assertLessEqual(box["y"] + box["height"], 800)
            page.get_by_role("button", name="Send to Bing").click()
            page.wait_for_function("() => !S.stream && S.data.messages.at(-1).status === 'ok'")
            self.assertEqual(self.sent, [(picture, 1)])
            page.locator(".activity summary").click()
            self.assertIn("Picture 1", page.locator(".activity").inner_text())
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
