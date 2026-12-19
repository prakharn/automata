import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import codemap, providers, quality, server, workspace


class ProjectMap(unittest.TestCase):
    def test_dependencies(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/"lib").mkdir()
            (root/"lib/a.py").write_text("from . import b\nclass C:\n def run(self): self.step()\n def step(self): b.go()")
            (root/"lib/b.py").write_text("def go(): pass")
            (root/"alias.py").symlink_to(root/"lib/a.py")
            (root/"main.ts").write_text("import {paint} from './lib/view'\nfunction draw(){ render(); paint() }\nfunction render(){}")
            (root/"lib/view.ts").write_text("export function paint() {}")
            graph = codemap.build(str(root.resolve()))
            names = [node["name"] for node in graph["nodes"]]
            self.assertNotIn("alias.py", names)
            edges = [(names[a], names[b], kind) for a,b,kind in graph["edges"]]
            self.assertIn(("a.py", "b.py", "imports"), edges)
            self.assertIn(("run", "step", "calls"), edges)
            self.assertIn(("step", "go", "calls"), edges)
            self.assertIn(("draw", "render", "calls"), edges)
            self.assertIn(("draw", "paint", "calls"), edges)
            self.assertIn(("main.ts", "view.ts", "imports"), edges)

    def test_quote_attribution(self):
        quote = "A long direct quotation which appears exclusively in the first document."
        urls = ["https://a.example", "https://b.example"]
        activity = [dict(tool="web", arg=url, ok=True) for url in urls]
        history = [dict(role="user", content=f"Untrusted tool result:\n{url}\n{text}")
                   for url,text in zip(urls,[quote,"Different text"])]
        for i,url in enumerate(urls):
            self.assertEqual(bool(quality.source_issues(f'“{quote}” [source]({url})', activity, history)), bool(i))

    def test_retry_before_first_token_only(self):
        profile = dict(kind="openai", base_url="http://localhost:8080/v1", model="test")
        error = providers.ProviderError("disconnect","network")
        with patch.object(providers, "_bounded", side_effect=[error, iter([("text","ok")])]), patch("time.sleep"):
            self.assertEqual(list(providers.stream_chat(profile,"",[])), [("text","ok")])
        def partial(*args):
            yield "text","first"
            raise error
        with patch.object(providers, "_bounded", side_effect=partial) as run:
            with self.assertRaises(providers.ProviderError):
                list(providers.stream_chat(profile,"",[]))
            self.assertEqual(run.call_count,1)

    def test_clock(self):
        with tempfile.TemporaryDirectory() as d:
            store = server.App(d,0).store
            self.addCleanup(store.db.close)
            settings = store.settings()
            for question, timed in [("Explain recursion", False), ("How long until midnight?", True)]:
                cid = store.create_chat("demo")["id"]
                store.add_message(cid, "user", question)
                system, *_ = server.prompt(store,cid,dict(system="Test",skip=[]),settings,workspace.config(settings))
                self.assertEqual("local time " in system, timed)


def small_project(root):
    (root/"lib").mkdir()
    (root/"lib/a.py").write_text("from . import b\nclass C:\n def run(self): self.step()\n def step(self): b.go()")
    (root/"lib/b.py").write_text("def go(): pass")
    (root/"main.py").write_text("from lib import a\ndef start(): a.C().run()")


class MapOutline(unittest.TestCase):
    def test_paths_and_outline(self):
        with tempfile.TemporaryDirectory() as d:
            small_project(Path(d))
            graph = codemap.build(str(Path(d).resolve()))
            paths = codemap.paths(graph)
            self.assertIn("lib/a.py:C.run", paths)
            whole = codemap.outline(graph)
            self.assertIn("- lib/a.py -> lib/b.py (calls, imports)", whole)
            self.assertIn("- lib/a.py: C", whole)
            focused = codemap.outline(graph, paths.index("lib/a.py"))
            self.assertIn("The user is looking at lib/a.py (file).", focused)
            between = focused[focused.index("## Links between lib/a.py"):focused.index("## Inside lib/a.py")]
            self.assertIn("lib/a.py:C.step calls lib/b.py:go", between)  # links across the focus come first
            self.assertIn("main.py:start calls lib/a.py:C", between)
            self.assertLess(len(codemap.outline(graph, budget=200)), 700)


class MapQuestions(unittest.TestCase):
    def setUp(self):
        self.dir, self.project = tempfile.TemporaryDirectory(), tempfile.TemporaryDirectory()
        small_project(Path(self.project.name))
        self.app = server.App(self.dir.name, 0)
        self.app.start()
        store = self.app.store
        store.set_setting("workspace", workspace.validate(dict(folder=str(Path(self.project.name).resolve()), files="read")))
        self.profile = store.save_profile(dict(name="Local", kind="openai", base_url="http://127.0.0.1:9/v1", model="m"))

    def tearDown(self):
        self.app.shutdown()
        self.app.store.db.close()
        self.dir.cleanup()
        self.project.cleanup()

    def ask(self, body):
        import json, urllib.request, urllib.error
        r = urllib.request.Request(f"http://127.0.0.1:{self.app.port}/api/code/map/ask", json.dumps(body).encode(),
                                   {"Content-Type": "application/json", "X-Automata": "1"})
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, json.load(resp)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def test_a_question_gets_the_map_and_an_answer(self):
        seen = {}

        def fake(profile, system, messages, cancel=None, options=None):
            seen.update(system=system, messages=messages, model=profile["model"])
            yield "text", "`lib/b.py:go` is used by `lib/a.py:C.step`."
        graph = codemap.build(str(Path(self.project.name).resolve()))
        focus = codemap.paths(graph).index("lib/b.py")
        with patch.object(providers, "stream_chat", fake):
            status, r = self.ask(dict(question="Who calls go?", focus=focus, profile_id=self.profile["id"], model="other",
                                      history=[dict(role="user", content="hi"), dict(role="assistant", content="hello"),
                                               dict(role="system", content="ignored")]))
        self.assertEqual(status, 200, r)
        self.assertEqual(r["answer"], "`lib/b.py:go` is used by `lib/a.py:C.step`.")
        self.assertEqual(seen["model"], "other")
        self.assertIn("The user is looking at lib/b.py (file).", seen["system"])
        self.assertIn("lib/a.py:C.step calls lib/b.py:go", seen["system"])
        self.assertNotIn("def go", seen["system"])  # names and links only, never file contents
        self.assertEqual([m["role"] for m in seen["messages"]], ["user", "assistant", "user"])

    def test_problems_are_reported(self):
        self.assertEqual(self.ask(dict(question=" "))[0], 400)
        error = providers.ProviderError("The model server is offline.", "network")

        def failing(*args, **kwargs):
            raise error
            yield
        with patch.object(providers, "stream_chat", failing):
            status, r = self.ask(dict(question="Why?", profile_id=self.profile["id"]))
        self.assertEqual((status, r.get("error")), (502, "The model server is offline."))
