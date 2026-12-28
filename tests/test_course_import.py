"""Importing course files into Learn from a fake LMS connector and a temporary folder."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from unittest import mock
import zipfile

from core import connectors, course_import, learn, workspace
from core.providers import ProviderError
from core.store import Store
from test_automata import Base, wait_for
from test_connectors import FAKE


class CourseImportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.write("7/Past papers/midsem.txt", "Q1. Prove it.")
        self.write("7/Lectures/L1.md", "Vector spaces")
        self.write("7/Lectures/marks.xlsx", "x")
        self.write("7/Lectures/broken.pdf", "not a pdf")
        with zipfile.ZipFile(self.root / "7/Lectures/labs.zip", "w") as z:
            for name in (".vscode/c.json", "lab1/1.c", "lab1/2.c"):
                z.writestr(name, "int main(){}")
        self.store = Store(":memory:")
        self.addCleanup(self.store.db.close)
        self.hub, self.courses = connectors.Connectors(), learn.Courses(self.store)
        self.addCleanup(self.hub.close)
        self.hub.change(self.store, dict(action="add", name="college", command=f'{FAKE} lms "{tmp.name}"'))
        self.cid = self.courses.create(dict(name="Algebra"))["id"]

    def write(self, name, body, when=None):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
        if when:
            os.utime(path, (when, when))

    def do(self, action, **data):
        return course_import.handle(self.courses, self.hub, self.cid, dict(action=action, **data))

    def states(self):
        return {f["name"]: f["state"] for f in self.do("files", connector="college", course=7)["files"]}

    def bring(self, *names, **extra):
        self.do("import", connector="college", course=7, name="Course 7", files=["id-" + n for n in names],
                revision=self.courses.get(self.cid)["revision"], **extra)
        return self.finish()

    def finish(self):
        return wait_for(lambda: (c := self.courses.get(self.cid)) and not c["job"].get("busy") and c, 20)

    def kinds(self):
        return {m["name"]: m["kind"] for m in self.courses.get(self.cid)["materials"]}

    def test_first_import(self):
        self.assertEqual(self.do("courses"), dict(connected=1, problems=[], courses=[dict(connector="college", id=7, name="Course 7")]))
        self.assertEqual(self.states(), {"midsem.txt": "new", "L1.md": "new", "marks.xlsx": "unreadable", "broken.pdf": "new", "labs.zip": "new"})
        course = self.bring("midsem.txt", "L1.md", "broken.pdf", "labs.zip")
        self.assertEqual(self.kinds(), {"midsem.txt": "PYQ", "L1.md": "Notes", "labs/lab1/1.c": "Lab sheets", "labs/lab1/2.c": "Lab sheets"})
        self.assertIn("Added 4 files from Course 7. Skipped 1: broken.pdf", course["job"]["notice"])
        self.assertFalse(course["dirty"])
        self.assertEqual(self.states(), {"midsem.txt": "added", "L1.md": "added", "marks.xlsx": "unreadable", "broken.pdf": "skipped", "labs.zip": "added"})

    def test_new_updated_and_removed_files(self):
        self.write("7/Lectures/L1.md", "Old text", 1000)
        self.bring("L1.md", "midsem.txt")
        course = self.courses.get(self.cid)
        course["topics"] = [dict(id="t", name="T", cards=[], problems=[], relevance={})]
        self.courses.save(course)
        self.write("7/Lectures/L1.md", "New text", 2000)
        self.write("7/Lectures/L2.md", "Maps")
        midsem = next(m["id"] for m in course["materials"] if m["name"] == "midsem.txt")
        self.courses.change(self.cid, dict(action="remove", id=midsem, revision=self.courses.get(self.cid)["revision"]))
        states = self.states()
        self.assertEqual((states["L1.md"], states["L2.md"], states["midsem.txt"]), ("updated", "new", "removed"))
        course = self.bring("L1.md", "L2.md")
        self.assertEqual(sorted(self.kinds()), ["L1.md", "L2.md"])
        self.assertEqual([r["body"] for r in self.store._rows("SELECT body FROM materials WHERE name='L1.md'")], ["New text"])
        self.assertTrue(course["dirty"])

    def test_unticked_files_are_not_announced_again(self):
        self.write("7/Lectures/L1.md", "Old", 1000)
        self.write("7/Lectures/L2.md", "Two", 1000)
        self.bring("midsem.txt", passed=["id-L1.md", "id-midsem.txt"])
        states = self.states()
        self.assertEqual((states["L1.md"], states["midsem.txt"], states["L2.md"]), ("passed", "added", "new"))
        self.write("7/Lectures/L1.md", "Changed", 2000)
        self.assertEqual(self.states()["L1.md"], "updated")
        self.bring("L1.md")
        self.write("7/Lectures/L1.md", "Third", 3000)
        self.bring("L2.md", passed=["id-L1.md"])
        self.assertEqual(self.states()["L1.md"], "passed")
        self.assertIn("L1.md", self.kinds())  # the version already here stays
        self.bring("L1.md")
        self.assertEqual(self.states()["L1.md"], "added")
        self.assertEqual(len(self.kinds()), 3)

    def test_unreadable_update_keeps_the_old_version(self):
        self.write("7/Lectures/L1.md", "Old text", 1000)
        self.bring("L1.md")
        self.write("7/Lectures/L1.md", "bad\0bytes", 2000)
        self.assertIn("Skipped 1", self.bring("L1.md")["job"]["notice"])
        self.assertEqual(list(self.kinds()), ["L1.md"])
        self.assertEqual(self.states()["L1.md"], "skipped")

    def test_mark_lists_are_not_offered_as_new(self):
        for name, state in {"Compre_after_recheck_13_12.pdf": "notice", "DD Mark Display.pdf": "notice", "Quiz_1 distribution.pdf": "notice",
                            "Normal distribution.pdf": "new", "Benchmarks.pdf": "new", "Quiz I Solutions.pdf": "new"}.items():
            self.write("7/General/" + name, "x")
            with self.subTest(name):
                self.assertEqual(self.states()[name], state)

    def test_uploaded_by_hand_before(self):
        self.courses.change(self.cid, dict(action="add", revision=0, kind="Notes", name="l1.MD", text="Mine"))
        self.assertEqual(self.states()["L1.md"], "here")

    def test_sorting_with_a_model_sees_the_section(self):
        profile = self.store.save_profile(dict(name="Local", kind="openai", model="m", base_url="http://127.0.0.1:9/v1"))
        with mock.patch.object(learn, "generate", return_value=dict(items=[dict(index=1, kind="Tutorial")])) as ask:
            self.bring("L1.md", profile=profile["id"])
        self.assertIn("Lectures/L1/L1.md", ask.call_args.args[3])
        self.assertEqual(self.kinds(), {"L1.md": "Tutorial"})
        with mock.patch.object(learn, "generate", side_effect=ProviderError("offline")):
            self.assertIn("Local couldn't sort them", self.bring("midsem.txt", profile=profile["id"])["job"]["notice"])
        self.assertEqual(self.kinds()["midsem.txt"], "PYQ")

    def test_stop_keeps_finished_files(self):
        for i in range(12):
            self.write(f"7/Lectures/slow{i:02}.md", f"Part {i}")
        names = ["id-" + f"slow{i:02}.md" for i in range(12)]
        self.do("import", connector="college", course=7, files=names, revision=0)
        with self.assertRaisesRegex(ValueError, "Wait"):
            self.do("import", connector="college", course=7, files=names, revision=1)
        wait_for(lambda: "Reading 3" in self.courses.jobs[self.cid]["message"], 10)
        self.do("stop")
        notice = self.finish()["job"]["notice"]
        self.assertTrue(notice.startswith("Stopped. Added"), notice)
        self.assertIn(len(self.kinds()), range(1, 6))
        self.assertIn("new", self.states().values())

    def test_signed_out(self):
        files = [f["id"] for f in self.do("files", connector="college", course=7)["files"]][:4]
        real = self.hub.materials

        def expire(store, name, tool, args, cancel=None):
            if tool == "materials_download":
                (self.root / "signed-out").touch()
            return real(store, name, tool, args, cancel)
        with mock.patch.object(self.hub, "materials", expire):
            self.do("import", connector="college", course=7, files=files, revision=0)
            course = self.finish()
        self.assertEqual(course["job"]["error"], "Sign in again")
        with self.assertRaisesRegex(ValueError, "Sign in again"):
            self.do("courses")
        (self.root / "signed-out").unlink()
        self.assertEqual(self.states()["L1.md"], "new")

    def test_link_survives_reconnecting_and_can_be_removed(self):
        self.bring("L1.md")
        row = connectors.view(self.store)[0]
        self.hub.change(self.store, dict(action="delete", id=row["id"]))
        with self.assertRaisesRegex(ValueError, "off or was removed"):
            self.states()
        self.assertEqual(self.do("courses")["connected"], 0)
        self.hub.change(self.store, dict(action="add", name="college", command=row["command"]))
        self.assertEqual({f["name"]: f["state"] for f in self.do("files", connector="college", course=7)["files"]}["L1.md"], "added")
        self.assertEqual(self.do("unlink", connector="college", course=7)["links"], [])
        self.assertEqual(list(self.kinds()), ["L1.md"])

    def test_chats_are_not_offered_import_tools(self):
        tools, _ = self.hub.available(self.store, workspace.validate({}), False, True)
        self.assertEqual(sorted(tools), ["college.due", "college.gmail_search", "college.note"])


class CourseImportApi(Base):
    def test_route(self):
        s, r = self.c.post("/api/learn", dict(name="A"))
        self.assertEqual(s, 200)
        self.assertEqual(self.c.post(f"/api/learn/{r['id']}/lms", dict(action="courses")), (200, dict(connected=0, courses=[], problems=[])))
        s, r = self.c.post(f"/api/learn/{r['id']}/lms", dict(action="files"))
        self.assertEqual(s, 400)

    def test_plan_calendar_and_chat_routes(self):
        s, plan = self.c.post("/api/learn/plan", dict(action="event", title="Midsem", date="2027-03-08", start="9:30"))
        self.assertEqual((s, plan["events"][0]["start"]), (200, "09:30"))
        s, text = self.c.req("GET", "/api/learn/calendar.ics", raw=True)
        self.assertEqual(s, 200)
        self.assertIn("SUMMARY:Midsem", text if isinstance(text, str) else text.decode())
        self.assertEqual(self.c.post("/api/learn/plan", dict(action="remove-event", id=plan["events"][0]["id"]))[1]["events"], [])
        self.assertEqual(self.c.post("/api/learn/plan", dict(action="drive", url="https://evil.example/x"))[0], 400)
        s, plan = self.c.post("/api/learn/plan", dict(action="drive", url="https://drive.google.com/drive/folders/abc"))
        self.assertEqual((s, len(plan["settings"]["drives"])), (200, 1))
        self.assertEqual(self.c.post("/api/learn/plan", dict(action="settings", google_calendar=True))[0], 400)
        self.assertFalse(self.c.get("/api/learn/plan")[1]["settings"]["google_calendar"])
        self.assertEqual(self.c.post("/api/learn/plan", dict(action="settings", drives=[]))[0], 200)
        self.assertEqual(self.c.get("/api/learn/home/chat"), (200, dict(messages=[], job={})))
        self.assertEqual(self.c.post("/api/learn/abc123/chat", dict(action="send", text="Hi"))[0], 400)


class MatchingTests(unittest.TestCase):
    """Which folders and courses belong to a course, by name."""
    PDE = "Partial Differential Equations"

    def test_a_misspelled_folder_is_found(self):
        self.assertTrue(course_import.matches([self.PDE], "MATH F343 Partial Differrential Equations"))
        self.assertTrue(course_import.matches(["Differential Geometry"], "Differnetial Geometry"))
        self.assertFalse(course_import.matches([self.PDE], "MATH F312 Ordinary Differential Equations"))
        self.assertFalse(course_import.matches(["Macroeconomics"], "Microeconomics"))

    def test_course_codes_work_with_or_without_their_letter(self):
        for name in ("MATH F343", "math f343", "F343", "math 343", "MATH343", "math 343 pde"):
            self.assertTrue(course_import.matches([name], "MATH F343 Partial Differrential Equations"), name)
        for label in ("MATH F342 Differential Geometry", "Math 2nd year Textbooks", "ECON F343 Something"):
            self.assertFalse(course_import.matches(["math 343"], label), label)

    def test_the_model_thinks_before_choosing(self):
        options = [dict(name=n, path=n, connector="c", id=n) for n in ("Drive/PoE old stuff", "Drive/CS F212 Database Systems")]
        with patch.object(course_import.learn, "generate", return_value=dict(matches=[1, 7])) as ask:
            picked = course_import.ask_matches({"kind": "x"}, "DBMS", options)
        self.assertEqual([p["id"] for p in picked], ["Drive/CS F212 Database Systems"])
        self.assertEqual(ask.call_args.kwargs["options"], {"effort": "low"})
        self.assertEqual(course_import.ask_matches(None, "DBMS", options), [])


if __name__ == "__main__":
    unittest.main()
