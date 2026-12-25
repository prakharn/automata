import json
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from core import ui_checks

# A countdown that survives a reload: enough to exercise every kind of step.
CLOCK = """
const $ = id => document.getElementById(id), log = document.querySelector('.log');
const show = () => {
  const end = Number(localStorage.end); if (!end) return;
  const left = Math.ceil((end - Date.now()) / 1000);
  $('left').textContent = left > 0 ? left : 'Finished';
  log.innerHTML = '<li>Started at ' + localStorage.from + '</li>';
};
$('start').onclick = () => { localStorage.from = $('from').value; localStorage.end = Date.now() + $('from').value * 1000; show(); };
setInterval(show, 250); show();
"""


class StaticChecks(unittest.TestCase):
    def test_test_author_cannot_copy_the_implementation(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "index.html").write_text(
                '<button id="add" onclick="wrong()">Add</button>'
                '<script>function wrong(){return 10}</script><output id="count">0</output>'
            )
            prompts = []
            ui_checks.steps_for(folder, "index.html", lambda html: prompts.append(html) or "{}")
            self.assertIn('id="add"', prompts[0])
            self.assertNotIn("wrong", prompts[0])
            self.assertNotIn("10", prompts[0])

    def test_action_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "index.html").write_text("<button>Demo</button>")
            for raw in ("{}", '{"steps":[["eval","alert(1)"]]}', '{"steps":[["advance",-1]]}'):
                self.assertFalse(ui_checks.steps_for(folder, "index.html", lambda html: raw))

    @unittest.skipUnless(
        shutil.which("chromium") or shutil.which("google-chrome"), "No system Chromium"
    )
    def test_page_with_a_clock(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "static").mkdir()
            Path(folder, "tests").mkdir()
            Path(folder, "static", "count.css").write_text("body{font:16px sans-serif}")
            Path(folder, "static", "count.js").write_text(CLOCK)
            Path(folder, "static", "count.html").write_text(
                '<!doctype html><html lang="en"><link rel="stylesheet" href="/count.css"><title>Count</title>'
                '<input id="from" value="60"><button id="start">Start</button><p id="left">Ready</p>'
                '<ol class="log"></ol><script src="/count.js"></script></html>')
            Path(folder, "tests", "count.checks.json").write_text(json.dumps({"steps": [
                ["expect", "#left", "Ready"], ["fill", "#from", "20"], ["value", "#from", "20"], ["click", "#start"],
                ["advance", 12000], ["expect", "#left", "8"], ["reload"], ["expect", "#left", "8"],
                ["advance", 9000], ["expect", "#left", "Finished"], ["contains", ".log", "Started at 20"]]}))
            pages = ui_checks.pages(folder, ["static/count.html", "static/count.css", "static/count.js"])
            self.assertEqual(pages, [str(Path("static/count.html"))])
            steps = ui_checks.steps_for(folder, pages[0], None)
            shot = Path(folder, "shot.png")
            ok, info = ui_checks.exercise(folder, pages[0], steps, threading.Event(), shot)
            self.assertTrue(ok, info)
            self.assertIn("5 interaction assertions", info)
            self.assertTrue(shot.is_file())
