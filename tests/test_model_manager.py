import io
import hashlib
from pathlib import Path
import time
from unittest.mock import patch
from test_automata import Base, Client, wait_for
from core import model_manager as mm


class ManagerTests(Base):
    def setUp(self):
        super().setUp()
        self.m = self.app.model_manager
        self.m.root = Path(self.dir)/"models"/"Automata"
        self.url = "/api/model-manager/"
        self.data = b"GGUF test fixture"
        self.row = dict(name="sample.gguf",repo="publisher/model",engine="gguf",
                        size=len(self.data),sha="1"*40,downloads=10,
                        digest=hashlib.sha256(self.data).hexdigest())
        self.m.cache[("gguf","")] = time.time(), [self.row]
        self.m.hw = dict(ram=16*mm.GIB,devices=[])

    def test_cached_search_and_local_only(self):
        status, data = self.c.post(self.url+"search",dict(engine="gguf"))
        self.assertEqual(status,200)
        self.assertTrue(data["items"][0]["fits"])
        self.assertEqual(self.c.post(self.url+"download",dict(digest="unknown"))[0],400)
        self.app.store.set_setting("remote_enabled",True)
        phone=Client(self.app.port,host="other.invalid",token=self.app.store.remote_token())
        self.assertEqual(phone.post(self.url+"inventory")[0],403)

    def test_resume_verify(self):
        folder=self.m.root/self.row["digest"][:16]
        folder.mkdir(parents=True)
        (folder/"download.part").write_bytes(self.data[:4])
        response=io.BytesIO(self.data[4:])
        response.status=206
        response.headers={"Content-Range":"bytes 4-16/17"}
        with patch.object(mm.urllib.request,"urlopen",return_value=response) as fetch:
            self.m.start(self.row["digest"])
            wait_for(lambda:not self.m.status()["active"])
            self.assertEqual(fetch.call_args.args[0].get_header("Range"),"bytes=4-")
        self.assertEqual(self.m.status()["state"],"Installed")
        self.assertEqual((folder/"sample.gguf").read_bytes(),self.data)
        with self.assertRaises(ValueError):
            self.m.start(self.row["digest"])

    def test_bad_checksum(self):
        response=io.BytesIO(b"x"*len(self.data))
        response.status=200
        with patch.object(mm.urllib.request,"urlopen",return_value=response):
            self.m.start(self.row["digest"])
            wait_for(lambda:not self.m.status()["active"])
        self.assertIn("Checksum failed",self.m.status()["state"])
        self.assertFalse(list(self.m.root.rglob("*.gguf")))

    def test_hybrid(self):
        hw=dict(ram=32*mm.GIB,devices=[dict(memory=8*mm.GIB)])
        rows=[dict(self.row,engine="basalt",moe=moe,size=20*mm.GIB) for moe in (False,True)]
        ranked=mm.rank(rows,hw,32*mm.GIB,"balanced")
        self.assertTrue(ranked[0]["fits"])
        self.assertFalse(ranked[1]["fits"])
        self.assertFalse(mm.rank(rows,hw,10*mm.GIB,"speed")[0]["space"])
