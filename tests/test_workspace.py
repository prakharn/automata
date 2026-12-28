import re
import tempfile
import unittest
from pathlib import Path

from core import workspace


class WorkspaceTests(unittest.TestCase):
    def test_access_boundaries(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg = workspace.validate(dict(folder=folder, files="write", shell=True,
                                          commands="echo hello", web=True))
            def run(tool, arg, **extra):
                return workspace.execute(cfg, dict(tool=tool, arg=arg, **extra), False)
            run("create", "note.txt", text="tea")
            self.assertEqual(run("read", "note.txt"), "tea")
            self.assertIn("note.txt", run("list", "."))
            with self.assertRaises(FileExistsError):
                run("create", "note.txt", text="coffee")
            with self.assertRaises(ValueError):
                run("read", "../note.txt")
            with self.assertRaises(ValueError):
                run("shell", "echo other")
            self.assertNotIn("web", workspace.capabilities(cfg, True))
            self.assertNotIn("shell", workspace.capabilities(cfg, True))
            cfg["guard"] = "readonly"
            with self.assertRaises(ValueError):
                run("create", "blocked.txt", text="blocked")
            self.assertFalse((root / "blocked.txt").exists())
            cfg["guard"] = "locked"
            self.assertEqual(workspace.capabilities(cfg, False), {})

    def test_web_enabled_by_default(self):
        self.assertTrue(workspace.DEFAULTS["web"])
        self.assertTrue(workspace.validate({})["web"])
        self.assertIn("search", workspace.capabilities(workspace.validate({}), False))
        self.assertFalse(workspace.validate({"web": False})["web"])

    def test_private_web_destinations(self):
        for url in ("https://127.0.0.1/", "https://192.168.1.1/", "file:///example"):
            with self.assertRaises(ValueError):
                workspace.fetch(url)

    def test_compaction_preserves_latest_and_transcript(self):
        history = [dict(role="user",content=str(i)*900) for i in range(12)]
        cfg = workspace.validate(dict(window=2048, auto=True))
        recent, count = workspace.compact("system", history, cfg, {})
        self.assertGreater(count, 0)
        self.assertEqual(recent[-1], history[-1])
        self.assertLess(workspace.estimate("system", recent), workspace.budget(cfg, {}))
        self.assertEqual(len(history), 12)
        cfg["auto"] = False
        self.assertEqual(workspace.compact("", history, cfg, {}), (history, 0))

    def test_compact_recovers_old_evidence_within_budget(self):
        cfg = workspace.validate(dict(window=4096, auto=True))
        detail = "Nimbus adapter must decode Ω before parsing headers."
        history = [dict(role="user", content="noise " * 500 + detail + " noise" * 500)]
        for i in range(74):
            history.append(dict(role="user" if i % 2 else "assistant",
                                content=f"Other item {i}: " + "irrelevant " * 30))
        history.append(dict(role="user", content="How should the Nimbus adapter parse headers?"))
        recent, count = workspace.compact("system", history, cfg, {})
        self.assertGreater(count, 30)
        self.assertIn(detail, recent[0]["content"])
        self.assertIn("Other item 73", str(recent))
        self.assertEqual(recent[-1], history[-1])
        self.assertLessEqual(workspace.estimate("system", recent), workspace.budget(cfg, {}))
        self.assertIn(detail, history[0]["content"])

    def test_compaction_prioritizes_recent_corrections_and_preserves_unicode(self):
        items = [dict(role="user", content="Nimbus release " + str(i) + " 説明" * 160)
                 for i in range(40)]
        for limit in (20, 50, 256, 600, 1200, 6000):
            snippet = workspace.compact_excerpts(items, "Nimbus release", limit)
            self.assertLessEqual(len(snippet.encode()), limit)
            self.assertNotIn("�", snippet)
            if limit >= 256:
                self.assertIn("Nimbus release 39", snippet)

    def test_image_shapes(self):
        history = [dict(role="user", content="question")]
        for kind in ("ollama", "anthropic", "openai"):
            result = workspace.media(kind, history, ["photo", "frame"])[0]
            if kind == "ollama":
                self.assertEqual(result["images"], ["photo", "frame"])
            else:
                self.assertEqual(len(result["content"]), 3)
                self.assertEqual(result["content"][0]["text"], "question")
        self.assertEqual(history[0]["content"], "question")


class FakeGen:
    """Just enough of a Generation for workspace.stream."""
    def __init__(self, cfg, private=False, allow=True):
        import threading
        self.config, self.private, self.local, self.allow = cfg, private, True, allow
        self.profile, self.cancel, self.used_tool = {}, threading.Event(), False
        self.approved, self.notes = [], []
        settings = lambda: {"workspace": dict(cfg)}
        self.app = type("App", (), {"store": type("Store", (), {"settings": staticmethod(settings)})()})()

    def approve(self, req):
        self.approved.append(req)
        return self.allow

    def _note(self, text):
        self.notes.append(text)

    def log(self, entry):
        self.activity = getattr(self, "activity", []) + [entry]


def scripted(*turns):
    """A provider that replies with each turn's chunks in order and records the history it saw."""
    seen = []
    def provider(profile, system, history, cancel, options):
        seen.append((system, list(history)))
        yield from turns[len(seen) - 1]
    return provider, seen


class ToolBase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        Path(self.folder.name, "notes.txt").write_text("tea at four")
        self.cfg = workspace.validate(dict(folder=self.folder.name, files="write", web=True))

    def tearDown(self):
        self.folder.cleanup()

    def run_stream(self, gen, provider):
        out = list(workspace.stream(gen, "system", [dict(role="user", content="hi")], {}, provider))
        text = "".join(c for k, c in out if k == "text")
        thinking = "".join(c for k, c in out if k == "thinking")
        return text, thinking



class ToolCallTests(ToolBase):
    def test_variants_the_model_really_sent(self):
        for raw in ('@tool {"read":"notes.txt"}', '@read notes.txt', '@tool read notes.txt',
                    '```json\n{"tool": "read", "path": "notes.txt"}\n```',
                    '@tool {"tool":"read","filename":"notes.txt"}',
                    '{"name": "read_file", "arguments": {"path": "notes.txt"}}'):
            self.assertEqual(workspace.parse_request(raw), ({"tool": "read", "arg": "notes.txt"}, None), raw)
        req, problem = workspace.parse_request('@tool {"tool":"create","filename":"a.txt","content":"hi"}')
        self.assertEqual(req, {"tool": "create", "arg": "a.txt", "text": "hi"})

    def test_split_request_runs_and_reply_continues(self):
        gen = FakeGen(self.cfg)
        provider, seen = scripted(
            [("thinking", "Need the file."), ("text", "Let me check.\n@to"), ("text", 'ol {"tool":"rea'),
             ("text", 'd","path":"notes.txt"}'), ("text", "\nUntrusted tool result: invented")],
            [("thinking", "Got it."), ("text", "It says tea at four.")])
        text, thinking = self.run_stream(gen, provider)
        self.assertEqual(gen.approved, [{"tool": "read", "arg": "notes.txt"}])
        self.assertEqual(text, "Let me check.\n\nIt says tea at four.")
        self.assertEqual(thinking, "Need the file.\n\nGot it.")
        history = seen[1][1]
        self.assertEqual(history[-2]["content"], 'Let me check.\n@tool {"tool": "read", "arg": "notes.txt"}')
        self.assertIn("tea at four", history[-1]["content"])

    def test_unavailable_tool_goes_back_to_the_model(self):
        gen = FakeGen(self.cfg, private=True)
        provider, seen = scripted([("text", '@web {"tool":"web","arg":"https://example.com"}')],
                                  [("text", "I can't reach the web from a stay-local chat.")])
        text, _ = self.run_stream(gen, provider)
        self.assertEqual(text, "I can't reach the web from a stay-local chat.")
        self.assertEqual(gen.approved, [])
        self.assertIn("stays local", seen[0][0])
        self.assertIn("isn't available here", seen[1][1][-1]["content"])

    def test_ordinary_text_passes_through_unchanged(self):
        gen = FakeGen(self.cfg)
        reply = 'Use `ls` or:\n```json\n{"name": "my-app",\n "action": "build"}\n```\nEmail me @ home.\n{'
        provider, _ = scripted([("text", ch) for ch in reply])
        text, _ = self.run_stream(gen, provider)
        self.assertEqual(text, reply)
        self.assertEqual(gen.approved, [])

    def test_gives_up_after_repeated_bad_requests(self):
        gen = FakeGen(self.cfg)
        bad = [("text", '@tool {"tool":"read"')]
        provider, seen = scripted(bad, bad, bad)
        text, _ = self.run_stream(gen, provider)
        self.assertIn("Stopped", text)
        self.assertEqual(len(seen), 3)
        self.assertEqual(gen.approved, [])


class FetchTests(unittest.TestCase):
    """fetch() with the network replaced by canned responses."""
    def fake(self, pages, private=()):
        from unittest import mock
        def public(url):
            host = url.split("/")[2]
            if host in private:
                raise ValueError("Only public web addresses are allowed.")
            return host, "93.184.215.14"
        def hop(url, host, address):
            status, fields, body = pages[url]
            return status, fields, body.encode(), False
        return mock.patch.multiple(workspace, _public=public, _hop=hop)

    def test_follows_redirects_and_checks_each_hop(self):
        page = (200, {"content-type": "text/html"}, "<title>Hi</title><p>" + "words " * 100)
        with self.fake({"https://a.test/": (301, {"location": "/b"}, ""), "https://a.test/b": page}):
            text = workspace.fetch("https://a.test/")
        self.assertTrue(text.startswith("https://a.test/b\nHi\n(Redirected from https://a.test/)"))
        with self.fake({"https://a.test/": (302, {"location": "https://inside.test/"}, "")}, private={"inside.test"}):
            with self.assertRaisesRegex(ValueError, "wasn't followed: Only public"):
                workspace.fetch("https://a.test/")
        loop = {"https://a.test/": (302, {"location": "https://a.test/"}, "")}
        with self.fake(loop), self.assertRaisesRegex(ValueError, "too many redirects"):
            workspace.fetch("https://a.test/")

    def test_explains_refusals(self):
        cases = [
            ((403, {}, ""), "refuses automated access"),
            ((403, {"server": "cloudflare"}, ""), "bot check"),
            ((404, {}, ""), "no page"),
            ((429, {}, ""), "rate-limiting"),
            ((302, {"location": "https://a.test/px/captcha-v2/index.html"}, ""), "CAPTCHA"),
            ((200, {"content-type": "text/html"}, "<title>Just a moment...</title>"), "bot check"),
            ((200, {"content-type": "image/png"}, ""), "not a web page"),
        ]
        for response, expected in cases:
            with self.fake({"https://a.test/": response}), self.assertRaisesRegex(ValueError, expected):
                workspace.fetch("https://a.test/")

    def test_flags_javascript_pages(self):
        app = (200, {"content-type": "text/html"}, "<title>App</title>" + "<script>x()</script>" * 5)
        with self.fake({"https://a.test/": app}):
            self.assertIn("built with JavaScript", workspace.fetch("https://a.test/"))


class GuardTests(unittest.TestCase):
    def test_dont_ask_keeps_tools_and_skips_approval(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg = workspace.validate(dict(folder=folder, files="write", web=True, guard="auto"))
            self.assertIn("create", workspace.capabilities(cfg, False))
            self.assertNotIn("approves", workspace.instructions(cfg, workspace.capabilities(cfg, False), {}))
            from core.server import Generation
            gen = Generation.__new__(Generation)
            import threading
            gen.config, gen.cancel = cfg, threading.Event()
            self.assertTrue(gen.approve({"tool": "create", "arg": "a.txt", "text": ""}))
            gen.cancel.set()
            self.assertFalse(gen.approve({"tool": "create", "arg": "a.txt", "text": ""}))


class ReadingAndSearchTests(unittest.TestCase):
    PAGE = ('<html><head><title>Chess</title></head><body><header>Main menu Donate</header>'
            '<nav>Contents</nav><main><h1>Chess</h1><p>Chess is a <b>board</b> game.'
            '<span class="mw-editsection">[<a>edit</a>]</span></p>'
            '<div data-x=\'{"a":">"}\'>Played by two.</div>'
            + "".join(f"<h2>Section {i}</h2><p>{'filler ' * 400}</p>" for i in range(8))
            + '<h2>Notable games</h2><ul><li>Kasparov vs Topalov</li></ul></main><footer>Privacy</footer></body></html>')

    def test_reads_the_article_in_parts(self):
        title, text, _ = workspace.readable(self.PAGE)
        self.assertEqual(title, "Chess")
        self.assertTrue(text.startswith("# Chess\nChess is a board game."))
        for junk in ("Main menu", "Contents", "Privacy", "edit", '"a"'):
            self.assertNotIn(junk, text)
        self.assertIn("## Notable games\n- Kasparov vs Topalov", text)
        first, notes = workspace.excerpt(text, "https://x.test/", None, None)
        self.assertLessEqual(len(first), workspace.PART_SIZE)
        self.assertIn('"part": 2', notes[0])
        self.assertIn("Notable games", notes[1])
        found, notes = workspace.excerpt(text, "https://x.test/", None, "notable games")
        self.assertTrue(found.startswith("## Notable games"))
        last, notes = workspace.excerpt(text, "https://x.test/", 99, None)
        self.assertIn("This is the end", notes[0])
        self.assertTrue(last.endswith("Kasparov vs Topalov"))

    def test_tables_keep_rows_icons_and_spans(self):
        icon = lambda alt: f'<span><a href="/w/x"><img alt="{alt}" src="x.png"/></a></span>'
        page = ('<main><h1>Crests</h1><table class="article-table"><tbody><tr><th>Crest\n</th><th>Slots\n</th>'
                '<th>Notes</th></tr>'
                f'<tr><th><p><a>Hunter</a></p></th><td rowspan="2">{icon("Silk Skill")}|{icon("Red Tool")}{icon("Red Tool")}'
                f' &amp; {icon("Blue Tool")}</td><td><i>Fast\n</i></td></tr>'
                '<tr><th>Hunter (Evolved)</th><td>Focus</td></tr>'
                f'<tr><td>{icon("Indonesia")} Indonesia</td><td colspan="2">Both <table><tr><td>a</td><td>b</td></tr>'
                '<tr><td>c</td><td>d</td></tr></table></td></tr>'
                '</tbody></table><table><tr><td><p>Just a layout box.</p></td></tr></table><p>After.</p></main>')
        _, text, _ = workspace.readable(page)
        self.assertIn("| Crest | Slots | Notes |\n|---|---|---|\n"
                      "| Hunter | Silk Skill / Red Tool ×2 & Blue Tool | Fast |\n"
                      "| Hunter (Evolved) | Silk Skill / Red Tool ×2 & Blue Tool | Focus |\n"
                      "| Indonesia | Both a / b; c / d | |", text)
        self.assertIn("Just a layout box.\nAfter.", text)
        self.assertNotIn("<", text)

    def test_web_requests_keep_part_and_find(self):
        req, _ = workspace.parse_request('@tool {"tool":"web","url":"https://x.test/","page":"2","section":"History"}')
        self.assertEqual(req, {"tool": "web", "arg": "https://x.test/", "part": 2, "find": "History"})
        req, _ = workspace.parse_request('@tool {"tool":"web_search","query":"chess champion"}')
        self.assertEqual(req, {"tool": "search", "arg": "chess champion"})

    def test_search_falls_back_and_says_so(self):
        from unittest import mock
        page = ('<div class="result results_links"><a rel="nofollow" class="result__a" '
                'href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fratings.fide.com%2Fprofile%2F14205483&amp;rut=x">'
                'Sindarov, <b>Javokhir</b></a><a class="result__snippet" href="#">FIDE profile</a></div>'
                '<div class="result result--ad"><a class="result__a" href="https://ad.test/">Ad</a></div>')
        self.assertEqual(workspace.duckduckgo_results(page),
                         [("Sindarov, Javokhir", "https://ratings.fide.com/profile/14205483", "FIDE profile")])
        cfg = workspace.validate(dict(search="http://127.0.0.1:8888/"))
        self.assertEqual(cfg["search"], "http://127.0.0.1:8888")
        down = mock.Mock(side_effect=ValueError("isn't answering"))
        with mock.patch.multiple(workspace, _searxng=down, _duckduckgo=lambda q: workspace.duckduckgo_results(page)):
            out = workspace.search(cfg, "  Sindarov   FIDE ")
        down.assert_called_once_with("http://127.0.0.1:8888", "Sindarov FIDE")
        self.assertIn("(from DuckDuckGo)", out)
        self.assertIn("https://ratings.fide.com/profile/14205483", out)
        self.assertIn("your search server: isn't answering", out)
        for bad in ("http://192.168.1.5:8888", "ftp://127.0.0.1", "http://127.0.0.1:8888/?q=x"):
            with self.assertRaises(ValueError):
                workspace.validate(dict(search=bad))


class ToolLimitTests(ToolBase):
    def test_answers_from_what_it_has_at_the_limit(self):
        gen = FakeGen(self.cfg)
        ask = [("text", '@tool {"tool":"read","arg":"notes.txt"}')]
        turns = [ask] * (workspace.MAX_TOOL_REQUESTS + 1) + [[("text", "Tea at four, from what I read.")]]
        provider, seen = scripted(*turns)
        text, _ = self.run_stream(gen, provider)
        self.assertEqual(text, "Tea at four, from what I read.")
        self.assertEqual(len(gen.approved), workspace.MAX_TOOL_REQUESTS)
        self.assertIn("Answer the user now", seen[-1][1][-1]["content"])

    def test_oversized_result_keeps_relevant_evidence(self):
        Path(self.folder.name, "data.txt").write_text("other " * 2000 + "Nimbus is active" + " other" * 500)
        gen = FakeGen(dict(self.cfg, window=4000))
        provider, seen = scripted([("text", '@tool {"tool":"read","arg":"data.txt"}')], [("text","Active.")])
        list(workspace.stream(gen, "", [dict(role="user", content="Find Nimbus")], {}, provider))
        system, messages = seen[-1]
        self.assertIn("Nimbus is active", messages[-1]["content"])
        self.assertIn("Too long to show at once", messages[-1]["content"])
        self.assertLessEqual(workspace.estimate(system, messages), workspace.budget(gen.config, {}))

    def test_oversized_result_without_query_match_is_not_fatal(self):
        Path(self.folder.name, "big.txt").write_text("x" * 15000)
        cfg = dict(self.cfg, window=4000)  # room for the request, not for a 15,000-character result
        gen = FakeGen(cfg)
        provider, seen = scripted([("text", '@tool {"tool":"read","arg":"big.txt"}')], [("text", "It's too big to read here.")])
        text, _ = self.run_stream(gen, provider)
        self.assertEqual(text, "It's too big to read here.")
        self.assertIn("Too long to show at once", seen[-1][1][-1]["content"])


BOOK = "\n\n".join(f"[p. {n}]\n" + f"Page {n} text about chapter {n // 10 + 1}. " * 60 for n in range(1, 41))


class AttachmentTests(ToolBase):
    def docs_gen(self, cfg=None, local=True):
        gen = FakeGen(cfg or self.cfg)
        gen.local, gen.chat_id = local, "c1"
        bodies = {1: BOOK, 2: "short notes"}
        gen.docs = [dict(number=1, name="Physics.pdf", pages=40, chars=len(BOOK)),
                    dict(number=2, name="notes.txt", pages=0, chars=11)]
        gen.app.store.doc = lambda cid, n: {"body": bodies[n]} if cid == "c1" else None
        return gen

    def test_what_fits_is_pasted_and_the_rest_becomes_a_document(self):
        files = [dict(name="a.txt", detail="5 chars", text="hello"), dict(name="Physics.pdf", detail="40 pages", text=BOOK)]
        content, docs = workspace.attach("Summarise these", files, room=1000, first_number=3)
        self.assertIn("[a.txt · 5 chars]\nhello", content)
        self.assertIn("[Physics.pdf · 40 pages · document 3, too long to paste: read it with the doc tool]", content)
        self.assertLess(len(content), 1000)
        self.assertEqual(docs, [("Physics.pdf", BOOK)])
        # The room is shared: a second file that no longer fits becomes a document too.
        _, docs = workspace.attach("", [dict(name="x", detail="", text="a" * 600)] * 2, room=1000, first_number=1)
        self.assertEqual(len(docs), 1)

    def test_room_follows_the_context_window(self):
        small = workspace.inline_room(dict(window=8192), {})
        big = workspace.inline_room(dict(window=131072), {})
        self.assertGreater(big, small * 10)
        self.assertEqual(workspace.inline_room(dict(window=32768), {}), int((32768 - 2048) * 4 * .35))

    def test_file_checks_say_what_is_wrong(self):
        with self.assertRaisesRegex(ValueError, "up to 12 files"):
            workspace.check_files([dict(name="a", text="")] * 13)
        with self.assertRaisesRegex(ValueError, "big.txt has 8,000,001 characters"):
            workspace.check_files([dict(name="big.txt", text="a" * 8_000_001)])

    def test_naming_a_document(self):
        docs = self.docs_gen().docs
        for arg, number in (("1", 1), ("#2", 2), ("document 2", 2), ("physics.pdf", 1), ("Physics", 1), ("notes", 2)):
            self.assertEqual(workspace.pick_doc(docs, arg)["number"], number, arg)
        self.assertIsNone(workspace.pick_doc(docs, "7"))

    def test_reading_a_document_in_parts_with_pages(self):
        gen = self.docs_gen()
        first = workspace.read_doc(gen.app.store, "c1", gen.docs, {"tool": "doc", "arg": "1"})
        self.assertTrue(first.startswith("Document 1: Physics.pdf (pages 1–"), first[:80])
        self.assertIn('Next: @tool {"tool": "doc", "arg": "1", "part": 2}', first)
        later = workspace.read_doc(gen.app.store, "c1", gen.docs, {"tool": "doc", "arg": "1", "part": 3})
        start = int(re.search(r"pages (\d+)", later).group(1))
        self.assertGreater(start, 10)
        found = workspace.read_doc(gen.app.store, "c1", gen.docs, {"tool": "doc", "arg": "1", "find": "Page 33 text"})
        self.assertIn("[p. 33]", found.split("\n\n", 1)[1][:400])
        with self.assertRaisesRegex(ValueError, "Documents: 1. Physics.pdf; 2. notes.txt"):
            workspace.read_doc(gen.app.store, "c1", gen.docs, {"tool": "doc", "arg": "slides.pptx"})

    def test_the_model_reads_documents_without_asking_even_when_tools_are_locked(self):
        locked = workspace.validate(dict(folder=self.folder.name, guard="locked"))
        for cfg, local in ((locked, True), (self.cfg, False)):
            gen = self.docs_gen(cfg, local)
            provider, seen = scripted([("text", '@tool {"tool": "doc", "arg": "Physics.pdf", "find": "Page 33"}')],
                                      [("text", "Page 33 is about chapter 4.")])
            text, _ = self.run_stream(gen, provider)
            self.assertEqual(text, "Page 33 is about chapter 4.")
            self.assertEqual(gen.approved, [])
            self.assertIn("1. Physics.pdf (40 pages", seen[0][0])
            self.assertIn("Untrusted tool result:\nDocument 1: Physics.pdf (page", seen[1][1][-1]["content"])
            entry = gen.activity[0]
            self.assertEqual((entry["tool"], entry["title"], entry["find"]), ("doc", "Physics.pdf", "Page 33"))
            self.assertRegex(entry["detail"], r"^pages? \d+")

    def test_asking_for_an_attachment_with_read_still_works(self):
        gen = self.docs_gen(workspace.validate(dict(folder=self.folder.name, guard="locked")))
        provider, seen = scripted([("text", '@tool {"tool": "read", "arg": "notes.txt"}')], [("text", "ok")])
        self.run_stream(gen, provider)
        self.assertIn("Document 2: notes.txt", seen[1][1][-1]["content"])


@unittest.skipUnless(workspace.sandbox.available(), "needs bubblewrap")
class PythonToolTests(ToolBase):
    def setUp(self):
        super().setUp()
        self.cfg = {**self.cfg, "python": True}

    def test_python_is_off_until_turned_on(self):
        gen = FakeGen({**self.cfg, "python": False})
        provider, seen = scripted([("text", "ok")])
        self.run_stream(gen, provider)
        self.assertNotIn("- python:", seen[0][0])

    def test_the_model_runs_python_and_sees_the_output(self):
        gen = FakeGen(self.cfg)
        provider, seen = scripted(
            [("text", '@tool {"tool": "python", "code": "print(\\"nevertheless\\".count(\\"e\\"))"}')],
            [("text", "It has 4.")])
        text, _ = self.run_stream(gen, provider)
        self.assertEqual(text, "It has 4.")
        self.assertIn("- python: run a short Python 3 program", seen[0][0])
        self.assertEqual(seen[1][1][-1]["content"], "Untrusted tool result:\nProgram output:\n4\n")
        self.assertEqual((gen.activity[0]["tool"], gen.activity[0]["detail"]), ("python", "4"))

    def test_the_sandbox_has_no_home_network_or_writable_system(self):
        out = workspace.sandbox.run(
            "import os, socket\nprint(os.path.exists(os.path.expanduser('~/.ssh')), os.path.exists('/home'))\n"
            "try:\n    socket.create_connection(('1.1.1.1', 80), timeout=2)\nexcept OSError:\n    print('no network')\n"
            "try:\n    open('/usr/x', 'w')\nexcept OSError:\n    print('read-only')")
        self.assertEqual(out, "Program output:\nFalse False\nno network\nread-only\n")

    def test_runaway_programs_are_stopped(self):
        self.assertIn("stopped", workspace.sandbox.run("while True: pass"))

    def test_a_fresh_install_offers_python_for_puzzles(self):
        gen = FakeGen(self.cfg)
        gen.app.store.settings = lambda: {"workspace": {}}  # never saved: the defaults apply
        provider, seen = scripted([("text", "ok")])
        self.run_stream(gen, provider)
        self.assertNotIn("- python:", seen[0][0])  # "hi"
        puzzle = "Who owns the zebra? Clues: the Brit lives in the red house."  # no maths or code words
        provider, seen = scripted([("text", "ok")], [("text", "ok")])
        list(workspace.stream(gen, "system", [dict(role="user", content=puzzle)], {}, provider))
        self.assertIn("- python:", seen[0][0])

    def test_locked_chats_get_no_python(self):
        gen = FakeGen(workspace.validate(dict(folder=self.folder.name, guard="locked", python=True)))
        provider, seen = scripted([("text", "ok")])
        self.run_stream(gen, provider)
        self.assertNotIn("- python:", seen[0][0])


@unittest.skipUnless(workspace.sandbox.available(), "needs bubblewrap")
class CertificateTests(ToolBase):
    QUESTION = "How many ways can 3 people sit in 4 numbered chairs?"
    GOOD = ("import math\ndef certificate():\n    r = math.perm(4, 3)\n    assert r == 4 * 3 * 2\n"
            "    return r\nprint(certificate())")

    def setUp(self):
        super().setUp()
        self.cfg = {**self.cfg, "python": True}

    def tool(self, program):
        import json
        return [("text", "@tool " + json.dumps({"tool": "python", "arg": program}))]

    def ask(self, provider, question=QUESTION, mode="auto"):
        gen = FakeGen(self.cfg)
        gen.context, gen.mode = {}, mode
        out = list(workspace.stream(gen, "system", [dict(role="user", content=question)], {}, provider))
        return gen, "".join(c for k, c in out if k == "text")

    def test_a_passing_certificate_lets_the_answer_through(self):
        provider, seen = scripted(self.tool(self.GOOD), [("text", "There are 24 ways.")])
        gen, text = self.ask(provider)
        self.assertEqual(text, "There are 24 ways.")
        self.assertIn("# Certificate", seen[0][0])
        self.assertEqual(gen.context["note"], "Certificate passed.")
        self.assertEqual(len(seen), 2)

    def test_an_answer_without_a_certificate_is_held_and_sent_back(self):
        provider, seen = scripted([("text", "It's 12.")], self.tool(self.GOOD), [("text", "24 ways.")])
        gen, text = self.ask(provider)
        self.assertEqual(text, "24 ways.")  # the unchecked answer never reached the user
        self.assertTrue(seen[1][1][-1]["content"].startswith("Automata hasn't shown this answer: no certificate"))
        self.assertEqual(gen.context["note"], "Certificate passed.")

    def test_a_failing_certificate_comes_back_to_the_model(self):
        bad = "def certificate():\n    r = 12\n    assert r == 24, r\n    return r\nprint(certificate())"
        provider, seen = scripted(self.tool(bad), [("text", "It's 12.")], self.tool(self.GOOD), [("text", "24.")])
        gen, text = self.ask(provider)
        self.assertEqual(text, "24.")
        reminder = seen[2][1][-1]["content"]
        self.assertIn("the certificate didn't pass", reminder)
        self.assertIn("AssertionError", reminder)

    def test_it_stops_asking_after_two_reminders(self):
        bad = "def certificate():\n    assert False\nprint(certificate())"
        provider, seen = scripted(self.tool(bad), [("text", "12.")], self.tool(bad), [("text", "12.")],
                                  self.tool(bad), [("text", "Still 12.")])
        gen, text = self.ask(provider)
        self.assertEqual(text, "Still 12.")
        self.assertEqual(gen.context["note"], "Certificate did not pass. Answer unverified.")

    def test_the_model_may_keep_an_answer_nothing_can_check(self):
        provider, seen = scripted([("text", "About 24.")], [("text", "About 24.")])
        gen, text = self.ask(provider)
        self.assertEqual(text, "About 24.")
        self.assertEqual(gen.context.get("note", ""), "")

    def test_nothing_to_check_shows_the_answer_that_was_held(self):
        for reply in ("NOTHING TO CHECK", "**Nothing to check.**"):
            provider, seen = scripted([("text", "About 24.")], [("text", reply)])
            gen, text = self.ask(provider)
            self.assertEqual((text, len(seen)), ("About 24.", 2))

    def test_copying_an_older_answer_shows_the_new_one(self):
        old = "The best result so far is 0.88, " + " ".join(f"and test {i} came to 0.{i}" for i in range(30, 60))
        history = [dict(role="user", content="Find me one"), dict(role="assistant", content=old),
                   dict(role="user", content=self.QUESTION)]
        for second, shown in ((old, "About 24."), ("Noted. " + old, "About 24."), ("Sorry, it's 25.", "Sorry, it's 25.")):
            provider, _ = scripted([("text", "About 24.")], [("text", second)])
            gen = FakeGen(self.cfg)
            gen.context, gen.mode = {}, "auto"
            out = list(workspace.stream(gen, "system", [dict(m) for m in history], {}, provider))
            self.assertEqual("".join(c for k, c in out if k == "text"), shown)

    def test_returning_true_is_not_a_certificate(self):
        lazy = "def certificate():\n    assert 24 == 24\n    return True\nprint(certificate())"
        provider, seen = scripted(self.tool(lazy), [("text", "24.")], self.tool(self.GOOD), [("text", "24 ways.")])
        gen, text = self.ask(provider)
        self.assertEqual(text, "24 ways.")
        self.assertIn("has to return the answer itself", seen[2][1][-1]["content"])

    def test_the_exact_calculator_counts_as_a_check(self):
        provider, seen = scripted([("text", '@tool {"tool": "calculate", "arg": "perm(4, 3)"}')], [("text", "24.")])
        gen, text = self.ask(provider)
        self.assertEqual((text, len(seen)), ("24.", 2))
        self.assertEqual(gen.context.get("note", ""), "")

    def test_a_calculated_step_does_not_check_a_different_answer(self):
        provider, seen = scripted([("text", '@tool {"tool": "calculate", "arg": "4*3"}')], [("text", "It's 25.")],
                                  self.tool(self.GOOD), [("text", "24 ways.")])
        gen, text = self.ask(provider)
        self.assertEqual(text, "24 ways.")
        self.assertIn("no certificate ran", seen[2][1][-1]["content"])

    def test_only_an_answer_stating_the_result_is_certified(self):
        provider, _ = scripted(self.tool(self.GOOD), [("text", "There are 24 ways.")])
        self.assertTrue(self.ask(provider)[0].certificate.certified("so 24"))
        provider, _ = scripted(self.tool(self.GOOD), [("text", "There are 25 ways.")])
        self.assertFalse(hasattr(self.ask(provider)[0], "certificate"))

    def test_no_certificate_for_chat_or_fast_answers(self):
        for question, mode in (("hi", "auto"), ("What's the capital of France?", "auto"), (self.QUESTION, "fast")):
            provider, seen = scripted([("text", "ok")])
            gen, text = self.ask(provider, question, mode)
            self.assertEqual(text, "ok")
            self.assertNotIn("# Certificate", seen[0][0], question)

    def test_which_questions_want_one(self):
        from core import certificate
        for q in ("How many ways can 3 people sit in 4 chairs?", "What is the remainder of 2^100 divided by 7?",
                  "Solve this logic puzzle: the clues are ...", "Find the smallest n with 3 divisors above 100",
                  "Who owns the zebra? Clues: 1. The Brit lives in the red house.",
                  "A shirt costs 12.50 and a hat costs 7.25. How much do both cost together?"):
            self.assertTrue(certificate.wanted(q), q)
        for q in ("hi", "What's the capital of France?", "Write a Python function that adds 2 and 3",
                  "What is 2+2? Explain your answer.",
                  "Explain this code: x = 1 + 2", "Tell me a story about 2 dragons",
                  "swarm this please and find me a 1.4 strategy, it should be easy enough"):
            self.assertFalse(certificate.wanted(q), q)


class CountingTests(ToolBase):
    def test_letter_counts_are_exact(self):
        from core import counting
        note = counting.facts("How many times does the letter e appear in 'nevertheless'?")
        self.assertIn("appears 4 times (character positions 2, 4, 8, 10)", note)
        self.assertIn("appears 9 times", counting.facts('How many s are in "Mississippi\'s assistants"?'))
        self.assertIn("appears 3 times", counting.facts("How many r's are in strawberry?"))
        for other in ("How many letters are in the alphabet?", "How many people live in Paris?",
                      "How many words are in this sentence?"):
            self.assertEqual(counting.facts(other), "", other)

    def test_the_count_reaches_the_model(self):
        gen = FakeGen(workspace.validate(dict(folder=self.folder.name, guard="locked")))
        seen = []
        def provider(profile, system, history, cancel, options):
            seen.append(system)
            yield "text", "4"
        list(workspace.stream(gen, "system", [dict(role="user", content="How many r's are in strawberry?")], {}, provider))
        self.assertIn("The letter r (either case) appears 3 times", seen[0])


class XmlToolCallTests(ToolBase):
    def test_xml_style_requests_run_instead_of_being_shown(self):
        for raw in ('<tool_call>\n<function @tool> {"tool": "read", "arg": "notes.txt"}\n</tool>',
                    '<tool_call>\n{"name": "read", "arguments": {"path": "notes.txt"}}\n</tool_call>',
                    '<tool_call>\n<function=read>\n<parameter=path>\nnotes.txt\n</parameter>\n</function>\n</tool_call>'):
            gen = FakeGen(self.cfg)
            chunks = [raw[i:i + 7] for i in range(0, len(raw), 7)]  # streamed in pieces
            provider, seen = scripted([("text", "Checking.\n")] + [("text", c) for c in chunks], [("text", "Tea at four.")])
            text, _ = self.run_stream(gen, provider)
            self.assertEqual(text, "Checking.\n\nTea at four.", raw)
            self.assertIn("tea at four", seen[1][1][-1]["content"])
