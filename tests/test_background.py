"""Learn's checks from a timer while Automata is closed. No real model or site."""
from datetime import date, timedelta
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock
import unittest

from core import background, connectors, learn, providers, server, study_plan
from core.store import Store
from test_study_plan import Case, NOW, SOON, LATER, spoken, event

APP = Path(__file__).resolve().parent.parent / "automata.py"


class BackgroundTests(Case):
    def setUp(self):
        super().setUp()
        self.data = self.root / "data"
        self.data.mkdir()

    def on_disk(self):
        """The same setup in a real data folder, with a course already made and checked."""
        self.store = Store(str(self.data / "automata.db"))
        self.courses, self.hub = learn.Courses(self.store), connectors.Connectors()
        self.profile = self.store.save_profile(dict(name="Local", kind="openai", model="m", base_url="http://127.0.0.1:9/v1"))
        self.store.set_setting("default_profile", self.profile["id"])
        self.watcher = study_plan.Watcher(self.courses, self.hub, notify=lambda *_: None)
        self.model()
        self.connect()
        cid = self.create()["id"]
        self.watcher.check()
        self.hub.close()
        self.age(self.store)
        self.store.db.close()
        return cid

    def age(self, store):
        store._exec("INSERT OR REPLACE INTO meta VALUES('learn_checked',?)", (json.dumps(dict(at=time.time() - 7 * 3600, problems=[])),))

    def run_once(self):
        said = []
        with mock.patch.object(study_plan.Watcher.__init__, "__defaults__", (lambda: None, lambda *a: said.append(a))):
            return background.run(str(self.data)), said

    def test_checks_when_due(self):
        self.on_disk()
        self.post("7", "q", "Quiz 2", f"Quiz 2 on {spoken(SOON)}")
        line, said = self.run_once()
        self.assertEqual(line, "Checked: 2 updates, 0 problems.")
        self.assertEqual([t for t, _ in said], ["Topology: 2 updates"])
        self.assertEqual(self.run_once(), ("No check is due.", []))
        store = Store(str(self.data / "automata.db"))
        self.addCleanup(store.db.close)
        self.assertTrue(background.seen(store))
        self.assertEqual(study_plan.unread(store), 2)

    def test_never_means_never_but_reminders_stay(self):
        self.on_disk()
        store = Store(str(self.data / "automata.db"))
        study_plan.configure(store, dict(every=0))
        study_plan.edit_event(store, dict(title="Midsem", kind="exam", date=(date.today() + timedelta(1)).isoformat()), store._row("SELECT id FROM courses")["id"])
        store.db.close()
        line, said = self.run_once()
        self.assertEqual(line, "No check is due.")
        self.assertEqual([t for t, _ in said], ["Coming up"])
        self.assertEqual(self.run_once()[1], [])

    def test_leaves_it_to_an_open_app(self):
        self.on_disk()
        app = server.App(str(self.data), 0)
        app.start()
        try:
            self.assertIn("Automata is open", background.run(str(self.data)))
        finally:
            app.shutdown()
        app.store.db.close()
        self.assertNotIn("Automata is open", self.run_once()[0])

    def test_one_check_at_a_time(self):
        self.on_disk()
        store = Store(str(self.data / "automata.db"))
        self.addCleanup(store.db.close)
        hub = connectors.Connectors()
        self.addCleanup(hub.close)
        other = study_plan.Watcher(learn.Courses(store), hub, notify=lambda *_: None)
        held = background.check_lock(store)
        self.assertIn("already running", other.check()["problems"][0])
        self.assertTrue(other.due())  # tried again later
        held.close()
        self.assertEqual(other.check()["problems"], [])

    def test_unused_data_is_left_alone(self):
        self.assertEqual(background.run(str(self.data)), "Nothing to check yet.")
        import sqlite3
        db = sqlite3.connect(self.data / "automata.db")
        db.execute("CREATE TABLE courses(id)")
        db.commit()
        db.close()
        before = (self.data / "automata.db").read_bytes()
        self.assertEqual(background.run(str(self.data)), "Learn has no linked courses yet.")
        self.assertEqual((self.data / "automata.db").read_bytes(), before)

    def test_command(self):
        done = subprocess.run([sys.executable, str(APP), "--check", "--data", str(self.data)], capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout.splitlines()[-1]), (0, "Nothing to check yet."), done.stderr)

    def test_dates_wait_for_the_model(self):
        self.model()
        self.connect()
        self.create()
        text = f"The quiz is on {spoken(SOON)}, {spoken(LATER)} for section 2"
        self.post("7", "q", "Quiz 2", text)
        with mock.patch.object(learn, "generate", side_effect=providers.ProviderError("Connection refused")):
            self.assertIn("will try again", self.watcher.check()["problems"][0])
        # A cloud model chosen meanwhile doesn't get the kept text.
        self.store._exec("UPDATE profiles SET base_url='https://api.example.com/v1'")
        self.model()
        self.assertIn("Allow cloud routes", self.watcher.check()["problems"][0])
        self.assertEqual(self.asked, [])
        self.store._exec("UPDATE profiles SET base_url='http://127.0.0.1:9/v1'")
        self.model([event("Quiz 2", SOON, f"The quiz is on {spoken(SOON)}")])
        self.assertEqual(self.watcher.check()["problems"], [])
        self.assertEqual(self.dates(), {"Quiz 2": SOON.isoformat()})
        self.asked.clear()
        self.watcher.check()
        self.assertEqual(self.asked, [])


del Case  # its tests run in test_study_plan

if __name__ == "__main__":
    unittest.main()
