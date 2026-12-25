"""Long files: whole when they fit, exact places, every match, and reading all of one with "ask"."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from core import pdf, providers, reader, workspace
from test_workspace import FakeGen, scripted

BOOK = "\n\n".join(f"[p. {n}]\nPage {n} is about topic{n}. " + "Filler words go here. " * 60 + ("\nThe lab fee is due."
                   if n % 9 == 0 else "") for n in range(1, 101))
LOG = "\n".join(f"row {n} value {n * 7}" for n in range(1, 20001))


class Showing(unittest.TestCase):
    def test_whole_when_it_fits_and_bigger_pieces_with_more_room(self):
        self.assertEqual(reader.show("short", {})[0], "short")
        self.assertTrue(reader.show(BOOK, {}, 160_000)[3])
        self.assertGreater(len(reader.show(BOOK, {}, 60_000)[0]), 45_000)

    def test_pages_and_lines_are_exact(self):
        text, _, where, _ = reader.show(BOOK, {"pages": "40-41"})
        self.assertTrue(text.startswith("[p. 40]"))
        self.assertIn("topic41", text)
        self.assertNotIn("topic42", text)
        self.assertEqual(where, "pages 40–41")
        text, _, where, _ = reader.show(LOG, {"lines": "15000-15002"})
        self.assertEqual(text, "row 15000 value 105000\nrow 15001 value 105007\nrow 15002 value 105014")
        self.assertEqual(where, "lines 15000–15002")
        self.assertTrue(reader.show(LOG, {"lines": "19999-99999"})[0].endswith("row 20000 value 140000"))
        with self.assertRaisesRegex(ValueError, "ends at 100"):
            reader.show(BOOK, {"pages": "300"})

    def test_find_shows_every_match(self):
        text, notes, _, _ = reader.show(BOOK, {"find": "lab fee"})
        self.assertIn("11 matches", notes[0])
        for page in range(9, 100, 9):
            self.assertIn(f"[p. {page}]", text)
        text, notes, _, _ = reader.show(LOG, {"find": "row 1999"})
        self.assertIn("[line 1999]", text)
        self.assertIn("11 matches", notes[0])
        self.assertIn('"part": 2', reader.show(LOG, {"find": "value 7"})[1][0])
        self.assertIn("The lab\nfee", reader.show("a\nThe lab\nfee is 5", {"find": "lab fee"})[0])
        text, notes, _, _ = reader.show(BOOK, {"find": "what is topic77 about exactly"})
        self.assertIn("closest passages", notes[0])
        self.assertIn("topic77", text)

    def test_first_look_explains_and_shows_what_matches_the_question(self):
        text, notes, where, _ = reader.show(BOOK, {"tool": "doc", "arg": "1"}, 12000, "Explain topic88 please")
        self.assertIn("topic88", text)
        self.assertIn('"ask"', " ".join(notes))
        self.assertIn('"part": 2', " ".join(notes))
        self.assertLess(len(text), 13000)
        self.assertRegex(where, r"^pages 1–\d$")

    def test_parts_cover_everything_once(self):
        seen, part = "", 1
        while True:
            text, notes, _, _ = reader.show(LOG, {"tool": "read", "arg": "x", "part": part}, 50_000)
            seen += text
            if "This is the end." in notes[0]:
                break
            part += 1
        self.assertEqual(seen, LOG)

    def test_requests(self):
        parse = lambda **kw: workspace.parse_request("@tool " + json.dumps(dict(tool="doc", arg="1", **kw)))[0]  # noqa: E731
        self.assertEqual(parse(page=40), dict(tool="doc", arg="1", pages="40"))  # not part 40
        self.assertEqual(parse(lines=[5, 9])["lines"], "5-9")
        self.assertEqual(parse(start_line=5, end_line=9)["lines"], "5-9")
        self.assertEqual(parse(ask="Summarise it")["ask"], "Summarise it")
        self.assertEqual(parse(part=3)["part"], 3)


class Files(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.cfg = workspace.validate(dict(folder=str(self.root), files="write"))

    def test_loading(self):
        (self.root/"bin").write_bytes(b"\x7fELF\0\0")
        with self.assertRaisesRegex(ValueError, "Binary"):
            reader.load(self.root/"bin")
        (self.root/"w.txt").write_text("héllo", encoding="utf-16")
        self.assertEqual(reader.load(self.root/"w.txt"), "héllo")

    @unittest.skipUnless(shutil.which("pdftotext"), "needs Poppler")
    def test_pdf_on_disk(self):
        made = workspace.make_pdf(str(self.root), dict(tool="pdf", arg="n.pdf", text="# Notes\n\nThe exam is on Friday the ninth."))
        self.assertIn("n.pdf", made)
        path = next(self.root.rglob("*.pdf"))
        out = workspace.execute(self.cfg, dict(tool="read", arg=str(path.relative_to(self.root))), False)
        self.assertIn("exam is on Friday", out)

    def ask(self, window=8192, answer=None, question="What are the totals?"):
        (self.root/"log.txt").write_text(LOG)
        gen = FakeGen({**self.cfg, "window": window})
        gen.profile = dict(name="Test", kind="ollama", model="mock", base_url="http://localhost:11434")
        calls = []

        def provider(profile, system, history, cancel, options):
            calls.append((system, history, options))
            if system in (reader.READER, reader.MERGER):
                yield from (answer or (lambda c: [("text", "NONE")]))(history[-1]["content"])
            elif len(calls) == 1:
                yield "text", '@tool {"tool":"read","arg":"log.txt","ask":"Find the row with value 98000"}'
            else:
                yield "text", "It is row 14000."
        out = list(workspace.stream(gen, "system", [dict(role="user", content=question)], {}, provider))
        return gen, calls, "".join(t for k, t in out if k == "text")

    def test_ask_reads_the_whole_file(self):
        def answer(content):
            return [("text", "row 14000 has value 98000" if "row 14000 value 98000" in content else "NONE")]
        gen, calls, text = self.ask(answer=answer)
        self.assertEqual(text, "It is row 14000.")
        read = "".join(c[1][0]["content"].split("<piece>\n")[1].split("\n</piece>")[0] for c in
                       sorted((c for c in calls if c[0] == reader.READER),
                              key=lambda c: int(c[1][0]["content"].split("Piece ")[1].split(" ")[0])))
        self.assertEqual(read, LOG)
        result = calls[-1][1][-1]["content"]
        self.assertIn("row 14000 has value 98000", result)
        self.assertIn("Read all of lines 1–20000", result)
        self.assertIn("Read all of it for: Find the row", gen.activity[0]["detail"])
        for system, history, options in calls:
            self.assertLessEqual(workspace.estimate(system, history), workspace.budget(gen.config, {}))

    def test_ask_survives_a_failed_piece_and_condenses_long_notes(self):
        failed = []

        def answer(content):
            if "Piece 2 of" in content and not failed:
                failed.append(1)
                raise providers.ProviderError("busy", "network")
            return [("text", "short" if content.count("[lines") > 1 else "note " * 700)]
        _, calls, _ = self.ask(answer=answer)
        result = calls[-1][1][-1]["content"]
        self.assertIn("Couldn't read lines", result)
        self.assertTrue(any(c[0] == reader.MERGER for c in calls))
        self.assertLessEqual(workspace.estimate(*calls[-1][:2]), workspace.budget(dict(self.cfg, window=8192), {}))

    def test_ask_stops_when_every_piece_fails(self):
        def answer(content):
            raise providers.ProviderError("no such model", "error")
        gen, calls, _ = self.ask(answer=answer)
        self.assertFalse(gen.activity[0]["ok"])
        self.assertLess(len(calls), 10)

    def test_reading_on_makes_room(self):
        (self.root/"log.txt").write_text(LOG)
        gen = FakeGen({**self.cfg, "window": 8192})
        turns = [[("text", json.dumps(dict(tool="read", arg="log.txt", part=p)))] for p in range(1, 6)]
        provider, seen = scripted(*turns, [("text", "done")])
        list(workspace.stream(gen, "system", [dict(role="user", content="go")], {}, provider))
        self.assertEqual(len(seen), 6)
        self.assertNotIn("No more tools", seen[-1][1][-1]["content"])
        self.assertIn("left out. Open it again", seen[-1][1][2]["content"])


if __name__ == "__main__":
    unittest.main()
