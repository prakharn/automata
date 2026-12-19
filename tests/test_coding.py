import json
from pathlib import Path
import tempfile
import unittest

from core import coding, workspace
from core.server import App, HTTPError
from test_workspace import FakeGen, scripted


class CodingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.file = self.root / "app.py"
        self.file.write_bytes(b"def f():\r\n    return 1\r\n")
        self.req = dict(tool="edit", arg="app.py", old="return 1", new="return 2")

    def change(self, **overrides):
        return coding.Change(str(self.root), {**self.req, **overrides})

    def test_diff_and_stale_review(self):
        self.file.chmod(0o750)
        edit = self.change()
        self.assertIn("+    return 2", edit.diff)
        edit.apply()
        self.assertEqual(self.file.read_bytes(), b"def f():\r\n    return 2\r\n")
        self.assertTrue(self.file.stat().st_mode & 0o100)
        with self.assertRaisesRegex(ValueError, "changed during review"):
            edit.apply()

    def test_ambiguous_and_unsafe_edits(self):
        for arg in ("../app.py", str(self.file), ".git/config", ".data/settings"):
            with self.assertRaises(ValueError):
                self.change(arg=arg)
        with self.assertRaises(ValueError):
            self.change(old=" ")
        with self.assertRaises(ValueError):
            self.change(tool="create", text="overwrite")
        (self.root/"link").symlink_to(self.file)
        with self.assertRaises(ValueError):
            self.change(arg="link")
        self.change(tool="create", arg="src/new.py", text="ok").apply()
        self.assertEqual((self.root/"src/new.py").read_text(), "ok")

    def test_denied_and_plan_modes(self):
        cfg = workspace.validate(dict(files="write", folder=str(self.root)))
        for planning in (True, False):
            gen = FakeGen(cfg, allow=False)
            gen.coding, gen.plan = str(self.root), planning
            provider, seen = scripted([("text","@tool "+json.dumps(self.req))], [("text","No changes.")])
            list(workspace.stream(gen, "", [], {}, provider))
            if planning:
                self.assertEqual(gen.approved, [])
                self.assertNotIn("- edit:", seen[0][0])
            else:
                self.assertIn("+    return 2", gen.approved[0]["diff"])
            self.assertIn("return 1", self.file.read_text())

    def test_project_binding_and_goals(self):
        app=App(str(self.root/"data"),0)
        store=app.store
        self.addCleanup(store.db.close)
        cid=store.create_chat()["id"]
        store._exec("INSERT INTO code_tasks(chat_id,folder,goal) VALUES(?,?,?)",(cid,str(self.root),"Fix it"))
        coding.update_plan(store,cid,"1. Read code\n2. Change code",True)
        coding.update_plan(store,cid,"- [x] Read code",False)
        text=coding.task_prompt(store._row("SELECT * FROM code_tasks WHERE chat_id=?",(cid,)),False)
        self.assertIn("Fix it",text)
        self.assertIn("[x] Read code",text)
        self.assertIn("[ ] Change code",text)
        with self.assertRaisesRegex(HTTPError,"Reopen"):
            app.begin_reply(cid,"hello",local=True)
        with self.assertRaisesRegex(HTTPError,"host PC"):
            app.begin_reply(cid,"hello",local=False)
