import unittest
from unittest.mock import patch
from core import workspace as w


class SearchDefaults(unittest.TestCase):
    def test_enabled_and_can_opt_out(self):
        self.assertIn("search", w.capabilities(w.validate({}), False))
        self.assertNotIn("search", w.capabilities(w.validate({}), True))
        self.assertNotIn("search", w.capabilities(w.validate(dict(web=False)), False))

    def test_redirects_and_fallback(self):
        bad = [('broken','http:///go/v1/broken','')]*10
        good = [('Docs','https://docs.python.org/','Python')]
        cfg = w.validate(dict(search='http://127.0.0.1:8888'))
        with patch.object(w,'_searxng',side_effect=[bad+good,bad]), patch.object(w,'_duckduckgo',return_value=good):
            self.assertIn('1. Docs',w.search(cfg,'python'))
            self.assertIn('from DuckDuckGo',w.search(cfg,'python'))
