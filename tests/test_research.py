import tempfile
import unittest
from unittest import mock

from core import research, workspace
from core.providers import ProviderError
from tests.test_workspace import FakeGen

SEARCH = """Search results for "q" (from your search server). Read one with the web tool:
1. Alpha page
   https://alpha.test/a
   about alpha
2. Beta page
   https://beta.test/b
3. Video
   https://video.test/v
   a video"""


def page(url):
    return f"{url}\n{url.split('/')[2].split('.')[0].title()} title\n\nBody of {url} with the facts."


class Model:
    """Answers each bookkeeping step by what the prompt asks for; streams the report."""
    def __init__(self, gaps=False):
        self.prompts, self.gaps = [], gaps

    def __call__(self, profile, system, history, cancel, options):
        prompt = history[-1]["content"]
        self.prompts.append((system, prompt, options))
        if "Plan web research" in prompt:
            yield "text", '{"goal": "Find alpha facts", "queries": ["alpha facts", "alpha history"]}'
        elif "Pick up to" in prompt:
            yield "text", '{"pick": [2, 1, 9]}'
        elif "write notes" in prompt:
            yield "text", "NONE" if "beta.test" in prompt else "- Alpha was founded in 1999."
        elif "still missing" in prompt:
            yield "text", '{"queries": ["alpha 2026"]}' if self.gaps else '{"done": true}'
        else:
            yield "thinking", "Drafting."
            yield "text", "Alpha began in 1999 [1]."


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.cfg = workspace.validate(dict(web=True, guard="ask"))
        self.searches = []
        def search(cfg, query):
            self.searches.append(query)
            return SEARCH
        self.patch = mock.patch.multiple(research.workspace, search=search, fetch=page)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.folder.cleanup()

    def run_research(self, gen, model):
        history = [dict(role="user", content="earlier"), dict(role="assistant", content="ok"),
                   dict(role="user", content="Tell me about alpha")]
        out = list(research.run(gen, "system", history, {}, model))
        return "".join(c for k, c in out if k == "text"), "".join(c for k, c in out if k == "thinking")

    def test_plans_reads_and_cites(self):
        gen, model = FakeGen(self.cfg), Model()
        text, log = self.run_research(gen, model)
        self.assertEqual(len(gen.approved), 1)  # one approval for the whole run
        self.assertEqual(gen.approved[0]["tool"], "research")
        self.assertEqual(self.searches, ["alpha facts", "alpha history"])
        self.assertTrue(text.startswith("Alpha began in 1999 [1]."))
        # Beta had nothing relevant, so only Alpha is a numbered source, with its real link.
        self.assertIn("**Sources**\n1. [Alpha title](https://alpha.test/a)", text)
        self.assertNotIn("beta.test", text.split("**Sources**")[1])
        self.assertIn("Read [Alpha title](https://alpha.test/a): kept notes", log)
        self.assertIn("Drafting.", log)
        report_system, report_prompt, _ = model.prompts[-1]
        self.assertIn("Alpha was founded in 1999", report_system)
        self.assertIn("Cite sources inline by number", report_prompt)
        tools = [a["tool"] for a in gen.activity]
        self.assertEqual(tools, ["research", "search", "search", "web", "web"])
        # Bookkeeping calls run without thinking; the report keeps the user's setting.
        self.assertTrue(all(o.get("thinking") is False for _, _, o in model.prompts[:-1]))

    def test_second_round_fills_gaps_without_rereading(self):
        gen, model = FakeGen(self.cfg), Model(gaps=True)
        self.run_research(gen, model)
        self.assertEqual(self.searches, ["alpha facts", "alpha history", "alpha 2026"])
        read = [a["arg"] for a in gen.activity if a["tool"] == "web"]
        self.assertEqual(len(read), len(set(read)))

    def test_needs_web_and_explains_why(self):
        with self.assertRaisesRegex(ProviderError, "stays local"):
            list(research.run(FakeGen(self.cfg, private=True), "s", [dict(role="user", content="q")], {}, Model()))
        off = workspace.validate(dict(web=False))
        with self.assertRaisesRegex(ProviderError, "turn on web access"):
            list(research.run(FakeGen(off), "s", [dict(role="user", content="q")], {}, Model()))

    def test_declined_runs_nothing(self):
        gen, model = FakeGen(self.cfg, allow=False), Model()
        text, _ = self.run_research(gen, model)
        self.assertEqual(text, "Research declined or expired.")
        self.assertEqual(self.searches, [])
        self.assertEqual(model.prompts, [])

    def test_no_sources_says_so(self):
        gen = FakeGen(self.cfg)
        with mock.patch.object(research.workspace, "search", side_effect=ValueError("search failed: blocked")):
            text, log = self.run_research(gen, Model())
        self.assertIn("couldn't find usable sources", text)
        self.assertIn("Search failed", log)
        self.assertTrue(all(not a["ok"] for a in gen.activity if a["tool"] == "search"))


class ActivityTests(unittest.TestCase):
    def test_entries_describe_what_happened(self):
        web = workspace.activity_entry(dict(tool="web", arg="https://a.test/", part=2), "https://a.test/x\nA page\n\nbody")
        self.assertEqual(web, dict(tool="web", arg="https://a.test/", ok=True, url="https://a.test/x", title="A page", part=2))
        self.assertEqual(workspace.activity_entry(dict(tool="search", arg="q"), SEARCH)["detail"],
                         "3 results from your search server")
        failed = workspace.activity_entry(dict(tool="read", arg="x.txt"), "Tool failed: Choose a regular file.", False)
        self.assertEqual(failed["detail"], "Choose a regular file.")
