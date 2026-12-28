"""PDFs: making them (core/pdf.py and the pdf tool), serving them, and reading PDFs from the web."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from core import pdf, workspace
from test_automata import Base
from test_workspace import FakeGen, ToolBase, scripted

POPPLER = shutil.which("pdftotext") is not None
SAMPLE = """# Study plan — café edition

Intro with **bold**, *italic*, `code` and a [link](https://example.com/guide).

## Week 1

1. Read chapter one
2. Practice problems
   - easy ones first

- [x] Done task
- [ ] Open task

> A quoted line.

| Day | Topic | Minutes |
|---|---|---:|
| Mon | Limits | 45 |
| Tue | Derivatives with a long description that has to wrap inside its cell | 60 |

```python
print("hello")
```

---

A link written out: <https://example.org/x>. Snowman ☃ and 日本 are outside the fonts.

\\newpage

## Appendix

Last page.
"""


def text_of(data):
    return subprocess.run(["pdftotext", "-layout", "-", "-"], input=data, capture_output=True, check=True).stdout.decode()


class RenderTests(unittest.TestCase):
    def test_a_document_becomes_a_valid_pdf(self):
        data, pages, lost = pdf.render(SAMPLE)
        self.assertTrue(data.startswith(b"%PDF-1.4") and data.rstrip().endswith(b"%%EOF"))
        self.assertEqual(pages, 2)  # \newpage starts the appendix on its own page
        self.assertEqual(lost, 3)  # ☃, 日 and 本
        self.assertEqual(len(re.findall(rb"/URI \(https://", data)), 2)  # both links are clickable
        offset = int(re.search(rb"startxref\n(\d+)", data).group(1))
        self.assertTrue(data[offset:].startswith(b"xref"))

    @unittest.skipUnless(POPPLER, "needs Poppler")
    def test_poppler_reads_back_the_content(self):
        data, _, _ = pdf.render(SAMPLE)
        text = text_of(data)
        for words in ("Study plan — café edition", "Read chapter one", "Derivatives", "print(\"hello\")",
                      "A quoted line.", "Last page.", "1 / 2", "2 / 2"):
            self.assertIn(words, text)
        self.assertNotIn("**", text)
        info = subprocess.run(["pdfinfo", "-enc", "UTF-8", "-"], input=data, capture_output=True).stdout.decode()
        self.assertRegex(info, r"Title:\s+Study plan — café edition\n")

    @unittest.skipUnless(shutil.which("pdffonts"), "needs Poppler")
    def test_the_apps_fonts_are_embedded_as_subsets(self):
        data, _, _ = pdf.render(SAMPLE)
        fonts = subprocess.run(["pdffonts", "-"], input=data, capture_output=True, check=True).stdout.decode()
        for name in ("CormorantGaramond-Medium", "SpaceGrotesk-Regular", "SpaceGrotesk-SemiBold", "IBMPlexMono-Regular"):
            self.assertRegex(fonts, rf"[A-Z]{{6}}\+{name}\s+CID TrueType\s+Identity-H\s+yes yes yes")
        self.assertLess(len(data), 80_000)  # only the glyphs in use are kept

    def test_greek_and_scripts_the_fonts_lack_are_spelled_out(self):
        clean = pdf._Text()
        self.assertEqual(clean("ε < δ, 2¹⁶, x² and H₂O"), "epsilon < delta, 2^16, x² and H_2O")
        self.assertEqual(clean.lost, 0)

    def test_white_paper_leaves_out_the_background_and_grid(self):
        self.assertTrue(pdf._Layout("t", pdf._Text()).pages[0])  # bone paper and grid
        self.assertEqual(pdf._Layout("t", pdf._Text(), paper="white").pages[0], [])
        bone, white = pdf.render(SAMPLE)[0], pdf.render(SAMPLE, paper="white")[0]
        self.assertLess(len(white), len(bone))
        if POPPLER:
            self.assertEqual(text_of(white), text_of(bone))

    def test_long_words_wrap_instead_of_running_off_the_page(self):
        layout = pdf._Layout("t", pdf._Text())
        lines = layout.wrap(pdf.inline("x" * 400), pdf.BODY, pdf.WIDTH)
        self.assertGreater(len(lines), 3)
        self.assertTrue(all(sum(p[3] for p in line) <= pdf.WIDTH + .02 for line in lines))

    def test_a_word_exactly_as_wide_as_its_cell_stays_whole(self):
        layout = pdf._Layout("t", pdf._Text())
        self.assertEqual(len(layout.wrap(pdf.inline("Dragon"), 9, pdf.width("Dragon", "R", 9))), 1)

    def test_many_pages_and_a_long_code_block(self):
        data, pages, _ = pdf.render("# Log\n\n```\n" + "\n".join(f"line {i}" for i in range(400)) + "\n```\n")
        self.assertGreater(pages, 4)
        self.assertEqual(data.count(b"/Type /Page "), pages)


class PdfToolTests(ToolBase):
    def setUp(self):
        super().setUp()
        self.data = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.data.cleanup()
        super().tearDown()

    def ask(self, gen, provider, question):
        gen.app.data_dir = self.data.name
        out = list(workspace.stream(gen, "system", [dict(role="user", content=question)], {}, provider))
        return "".join(c for k, c in out if k == "text")

    def test_offered_only_when_the_user_asks_for_a_pdf(self):
        provider, seen = scripted([("text", "ok")], [("text", "ok")])
        self.ask(FakeGen(self.cfg), provider, "What is a derivative?")
        self.assertNotIn("- pdf:", seen[0][0])
        self.ask(FakeGen(self.cfg), provider, "Make me a PDF cheat sheet on derivatives")
        self.assertIn("- pdf: make a PDF the user can download", seen[1][0])

    def test_the_model_makes_a_pdf_and_gets_a_link(self):
        gen = FakeGen({**self.cfg, "guard": "ask"})
        provider, seen = scripted(
            [("text", '@tool {"tool": "create_pdf", "filename": "../../Cheat sheet?.pdf", '
                      '"content": "# Derivatives\\n\\n- d/dx x^2 = 2x"}')],
            [("text", "Here it is.")])
        self.assertEqual(self.ask(gen, provider, "Make a PDF cheat sheet"), "Here it is.")
        self.assertEqual(gen.approved, [])  # it only writes into Automata's own data folder
        result = seen[1][1][-1]["content"]
        link = re.search(r"\[Cheat sheet-.pdf\]\((/files/([0-9a-f]{32})/Cheat%20sheet-.pdf)\)", result)
        self.assertTrue(link, result)
        saved = Path(self.data.name, "files", link.group(2), "Cheat sheet-.pdf")
        self.assertTrue(saved.read_bytes().startswith(b"%PDF"))
        entry = gen.activity[0]
        self.assertEqual((entry["tool"], entry["url"], entry["detail"], entry["ok"]),
                         ("pdf", link.group(1), "1 page", True))

    def test_a_request_without_content_is_handed_back(self):
        gen = FakeGen(self.cfg)
        provider, seen = scripted([("text", '@tool {"tool": "pdf", "arg": "x.pdf"}')], [("text", "Sorry.")])
        self.ask(gen, provider, "pdf please")
        self.assertIn('pdf needs "text"', seen[1][1][-1]["content"])

    def test_locked_chats_get_no_pdf_tool(self):
        provider, seen = scripted([("text", "ok")])
        self.ask(FakeGen(workspace.validate(dict(folder=self.folder.name, guard="locked"))), provider, "a pdf")
        self.assertNotIn("- pdf:", seen[0][0])


@unittest.skipUnless(POPPLER, "needs Poppler")
class WebPdfTests(unittest.TestCase):
    def test_text_comes_with_page_marks(self):
        data, _, _ = pdf.render(SAMPLE)
        title, text, _, about = workspace.pdf_text(data)
        self.assertEqual(title, "Study plan — café edition")
        self.assertIn("[p. 1]\nStudy plan", text)
        self.assertIn("[p. 2]\nAppendix", text)
        self.assertEqual(about, "(PDF, 2 pages)")

    def test_a_pdf_without_text_says_so(self):
        footers, pdf._Layout.footers = pdf._Layout.footers, lambda self: None  # a page with nothing on it
        try:
            data, _, _ = pdf.render("")
        finally:
            pdf._Layout.footers = footers
        with self.assertRaisesRegex(ValueError, "no text layer"):
            workspace.pdf_text(data)

    def test_fetch_reads_a_pdf_answer(self):
        data, _, _ = pdf.render(SAMPLE)
        original = workspace._hop, workspace._public
        workspace._public = lambda url: ("example.com", "93.184.216.34")
        workspace._hop = lambda url, host, address: (200, {"content-type": "application/pdf"}, data, False)
        try:
            out = workspace.fetch("https://example.com/plan.pdf", find="Appendix")
        finally:
            workspace._hop, workspace._public = original
        self.assertTrue(out.startswith("https://example.com/plan.pdf\nStudy plan — café edition\n(PDF, 2 pages)"))
        self.assertIn("Last page.", out)


class ServingTests(Base):
    def test_made_pdfs_are_served_by_their_link_only(self):
        result = workspace.make_pdf(self.dir, {"arg": "notes.pdf", "text": "# Notes\n\nHello."})
        link = re.search(r"\]\((/files/[^)]+)\)", result).group(1)
        with urllib.request.urlopen(f"http://127.0.0.1:{self.app.port}{link}") as r:
            self.assertEqual(r.headers["Content-Type"], "application/pdf")
            self.assertIn("inline; filename*=UTF-8''notes.pdf", r.headers["Content-Disposition"])
            self.assertTrue(r.read().startswith(b"%PDF"))
        for bad in ("/files/" + "0" * 32 + "/notes.pdf", "/files/abc/notes.pdf", link.replace(".pdf", ".txt"),
                    "/files/..%2f..%2fautomata.db"):
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(f"http://127.0.0.1:{self.app.port}{bad}")
            self.assertEqual(caught.exception.code, 404, bad)

    def test_a_chat_exports_as_pdf(self):
        cid = self.chat(self.route()["id"])
        self.say(cid, "Hello there")
        r = urllib.request.Request(f"http://127.0.0.1:{self.app.port}/api/chats/{cid}/pdf", headers={"X-Automata": "1"})
        with urllib.request.urlopen(r) as resp:
            data = resp.read()
            self.assertIn("attachment; filename*=UTF-8''automata-", resp.headers["Content-Disposition"])
        self.assertTrue(data.startswith(b"%PDF"))
        if POPPLER:
            text = text_of(data)
            self.assertIn("YOU", text)  # speaker names are small uppercase labels, as in the app
            self.assertIn("Hello there", text)
            self.assertIn("AUTOMATA", text)
        r = urllib.request.Request(f"http://127.0.0.1:{self.app.port}/api/chats/{cid}/pdf?paper=white",
                                   headers={"X-Automata": "1"})
        with urllib.request.urlopen(r) as resp:
            self.assertRegex(resp.headers["Content-Disposition"], r"-print\.pdf$")
            self.assertTrue(resp.read().startswith(b"%PDF"))

    def test_a_research_lab_chat_exports_as_a_report(self):
        cid = self.chat(self.route()["id"])
        store = self.app.store
        store.add_message(cid, "user", "Count the top events on a small box.")
        ideas = ["Count-min sketch", "Exact hash map", "Sampling"]
        activity = [dict(tool="lab", arg="Research Lab", ok=True),
                    dict(tool="lab", arg="Candidate approaches", ok=True, candidates=ideas, own=1, decision=None),
                    dict(tool="lab", arg="Round 1/3 · Decision", ok=True, candidates=ideas, own=1,
                         decision=dict(keep=[1], reasons=["Bounded memory.", "Too much I/O.", "Misses rare keys."]))]
        m = store.add_message(cid, "assistant", "### Round 1/3 · Agent 1 · findings\n\nIt fits in 1 MB.\n\n"
                                                "### Recommendation\n\nUse the sketch with a top-k heap.")
        store.update_message(m["id"], activity=json.dumps(activity))
        r = urllib.request.Request(f"http://127.0.0.1:{self.app.port}/api/chats/{cid}/pdf", headers={"X-Automata": "1"})
        with urllib.request.urlopen(r) as resp:
            data = resp.read()
        self.assertTrue(data.startswith(b"%PDF"))
        if POPPLER:
            text = " ".join(text_of(data).split())
            for words in ("PROBLEM", "Count the top events", "RECOMMENDATION", "Use the sketch with a top-k heap.",
                          "Round 1 · 1 kept, 2 dropped", "01 KEEP", "02 DROP", "Your approach · Count-min sketch",
                          "Too much I/O.", "WORKING NOTES", "It fits in 1 MB."):
                self.assertIn(words, text)
            self.assertLess(text.index("Use the sketch"), text.index("WORKING NOTES"))


if __name__ == "__main__":
    unittest.main()
