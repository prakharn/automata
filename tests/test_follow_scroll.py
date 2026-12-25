"""Scrolling a chat while a reply is being written, in a real Chromium with real wheel events."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time
import unittest

from core.chromium import executable
from test_automata import Base

THINK = " ".join(f"Thought {n} looks at angle {n * 7} of it." for n in range(1, 1200))
REPLY = "\n\n".join(f"## Section {n}\n\n" + " ".join(f"Sentence {n}.{k} fills the line." for k in range(14))
                    for n in range(1, 200))


class Slow(BaseHTTPRequestHandler):
    """Writes until the test sets `ended`. A message with THINK gets thoughts only."""
    ended = threading.Event()

    def log_message(self, *args):
        pass

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        ask = str(req["messages"][-1]["content"])
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        key, text = ("reasoning_content", THINK) if "THINK" in ask else ("content", REPLY)
        try:
            for i in range(0, len(text) if "GO" in ask else 0, 12):
                if self.ended.is_set():
                    break
                self.part({key: text[i:i + 12]})
                time.sleep(.01)
            self.part({"content": "\n\nThe end."}, "stop")
            self.wfile.write(b"data: [DONE]\n\n")
        except (BrokenPipeError, ConnectionResetError):
            pass

    def part(self, delta, finish=None):
        body = dict(choices=[dict(index=0, delta=delta, finish_reason=finish)])
        self.wfile.write(b"data: " + json.dumps(body).encode() + b"\n\n")
        self.wfile.flush()


@unittest.skipUnless(executable(), "No system Chromium")
class FollowScroll(Base):
    edit = None  # lets a one-off check run the page with changed code

    def setUp(self):
        super().setUp()
        from playwright.sync_api import sync_playwright
        Slow.ended.clear()
        self.model = ThreadingHTTPServer(("127.0.0.1", 0), Slow)
        threading.Thread(target=self.model.serve_forever, daemon=True).start()
        self.addCleanup(self.model.server_close)
        self.addCleanup(self.model.shutdown)
        self.addCleanup(Slow.ended.set)
        route = self.route(base_url=f"http://127.0.0.1:{self.model.server_address[1]}/v1", model="slow")
        self.cid = self.chat(route["id"])
        engine = sync_playwright().start()
        self.addCleanup(engine.stop)
        browser = engine.chromium.launch(executable_path=executable(), args=["--disable-gpu"])
        self.addCleanup(browser.close)
        self.page = browser.new_page(viewport=dict(width=1300, height=800))
        if self.edit:
            self.page.route("**/app.js*", self.edit)
        self.open()

    def open(self):
        self.page.goto(f"http://127.0.0.1:{self.app.port}/#/chat/{self.cid}/transcript")
        self.page.wait_for_selector("#composer")

    def send(self, text, chars):
        self.page.fill("#composer", text)
        self.page.press("#composer", "Enter")
        self.grown(chars)

    def grown(self, chars):
        self.page.wait_for_function(
            "n => { const m = S.data?.messages.at(-1); return m && (m.content + (m.thinking || '')).length > n }", arg=chars)

    def at(self):
        return self.page.evaluate("[scrollY, transcriptEnd(), S.data.messages.at(-1).content.length]")

    def wheel(self, dy, x=600, y=300):
        self.page.mouse.move(x, y)
        self.page.mouse.wheel(0, dy)

    def stays(self, read, ms=900):
        """Every position seen while the reply keeps growing."""
        self.page.wait_for_timeout(250)
        seen = set()
        for _ in range(ms // 30):
            seen.add(round(self.page.evaluate(read)))
            self.page.wait_for_timeout(30)
        return seen

    def test_scrolling_up_holds_and_returning_follows(self):
        self.send("GO", 3000)
        y, end, _ = self.at()
        self.assertGreater(end, 300)
        self.assertLess(abs(y - end), 90)  # it follows from the start
        for notch in (-40, -100):
            self.wheel(notch)
            seen = self.stays("scrollY")
            self.assertEqual(len(seen), 1, seen)
            y, end, _ = self.at()
            self.assertGreater(end - y, 60 - notch)  # the reply went on growing below
            self.wheel(20000)  # back to the end
            self.page.wait_for_timeout(500)
            y, end, _ = self.at()
            self.assertLess(abs(y - end), 90)
        self.wheel(-600)
        held = self.stays("scrollY", 300)
        Slow.ended.set()  # the reply ending doesn't move the page either
        self.page.wait_for_function("() => !S.stream && S.data?.messages.at(-1)?.status === 'ok'")
        self.assertEqual(self.stays("scrollY", 600), held)

    def test_thinking_box(self):
        self.send("GO THINK", 5000)
        box = "document.querySelector('.thinking[open] .thinking-body')"
        r = self.page.evaluate(f"(() => {{ const r = {box}.getBoundingClientRect(); return [r.left + 60, r.top + 40] }})()")
        gap = f"{box}.scrollHeight - {box}.clientHeight - {box}.scrollTop"
        self.assertLess(self.page.evaluate(gap), 40)
        self.wheel(-20, *r)
        seen = self.stays(box + ".scrollTop")
        self.assertEqual(len(seen), 1, sorted(seen))
        self.assertGreater(self.page.evaluate(gap), 40)

    def test_after_reopening_the_chat_mid_reply(self):
        self.send("GO", 1500)
        self.open()
        self.page.reload()
        self.grown(3000)
        self.wheel(-300)
        self.page.wait_for_timeout(250)
        size, y = self.at()[2], self.at()[0]
        self.page.evaluate("refresh()")  # what any change elsewhere in the app triggers
        self.page.wait_for_timeout(150)
        self.assertGreaterEqual(self.at()[2], size)
        self.assertEqual(self.stays("scrollY", 600), {round(y)})


if __name__ == "__main__":
    unittest.main()
