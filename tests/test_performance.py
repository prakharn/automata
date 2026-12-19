"""Correctness checks for the library and suggestion shortcuts."""
from types import SimpleNamespace
import sqlite3
import tempfile
import unittest

from core import analysis
from core.server import App, snapshot


class LibraryTests(unittest.TestCase):
    def setUp(self):
        data = tempfile.TemporaryDirectory()
        self.addCleanup(data.cleanup)
        self.app = App(data.name, 0)
        self.store = self.app.store
        self.addCleanup(self.store.db.close)
        self.ids = [self.store.create_chat(f"Topic {i}")["id"] for i in range(5)]

    def test_cache_isolation_and_external_commit(self):
        s = self.store
        cid = self.ids[0]
        rows = s.chats()
        rows[0]["title"] = "mutated"
        self.assertNotEqual(s.chats()[0]["title"], "mutated")
        s.add_message(cid, "user", "test")
        self.assertEqual(s.chat(cid)["prompt_count"], 1)
        self.assertEqual(next(c for c in s.chats() if c["id"] == cid)["message_count"], 1)
        with self.assertRaises(ValueError), s.transaction():
            s.add_message(cid, "user", "rolled back")
            self.assertEqual(s.chat(cid)["prompt_count"], 2)
            s.chats()
            raise ValueError
        self.assertEqual(s.chat(cid)["prompt_count"], 1)
        s.chats()
        other = sqlite3.connect(s.path)
        self.addCleanup(other.close)
        with other:
            other.execute("UPDATE chats SET title='External' WHERE id=?", (cid,))
        self.assertEqual(s.chat(cid)["title"], "External")
        self.assertIn("External", [c["title"] for c in s.chats()])

    def test_bulk_views_match_individual_views(self):
        a,b,c,*_ = self.ids
        self.store.set_link(a,b,"linked")
        self.store.set_link(a,c,"suggested")
        self.store.add_message(a,"user","hello")
        result = snapshot(SimpleNamespace(app=self.app))
        self.assertEqual(result["views"], {cid:self.app.chat_view(cid) for cid in self.ids})
        self.assertEqual(result["graph"], analysis.graph(self.store))

    def test_suggestion_candidates_match_exhaustive_scores(self):
        s = self.store
        for cid, label in zip(self.ids, ("probability theory","probability","astronomy","space","space")):
            s._exec("UPDATE chats SET analyzed_at=1 WHERE id=?", (cid,))
            s.add_message(cid, "user", "Repeated common material for comparisons " * 10)
            s._exec("INSERT INTO facts(chat_id,kind,label,norm) VALUES(?,?,?,?)",(cid,"topic",label,label))
        s.set_link(self.ids[0],self.ids[2],"suggested","old",1)
        s.set_link(self.ids[3],self.ids[4],"dismissed")
        existing = {(l["a"],l["b"]):l for l in s.all_links()}
        scores = analysis.relatedness(s)
        short = analysis.relatedness(s,existing=existing)
        self.assertLess(len(short),len(scores))
        for key, value in scores.items():
            if value[2] or key in existing:
                self.assertEqual(short[key],value)
        analysis.refresh_suggestions(s)
        self.assertEqual(s.link(*self.ids[3:])["status"],"dismissed")
        self.assertLess(s.link(self.ids[0], self.ids[2])["score"], 1)
