"""Learn's watched folder: files saved there join the right course. No real model."""
from pathlib import Path
import time
import unittest
from unittest import mock

from core import course_folder, learn, pdf, providers, study_plan
from core.store import Store
from test_study_plan import Case
from test_background import BackgroundTests


class Matching(unittest.TestCase):
    COURSES = [("dsa", ["CS F211 Data Structures and Algorithms"]), ("top", ["Topology", "MATH F311 INTRODUCTION TO TOPOLOGY"]),
               ("os", ["Operating Systems"]), ("maths", ["MATH F211"])]

    def test_names(self):
        for path, want in (("CSF211_Midsem_2024.pdf", "dsa"), ("cs f211 quiz.pdf", "dsa"), ("CS_F211-Compre.pdf", "dsa"), ("DSA midsem.pdf", "dsa"),
                           ("Data Structures Lab 3.pdf", "dsa"), ("topology handout.pdf", "top"), ("F311 notes.pdf", "top"), ("OS_quiz1.pdf", "os"),
                           ("CS F211/2023/midsem.pdf", "dsa"), ("Topology/quiz.pdf", "top"),
                           ("scan1.pdf", None), ("compre sample.pdf", None), ("midsem 2024.pdf", None),
                           ("F211 midsem.pdf", None),            # two courses have an F211
                           ("CS F301 topology.pdf", None),       # names a course that isn't here
                           ("CS F211/MATH F999 midsem.pdf", None)):
            self.assertEqual(course_folder.course_for(self.COURSES, path), want, path)

    def test_text_is_the_last_hint(self):
        self.assertEqual(course_folder.course_for(self.COURSES, "scan1.pdf", [["CS", "F211"], ["IS", "F211"]]), "dsa")
        self.assertIsNone(course_folder.course_for(self.COURSES, "scan1.pdf", [["CS", "F211"], ["MATH", "F311"]]))
        self.assertEqual(course_folder.course_for(self.COURSES, "topology 1.pdf", [["CS", "F211"]]), "top")


class FolderTests(Case):
    def setUp(self):
        super().setUp()
        self.drop = self.root / "h4u"
        for change in (mock.patch.object(course_folder, "SETTLE", 0), mock.patch.object(learn, "generate", side_effect=providers.ProviderError("off"))):
            change.start()
            self.addCleanup(change.stop)
        self.dsa = self.courses.create(dict(name="CS F211 Data Structures"))["id"]
        self.top = self.courses.create(dict(name="Topology"))["id"]
        study_plan.configure(self.store, dict(folder=str(self.drop)))

    def put(self, name, text="Q1. Explain hashing. " * 5):
        path = self.drop / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text) if isinstance(text, str) else path.write_bytes(text)
        return path

    def names(self, cid):
        return [(m["name"], m["kind"]) for m in self.courses.get(cid)["materials"]]

    def view(self):
        return course_folder.view(self.store, str(self.drop))

    def test_adds_to_the_right_course_once(self):
        self.assertTrue(self.drop.is_dir())  # made for the user
        self.put("CSF211_midsem_2024.txt")
        self.put("random.txt", "Nothing useful here")
        self.put("Topology/quiz 1.pdf", pdf.render("# Quiz 1\n\nDefine a compact space.", "")[0])
        self.watcher.folder()
        self.assertEqual(self.names(self.dsa), [("CSF211_midsem_2024.txt", "PYQ")])
        self.assertEqual(self.names(self.top), [("quiz 1.pdf", "PYQ")])
        self.assertEqual([r["path"] for r in self.view()["ask"]], ["random.txt"])
        self.assertEqual(sorted(t for t, _ in self.said), ["1 file needs a course", "CS F211 Data Structures: added 1 file", "Topology: added 1 file"])
        self.assertIn("Added CSF211_midsem_2024.txt", [n["title"] for n in study_plan.news(self.store)])
        before = len(self.said)
        self.assertEqual(self.watcher.folder(), [])
        self.assertEqual(len(self.said), before)
        self.assertEqual(sorted(p.name for p in self.drop.rglob("*") if p.is_file()), ["CSF211_midsem_2024.txt", "quiz 1.pdf", "random.txt"])

    def test_text_code_and_user_choice(self):
        self.put("scan0001.txt", "EXAMPLE UNIVERSITY\nCS F211 Midsem 2023\nQ1. Trees")
        self.put("mystery.txt", "Q1. Something")
        self.put("junk.txt", "shopping list")
        self.watcher.folder()
        self.assertEqual(len(self.names(self.dsa)), 1)
        course_folder.assign(self.courses, str(self.drop), "mystery.txt", self.top)
        course_folder.assign(self.courses, str(self.drop), "junk.txt", "")
        self.assertEqual(self.names(self.top), [("mystery.txt", "Notes")])
        self.watcher.folder()
        self.assertFalse(self.view()["ask"])
        with self.assertRaises(ValueError):
            course_folder.assign(self.courses, str(self.drop), "../side.json", self.top)

    def test_new_course_picks_up_waiting_files(self):
        self.put("MATH F113 handout.txt", "Probability and statistics")
        self.watcher.folder()
        self.assertEqual(self.view()["ask"][0]["code"], "MATH F113")
        made = self.courses.create(dict(name="MATH F113"))["id"]
        self.watcher.folder()
        self.assertEqual(self.names(made), [("MATH F113 handout.txt", "Handout")])

    def test_new_version_and_repeats(self):
        path = self.put("CS F211 notes.txt", "First version of the notes")
        self.watcher.folder()
        path.write_text("Second version of the notes, longer")
        self.watcher.folder()
        rows = self.store._rows("SELECT body FROM materials WHERE course=?", (self.dsa,))
        self.assertEqual(len(rows), 1)
        self.assertIn("Second", rows[0]["body"])
        self.put("CS F211 notes copy.txt", "Second version of the notes, longer")
        self.watcher.folder()
        self.assertEqual(len(self.names(self.dsa)), 1)
        self.assertEqual(self.view()["added"][0]["state"], "here")
        # Taken out by the user in Learn, or deleted from the folder: neither is undone.
        self.store._exec("DELETE FROM materials WHERE course=?", (self.dsa,))
        path.unlink()
        self.watcher.folder()
        self.assertEqual(self.names(self.dsa), [])

    def test_leaves_unfinished_and_unreadable_files(self):
        self.put("CS F211 a.pdf.crdownload")
        self.put("CS F211 b.pdf", b"%PDF")
        (self.drop / "CS F211 b.pdf.part").write_text("x")
        self.put("CS F211 empty.pdf", "")
        self.put(".CS F211 hidden.txt")
        self.put("CS F211 marks.xlsx", "x")
        self.put("CS F211 broken.pdf", b"not a pdf")
        (self.drop / "CS F211 link.txt").symlink_to(self.root / "side.json")
        self.watcher.folder()
        self.assertEqual(self.names(self.dsa), [])
        self.assertEqual(sorted(r["path"] for r in self.view()["failed"]), ["CS F211 broken.pdf", "CS F211 marks.xlsx"])
        with mock.patch.object(course_folder, "SETTLE", 60):
            self.put("CS F211 fresh.txt")
            self.assertEqual(self.watcher.folder(), [])

    def test_text_stays_off_cloud_models(self):
        cloud = self.store.save_profile(dict(name="Cloud", kind="openai", model="m", base_url="https://api.example.com/v1", api_key="k"))
        study_plan.configure(self.store, dict(profile=cloud["id"]))
        self.put("CS F211 quiz.txt")
        with mock.patch.object(learn, "categorize_materials") as asked:
            self.watcher.folder()
            asked.assert_not_called()
            study_plan.configure(self.store, dict(profile=self.profile["id"]))
            asked.return_value = ["Tutorial"]
            self.put("CS F211 sheet.txt", "Problems")
            self.watcher.folder()
        self.assertEqual(self.names(self.dsa), [("CS F211 quiz.txt", "PYQ"), ("CS F211 sheet.txt", "Tutorial")])

    def test_choosing_a_folder(self):
        for bad in (str(Path.home()), str(Path.home().parent), "/", "relative/folder", str(self.root / "no" / "such")):
            with self.assertRaises(ValueError, msg=bad):
                study_plan.configure(self.store, dict(folder=bad))
        self.assertEqual(study_plan.config(self.store)["folder"], str(self.drop))  # a refused one changes nothing
        study_plan.configure(self.store, dict(folder=""))
        self.put("CS F211 notes.txt")
        self.assertEqual(self.watcher.folder(), [])

    def test_missing_folder_and_busy_course(self):
        self.drop.rmdir()
        self.watcher.folder()
        self.assertIn("missing", self.watcher.folder_problem)
        self.put("CS F211 notes.txt")
        self.courses.jobs[self.dsa] = dict(busy=True)
        self.watcher.stop.set()  # Automata closing while the course is being built
        course_folder.scan(self.courses, str(self.drop))
        self.assertEqual(self.names(self.dsa), [])
        self.courses.jobs.clear()
        self.watcher.stop.clear()
        self.watcher.folder()
        self.assertEqual(len(self.names(self.dsa)), 1)

    def test_old_handouts_do_not_replace_the_current_one(self):
        """Handouts from a shared archive are often last year's, so their dates count only without a current one."""
        self.connect()
        cid = self.create("MATH F311")["id"]
        self.put("MATH F311 handout 2022.txt", "Course handout for an earlier year")
        self.watcher.folder()
        self.assertEqual(len(self.names(cid)), 2)
        self.store._exec("DELETE FROM meta WHERE key=?", ("learn_checked:" + cid,))
        with mock.patch.object(study_plan.exam_dates, "from_handout", return_value=[]) as read:
            study_plan.scan(self.hub, self.store, cid, first=True)
        self.assertEqual([c.args[0] for c in read.call_args_list], ["handout.txt (course handout)"])

    def test_api(self):
        from core import server
        app = type("A", (), {})()
        app.store, app.courses, app.connectors, app.watcher, app.bump = self.store, self.courses, self.hub, self.watcher, lambda: None

        def call(local=True, **data):
            handler = type("H", (), dict(app=app, body=lambda s: data, is_local=lambda s: local))()
            with mock.patch.object(server, "modes_only"):
                return server.change_learn_plan(handler)
        self.put("mystery.txt", "Q1. Something")
        self.watcher.folder()
        plan = call(action="folder-file", path="mystery.txt", course=self.top)
        self.assertEqual(plan["folder"]["added"][0]["course"], "Topology")
        self.assertEqual(plan["folder"]["path"], str(self.drop))
        with self.assertRaises(server.HTTPError):
            call(local=False, action="folder-file", path="mystery.txt", course=self.top)
        with self.assertRaises(server.HTTPError):
            call(action="settings", folder="/")


class ClosedApp(BackgroundTests):
    """The timer takes files in while Automata is closed, even when no check is due."""

    def test_timer(self):
        cid = self.on_disk()
        drop = self.root / "h4u"
        store = Store(str(self.data / "automata.db"))
        study_plan.configure(store, dict(folder=str(drop)))
        store._exec("INSERT OR REPLACE INTO meta VALUES('learn_checked',?)", (learn.json.dumps(dict(at=time.time(), problems=[])),))
        store.db.close()
        (drop / "Topology midsem.txt").write_text("Q1. Compactness")
        with mock.patch.object(course_folder, "SETTLE", 0):
            line, said = self.run_once()
        self.assertEqual(line, "No check is due.")
        self.assertEqual([t for t, _ in said], ["Topology: added 1 file"])


for name in [n for n in dir(BackgroundTests) if n.startswith("test_")]:
    setattr(ClosedApp, name, None)  # those run in their own file
del BackgroundTests

if __name__ == "__main__":
    unittest.main()
