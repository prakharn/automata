"""Finding material for a course, exam dates, news, the watcher and the Learn assistant. No real model or site."""
from datetime import date, timedelta
import json
import os
from pathlib import Path
import tempfile
import time
import types
import unittest
from unittest import mock

from core import connectors, course_import, exam_dates, learn, learn_chat, study_plan
from core.store import Store
from test_automata import wait_for
from test_connectors import FAKE

NOW = int(time.time())
SOON = date.today() + timedelta(20)
LATER = date.today() + timedelta(24)


def spoken(day):
    return f"{day.day} {day:%B}"


def event(title, day, quote, text=0, **more):
    return {**dict(title=title, kind="exam", date=day.isoformat(), start="", end="", place="", note="", text=text, quote=quote, cancelled=False), **more}


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root, self.store = Path(tmp.name), Store(":memory:")
        self.addCleanup(self.store.db.close)
        self.courses, self.hub = learn.Courses(self.store), connectors.Connectors()
        self.addCleanup(self.hub.close)
        self.profile = self.store.save_profile(dict(name="Local", kind="openai", model="m", base_url="http://127.0.0.1:9/v1"))
        self.store.set_setting("default_profile", self.profile["id"])
        self.said = []
        self.watcher = study_plan.Watcher(self.courses, self.hub, notify=lambda title, body: self.said.append((title, body)))
        self.side = dict(names={"7": "MATH F311 INTRODUCTION TO TOPOLOGY", "8": "MATH F312 ORDINARY DIFF EQUATIONS"}, news={})
        self.write("7/General/handout.txt", "Topology handout")
        self.write("8/General/ode.txt", "Other course")
        self.save()

    def write(self, name, body):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)

    def save(self):
        (self.root / "side.json").write_text(json.dumps(self.side))

    def connect(self):
        self.hub.change(self.store, dict(action="add", name="college", command=f'{FAKE} lms "{self.root}"'))

    def post(self, course, ident, title, text="", at=NOW, **more):
        rows = self.side["news"].setdefault(course, [])
        rows[:] = [r for r in rows if r["id"] != ident] + [{**dict(id=ident, kind="mail" if course == "mail" else "announcement", title=title, text=text, at=at, due=0, url="https://x/" + ident), **more}]
        self.save()

    def model(self, *answers):
        """Answers for the date reader, in order; empty after that."""
        answers = list(answers)

        def generate(profile, goal, schema, material, options=None):
            fields = schema["properties"]
            self.asked.append(material)
            if "events" in fields:
                return dict(events=answers.pop(0) if answers else [])
            return dict(matches=[]) if "matches" in fields else dict(items=[])
        self.asked = []
        patch = mock.patch.object(learn, "generate", generate)
        patch.start()
        self.addCleanup(patch.stop)

    def create(self, name="Topology", build=False):
        cid = study_plan.create(self.courses, self.hub, name, self.profile, build)["id"]
        return wait_for(lambda: (c := self.courses.get(cid)) and not c["job"].get("busy") and c, 20)

    def dates(self, cid=None):
        return {e["title"]: e["date"] for e in study_plan.events(self.store, cid)}


class PlanTests(Case):
    def test_course_from_every_source(self):
        study_plan.configure(self.store, dict(drives=[dict(url="https://drive.google.com/drive/folders/abc", name="Acads")]))
        for ident, path in {"30": "3-1", "31": "3-1/MATH F311", "32": "3-1/MATH F311/PYQs", "33": "3-1/ME F311 Heat"}.items():
            self.write("@" + ident, path)
        self.write("31/PYQs/midsem 2025.txt", "Q1")
        self.write("31/Notes/handout.txt", "Topology handout")  # the same file as on the LMS
        quote = f"happens on {spoken(SOON)} at 9:30"
        self.post("mail", "m1", "F311 midsem", f"MATH F311 {quote} in F102")
        self.post("mail", "m2", "Hostel night", "Come along")
        self.model([event("Midsem", SOON, quote, start="09:30", place="F102"), event("Compre", LATER, "compre is on 5 May"),
                    event("Quiz 1", LATER, quote)])
        self.connect()
        self.side["names"]["31"] = "ignore me"
        self.save()
        course = self.create()
        self.assertEqual({x["name"] for x in course["links"]}, {"MATH F311 INTRODUCTION TO TOPOLOGY", "Acad/3-1/MATH F311", "Mail"} | set())
        self.assertEqual(sorted((m["name"], m["kind"]) for m in course["materials"]), [("handout.txt", "Handout"), ("midsem 2025.txt", "PYQ")])
        # Only the date whose quote is in the mail and says that day survives.
        self.assertEqual(self.dates(), {"Midsem": SOON.isoformat()})
        row = study_plan.events(self.store)[0]
        self.assertEqual((row["start"], row["place"], row["course_name"]), ("09:30", "F102", "Topology"))
        self.assertEqual([n["title"] for n in study_plan.news(self.store)], ["F311 midsem"])
        self.assertEqual((study_plan.unread(self.store), self.said), (0, []))  # nothing is news on day one
        self.assertIn("Dates found: Midsem", course["job"]["notice"])

    def test_mail_about_a_post_is_not_news_twice(self):
        self.model()
        self.post("mail", "m0", "Old", "MATH F311")
        self.connect()
        self.create()
        self.post("7", "q", "Quiz-2", "Portions are up")
        self.post("mail", "m1", "[LMS] MATH F311: Quiz-2", "Portions are up. Topology")
        self.post("mail", "m2", "Re: Quiz-2", "Topology doubt")
        self.watcher.check()
        self.assertEqual({n["title"] for n in study_plan.news(self.store) if not n["seen"]}, {"Quiz-2", "Re: Quiz-2"})

    def test_old_handouts_in_shared_drives(self):
        self.model()
        self.connect()
        course = self.courses.create(dict(name="Topology"))
        cid, last_year = course["id"], date.today() - timedelta(400)
        course["links"] = [dict(connector="college", course="drive:x", name="Acads", files={"f": dict(modified=NOW, materials=["m1"])})]
        self.courses.save(course)

        def handout(ident, *days):
            body = "Evaluation scheme\n" + "\n".join(f"{name}  {day:%d/%m/%Y}  9:30-11:00" for name, day in zip(("Midsem", "Compre"), days))
            self.store._exec("INSERT INTO materials VALUES(?,?,?,?,?,0)", (ident, cid, ident, "Handout", body))
        handout("m1", last_year, LATER)
        study_plan.scan(self.hub, self.store, cid, first=True)
        self.assertEqual(self.dates(), {"Compre": LATER.isoformat()})  # last year's date is left out
        self.store._exec("DELETE FROM learn_events")
        self.store._exec("DELETE FROM meta")
        handout("m2", SOON)  # this one didn't come from a shared drive, so it's the course's own
        study_plan.scan(self.hub, self.store, cid, first=True)
        self.assertEqual(self.dates(), {"Midsem": SOON.isoformat()})

    def test_builds_the_map_afterwards(self):
        self.connect()
        self.model()
        seen = []
        with mock.patch.object(learn, "build_map", side_effect=lambda p, course, sources, *a: seen.append(sources) or [dict(
                name="T", id="aa", cards=[], problems=[], relevance={}, prerequisites=[], related=[], types=[])]):
            course = self.create(build=True)
        self.assertEqual((len(seen), len(course["topics"]), course["dirty"]), (1, 1, False))
        self.assertEqual(course["profile"], self.profile["id"])
        self.assertIn("Added 1 file", course["job"]["notice"])

    def test_nothing_connected_or_found(self):
        self.model()
        self.assertIn("No sources are connected", self.create()["job"]["notice"])
        self.connect()
        self.assertIn("Nothing matching", self.create("Quantum Mechanics")["job"]["notice"])

    def test_watcher_tells_only_what_is_new(self):
        self.model([event("Quiz-II", LATER, f"now happening {spoken(LATER)}")])
        self.connect()
        self.post("7", "old", "Welcome", "Hello")
        cid = self.create()["id"]
        self.watcher.check()
        self.assertEqual(self.said, [])
        self.post("7", "q", "Quiz 2", f"Quiz 2 on {spoken(SOON)}")
        self.write("7/Slides/L1.txt", "Spaces")
        self.watcher.check()
        self.assertEqual([t for t, _ in self.said], ["Topology: 3 updates"])
        self.assertIn(f"Quiz 2: {study_plan.describe(dict(date=SOON.isoformat()))}", self.said[0][1])
        self.assertIn("L1.txt", self.said[0][1])
        self.assertEqual(study_plan.unread(self.store), 3)
        self.assertEqual(len(self.courses.get(cid)["materials"]), 1)  # adding files stays the user's choice
        self.watcher.check()
        self.assertEqual(len(self.said), 1)
        # The post is edited: the same quiz moves instead of appearing twice.
        self.post("7", "q", "Quiz 2", f"The second quiz is now happening {spoken(LATER)}, not {spoken(SOON)}", at=NOW + 60)
        self.watcher.check()
        self.assertEqual(self.dates(), {"Quiz 2": LATER.isoformat()})
        self.assertIn("Quiz 2 moved from", self.said[1][1])

    def test_adds_files_when_asked_to(self):
        self.model()
        self.connect()
        cid = self.create()["id"]
        study_plan.configure(self.store, dict(auto_add=True, notify=False))
        self.write("7/Slides/L1.txt", "Spaces")
        self.watcher.check()
        self.assertEqual([m["name"] for m in self.courses.get(cid)["materials"]], ["handout.txt", "L1.txt"])
        self.assertEqual(self.said, [])

    def test_problems_are_said_once(self):
        self.model()
        self.connect()
        self.create()
        (self.root / "signed-out").touch()
        for _ in range(2):
            self.assertIn("Sign in again", self.watcher.check()["problems"][0])
        self.assertEqual([t for t, _ in self.said], ["Learn couldn't check everything"])
        (self.root / "signed-out").unlink()
        self.side["note"] = "Google held back some mail."
        self.save()
        self.assertIn("held back", self.watcher.check()["problems"][0])
        self.assertIn("held back", self.said[-1][1])

    def test_cloud_routes_need_permission_for_posts(self):
        self.store._exec("UPDATE profiles SET base_url='https://api.example.com/v1'")
        self.model()
        self.connect()
        cid = self.create()["id"]
        self.asked.clear()
        self.post("7", "q", "Quiz 2", f"The quiz is on {spoken(SOON)}, {spoken(LATER)} for section 2")
        problems = self.watcher.check()["problems"]
        self.assertEqual(self.asked, [])
        self.assertIn("Allow cloud routes for college", problems[0])
        row = connectors.view(self.store)[0]
        self.hub.change(self.store, dict(action="cloud", id=row["id"], value=True))
        self.post("7", "q3", "Quiz 3", f"The quiz is on {spoken(SOON)}, {spoken(LATER)} for section 2")
        self.assertEqual(study_plan.scan(self.hub, self.store, cid)[1], [])
        self.assertIn("Quiz 3", self.asked[0])

    def test_due_dates_need_no_model(self):
        self.connect()
        self.post("7", "w", "Assignment 1")
        self.side["news"]["7"][0]["due"] = int(time.mktime(SOON.timetuple())) + 17 * 3600
        self.save()
        cid = self.courses.create(dict(name="Topology"))["id"]
        course_import.join(course := self.courses.get(cid), "college", 7, "LMS")
        self.courses.save(course)
        self.store._exec("DELETE FROM profiles")
        study_plan.scan(self.hub, self.store, cid, first=True)
        row = study_plan.events(self.store)[0]
        self.assertEqual((row["title"], row["date"], row["start"], row["kind"]), ("Assignment 1", SOON.isoformat(), "17:00", "deadline"))
        self.side["news"]["7"][0]["done"] = True
        self.save()
        study_plan.scan(self.hub, self.store, cid)
        self.assertEqual(study_plan.events(self.store), [])

    def test_dates_must_be_in_the_quote(self):
        ok = study_plan.supported
        day, posted = date(2027, 3, 4), time.mktime((2027, 3, 1, 9, 0, 0, 0, 0, -1))  # a Monday; 4 March is a Thursday
        for quote in ("on 4th March 2027", "March 4", "04/03/27", "4-3-2027", "this Thursday", "4 Mar", "2027-03-04"):
            self.assertTrue(ok(day, quote, posted), quote)
        for quote in ("on 5th March", "14 March", "04/05", "on Friday", "tomorrow", "soon", "March 14", "2 March and 5 March"):
            self.assertFalse(ok(day, quote, posted), quote)
        self.assertTrue(ok(date(2027, 3, 2), "quiz tomorrow", posted))
        self.assertFalse(ok(date(2027, 3, 2), "quiz tomorrow", 0))

    def test_plain_dates_need_no_model(self):
        posted = time.mktime((2026, 9, 26, 12, 0, 0, 0, 0, -1))

        def post(title, body=""):
            return [(e["title"], e["date"], e["start"], e["finish"], e["place"]) for e in exam_dates.from_post("LMS", posted, "", title, body)]
        self.assertEqual(post("Midsemester Exam notice", "Date of Exam: 10th October\nTime: 9:30 a.m to 11:00 a.m.\nVenue: F-102\nSyllabus: Sections 1.1-1.5"),
                         [("Midsem", "2026-10-10", "09:30", "11:00", "F-102")])
        self.assertEqual(post("Quiz - 1", "The Quiz - 1 will be held on 8th October from 5 PM to 5.15 PM i.e, during the first 15 minutes."),
                         [("Quiz 1", "2026-10-08", "17:00", "17:15", "")])
        self.assertEqual([e[:2] for e in post("Tentative dates", "Tutorial Test – 3: 27th Oct\nQuiz 2: 3rd Nov")],
                         [("Tutorial Test 3", "2026-10-27"), ("Quiz 2", "2026-11-03")])
        self.assertEqual([e[:2] for e in post("Quiz II", "Quiz II on 5 October is moved to 9 October.")], [("Quiz 2", "2026-10-09")])
        self.assertEqual([e[1] for e in post("Compre", "Compre is on 3 Jan at 2 pm")], ["2027-01-03"])
        for text in ("The papers of Quiz-1 will be distributed on 10th Oct from 4 PM.", "Midsem marks are out since 1 Oct", "Quiz 2 on 5 Oct is cancelled",
                     "Fill the form for Quiz 1 by 3 Oct", "Quiz 1 and quiz 2 cover 1.5 to 2.3", "Lecture on 4 Oct"):
            self.assertEqual(post("Notice", text), [], text)
        table = """Evaluation Scheme:
        Component             Duration                                   Date & Time
          Quizzes            40 minutes           10 %                  announced in     Closed Book
                                                                          class
                                                                        6th October 2026
       Mid Semester
                             90 minutes           30 %          90          11.30AM-       Closed Book
       Examination
                                                                             1.00PM
      Comprehensive                                                                     CB 20%
                              180 minutes            40 %      120     3.12.2026 (FN)
"""
        rows = exam_dates.from_handout("H", posted, "", table)
        self.assertEqual([(e["title"], e["date"], e["start"], e["finish"], e["notes"]) for e in rows],
                         [("Midsem", "2026-10-06", "11:30", "13:00", ""), ("Compre", "2026-12-03", "", "", "Forenoon")])
        cells = "Evaluation Scheme\nQuiz 1\nTo be announced\n5%\nMid-Semester Test\n90 min\n30%\n05/10 - 11.30 - 1.00PM\nClosed Book"
        self.assertEqual([(e["title"], e["date"], e["start"]) for e in exam_dates.from_handout("H", posted, "", cells)], [("Midsem", "2026-10-05", "11:30")])

    def test_your_own_dates_win(self):
        cid = self.courses.create(dict(name="A"))["id"]
        study_plan.edit_event(self.store, dict(title="Midsem", date=SOON.isoformat(), start="9:30"), cid)
        found = dict(title="Mid-Sem Exam", kind="exam", date=LATER.isoformat(), start="", finish="", place="", notes="", source="LMS", url="", quote="", at=time.time() + 5)
        lines = study_plan.merge(self.store, cid, [found])
        self.assertIn("but you set", lines[0])
        self.assertEqual(study_plan.merge(self.store, cid, [found]), [])
        self.assertEqual(self.dates(), {"Midsem": SOON.isoformat()})
        study_plan.hide_event(self.store, study_plan.events(self.store)[0]["id"])
        study_plan.merge(self.store, cid, [dict(found, date=SOON.isoformat(), at=time.time() + 9)])
        self.assertEqual(self.dates(), {})
        for bad in (dict(title="", date="2027-01-01"), dict(title="X", date="soon"), dict(title="X", date="2027-01-01", start="25:00")):
            with self.assertRaises(ValueError):
                study_plan.edit_event(self.store, bad)

    def test_cancelled(self):
        cid = self.courses.create(dict(name="A"))["id"]
        quiz = dict(title="Quiz 1", kind="quiz", date=SOON.isoformat(), start="", finish="", place="", notes="", source="LMS", url="", quote="", at=5)
        study_plan.merge(self.store, cid, [quiz])
        self.assertIn("was cancelled", study_plan.merge(self.store, cid, [dict(quiz, at=9, cancelled=True)])[0])
        self.assertEqual(self.dates(), {})

    def test_reminders_once(self):
        for title, days in dict(Far=30, Week=6, Tomorrow=1).items():
            study_plan.edit_event(self.store, dict(title=title, date=(date.today() + timedelta(days)).isoformat()))
        self.assertEqual(study_plan.reminders(self.store), ["Tomorrow tomorrow", "Week in 6 days"])
        self.assertEqual(study_plan.reminders(self.store), [])

    def test_calendar_file_and_google_copy(self):
        cid = self.courses.create(dict(name="Topology; A, B"))["id"]
        study_plan.edit_event(self.store, dict(title="Midsem", date="2027-03-04", start="09:30", finish="11:00", place="F102"), cid)
        study_plan.edit_event(self.store, dict(title="Fest", date=SOON.isoformat(), notes="ü" * 90))
        text = study_plan.ics(self.store)
        self.assertTrue(all(len(line) <= 75 for line in text.split(b"\r\n")))
        plain = text.replace(b"\r\n ", b"").decode()
        self.assertIn("SUMMARY:Topology\; A\\, B: Midsem\r\n", plain)
        self.assertIn("DTSTART;VALUE=DATE:" + SOON.strftime("%Y%m%d"), plain)
        self.assertIn("ü" * 90, plain)
        self.assertRegex(plain, r"DTSTART:202703\d\dT\d{6}Z")
        self.connect()
        study_plan.push_calendar(self.hub, self.store)
        self.assertFalse((self.root / "calendar.json").exists())  # off unless the user turns it on
        study_plan.configure(self.store, dict(google_calendar=True))
        study_plan.push_calendar(self.hub, self.store)
        sent = json.loads((self.root / "calendar.json").read_text())["events"]
        self.assertIn("Fest", [e["title"] for e in sent])

    def test_settings_are_checked(self):
        for bad in (dict(every=2), dict(drives=[dict(url="https://evil.example/x")]), dict(drives="x")):
            with self.assertRaises(ValueError):
                study_plan.configure(self.store, bad)

    def test_old_link_format(self):
        cid = self.courses.create(dict(name="A"))["id"]
        self.store._exec("UPDATE courses SET data=?", (json.dumps(dict(id=cid, name="A", topics=[], lms=dict(connector="college", course=7, name="X", files={}))),))
        self.assertEqual(self.courses.get(cid)["links"][0]["course"], 7)


class ChatTests(Case):
    def setUp(self):
        super().setUp()
        self.app = types.SimpleNamespace(courses=self.courses, store=self.store, connectors=self.hub, watcher=self.watcher)
        self.chat = learn_chat.Assistant(self.app)
        course = self.courses.create(dict(name="Topology"))
        self.cid = course["id"]
        course["assessments"] = [dict(name="Midsem", weight="30%", coverage="")]
        course["topics"] = [dict(name=n, id=i * 2, explanation=f"About {n}", difficulty=5, evidence="", sources=[], types=["proof"],
                                 prerequisites=[0] if i == "b" else [], related=[], cards=learn.cards([dict(front=f"Define {n}", back="…")]),
                                 relevance=dict(Midsem=50), problems=[]) for n, i in (("Bases", "a"), ("Compactness", "b"))]
        self.courses.save(course)
        self.store._exec("INSERT INTO materials VALUES('m1',?,'Notes.pdf','Notes','A compact space has finite subcovers.',0)", (self.cid,))

    def say(self, text, *replies, cid=None, local=True, **where):
        """Run one message with scripted model replies; returns the finished chat."""
        replies, self.sent = list(replies), []

        def stream(profile, system, messages, cancel=None, options=None):
            self.system = system
            self.sent.append(messages[-1]["content"])
            for part in replies.pop(0).splitlines(True):
                yield "text", part
        cid = self.cid if cid is None else cid
        with mock.patch.object(learn_chat.providers, "stream_chat", stream):
            self.chat.send(cid, dict(text=text, **where), local)
            wait_for(lambda: not self.chat.view(cid)["job"].get("busy"), 20)
        return self.chat.view(cid)

    def topics(self):
        return {t["name"]: t for t in self.courses.get(self.cid)["topics"]}

    def test_explains_with_context(self):
        view = self.say("Why?", 'Let me look.\n@search {"query": "compact"}\n', "It has **finite subcovers** (Notes.pdf).", topic="bb", section="topic")
        self.assertIn("The student is on the topic “Compactness”", self.system)
        self.assertIn("A compact space has finite subcovers.", self.sent[1])
        self.assertEqual([m["content"] for m in view["messages"]], ["Why?", "Let me look.\n\nIt has **finite subcovers** (Notes.pdf)."])
        self.assertFalse(view["job"]["changed"])

    def test_changes_and_undo(self):
        view = self.say("Fix it", '@edit_topic {"topic": "compactness", "name": "Compact spaces", "chances": {"mid-sem": 1, "Midsem": 90}}',
                        '@edit_topic {"topic": "compactness", "name": "Compact spaces", "chances": {"Midsem": 90}}\n'
                        '@add_topic {"name": "Continuity", "explanation": "Preimages", "prerequisites": ["Bases"]}\n'
                        '@edit_topic {"topic": "Bases", "prerequisites": ["Continuity"]}\n'
                        '@add_cards {"topic": "Bases", "cards": [{"front": "Q", "back": "A"}]}\n@remove_topic {"topic": "Nope"}\n'
                        '@edit_source {"source": "Notes.pdf", "remove": true}\n'
                        f'@set_event {{"title": "Midsem", "date": "{SOON}"}}', "All done.")
        self.assertIn("There is no assessment “mid-sem”", self.sent[1])
        self.assertIn("No topics match “Nope”", self.sent[2])
        topics = self.topics()
        self.assertEqual((topics["Compact spaces"]["relevance"]["Midsem"], len(topics["Bases"]["cards"])), (90, 2))
        order = [t["name"] for t in self.courses.get(self.cid)["topics"]]
        for t in topics.values():  # the map needs prerequisites first
            self.assertTrue(all(n < order.index(t["name"]) for n in t["prerequisites"]), t)
        self.assertEqual((self.courses.get(self.cid)["materials"], len(self.dates())), ([], 1))
        last = view["messages"][-1]
        self.assertEqual((len(last["changes"]), last["undo"], view["job"]["changed"]), (6, 1, True))
        # Work done after the change survives undoing it.
        course = self.courses.get(self.cid)
        bases = next(t for t in course["topics"] if t["name"] == "Bases")
        bases["cards"][0]["reviews"] = 3
        bases["cards"] += learn.cards([dict(front="Later", back="x")])
        self.courses.save(course)
        study_plan.edit_event(self.store, dict(title="Mine", date=LATER.isoformat()), self.cid)
        view = self.chat.undo(self.cid, last["id"])
        topics = self.topics()
        self.assertEqual(list(topics), ["Bases", "Compactness"])
        self.assertEqual([(c["front"], c["reviews"]) for c in topics["Bases"]["cards"]], [("Define Bases", 3), ("Later", 0)])
        self.assertEqual([m["name"] for m in self.courses.get(self.cid)["materials"]], ["Notes.pdf"])
        self.assertEqual(list(self.dates()), ["Mine"])
        self.assertEqual(view["messages"][-1]["undo"], 0)
        with self.assertRaisesRegex(ValueError, "Only the latest"):
            self.chat.undo(self.cid, last["id"])

    def test_problems_and_plan(self):
        self.say("Add", '@add_problem {"topic": "Bases", "question": "Which?", "solution": "a", "format": "mcq", "choices": ["a", "b"], "answer": "c"}',
                 '@add_problem {"topic": "Bases", "question": "Which?", "solution": "a", "format": "mcq", "choices": ["a", "b"], "answer": "a"}\n'
                 '@set_assessments {"assessments": [{"name": "Midsem"}, {"name": "Compre", "weight": "40%"}]}', "Ok")
        self.assertIn("answer must be exactly one", self.sent[1])
        self.assertEqual(self.topics()["Bases"]["problems"][0]["exam"], "Midsem")
        self.assertEqual(self.topics()["Bases"]["relevance"], dict(Midsem=50, Finals=0))

    def test_course_from_a_sentence(self):
        self.model()
        self.connect()
        view = self.say("Make a course for ODE", '@create_course {"name": "ODE", "build": false}', "On it.", cid="")
        cid = view["job"]["open"].split("/")[0]
        course = wait_for(lambda: (c := self.courses.get(cid)) and not c["job"].get("busy") and c, 20)
        self.assertEqual([m["name"] for m in course["materials"]], ["ode.txt"])
        self.assertEqual(self.chat.view("")["messages"][-1]["changes"], ["making the course “ODE”"])

    def test_phones_cannot_reach_sources(self):
        self.say("Make one", '@create_course {"name": "ODE"}\n@check_updates {}', "Sorry", cid="", local=False)
        self.assertEqual(self.sent[1].count("only on the PC"), 2)

    def test_mail_is_hidden_from_cloud_models(self):
        study_plan.add_news(self.store, self.cid, "mail", "Secret", "salary", "Gmail")
        self.store._exec("UPDATE profiles SET base_url='https://api.example.com/v1'")
        self.say("News?", "@read_news {}", "None")
        self.assertNotIn("Secret", self.sent[1])
        self.assertIn("1 posts or mails are hidden", self.sent[1])

    def test_model_error_and_stop(self):
        with mock.patch.object(learn_chat.providers, "stream_chat", side_effect=learn_chat.providers.ProviderError("offline")):
            self.chat.send(self.cid, dict(text="Hi"), True)
            view = wait_for(lambda: (v := self.chat.view(self.cid)) and not v["job"]["busy"] and v, 5)
        self.assertEqual(view["job"]["error"], "offline")
        self.assertEqual(len(self.say("Again", "Hello")["messages"]), 3)

    def test_reading_tool_lines(self):
        text, calls = learn_chat.parse('Hi @bob.\n```json\n@search {"query": "a\nb"}\n```\nThen\n@read_news\n@edit_topic {"topic": ')
        self.assertEqual(text, "Hi @bob.\n\nThen")
        self.assertEqual(calls[:2], [("search", dict(query="a\nb")), ("read_news", {})])
        self.assertIn("isn't valid JSON", calls[2][1])
        self.assertEqual(learn_chat.visible('Sure.\n@sea'), "Sure.")
        self.assertEqual(learn_chat.visible("Mail me@x.org about it"), "Mail me@x.org about it")


if __name__ == "__main__":
    unittest.main()
