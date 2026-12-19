import base64
import tempfile
import unittest
from unittest.mock import patch

from core import papers, providers, server


class Papers(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = server.App(temp.name, 0).store
        self.addCleanup(self.store.db.close)
        self.data = dict(
            project="Example",
            filename="Paper.txt",
            data=base64.b64encode(b"Paper about data. " * 40).decode(),
        )
        self.pid = papers.upload(self.store, self.data)

    def test_reading_table(self):
        with self.assertRaises(ValueError):
            papers.upload(self.store, self.data)
        papers.upload(self.store, dict(self.data, project="Other"))
        papers.edit(self.store, self.pid, dict(status="Read", idea="First\nSecond"))
        other, first = papers.listing(self.store)
        self.assertNotIn("content", first)
        self.assertEqual(first["idea"], "First\nSecond")
        self.assertEqual(first["status"], "Read")
        self.assertEqual(other["status"], "Unread")
        with self.assertRaises(ValueError):
            papers.edit(self.store, self.pid, dict(status="Invalid"))

    def test_draft(self):
        profile = self.store.save_profile(
            dict(
                name="Local",
                kind="openai",
                model="demo",
                base_url="http://localhost:8080/v1",
            )
        )
        with patch.object(
            providers,
            "complete_json",
            return_value=dict(title="Paper", idea=["First", "Second"]),
        ):
            draft = papers.suggest(self.store, self.pid, profile["id"])
        self.assertEqual(draft["idea"], "First\nSecond")
        self.assertEqual(papers.get(self.store, self.pid)["idea"], "")

    def test_query_ranks_passages_and_retains_pdf_location(self):
        from types import SimpleNamespace
        import threading

        pid = papers.upload(
            self.store, dict(self.data, filename="example.pdf", project="Other")
        )
        gen = SimpleNamespace(
            app=SimpleNamespace(store=self.store),
            cancel=threading.Event(),
            _note=lambda s: None,
        )
        text = "[p. 1]\nIntroduction\n\n[p. 2]\nEvidence about orbital stability."
        with patch.object(papers.learn, "extract", return_value=(text, False)):
            refs = papers.evidence(gen, [pid], "orbital stability")["sources"]
        self.assertEqual(refs["P1"]["page"], 2)
        self.assertIn("orbital stability", refs["P1"]["passage"])
