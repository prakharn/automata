import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from core import ui_checks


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
    def test_timer(self):
        root = str(Path(__file__).resolve().parents[1])
        pages = ui_checks.pages(root, ["static/timer.html", "static/timer.css", "static/timer.js"])
        self.assertEqual(pages, ["static/timer.html"])
        steps = ui_checks.steps_for(root, pages[0], None)
        with tempfile.TemporaryDirectory() as folder:
            shot = Path(folder, "shot.png")
            ok, info = ui_checks.exercise(root, pages[0], steps, threading.Event(), shot)
            self.assertTrue(ok, info)
            self.assertIn("12 interaction assertions", info)
            self.assertTrue(shot.is_file())
