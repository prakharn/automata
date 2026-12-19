import tempfile
import unittest
import urllib.request

from core import quality, server, workspace


class LiveReplies(unittest.TestCase):
    """Replies can carry pictures (```svg) and demos (```html) that the chat runs in a sandbox page."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.app = server.App(self.dir.name, 0)
        self.app.start()

    def tearDown(self):
        self.app.shutdown()
        self.app.store.db.close()
        self.dir.cleanup()

    def test_the_sandbox_page_can_run_inline_code_but_reach_nothing(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.app.port}/sandbox.html") as r:
            policy = r.headers["Content-Security-Policy"]
            page = r.read().decode()
        self.assertIn("script-src 'unsafe-inline'", policy)
        self.assertIn("default-src 'none'", policy)
        self.assertIn("connect-src 'none'", policy)
        self.assertNotIn("'self'", policy)  # not even this server
        self.assertIn("parent.postMessage({type: 'ready'}", page)
        with urllib.request.urlopen(f"http://127.0.0.1:{self.app.port}/") as r:
            self.assertNotIn("unsafe-inline", r.headers["Content-Security-Policy"].split("script-src")[1].split(";")[0])

    def test_models_are_told_how_to_draw_except_small_ones(self):
        store = self.app.store
        settings = store.settings()
        cid = store.create_chat("demo")["id"]
        store.add_message(cid, "user", "Show me how a heap works")
        for small in (False, True):
            system, *_ = server.prompt(store, cid, dict(system="Test", skip=[]), settings,
                                       workspace.config(settings), small=small)
            self.assertEqual(quality.VISUALS in system, not small)
        self.assertIn("```svg", quality.VISUALS)
        self.assertIn("ONE ```html fence", quality.VISUALS)
