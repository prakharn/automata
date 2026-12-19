import json
from pathlib import Path
import tempfile
import unittest
from core import coding,workspace
from test_workspace import FakeGen,scripted


class ComputerFiles(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.project=self.root/"project"
        self.project.mkdir()
        self.file=self.root/"external.txt"
        self.file.write_bytes(b"before\r\nsecond\r\n")
        self.cfg=workspace.validate(dict(folder=str(self.project),computer=True,files="write",verify=False))
        self.edit=dict(tool="edit",arg=str(self.file),old="before\nsecond",new="after\nsecond")

    def test_workspace(self):
        gen=FakeGen(self.cfg)
        provider,seen=scripted([("text","@tool "+json.dumps(self.edit))],[("text","Done")])
        list(workspace.stream(gen,"system",[dict(role="user",content="Edit the file")],{},provider))
        self.assertIn("Computer-wide file access",seen[0][0])
        self.assertIn("+after",gen.approved[0]["diff"])
        self.assertEqual(self.file.read_bytes(),b"after\r\nsecond\r\n")

    def test_list_read_create(self):
        for i in range(52):
            (self.root/f"page{i:02}").touch()
        def run(tool,path,**kw):
            return workspace.execute(self.cfg,dict(tool=tool,arg=str(path),**kw),False)
        self.assertIn("page51",run("list",self.root,find="page",part=2))
        path=self.root/"stuff"/"big.txt"
        run("create",path,text="a"*12001+"XYZ")
        self.assertIn(str(path),run("locate",self.root,find="BIG.txt"))
        self.assertIn("XYZ",run("read",path,part=2))
        self.assertIn("XYZ",run("read",path,find="aXYZ"))
        with self.assertRaises(ValueError):
            run("create",path,text="bad")

    def test_stale_destination(self):
        link=self.project/"link"
        link.symlink_to(self.file)
        change=coding.Change(str(self.project),dict(self.edit,arg="link"),computer=True)
        link.unlink()
        (self.root/"other").write_bytes(self.file.read_bytes())
        link.symlink_to(self.root/"other")
        with self.assertRaisesRegex(ValueError,"location changed"):
            change.apply()

    def test_scope_and_plan(self):
        for override in [dict(computer=False),dict(files="read"),dict(guard="readonly"),dict(guard="locked")]:
            with self.assertRaises(ValueError):
                workspace.execute({**self.cfg,**override},self.edit,False)
        gen=FakeGen(self.cfg)
        gen.coding,gen.plan=str(self.project),True
        provider,seen=scripted([("text","@tool "+json.dumps(self.edit))],[("text","Planning")])
        list(workspace.stream(gen,"system",[],{},provider))
        self.assertNotIn("- edit:",seen[0][0])
        self.assertIn("before",self.file.read_text())
