"""Study state and evidence routing without contacting a real model."""
import base64
import importlib.util
import io
import shutil
import struct
import subprocess
import unittest
import zipfile
from unittest.mock import patch

from core import learn, providers
from core.store import Store


def _book():
    pages = ["Contents\nChapter 1 Vector Spaces .......... 3\nChapter 2 Linear Maps .......... 10\n"
             "Chapter 3 Eigenvalues .......... 17"]
    pages.append("Preface\\nChapter 4 shows that every operator matters.")
    chapters = {3: ("1", "Vector Spaces", [("1.1", "Fields and Scalars"), ("1.2", "Subspaces")],
                    "A vector space over a field is closed under addition and scalar multiplication."),
                10: ("2", "Linear Maps", [("2.1", "Definition of Linear Maps"), ("2.2", "Null Space and Range")],
                     "The null space of T is the set of vectors that T maps to zero; null space and range"
                     " give the rank nullity theorem."),
                17: ("3", "Eigenvalues", [("3.1", "Invariant Subspaces"), ("3.2", "Characteristic Polynomial")],
                     "An eigenvalue is a root of the characteristic polynomial det(A - tI).")}
    for page in range(3, 24):
        lines = [f"CHAPTER {max(n for n in chapters if n <= page) // 7 + 1}. RUNNING HEADER     {page}"]
        if page in chapters:
            number, title, sections, lead = chapters[page]
            lines += ["", f"Chapter {number}", title, "", lead]
            for i, (sec, name) in enumerate(sections):
                lines += [""] * 0
                if i == 0:
                    lines += [f"{sec} {name}", lead]
        for sec_page, (number, title, sections, lead) in chapters.items():
            if page == sec_page + 2:
                lines += [f"{sections[1][0]} {sections[1][1]}", lead]
        lines.append("Filler about matrices and bases. " * 20)
        pages.append("\n".join(lines))
    while len(pages) < 23:
        pages.append("")
    return "\n\n".join(f"[p. {i+1}]\n{p}" for i, p in enumerate(pages))


BOOK = _book()


class LearnTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.db.close)
        self.catalog = learn.Courses(self.store)
        self.course = self.catalog.create({"name": "Matrices"})

    @patch("core.learn.providers.stream_chat")
    def test_tutor_can_fill_in_missing_steps(self, stream):
        lesson = ("The definition gives us the next equality. " * 140).strip()
        stream.return_value = iter([("text", lesson)])
        result = learn.discuss(dict(kind="openai", base_url="http://127.0.0.1:9/v1"), {"question": "Find the rank.", "solution": "Two pivots."},
                                {"answer": "Why do we count pivots?", "turns": []})
        self.assertEqual(result["reply"], lesson)
        self.assertIn("first principles", stream.call_args.args[1])
        self.assertNotIn("five short sentences", stream.call_args.args[1])

    def test_material_updates_are_versioned_and_deleted_together(self):
        cid = self.course["id"]
        request = dict(action="add", revision=0, kind="PYQ", name="Midsem", text="Find the rank.")
        self.catalog.change(cid, request)
        with self.assertRaises(ValueError):
            self.catalog.change(cid, request)
        self.assertEqual(len(self.catalog.get(cid)["materials"]), 1)
        self.catalog.change(cid, dict(action="delete", revision=1))
        self.assertFalse(self.store._rows("SELECT * FROM materials"))

    @patch("core.learn.generate")
    def test_mapping_and_format_evidence(self, generate):
        source = [dict(name="Quiz", kind="PYQ", body="Find the rank. A. 1 B. 2")]
        def topic(name, dependencies):
            return dict(name=name, prerequisites=dependencies, related=[], difficulty=4,
                        sources=[1, 900], types=["Reduction"], explanation="Basis vectors.",
                        chances=[dict(assessment="Quiz", chance=80), dict(assessment="Midsem", chance=25),
                                 dict(assessment="Compre", chance=45)],
                        evidence="Quiz question 1", cards=[])
        generate.return_value = dict(topics=[topic("Rank", ["Basis"]), topic("Basis", [])],
                                     formats=[dict(assessment="Quiz", format="Multiple choice")])
        topics = learn.build_map({}, self.course, source, 8000, lambda _: None)
        self.assertEqual(topics[1]["prerequisites"], [0])
        self.assertEqual(topics[1]["sources"], [1])
        self.assertEqual(topics[1]["relevance"]["Midsem"], 25)
        # No evaluation scheme in the reply: the defaults, with Compre called Finals.
        self.assertEqual([a["name"] for a in self.course["assessments"]], ["Quiz", "Midsem", "Finals"])
        self.assertEqual(topics[1]["relevance"]["Finals"], 45)
        generate.return_value = dict(cards=[], problems=[
            dict(kind="Reduction", question="What is the rank?", difficulty=3,
                 format="mcq", choices=["1","2"], answer="B", hint="Count pivots.",
                 solution="Two pivots.")])
        learn.practice({}, topics[1], source, 8000, lambda _: None, "", "Quiz", self.course)
        self.assertIn("Multiple choice", generate.call_args.args[-1])
        q = topics[1]["problems"][0]
        self.assertEqual(learn.evaluate({}, q, dict(answer="2"))["verdict"], "solved")
        self.assertEqual(learn.evaluate({}, q, dict(answer="1"))["verdict"], "missed")

    def test_reference_book_is_a_material_kind(self):
        cid = self.course["id"]
        self.assertIn("Reference book", learn.KINDS)
        course = self.catalog.change(cid, dict(action="add", revision=0, kind="Reference book",
                                               name="Handbook", text="Eigenvalues table."))
        self.assertEqual(course["materials"][0]["kind"], "Reference book")
        with self.assertRaisesRegex(ValueError, "material type"):
            self.catalog.change(cid, dict(action="add", revision=1, kind="Novel", name="x", text="y"))

    def test_book_limits_are_larger_but_still_enforced(self):
        learn.size_check("Textbook", 150 * learn.MB)
        with self.assertRaisesRegex(ValueError, "160 MB"):
            learn.size_check("Reference book", 161 * learn.MB)
        with self.assertRaisesRegex(ValueError, "Textbook or Reference book"):
            learn.size_check("Handout", 33 * learn.MB)
        self.assertGreater(learn.REQUEST_BYTES, learn.BOOK_BYTES * 4 // 3)
        long = "word " * 700_000  # 3.5 million characters
        self.assertEqual(len(learn.text_check("Textbook", long)), len(long.strip()))
        with self.assertRaisesRegex(ValueError, "2,000,000"):
            learn.text_check("Notes", long)
        with self.assertRaisesRegex(ValueError, "8,000,000"):
            learn.text_check("Textbook", "x" * 8_000_001)
        cid = self.course["id"]
        with self.assertRaisesRegex(ValueError, "2,000,000"):
            self.catalog.change(cid, dict(action="add", revision=0, kind="Notes", name="n", text=long))
        course = self.catalog.change(cid, dict(action="add", revision=0, kind="Textbook", name="b", text=long))
        self.assertEqual(course["materials"][0]["size"], len(long.strip()))

    def scan(self, unreadable=(), by_hand=(), **options):
        """Read a book with one typed page and 150 scanned ones."""
        def run(command, raw, *rest):
            if command[0] == "pdftotext":
                return ("Text page\n" * 3 + "\f" + "\f".join([" "] * 150) + "\f").encode()
            return command[2].encode()  # pdftoppm: the page number stands in for the picture

        def ocr(picture):
            if int(picture) in unreadable:
                raise ValueError("tesseract couldn't read it")
            return f"Scanned text of page {picture.decode()}", 40 if int(picture) in by_hand else 90
        with patch.object(learn, "run", side_effect=run), patch.object(learn, "ocr", side_effect=ocr) as seen:
            try:
                return learn.extract("book.pdf", b"%PDF", "Textbook", **options)
            finally:
                self.reads = seen.call_count

    def test_long_scanned_books_are_read_in_page_order(self):
        notes = []
        body, scanned = self.scan(progress=notes.append)
        self.assertTrue(scanned)
        self.assertEqual(self.reads, 150)
        self.assertEqual([int(n) for n in learn.re.findall(r"Scanned text of page (\d+)", body)], list(range(2, 152)))
        self.assertIn("[p. 151]\nScanned text of page 151", body)
        self.assertEqual(notes[-1], "Reading scanned pages: 150 of 150")

    def test_one_unreadable_scan_does_not_lose_the_book(self):
        body, _ = self.scan(unreadable={40})
        self.assertIn("[p. 40]\n" + learn.UNREAD_PAGE, body)
        self.assertIn("Scanned text of page 41", body)
        with self.assertRaisesRegex(ValueError, "couldn't read"):
            self.scan(unreadable=set(range(200)))

    def test_handwritten_pages_go_to_the_model_and_printed_ones_do_not(self):
        asked = []

        def reader(picture, stop):
            asked.append(int(picture))
            return "$K_s = 1/R$"
        body, _ = self.scan(by_hand={5, 9}, reader=reader)
        self.assertEqual(asked, [5, 9])
        self.assertIn("[p. 5]\n$K_s = 1/R$", body)
        self.assertIn("Scanned text of page 6", body)

    def test_handwriting_the_model_cannot_read_is_marked(self):
        asked = []

        def reader(picture, stop):
            asked.append(picture)
            raise learn.providers.ProviderError("no pictures here")
        body, _ = self.scan(by_hand={5, 9, 12, 14}, reader=reader)
        self.assertEqual(len(asked), 2)  # it gives up instead of failing on every page
        self.assertEqual(body.count(learn.HANDWRITTEN), 4)
        self.assertEqual(self.scan(by_hand={5})[0].count(learn.HANDWRITTEN), 1)  # no model at all

    def test_handwriting_only_goes_to_a_model_on_this_pc(self):
        local = dict(kind="openai", model="m", base_url="http://127.0.0.1:9/v1")
        cloud = dict(local, base_url="https://api.example.com/v1")

        class Store:
            def __init__(self, default): self.default = default
            def settings(self): return dict(default_profile="x")
            def profile(self, pid): return self.default
        self.assertIsNone(learn.handwriting(Store(cloud), cloud))
        self.assertIsNone(learn.handwriting(Store(None)))
        with patch.object(learn.providers, "stream_chat", return_value=iter([("thinking", "hm"), ("text", "[blank]")])) as chat:
            self.assertEqual(learn.handwriting(Store(local), cloud)(b"jpg"), "")
        self.assertEqual(chat.call_args.args[0], local)

    def test_reading_scans_can_be_stopped(self):
        stop = learn.threading.Event()
        with self.assertRaisesRegex(ValueError, "Stopped"):
            self.scan(stop=stop, progress=lambda note: stop.set())
        self.assertLess(self.reads, 150)

    def test_outline_uses_real_headings_not_contents_or_running_headers(self):
        outline = learn.outline(BOOK)
        titles = [(e["title"], e["page"]) for e in outline if e["level"] == 1]
        self.assertEqual(titles[:3], [("Chapter 1: Vector Spaces", 3), ("Chapter 2: Linear Maps", 10),
                                      ("Chapter 3: Eigenvalues", 17)])
        sections = {e["title"]: e["page"] for e in outline if e["level"] == 2}
        self.assertEqual(sections["2.2 Null Space and Range"], 12)
        self.assertFalse(any("shows that" in e["title"] for e in outline))

    @patch("core.learn.generate")
    def test_books_are_outlined_without_model_calls(self, generate):
        sources = [dict(name="Handout", kind="Handout", body="Quiz covers chapters 1-2."),
                   dict(name="Axler", kind="Textbook", body=BOOK * 40),
                   dict(name="Tables", kind="Reference book", body="SECRET-TABLE " * 50000)]
        messages = []
        text = learn.digest({}, sources, 20000, messages.append)
        generate.assert_not_called()
        self.assertLessEqual(len(text), 20000)
        self.assertIn("[Source 2 | Textbook | Axler", text)
        self.assertIn("Chapter 3: Eigenvalues (p. 17)", text)
        self.assertIn("[Source 3 | Reference book | Tables", text)
        self.assertNotIn("SECRET-TABLE", text)
        self.assertIn("Quiz covers chapters", text)
        self.assertTrue(any(m.startswith("Outlined Axler") for m in messages))
        # A book with no headings still gets a sampled outline.
        plain, found = learn.book_outline(1, dict(name="P", kind="Textbook", body="plain words " * 90000), 6000)
        self.assertIn("Sampled outline", plain)
        self.assertLessEqual(len(plain), 6000)

    def test_retrieval_finds_relevant_pages(self):
        sources = [dict(name="Quiz", kind="PYQ", body="eigenvalue eigenvalue"),
                   dict(name="Axler", kind="Textbook", body=BOOK, id="b1")]
        found = learn.retrieve(sources, learn.query_terms("Eigenvalues characteristic polynomial"), 2, 400)
        self.assertTrue(found)
        self.assertEqual(found[0]["source"], 2)
        first, last = found[0]["pages"]
        self.assertTrue(first <= 17 <= last or first <= 19 <= last, found[0]["pages"])
        self.assertIn("characteristic polynomial", found[0]["text"])
        self.assertEqual(learn.retrieve(sources, {}, 2), [])
        # The contents page names every chapter but is never offered as reading.
        listed = learn.retrieve(sources, learn.query_terms("Vector Spaces Linear Maps Eigenvalues"), 5, 300)
        self.assertTrue(listed)
        self.assertNotIn(1, [p["pages"][0] for p in listed])

    @patch("core.learn.generate")
    def test_map_readings_and_practice_pull_book_passages(self, generate):
        sources = [dict(name="Axler", kind="Textbook", body=BOOK * 30, id="b1"),
                   dict(name="Tutorial 4", kind="Tutorial", body="Find the null space of A.")]
        topic = dict(name="Null space", prerequisites=[], related=[], difficulty=4, sources=[1],
                     types=["Kernel computation"], explanation="Vectors mapped to zero.",
                     chances=[dict(assessment="Quiz", chance=50)], evidence="Chapter 2", cards=[])
        generate.return_value = dict(topics=[topic], formats=[])
        topics = learn.build_map({}, self.course, sources, 12000, lambda _: None)
        reading = topics[0]["readings"][0]
        first, last = reading["pages"]
        self.assertEqual(reading["id"], "b1")
        self.assertTrue(first <= 10 <= last or first <= 12 <= last, reading["pages"])
        generate.return_value = dict(cards=[], problems=[dict(
            kind="Kernel computation", question="Find null A.", difficulty=3, format="written",
            choices=[], answer="span", hint="Row reduce.", solution="Row reduce A.")])
        messages = []
        learn.practice({}, topics[0], sources, 12000, messages.append, "", "Quiz", self.course)
        material = generate.call_args.args[-1]
        self.assertIn("Book passages for this topic", material)
        self.assertIn("null space of T", material)
        self.assertIn("Find the null space of A.", material)
        self.assertLess(len(material), 14000)
        self.assertTrue(any(m.startswith("Searching 1 book for Null space") for m in messages))

    def test_checks_receive_book_passages_with_course_numbering(self):
        cid = self.course["id"]
        self.catalog.change(cid, dict(action="add", revision=0, kind="PYQ", name="Quiz", text="Q1"))
        self.catalog.change(cid, dict(action="add", revision=1, kind="Reference book", name="Handbook",
                                      text=BOOK))
        topic = dict(name="Eigenvalues")
        question = dict(question="Compute the characteristic polynomial of A.", kind="Eigenvalues")
        text = self.catalog.reference(cid, topic, question)
        self.assertIn("[Source 2 | Reference book | Handbook | p", text)
        self.assertIn("characteristic polynomial", text)
        self.assertLessEqual(len(text), 2600)

    @unittest.skipUnless(importlib.util.find_spec("fsrs"), "Install requirements.txt")
    def test_fsrs_review_cannot_be_double_applied(self):
        card = learn.cards([dict(front="Rank?", back="Dimension of the image.")])[0]
        learn.review(card, 3)
        self.assertEqual(card["reviews"], 1)
        self.assertIsNotNone(card["schedule"]["stability"])
        with self.assertRaises(ValueError):
            learn.review(card, 4)

    def _zip_bytes(self, entries):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for name, content in entries.items():
                zf.writestr(name, content)
        return buf.getvalue()

    def test_zip_upload_unpacks_valid_files_and_skips_junk_or_unsafe(self):
        cid = self.course["id"]
        archive = self._zip_bytes({
            "Notes/week1.txt": "Eigenvalues and eigenvectors.",
            "__MACOSX/Notes/._week1.txt": "metadata",
            ".DS_Store": "junk",
            "../evil.txt": "escape",
            "bad.bin": b"\x00\x01\x02\x03",
            "Tutorials/tut1.md": "Problem 1: Show A is invertible.",
        })
        res = self.catalog.change(cid, dict(
            action="add", revision=0, kind="Notes", name="course.zip",
            file=base64.b64encode(archive).decode(),
        ))
        names = [m["name"] for m in res["materials"]]
        self.assertEqual(names, ["Notes/week1.txt", "Tutorials/tut1.md"])
        self.assertTrue(all(m["kind"] == "Notes" for m in res["materials"]))
        self.assertEqual(len(res["skipped"]), 1)
        self.assertIn("bad.bin", res["skipped"][0])

    @patch("core.learn.generate")
    def test_batch_and_zip_auto_categorize_materials(self, generate):
        profile = self.store.save_profile(dict(name="Local", kind="openai", model="mock",
                                                 base_url="http://127.0.0.1:8080/v1"))
        self.store.set_setting("default_profile", profile["id"])
        cid = self.course["id"]
        archive = self._zip_bytes({
            "PYQs/midsem_2025.txt": "Midsem Exam. Answer all questions.",
            "syllabus.txt": "Course syllabus and grading policy.",
        })
        long_book = ("Chapter 1 Vector Spaces. " * 120_000).strip()
        generate.return_value = dict(items=[
            dict(index=1, kind="Notes"),       # loose lecture notes
            dict(index=2, kind="PYQ"),         # from zip
            dict(index=3, kind="Handout"),     # from zip
            dict(index=4, kind="Notes"),       # >2M chars: must be constrained to Textbook
        ])
        res = self.catalog.change(cid, dict(
            action="add", revision=0, kind="Auto",
            files=[
                dict(name="lec1.txt", file=base64.b64encode(b"Lecture 1: spans and bases.").decode()),
                dict(name="dump.zip", file=base64.b64encode(archive).decode()),
                dict(name="big_textbook.txt", file=base64.b64encode(long_book.encode()).decode()),
            ],
        ))
        generate.assert_called_once()
        got = [(m["name"], m["kind"]) for m in res["materials"]]
        self.assertEqual(got, [
            ("lec1.txt", "Notes"),
            ("PYQs/midsem_2025.txt", "PYQ"),
            ("syllabus.txt", "Handout"),
            ("big_textbook.txt", "Textbook"),
        ])

    def test_auto_categorize_requires_route_and_retype_validates_limits(self):
        cid = self.course["id"]
        with self.assertRaisesRegex(ValueError, "model route"):
            self.catalog.change(cid, dict(
                action="add", revision=0, kind="Auto", name="notes.txt", text="Lecture 1",
            ))
        res = self.catalog.change(cid, dict(
            action="add", revision=0, kind="Notes", name="notes.txt", text="Lecture 1",
        ))
        mid = res["materials"][0]["id"]
        retyped = self.catalog.change(cid, dict(action="retype", revision=res["revision"], id=mid, kind="PYQ"))
        self.assertEqual(retyped["materials"][0]["kind"], "PYQ")
        long_book = "word " * 500_000  # 2.5M chars
        res2 = self.catalog.change(cid, dict(
            action="add", revision=retyped["revision"], kind="Textbook", name="book.txt", text=long_book,
        ))
        book_id = res2["materials"][1]["id"]
        with self.assertRaisesRegex(ValueError, "2,000,000"):
            self.catalog.change(cid, dict(action="retype", revision=res2["revision"], id=book_id, kind="Notes"))

    def test_slides_and_lab_sheets_categories_and_fallback(self):
        self.assertIn("Slides", learn.KINDS)
        self.assertIn("Lab sheets", learn.KINDS)
        self.assertEqual(learn._fallback_kind("Week03_Deck.pptx", "Topic overview"), "Slides")
        self.assertEqual(learn._fallback_kind("lab04_circuits.pdf", "Experiment 4 procedure"), "Lab sheets")
        for name, kind in {"General/Solutions_Quiz-1/Quiz I Solutions.pdf": "PYQ", "Mid-Sem/Solution_sheet_Mid-Sem.pdf": "PYQ",
                           "Tut_test-4 Solutions.pdf": "PYQ", "NOTICE/TUTORIAL/TUT_06_15th_Sept_U.pdf": "Tutorial",
                           "NOTICE/LAB DOCUMENTS/DD_Expt-6-Doc.pdf": "Lab sheets", "NOTICE/Quiz Schedule/QUIZ SCHEDULE.pdf": "Handout",
                           "L1/LECTURE SLIDES/Lect_02_06082026_U.pdf": "Slides", "cs_f214_FinalHandout.pdf": "Handout",
                           "Logic/Lecture-3/Logic_6_Aug.pptx": "Slides", "Lectures/labs/lab1/1.c": "Lab sheets",
                           "Lectures/L1/L1.md": "Notes", "Notes_Quotient_topology.pdf": "Notes"}.items():
            with self.subTest(name):
                self.assertEqual(learn._fallback_kind(name, "Dates of the quiz" if kind == "Slides" else ""), kind)
        cid = self.course["id"]
        # Add both categories directly via catalog and confirm persistence
        r1 = self.catalog.change(cid, dict(action="add", revision=0, kind="Slides", name="week1.pptx", text="Slide 1"))
        r2 = self.catalog.change(cid, dict(action="add", revision=r1["revision"], kind="Lab sheets", name="lab1.txt", text="Lab 1"))
        self.assertEqual([m["kind"] for m in r2["materials"]], ["Slides", "Lab sheets"])

    def test_openai_json_streams_and_ignores_thinking(self):
        seen = []

        def fake_post(profile, system, messages, stream, opts=None):
            seen.append((stream, dict(opts or {})))
            payload = (
                b'data: {"choices":[{"delta":{"reasoning_content":"pondering..."}}]}\n\n'
                b'data: {"choices":[{"delta":{"content":"{\\"topics\\": []}"}}]}\n\n'
                b'data: [DONE]\n\n'
            )
            return io.BytesIO(payload)

        profile = dict(kind="openai", base_url="http://127.0.0.1:8080/v1", model="unbound-1.4")
        with patch.object(providers, "_openai_post", fake_post):
            got = providers.complete_json(profile, "sys", "prompt", {"type": "object"})
        self.assertEqual(got, {"topics": []})
        self.assertTrue(seen[0][0])

    def _build_ppt(self, pp_stream: bytes) -> bytes:
        # Build a minimal valid OLE2 v3 file (512-byte sectors) with Root Entry + PowerPoint Document.
        def rec(ver_inst, rtype, data):
            return struct.pack("<HHI", ver_inst, rtype, len(data)) + data
        sec = 512
        pp_secs = max(1, (len(pp_stream) + sec - 1) // sec)
        pp_padded = pp_stream.ljust(pp_secs * sec, b"\x00")
        # Sectors: 0 = FAT, 1 = Directory, 2.. = PowerPoint Document
        fat_entries = [0xFFFFFFFD, 0xFFFFFFFE] + [2 + i + 1 for i in range(pp_secs - 1)] + [0xFFFFFFFE]
        fat_sec = struct.pack(f"<{len(fat_entries)}I", *fat_entries).ljust(sec, b"\xff")

        def dir_entry(name, otype, start, size):
            raw_name = (name + "\x00").encode("utf-16-le")
            buf = bytearray(128)
            buf[:len(raw_name)] = raw_name
            struct.pack_into("<HB", buf, 64, len(raw_name), otype)
            struct.pack_into("<II", buf, 116, start, size)
            return bytes(buf)

        dir_sec = (
            dir_entry("Root Entry", 5, 0xFFFFFFFE, 0)
            + dir_entry("PowerPoint Document", 2, 2, len(pp_stream))
        ).ljust(sec, b"\x00")
        hdr = bytearray(512)
        hdr[:8] = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
        struct.pack_into("<HH", hdr, 24, 0x003E, 0x0003)  # minor, major v3
        struct.pack_into("<HHH", hdr, 28, 0xFFFE, 9, 6)   # byte order, sec_shift=9, mini_shift=6
        struct.pack_into("<IIIIIIII", hdr, 44, 1, 1, 0, 4096, 0xFFFFFFFE, 0, 0xFFFFFFFE, 0)
        difat = [0] + [0xFFFFFFFF] * 108
        struct.pack_into("<109I", hdr, 76, *difat)
        return bytes(hdr) + fat_sec + dir_sec + pp_padded

    def test_legacy_ppt_ole2_extracts_slide_text_and_skips_master(self):
        def rec(ver_inst, rtype, data):
            return struct.pack("<HHI", ver_inst, rtype, len(data)) + data
        master = rec(0x000F, 0x03F8, rec(0x0000, 0x0FA8, b"Click to edit Master title style"))
        slide1 = rec(0x000F, 0x03EE, rec(0x0000, 0x0FA0, "Algorithms & Trees".encode("utf-16-le"))
                     + rec(0x0000, 0x0FA8, b"Time complexity\rBig-O notation"))
        raw = self._build_ppt(master + slide1)
        text, scanned = learn.extract("DSA - L1.ppt", raw, "Slides")
        self.assertFalse(scanned)
        self.assertIn("[Slide 1]", text)
        self.assertIn("Algorithms & Trees", text)
        self.assertIn("Time complexity\nBig-O notation", text)
        self.assertNotIn("Click to edit Master", text)


class ArchiveTests(unittest.TestCase):
    FILES = {"lab1/1.c": "int main(){}", ".vscode/c_cpp_properties.json": "{}", "lab3/.vscode/x.json": "{}", ".git/HEAD": "x",
             "__MACOSX/a.txt": "x", "lab1/._1.c": "x", "node_modules/a.js": "x", "notes..final.txt": "kept"}

    def archive(self):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for name, body in self.FILES.items():
                z.writestr(name, body)
        return out.getvalue()

    def test_hidden_and_tool_files_are_dropped(self):
        entries, skipped = learn.unpack_zip(self.archive())
        self.assertEqual([n for n, _ in entries], ["lab1/1.c", "notes..final.txt"])
        self.assertEqual(skipped, [])

    @unittest.skipUnless(shutil.which("bsdtar"), "bsdtar isn't installed")
    def test_other_archives(self):
        seven = subprocess.run(["bsdtar", "--format", "7zip", "-cf", "-", "@-"], input=self.archive(), capture_output=True, check=True).stdout
        self.assertEqual(learn.unpack_archive("x.7z", seven)[0][0], ("lab1/1.c", b"int main(){}"))
        with self.assertRaisesRegex(ValueError, "damaged"):
            learn.unpack_archive("x.rar", b"not an archive")
        with patch.object(learn, "ZIP_MAX_BYTES", 50), self.assertRaisesRegex(ValueError, "too large"):
            learn.unpack_archive("x.7z", seven)
        with patch.object(learn.shutil, "which", return_value=None), self.assertRaisesRegex(ValueError, "Install bsdtar"):
            learn.unpack_archive("x.rar", b"")

    def test_scan_with_typed_marks_is_recognized(self):
        listing = ("page num type width height color comp bpc enc interp object ID x-ppi y-ppi size ratio\n---\n"
                   "1 0 image 2184 3064 rgb 3 8 jpeg no 7 0 264 264 740K 3.8%\n"  # fills the page
                   "2 1 image 300 300 rgb 3 8 jpeg no 8 0 264 264 40K 3.8%\n"  # a logo
                   "3 2 image 2184 3064 rgb 3 8 jpeg no 9 0 264 264 740K 3.8%\n")
        text = "[1 M]     [2 M]    [2 M]\fA short title page\f" + "Plenty of real text. " * 20 + "\f"
        answers = dict(pdftotext=text, pdfinfo="".join(f"Page    {n} size: 595 x 842 pts (A4)\n" for n in (1, 2, 3)),
                       pdfimages=listing, pdftoppm="picture")
        with patch.object(learn, "run", side_effect=lambda command, *a: answers[command[0]].encode()), \
                patch.object(learn, "ocr", return_value=("Define the product topology. [1 M]", 90)) as ocr:
            body, scanned = learn.extract("quiz.pdf", b"x", auto=True)
        ocr.assert_called_once()
        self.assertTrue(scanned)
        self.assertIn("[p. 1]\nDefine the product topology.", body)
        self.assertIn("[p. 2]\nA short title page", body)

    def test_code_is_sorted_by_folder_and_never_a_handout(self):
        names = ["final/1.c", "final/2.c", "final/3.c", "lab1/1.c", "handout.pdf", "book.c"]
        kinds = ["Handout", "PYQ", "Handout", "Handout", "Handout", "Textbook"]
        self.assertEqual(learn.code_kinds([dict(name=n) for n in names], kinds),
                         ["PYQ", "PYQ", "PYQ", "Lab sheets", "Handout", "Textbook"])


class AssessmentPlanTests(unittest.TestCase):
    """Assessments come from the handout, and the student can tell the model about changes."""
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.db.close)
        self.catalog = learn.Courses(self.store)
        self.course = self.catalog.create({"name": "Signals"})

    @staticmethod
    def topic(name, **odds):
        return dict(name=name, prerequisites=[], related=[], difficulty=4, sources=[1],
                    types=["Convolution"], explanation="Explained.", evidence="Handout",
                    chances=[dict(assessment=k, chance=v) for k, v in odds.items()], cards=[])

    def test_finals_naming(self):
        for raw in ("Compre", "comprehensive exam", "End-sem", "Endsem examination", "Final exam", "finals"):
            self.assertEqual(learn.assessment_name(raw), "Finals", raw)
        for raw in ("Quiz 1", "Midsem", "Lab exam", "Final project"):
            self.assertEqual(learn.assessment_name(raw), raw)
        self.assertEqual(learn.exam_aliases("Finals")[:3], ("finals", "final", "compre"))

    @patch("core.learn.generate")
    def test_map_uses_the_handouts_assessments(self, generate):
        sources = [dict(name="Handout", kind="Handout", body="Midsem 35%, Comprehensive exam 45%, Lab 20%")]
        generate.return_value = dict(
            assessments=[dict(assessment="Midsem", weight="35%", coverage="Units 1-3"),
                         dict(assessment="Comprehensive exam", weight="45%", coverage=""),
                         dict(assessment="Lab exam", weight="20%", coverage=""),
                         dict(assessment="midsem", weight="", coverage="")],
            topics=[self.topic("Convolution", Midsem=70, Compre=90, **{"Lab exam": 10})],
            formats=[dict(assessment="Compre", format="Long answers")])
        topics = learn.build_map({}, self.course, sources, 8000, lambda _: None)
        plan = self.course["assessments"]
        self.assertEqual([a["name"] for a in plan], ["Midsem", "Finals", "Lab exam"])
        self.assertEqual(plan[0]["weight"], "35%")
        self.assertEqual(topics[0]["relevance"], {"Midsem": 70, "Finals": 90, "Lab exam": 10})
        self.assertEqual(self.course["formats"]["Finals"], "Long answers")
        self.assertNotIn("Quiz", self.course["formats"])

    def test_old_courses_call_compre_finals(self):
        cid = self.course["id"]
        old = dict(id=cid, name="Signals", scope="", profile="", route="", dirty=False,
                   formats={"Quiz": "MCQ", "Midsem": "Unknown", "Compre": "Written"},
                   topics=[dict(name="Convolution", relevance={"Quiz": 10, "Midsem": 20, "Compre": 30},
                                problems=[dict(exam="Compre"), dict(exam="Quiz")])])
        self.store._exec("UPDATE courses SET data=? WHERE id=?", (learn.json.dumps(old), cid))
        course = self.catalog.get(cid)
        self.assertEqual([a["name"] for a in course["assessments"]], ["Quiz", "Midsem", "Finals"])
        self.assertEqual(course["topics"][0]["relevance"], {"Quiz": 10, "Midsem": 20, "Finals": 30})
        self.assertEqual([p["exam"] for p in course["topics"][0]["problems"]], ["Finals", "Quiz"])
        self.assertEqual(course["formats"]["Finals"], "Written")
        self.assertEqual(course["updates"], [])

    def test_change_before_the_map_is_saved_for_the_build(self):
        cid = self.course["id"]
        with patch("core.learn.generate") as generate:
            course = self.catalog.change(cid, dict(action="revise", revision=0, text="No quizzes this term."))
            generate.assert_not_called()
        self.assertEqual([u["text"] for u in course["updates"]], ["No quizzes this term."])
        self.assertFalse(course["job"])
        with patch("core.learn.generate") as generate:
            generate.return_value = dict(assessments=[], topics=[self.topic("Convolution", Midsem=60)], formats=[])
            learn.build_map({}, course, [dict(name="H", kind="Handout", body="x")], 8000, lambda _: None)
            self.assertIn("No quizzes this term.", generate.call_args.args[-1])
        with self.assertRaises(ValueError):
            self.catalog.change(cid, dict(action="revise", revision=1, text="  "))

    @patch("core.learn.generate")
    def test_change_rewrites_plan_and_keeps_study_state(self, generate):
        course = self.catalog.get(self.course["id"])
        course.update(assessments=learn.default_assessments(), scope="Quiz covers unit 1.",
                      formats={"Quiz": "MCQ", "Midsem": "Mixed", "Finals": "Written"},
                      topics=[dict(name="Convolution", relevance={"Quiz": 80, "Midsem": 40, "Finals": 60},
                                   problems=[dict(id="p1", exam="Quiz")], cards=[dict(front="Define")]),
                              dict(name="Sampling", relevance={"Quiz": 5, "Midsem": 30, "Finals": 70},
                                   problems=[], cards=[])])
        generate.return_value = dict(
            summary="Quiz removed; a 20% lab exam added.", scope="Midsem: units 1-3. Finals: all.",
            assessments=[dict(assessment="Midsem", weight="", coverage="Units 1-3"),
                         dict(assessment="Compre", weight="", coverage="All units"),
                         dict(assessment="Lab exam", weight="20%", coverage="")],
            estimates=[dict(topic="convolution", chances=[dict(assessment="Midsem", chance=55),
                                                          dict(assessment="Lab exam", chance=90)])])
        summary = learn.revise({}, course, "Quiz is cancelled, there's a lab exam worth 20%", lambda _: None)
        self.assertEqual(summary, "Quiz removed; a 20% lab exam added.")
        self.assertEqual([a["name"] for a in course["assessments"]], ["Midsem", "Finals", "Lab exam"])
        conv, samp = course["topics"]
        # Given estimates win; unchanged ones are kept; new assessments without one start at zero.
        self.assertEqual(conv["relevance"], {"Midsem": 55, "Finals": 60, "Lab exam": 90})
        self.assertEqual(samp["relevance"], {"Midsem": 30, "Finals": 70, "Lab exam": 0})
        self.assertEqual(conv["problems"], [dict(id="p1", exam="Quiz")])
        self.assertEqual(course["formats"], {"Midsem": "Mixed", "Finals": "Written", "Lab exam": "Unknown"})
        self.assertEqual(course["scope"], "Midsem: units 1-3. Finals: all.")
        self.assertEqual(course["updates"][-1]["text"], "Quiz is cancelled, there's a lab exam worth 20%")
        sent = generate.call_args.args[-1]
        self.assertIn("Quiz is cancelled", sent)
        self.assertIn("Convolution", sent)
        generate.return_value = dict(summary="", scope="", assessments=[], estimates=[])
        with self.assertRaises(ValueError):
            learn.revise({}, course, "Something", lambda _: None)

    @patch("core.learn.generate")
    def test_change_runs_as_a_background_job_and_saves(self, generate):
        cid = self.course["id"]
        course = self.catalog.get(cid)
        course.update(assessments=learn.default_assessments(),
                      topics=[dict(name="Convolution", relevance={"Quiz": 80, "Midsem": 40, "Finals": 60},
                                   problems=[], cards=[])])
        self.catalog.save(course)
        course = self.catalog.get(cid)
        generate.return_value = dict(summary="Quiz dropped.", scope="",
                                     assessments=[dict(assessment="Midsem", weight="", coverage=""),
                                                  dict(assessment="Finals", weight="", coverage="")],
                                     estimates=[])
        self.catalog.generate(course, {"kind": "openai"}, None, "", "", "No quiz")
        # The job may already be over: join its thread only if it's still there.
        for thread in [t for t in learn.threading.enumerate() if t.name == "learn-" + cid]:
            thread.join(5)
        saved = self.catalog.get(cid)
        self.assertFalse(saved["job"])
        self.assertEqual([a["name"] for a in saved["assessments"]], ["Midsem", "Finals"])
        self.assertEqual(saved["topics"][0]["relevance"], {"Midsem": 40, "Finals": 60})
        self.assertEqual(saved["updates"][0]["summary"], "Quiz dropped.")
