"""The row under the message box, in a real Chromium: nothing may stick out, whatever the width and the names in it."""
import os
import tempfile
import unittest

from core import workspace
from core.chromium import executable
from test_automata import Base

WIDTHS = (320, 375, 480, 600, 704, 706, 720, 740, 760, 780, 800, 850, 900, 990, 1050, 1100, 1150, 1199, 1200, 1240, 1280, 1366, 1440, 1536, 1700, 1920)
NAMES = (("", "qwen"), ("Margin", "basalt · unbound-1.4"), ("Professor of long names", "a provider · with-a-very-long-model-name-70b-instruct"))
FIT = """([who, model]) => {
    const bar = document.querySelector('.composer-bar'), box = bar.closest('.composer-box').getBoundingClientRect(), out = [];
    const name = bar.querySelector('.who-btn>span:last-child');
    // As much as can be switched on at once: research or a swarm, and a persona.
    const on = bar.querySelector('.research-btn') || bar.querySelector('.swarm-btn');
    if (on) on.setAttribute('aria-pressed', 'true');
    bar.querySelector('.who-btn')?.classList.toggle('idle', !who);
    if (name) name.textContent = who || 'Me';
    bar.querySelector('.routepick span').textContent = model;
    const seen = [...bar.children].filter(e => e.checkVisibility() && e.type !== 'file' && e.getBoundingClientRect().width);
    for (const e of seen) {
      const r = e.getBoundingClientRect(), what = e.className + ' ' + Math.round(r.left - box.left) + '-' + Math.round(r.right - box.left);
      if (r.left < box.left || r.right > box.right || r.bottom > box.bottom + 1) out.push('outside the box: ' + what);
      for (const o of seen) {
        const q = o.getBoundingClientRect();
        if (o !== e && r.left < q.right - 2 && q.left < r.right - 2 && r.top < q.bottom - 1 && q.top < r.bottom - 1) out.push('overlap: ' + what);
      }
    }
    if (bar.querySelector('.routepick').getBoundingClientRect().width < 34) out.push('the model button is too small');
    if (bar.offsetHeight > 72) out.push('more than one line: ' + bar.offsetHeight);
    return out;
  }"""


@unittest.skipUnless(executable(), "No system Chromium")
class ComposerFit(Base):
    maxDiff = None

    def test_nothing_sticks_out(self):
        self.app.store.set_setting("auto_summary", False)
        self.app.store.set_setting("answer_quality", "fast")
        route = self.route()
        self.app.store.set_setting("default_profile", route["id"])
        cid = self.chat(route["id"])
        self.say(cid, "Hello")
        with tempfile.TemporaryDirectory() as folder:
            folder = os.path.realpath(folder)
            self.app.store.set_setting("workspace", workspace.validate(dict(folder=folder, files="write")))
            task = self.c.post("/api/chats", dict(project=folder, profile_id=route["id"]))[1]["chat"]["id"]
            found = self.measure(("#/", f"#/chat/{cid}/transcript", "#/code/" + task))
        self.assertEqual(found, [])

    def measure(self, places):
        from playwright.sync_api import sync_playwright
        found = []
        with sync_playwright() as engine:
            browser = engine.chromium.launch(executable_path=executable(), args=["--disable-gpu"])
            page = browser.new_page()
            page.set_default_timeout(8000)
            page.on("pageerror", lambda e: found.append(str(e)))
            for where in places:
                page.set_viewport_size(dict(width=1280, height=800))
                page.goto(f"http://127.0.0.1:{self.app.port}/{where}")
                page.wait_for_selector(".composer-bar .send")
                for width in WIDTHS:
                    page.set_viewport_size(dict(width=width, height=800))
                    for names in NAMES:
                        found += [f"{where} {width} {names[0] or '-'}: {x}" for x in page.evaluate(FIT, names)]
            browser.close()
        return found


if __name__ == "__main__":
    unittest.main()
