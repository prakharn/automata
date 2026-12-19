import json
import tempfile
import unittest
from unittest.mock import patch
from core import server, lab, providers


def generate(profile, system, history, cancel, options):
    payload = json.loads(history[0]["content"])
    yield "thinking", "private trace"
    if "Candidate approaches" in system:
        count = payload["material"]["count"]
        yield "text", json.dumps(dict(ideas=list("ABCDEFGH"[:count])))
    elif "· Decision" in system:
        count = len(payload["material"]["ideas"])
        yield "text", json.dumps(dict(keep=[2], reasons=["Higher cost","Simpler"]+["Unproven"]*(count-2)))
    elif "Recommendation" in system:
        yield "text", "Final solution " + " ".join(payload["user_directions"])
    elif "peer review" in system:
        assert len(payload["material"]["reports"])>=2
        yield "text", "Check cost"
    else:
        yield "text", "Report " + payload["material"]["assigned"]


class Lab(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = server.App(self.tmp.name, 0)
        self.addCleanup(self.app.store.db.close)
        store = self.app.store
        store.set_setting("auto_summary", False)
        p = store.save_profile(dict(name="Local",kind="openai",model="demo",base_url="http://localhost:8080/v1"))
        self.cid = store.create_chat("Lab",profile_id=p["id"])["id"]

    def start(self, **kwargs):
        gen = self.app.begin_reply(self.cid, "Solve this", local=True, use_lab=True, **kwargs)
        gen.thread.join(4)
        self.assertTrue(gen.done)
        return gen

    def test_rounds(self):
        with patch.object(providers, "stream_chat", side_effect=generate) as model:
            gen = self.start()
        self.assertEqual(gen.final["status"],"ok",gen.final["error"])
        self.assertEqual(model.call_count,23)
        self.assertNotIn("private trace",gen.text)
        self.assertIn("Drop",gen.text)
        self.assertIn("Keep",gen.text)
        self.assertIn("Final solution",gen.text)
        self.assertFalse(self.app.store._rows("SELECT * FROM lab_runs"))
        self.app.store.delete_message(gen.message["id"])
        self.assertFalse(self.app.store._rows("SELECT * FROM lab_runs"))

    def test_resume_after_restart(self):
        def pause(profile,system,history,cancel,options):
            if "Agent 2" in system:
                cancel.set()
                return
            yield from generate(profile,system,history,cancel,options)
        with patch.object(providers,"stream_chat",side_effect=pause):
            gen = self.start()
        self.assertEqual(gen.final["status"],"stopped")
        self.assertIn("Report A",gen.text)
        app = server.App(self.tmp.name,0)
        self.addCleanup(app.store.db.close)
        class Handler:
            def body(self):return dict(action="resume", direction="Optimize memory")
            def is_local(self):return True
            def trusted(self):return True
        h = Handler()
        h.app = app
        with patch.object(providers,"stream_chat",side_effect=generate) as model:
            with patch.object(server.Generation,"start",lambda g:None):
                server.lab_control(h,self.cid,gen.message["id"])
            resumed = app.generations[self.cid]
            resumed._run()
        self.assertEqual(model.call_count,21)
        self.assertIn("Final solution Optimize memory",resumed.text)
        self.assertEqual(resumed.text.count("Report A"),1)
        self.assertEqual(len(app.store.messages(self.cid)),2)

    def test_custom_proposals(self):
        with patch.object(providers, "stream_chat", side_effect=generate):
            gen = self.start(lab_count=8, lab_proposals=["Use a trie", "Sort first", "Bloom filter"])
        self.assertEqual(gen.final["status"], "ok", gen.final["error"])
        self.assertEqual(gen.lab["steps"]["1.work.1"], "Report Use a trie")
        self.assertEqual(gen.lab["steps"]["1.work.11"], "Report H")
        self.assertEqual(len(gen.lab["steps"]["1.vote"]["reasons"]),11)
        self.assertIn("1.review.11",gen.lab["steps"])

    def test_duplicate_and_invalid_options(self):
        for n, ideas in [(9,[]),(True,[]),(2,["a"," A "]),(3,[""]),(3,["a"]*4)]:
            with self.assertRaises(server.HTTPError):
                self.start(lab_count=n, lab_proposals=ideas)
        self.assertFalse(self.app.store.messages(self.cid))
        with self.assertRaises(ValueError):
            lab.structured('{"ideas":["Use Set", "sort"]}',2,False,["use  set"])

    def test_bad_decisions(self):
        for keep in ([],[4],[0],[1,1],[True]):
            with self.assertRaises(ValueError):
                lab.structured(json.dumps(dict(keep=keep,reasons=["a","b","c"])),3,True)

    def test_reject_other_modes_before_write(self):
        with self.assertRaises(server.HTTPError):
            self.app.begin_reply(self.cid,"problem",local=True,research=True,use_lab=True)
        self.assertFalse(self.app.store.messages(self.cid))

    def test_paper_evidence_across_rounds(self):
        import base64
        from core import papers

        pid = papers.upload(self.app.store, dict(project="Lab", filename="trial.txt",
                            data=base64.b64encode(b"Group A scored 12 points.").decode()))
        attempts = []
        def grounded(profile, system, history, cancel, options):
            payload = json.loads(history[0]["content"])
            attempts.append(payload["paper_excerpts"])
            for kind, value in generate(profile, system, history, cancel, options):
                if kind == "text" and not value.startswith("{"):
                    value += " [P99]" if len(attempts) == 2 else " [P1]"
                yield kind, value
        with patch.object(providers, "stream_chat", side_effect=grounded):
            gen = self.start(lab_papers=[pid])
        self.assertEqual(gen.final["status"], "ok", gen.final["error"])
        self.assertEqual(len(attempts), 24)
        self.assertTrue(all(row["P1"]["passage"] == "Group A scored 12 points." for row in attempts))
        self.assertNotIn("[P99]", gen.text)
        self.assertIn("[P1] trial", gen.text)
        self.assertNotIn("private trace", gen.text)
        stored = json.loads(self.app.store.messages(self.cid)[-1]["activity"])
        self.assertTrue(any(a.get("sources", {}).get("P1", {}).get("id") == pid for a in stored))

    def test_missing_paper_rejected_before_write(self):
        with self.assertRaises(server.HTTPError):
            self.start(lab_papers=["missing"])
        self.assertFalse(self.app.store.messages(self.cid))
