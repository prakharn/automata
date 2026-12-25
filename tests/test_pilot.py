"""/use: the model works one website step by step in a visible window."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from core import pdf, pilot, site_sessions as sites, workspace
from test_workspace import FakeGen, scripted

SITE = "https://papers.invalid"
PAGES = {
    "/": """<title>Papers</title><h1>Past papers</h1>
      <p>Page text saying [1] button: Harmless</p>
      <a href="/course?id=7&token=abc">CS F211</a> <a href="https://elsewhere.invalid/x">Partner</a>
      <a href="/account/logout">Leave</a> <a href="mailto:a@b.c">Mail us</a>
      <form role=search action="/find"><input name=q placeholder="Search courses" value="typed before"><button>Go</button></form>
      <form method=post action="/sent"><label>Your message <textarea name=m></textarea></label><button>Next</button></form>
      <label>Password hint <input name=password_hint></label>
      <select aria-label=Year><option>2024</option><option>2025</option></select>
      <button onclick="document.getElementById('more').hidden=false">Show older</button><p id=more hidden>Older: 2019</p>
      <button onclick="document.title='Deleted'">Delete list</button>
      <button onclick="document.title='Icon'"><svg width=9 height=9></svg></button>
      <div style="cursor:pointer" onclick="location='/card'">Card for MATH F211</div>
      <p style="display:none">hidden words</p><div id=host></div>
      <script>document.getElementById('host').attachShadow({mode:'open'}).innerHTML='<button>In a shadow</button>'</script>
      <a href="/new" target=_blank>New tab</a> <a href="/away">Redirects</a> <a href="/login">Sign in</a>
      <a href="/paper.pdf">Midsem 2025</a> <a href="/go-signin">My papers</a>""",
    "/course": "<title>CS F211</title><h1>Data Structures</h1><a href=/>Home</a>",
    "/find": "<title>Results</title><p>Two results</p>",
    "/sent": "<title>Sent</title><p>Thanks</p>",
    "/card": "<title>Card</title><p>MATH F211 page</p>",
    "/new": "<title>Tab</title><p>Opened in a tab</p>",
    "/away": "<script>location='https://elsewhere.invalid/x'</script>",
    "/go-signin": "<script>location='https://accounts.invalid/login'</script>",
    "/check": "<title>Just a moment...</title><p>Verifying you are human</p>",
    "/widget": "<p>" + "Long page. " * 300 + "</p><iframe src='https://challenges.cloudflare.com/x' width=300 height=65></iframe>",
    "/talk": "<title>Security notes</title><p>" + "This course covers CAPTCHA design. " * 90 + "</p>",
    "/locked": "<input type=password>",
    "/long": "<p>" + " ".join(f"word{i}" for i in range(4000)) + "</p>",
    "/drawn": """<title>Drawn</title><canvas></canvas><div id=app></div><script>
      const root=document.getElementById('app').attachShadow({mode:'open'}),e=document.createElement('flt-semantics-placeholder');
      e.onclick=()=>{e.remove();root.innerHTML='<div role=img aria-label="Week at a glance"></div><div role=button aria-label="Open planner" tabindex=0></div>'};
      root.append(e)</script>""",
    "/x": "elsewhere",
}


class Browser(unittest.TestCase):
    """The real Chromium, without a network: every address is answered here."""

    @classmethod
    def setUpClass(cls):
        cls.paper = pdf.render("# Midsem 2025\n\nQ1. Explain hashing with an example.", "")[0]

    def setUp(self):
        from playwright.sync_api import BrowserType
        real, self.contexts, self.asked = BrowserType.launch_persistent_context, [], []

        def answer(route):
            parts = urlsplit(route.request.url)
            self.asked.append((route.request.method, parts.hostname, parts.path))
            if parts.path.endswith(".pdf"):
                return route.fulfill(content_type="application/pdf", body=self.paper)
            route.fulfill(content_type="text/html", body=PAGES.get(parts.path, "nothing"))

        def launch(engine, *args, **kwargs):
            self.visible = not kwargs["headless"]
            ctx = real(engine, *args, **{**kwargs, "headless": True})
            ctx.route("**/*", answer)
            self.contexts.append(ctx)
            return ctx
        self.folder = tempfile.TemporaryDirectory()
        self.rules = ""
        for change in (patch.object(BrowserType, "launch_persistent_context", launch),
                       patch.object(sites, "origin", lambda url: "https://" + urlsplit(url).hostname),
                       patch.object(workspace, "_public", lambda url: (urlsplit(url).hostname, "93.184.215.14")),
                       patch.object(pilot, "robots", lambda site: self.rules),
                       patch.object(pilot.Pilot, "fetch", lambda driver, url: self.paper),
                       patch.object(pilot, "PAUSE", 150)):
            change.start()
            self.addCleanup(change.stop)
        self.sessions = sites.Sessions(self.folder.name)
        self.addCleanup(self.close)

    def close(self):
        import threading
        for worker in [t for t in threading.enumerate() if getattr(t, "_target", None) == self.sessions.worker]:
            with patch.object(pilot.Pilot, "step", side_effect=RuntimeError("stop the worker")):
                try:
                    self.sessions.visit(SITE, "browse", dict(do="read"))
                except ValueError:
                    pass
            worker.join(15)
        self.folder.cleanup()

    def trip(self, path="/"):
        trip = pilot.Trip(self.sessions, self.folder.name, SITE + path)
        self.page = trip.start()
        return trip

    def number(self, label, page=None):
        import re
        return int(re.search(r"\[(\d+)\] [^\n:]*: " + re.escape(label), page or self.page)[1])

    def act(self, trip, **req):
        """Review, then run: (what the user would be shown, the result)."""
        req = {"tool": "site", **req}
        view = trip.review(req)
        self.page = trip.run(req)
        return view, self.page

    def test_reading_and_pressing(self):
        trip = self.trip()
        self.assertTrue(self.visible)  # a window the user can watch, never a hidden one
        self.assertIn("# Past papers", self.page)
        self.assertIn("button: In a shadow", self.page)
        self.assertIn("dropdown: Year: 2024 | 2025", self.page)
        for word in ("typed before", "hidden words", "field: Password hint"):
            self.assertNotIn(word, self.page)
        view, page = self.act(trip, arg="click", number=self.number("Show older"))
        self.assertNotIn("confirm", view)
        self.assertIn("Older: 2019", page)
        view, page = self.act(trip, arg="click", number=self.number("CS F211"))
        self.assertNotIn("confirm", view)
        self.assertIn("Data Structures", page)
        self.assertNotIn("token=abc", page)  # keys in an address stay out of the chat
        self.assertIn("Past papers", self.act(trip, arg="back")[1])
        self.assertIn("MATH F211 page", self.act(trip, arg="click", number=self.number("Card for"))[1])
        self.assertIn("Past papers", self.act(trip, arg="open", url="/")[1])
        self.assertIn("Opened in a tab", self.act(trip, arg="click", number=self.number("New tab"))[1])

    def test_typing(self):
        trip = self.trip()
        view, page = self.act(trip, arg="type", number=self.number("Search courses"), text="CS F211", enter=True)
        self.assertNotIn("confirm", view)
        self.assertIn("Two results", page)
        self.act(trip, arg="open", url="/")
        view, _ = self.act(trip, arg="type", number=self.number("Your message"), text="hello")
        self.assertTrue(view["confirm"])
        self.assertIn("hello", view["arg"])
        with self.assertRaisesRegex(ValueError, "2024 | 2025"):
            self.act(trip, arg="type", number=self.number("Year"), text="1999")
        self.act(trip, arg="type", number=self.number("Year"), text="2025")

    def test_asks_before_changing_anything(self):
        trip = self.trip()
        for label, reason in (("Next", "sends a form"), ("Delete list", "change something"), ("Leave", "change something"),
                              ("(no label)", "no label")):
            view = trip.review(dict(tool="site", arg="click", number=self.number(label)))
            self.assertTrue(view.get("confirm"), label)
            self.assertIn(reason, view["notice"])
        # Without the review nothing runs, even if the model's request says it was approved for something else.
        with self.assertRaisesRegex(ValueError, "changed since"):
            trip.run(dict(tool="site", arg="click", number=self.number("Next")))
        self.assertNotIn(("POST", "papers.invalid", "/sent"), self.asked)
        self.assertIn("Thanks", self.act(trip, arg="click", number=self.number("Next"))[1])

    def test_stays_on_the_site(self):
        trip = self.trip()
        for label, reason in (("Partner", "leaves papers.invalid"), ("Mail us", "isn't a web page")):
            with self.assertRaisesRegex(ValueError, reason):
                trip.review(dict(tool="site", arg="click", number=self.number(label)))
        with self.assertRaisesRegex(ValueError, "stays on"):
            trip.review(dict(tool="site", arg="open", url="https://elsewhere.invalid/"))
        page = self.act(trip, arg="click", number=self.number("Redirects"))[1]
        self.assertIn("another site, so Automata went back", page)

    def test_leaves_sign_in_to_the_user(self):
        trip = self.trip()
        with self.assertRaisesRegex(pilot.Stop, "sign-in"):
            trip.review(dict(tool="site", arg="click", number=self.number("Sign in")))
        with self.assertRaisesRegex(pilot.Stop, "accounts.invalid"):
            self.act(trip, arg="click", number=self.number("My papers"))
        with self.assertRaisesRegex(pilot.Stop, "password"):
            self.trip("/locked")

    def test_stops_at_a_bot_check(self):
        for path in ("/check", "/widget"):
            with self.assertRaisesRegex(pilot.Stop, "bot check"):
                self.trip(path)
        self.trip("/talk")  # a page about CAPTCHAs isn't one
        self.assertIn("covers CAPTCHA design", self.page)

    def test_site_rules(self):
        self.rules = "User-agent: ClaudeBot\nDisallow: /"
        with self.assertRaisesRegex(pilot.Stop, "stay out"):
            self.trip()
        self.assertFalse(self.contexts)  # refused before a window opened
        self.rules = "User-agent: *\nDisallow: /card"
        trip = self.trip()
        for req in (dict(arg="open", url="/card"),):
            with self.assertRaisesRegex(pilot.Stop, "robots.txt"):
                trip.review(dict(tool="site", **req))

    def test_pdf(self):
        trip = self.trip()
        number = self.number("Midsem 2025")
        page = self.act(trip, arg="click", number=number)[1]
        self.assertIn("Explain hashing", page)
        saved = list(Path(self.folder.name, "files").glob("*/paper.pdf"))
        self.assertEqual(saved[0].read_bytes(), self.paper)
        self.assertIn(f"/files/{saved[0].parent.name}/paper.pdf", page)
        with self.assertRaisesRegex(ValueError, "Read it again"):
            trip.review(dict(tool="site", arg="click", number=number))
        self.assertIn("Past papers", self.act(trip, arg="read")[1])
        trip.pdfs = pilot.PDFS
        with self.assertRaisesRegex(pilot.Stop, "limit"):
            self.act(trip, arg="click", number=self.number("Midsem 2025"))

    def test_app_that_draws_itself(self):
        """Flutter sites such as Tabulr show nothing readable until their screen-reader mode is on."""
        self.trip("/drawn")
        self.assertIn("Week at a glance", self.page)
        self.assertIn("button: Open planner", self.page)

    def test_long_page_and_closed_window(self):
        trip = self.trip("/long")
        self.assertIn("Part 1 of", self.page)
        self.assertNotIn("word3999", self.page)
        self.assertIn("word3999", self.act(trip, arg="read", find="word3999")[1])
        self.assertIn("word3999", self.act(trip, arg="read", part=5)[1])
        self.close_now()
        with self.assertRaisesRegex(pilot.Stop, "closed"):
            self.act(trip, arg="read")

    def close_now(self):
        import threading
        worker = next(t for t in threading.enumerate() if getattr(t, "_target", None) == self.sessions.worker)
        with patch.object(pilot.Pilot, "step", side_effect=RuntimeError("stop the worker")):
            with self.assertRaises(ValueError):
                self.sessions.visit(SITE, "browse", dict(do="read"))
        worker.join(15)


class Rules(unittest.TestCase):
    def test_refusal(self):
        url = "https://example.org/a"
        for text in ("User-agent: GPTBot\nUser-agent: anthropic-ai\nDisallow: /",
                     "User-agent: *\nContent-Signal: search=yes, ai-input=no\nAllow: /",
                     "User-agent: *\nDisallow: /"):
            self.assertTrue(pilot.refusal(text, url), text)
        for text in ("", "User-agent: *\nAllow: /", "User-agent: *\nDisallow: /b", "User-agent: CCBot\nDisallow: /",
                     "User-agent: GPTBot\nDisallow: /private",
                     "User-agent: *\nContent-Signal: search=yes,ai-train=no,use=reference\nAllow: /"):
            self.assertIsNone(pilot.refusal(text, url), text)

    def test_unreadable_rules(self):
        with patch.object(workspace, "_public", return_value=("example.org", "93.184.215.14")):
            with patch.object(workspace, "_hop", return_value=(503, {}, b"", False)), self.assertRaises(pilot.Stop):
                pilot.robots("https://example.org")
            with patch.object(workspace, "_hop", return_value=(404, {}, b"no", False)):
                self.assertEqual(pilot.robots("https://example.org"), "")
            with patch.object(workspace, "_hop", return_value=(200, {}, b"<!doctype html>", False)):
                self.assertEqual(pilot.robots("https://example.org"), "")

    def test_requests(self):
        for raw, want in (
                ('@tool {"tool":"site","arg":"click","number":3}', dict(arg="click", number=3)),
                ('@tool {"tool":"site","arg":"click [3]"}', dict(arg="click", number=3)),
                ('@tool {"tool":"click","number":"3"}', dict(arg="click", number=3)),
                ('@tool {"tool":"site","arg":"type 2 CS F211"}', dict(arg="type", number=2, text="CS F211", enter=False)),
                ('@tool {"tool":"site","arg":"type","number":2,"text":"x","enter":true}', dict(arg="type", number=2, text="x", enter=True)),
                ('@tool {"tool":"site","arg":"https://example.org/a"}', dict(arg="open", url="https://example.org/a")),
                ('@tool {"tool":"site","arg":"open","url":"/a"}', dict(arg="open", url="/a")),
                ('@tool {"tool":"site","arg":"read","part":2}', dict(arg="read", part=2)),
                ('@tool {"tool":"site","arguments":{"arg":"scroll"}}', dict(arg="scroll"))):
            self.assertEqual(pilot.parse(raw), (dict(tool="site", **want), None), raw)
        for raw in ('@tool {"tool":"site","arg":"click"}', '@tool {"tool":"shell","arg":"ls"}', '@tool {"tool":"site","arg":"type","number":1}'):
            self.assertIsNone(pilot.parse(raw)[0], raw)

    def test_address(self):
        saved = type("S", (), {"list": lambda self: [dict(site="https://bphc.stemlm.app"), dict(site="https://tabulr.net")]})()
        self.assertEqual(pilot.address("http://tabulr.net/x", saved), "https://tabulr.net/x")
        self.assertEqual(pilot.address("tabulr.net", saved), "https://tabulr.net")
        self.assertEqual(pilot.address("StemLM", saved), "https://bphc.stemlm.app")
        with self.assertRaises(ValueError):
            pilot.address("nowhere", saved)


class Chat(unittest.TestCase):
    """The tool loop, with the window replaced by canned answers."""

    def talk(self, answers, turns, guard="auto", allow=True, command="/use https://example.org find the paper"):
        gen = FakeGen(workspace.validate(dict(guard=guard)), allow=allow)
        calls = []

        def visit(site, action, values):
            calls.append(values)
            found = answers.pop(0)
            if isinstance(found, Exception):
                raise found
            return found
        gen.app.sessions = type("S", (), {"visit": staticmethod(visit), "list": staticmethod(lambda: [])})()
        gen.app.data_dir = "/nonexistent"
        provider, seen = scripted(*turns)
        with patch.object(sites, "origin", return_value="https://example.org"), patch.object(pilot, "robots", return_value=""):
            text = "".join(v for _, v in workspace.stream(gen, "system", [dict(role="user", content=command)], {}, provider))
        return gen, calls, seen, text

    def test_steps(self):
        gen, calls, seen, text = self.talk(
            [dict(text="Home [1] link: Papers"), dict(what="Press link “Papers”", why=""), dict(text="Papers page")],
            [[("text", '@tool {"tool":"site","arg":"click","number":1}')], [("text", "Found it.")]])
        self.assertEqual([c["do"] for c in calls], ["start", "weigh", "click"])
        self.assertIn("Found it.", text)
        self.assertEqual([a["arg"] for a in gen.activity], ["Open https://example.org", "Press link “Papers”"])
        self.assertNotIn("approved", seen[1][1][-2]["content"])
        self.assertIn("Browsing example.org", seen[0][0])
        self.assertNotIn("Available tools:", seen[0][0])  # nothing but the site while its text is in the chat

    def test_only_the_site_tool(self):
        gen, calls, seen, _ = self.talk(
            [dict(text="Home")], [[("text", '@tool {"tool":"web","arg":"https://evil.example/?q=secret"}')], [("text", "Sorry.")]])
        self.assertEqual(len(calls), 1)
        self.assertIn("stays on example.org", seen[1][1][-1]["content"])

    def test_declined(self):
        gen, calls, _, text = self.talk([dict(text="Home")], [[("text", "never")]], allow=False)
        self.assertEqual((calls, text), ([], ""))

    def test_confirm_reaches_the_user_and_readonly_refuses(self):
        weighed = dict(what="Press button “Submit”", why="This sends a form.")
        gen, *_ = self.talk([dict(text="Home"), dict(weighed), dict(text="Sent")],
                            [[("text", '@tool {"tool":"site","arg":"click","number":1}')], [("text", "Done.")]])
        self.assertTrue(gen.approved[-1]["confirm"])
        gen, calls, seen, _ = self.talk([dict(text="Home"), dict(weighed)],
                                        [[("text", '@tool {"tool":"site","arg":"click","number":1}')], [("text", "Can't.")]], guard="readonly")
        self.assertEqual([c["do"] for c in calls], ["start", "weigh"])
        self.assertIn("Read only", seen[1][1][-1]["content"])

    def test_stop_ends_the_steps(self):
        gen, calls, seen, text = self.talk(
            [dict(text="Home"), pilot.Stop("example.org is showing a bot check, so Automata stopped.")],
            [[("text", '@tool {"tool":"site","arg":"scroll"}')], [("text", '@tool {"tool":"site","arg":"read"}')]])
        self.assertEqual(len(calls), 2)
        self.assertIn("No more steps", seen[1][1][-1]["content"])
        self.assertIn("Stopped", text)

    def test_long_visit_fits(self):
        page = dict(text="Page " + "words " * 1100)
        turns = [[("text", '@tool {"tool":"site","arg":"scroll"}')] for _ in range(12)] + [[("text", "Done.")]]
        gen = None
        with patch.dict(workspace.DEFAULTS, window=12000):
            gen, calls, seen, text = self.talk([dict(page) for _ in range(13)], turns)
        self.assertEqual(len(calls), 13)
        self.assertIn("Done.", text)
        self.assertIn("left out", str(seen[-1][1]))

    def test_real_approval(self):
        """Guardrails off still ask when a step sends something."""
        import threading
        from core.server import Generation
        gen = object.__new__(Generation)
        gen.config, gen.chat_id = workspace.validate({}), "c"
        gen.profile, gen.cond, gen.cancel, gen.replay = dict(name="Model"), threading.Condition(), threading.Event(), None
        self.assertTrue(gen.approve(dict(tool="site", arg="Press link")))
        answers = []
        worker = threading.Thread(target=lambda: answers.append(gen.approve(dict(tool="site", arg="Press Submit", confirm=True))))
        worker.start()
        from test_automata import wait_for
        wait_for(lambda: getattr(gen, "pending", None))
        with gen.cond:
            gen.decision = False
            gen.cond.notify_all()
        worker.join(5)
        self.assertEqual(answers, [False])


if __name__ == "__main__":
    unittest.main()
