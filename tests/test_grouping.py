"""Sorting chats into groups: reading the model's answer, what it may see, moving, undoing, filing by itself, and the dialog."""
import threading
import unittest
from unittest import mock

from core import grouping, providers
from core.chromium import executable
from test_automata import Base, wait_for

CHATS = ("Nginx on the home server", "Backups for the home server", "Optics revision", "Wave equations", "A birthday poem")


class Reading(unittest.TestCase):
    def test_messy_answers(self):
        text = ("<think>Wrong: 1, 2</think>Here you go:\n**Home server**: 1, 3\n- Physics exam: 2 and 5\n1. Trip to Goa: #6, #7.\n"
                "Folder: Cooking: 9-11\nOther: 12\nMisc chats: 13\nhome Server: 14, 1\nNotes: see 3 above\nToo far: 99, 0\n" + "x" * 41 + ": 15")
        self.assertEqual(grouping.read(text, 15), [("Home server", [1, 3, 14]), ("Physics exam", [2, 5]), ("Trip to Goa", [6, 7]), ("Cooking", [9, 10, 11])])
        for nothing in ("", "NONE", "Nothing fits.", "Chats:"):
            self.assertEqual(grouping.read(nothing, 5), [])


class Sorting(Base):
    ANSWER = "Home server: 1, 2\nPhysics: 3, 4\nPoems: 5"

    def setUp(self):
        super().setUp()
        self.store = self.app.store
        self.rid = self.route()["id"]
        self.store.set_setting("default_profile", self.rid)
        self.store.set_setting("auto_summary", False)
        self.store.set_setting("answer_quality", "fast")
        self.ids = {}
        for n, title in enumerate(CHATS):
            cid = self.store.create_chat(title, profile_id=self.rid)["id"]
            self.store.add_message(cid, "user", f"About {title}\n\n[a.txt · 1 KB]\nsecret file text")
            self.store.update_chat(cid, updated_at=2e9 - n)  # the list is newest first
            self.ids[title] = cid
        self.asked, self.answers, self.hold = [], [], None

        def stream(profile, system, messages, cancel=None, options=None):
            self.asked.append(messages[0]["content"])
            if self.hold:
                self.hold.set()
                cancel.wait(10)
            yield "text", self.answers.pop(0) if self.answers else self.ANSWER
        patcher = mock.patch.object(providers, "stream_chat", stream)
        patcher.start()
        self.addCleanup(patcher.stop)

    def do(self, action, want=200, **more):
        status, found = self.c.post("/api/groups/auto", dict(action=action, **more))
        self.assertEqual(status, want, found)
        return found

    def where(self):
        names = {g["id"]: g["name"] for g in self.store.groups()}
        return {c["title"]: names.get(c["group_id"]) for c in self.store.chats()}


class Work(Sorting):
    def test_suggest_check_apply_undo(self):
        self.store.create_chat("Empty")
        mine = self.store.create_group("Physics")
        plan = self.do("suggest")["plan"]
        self.assertEqual([(g["id"], g["name"], len(g["chats"])) for g in plan["groups"]], [(mine["id"], "Physics", 2), (None, "Home server", 2)])
        self.assertEqual((plan["left"], plan["private"]), (1, 0))  # one chat makes no new group
        self.assertIn("- Physics", self.asked[0])
        self.assertIn("1. Nginx on the home server | About Nginx", self.asked[0])
        self.assertNotIn("secret file text", self.asked[0])
        self.assertNotIn("Empty", self.asked[0])
        self.assertEqual(set(self.where().values()), {None})       # nothing has moved yet

        self.store.update_chat(self.ids["Wave equations"], group_id=self.store.create_group("Mine")["id"])  # moved meanwhile
        plan["groups"][1]["name"] = "Homelab"
        self.assertEqual(self.do("apply", groups=plan["groups"]), dict(moved=3, groups=2))
        self.assertEqual({k: v for k, v in self.where().items() if v}, {
            "Nginx on the home server": "Homelab", "Backups for the home server": "Homelab", "Optics revision": "Physics", "Wave equations": "Mine"})
        self.assertEqual(self.c.get("/api/groups/auto")[1]["undo"], 3)
        self.assertEqual(self.do("undo")["count"], 3)
        self.assertEqual([g["name"] for g in self.store.groups()], ["Physics", "Mine"])
        self.assertEqual({k: v for k, v in self.where().items() if v}, {"Wave equations": "Mine"})
        self.do("undo", 409)

    def test_bad_requests_change_nothing(self):
        for groups in (None, [], [dict(name=" ", chats=[])], [dict(name="x", chats="y")], [dict(name="x", chats=[1])], [dict(id=3, name="x", chats=[])]):
            self.do("apply", 400, groups=groups)
        self.assertEqual(self.do("apply", groups=[dict(name="x", chats=["nope"])]), dict(moved=0, groups=0))
        self.assertEqual(self.store.groups(), [])
        self.do("other", 400)

    def test_private_chats_and_their_groups_stay_unseen(self):
        secret = self.store.create_group("Divorce")
        self.store.update_chat(self.ids["A birthday poem"], stay_local=1, group_id=secret["id"])
        self.store.update_chat(self.ids["Optics revision"], stay_local=1)
        self.store.update_chat(self.ids["Wave equations"], derived_from=self.ids["Optics revision"])
        with mock.patch.object(providers, "trusted_local", lambda p: False):
            info = self.c.get("/api/groups/auto")[1]
            self.assertEqual((info["loose"], info["private"]), (2, 2))
            self.assertEqual(self.do("suggest")["plan"]["private"], 2)
        for word in ("Divorce", "poem", "Optics", "Wave"):
            self.assertNotIn(word, self.asked[0])
        self.do("suggest")                                         # a trusted local model may read them
        self.assertIn("Divorce", self.asked[1])
        self.assertIn("Optics", self.asked[1])

    def test_many_chats_go_in_parts_with_the_same_groups(self):
        with mock.patch.object(grouping, "BATCH", 2):
            self.answers = ["Home server: 1, 2", "Physics: 1", "Poems: 1"]
            plan = self.do("suggest")["plan"]
            self.assertEqual(len(self.asked), 3)
            self.assertIn("- Home server", self.asked[1])
            self.assertEqual([g["name"] for g in plan["groups"]], ["Home server"])
            self.assertEqual(plan["left"], 3)

    def test_files_new_chats_only_when_asked_to(self):
        nginx, sorter = self.ids["Nginx on the home server"], self.app.sorter
        self.answers = ["Home server: 1, 2"]
        self.assertFalse(sorter.file(self.store, nginx))
        self.assertEqual(self.asked, [])
        self.assertEqual(self.c.req("PUT", "/api/settings", dict(auto_group=True))[0], 200)
        self.assertTrue(sorter.file(self.store, nginx))
        self.assertEqual({k for k, v in self.where().items() if v == "Home server"}, set(CHATS[:2]))
        self.answers = ["home server: 1", "NONE", "Verse: 1"]
        poem = self.ids["A birthday poem"]
        self.assertTrue(sorter.file(self.store, poem))             # into a group that exists, alone
        self.c.req("PATCH", f"/api/chats/{poem}", dict(group_id=None))    # taken out: it stays out
        asked = len(self.asked)
        self.assertFalse(sorter.file(self.store, poem))
        self.assertEqual(len(self.asked), asked)
        optics = self.ids["Optics revision"]
        self.assertFalse(sorter.file(self.store, optics))
        self.assertFalse(sorter.file(self.store, optics))          # nothing changed, so it isn't asked again
        self.assertEqual(len(self.asked), asked + 1)
        self.assertNotIn("birthday", self.asked[-1])
        self.store.update_chat(optics, title="Optics, last week")
        self.assertFalse(sorter.file(self.store, optics))          # no new group for one chat
        self.assertEqual(len(self.store.groups()), 1)

    def test_it_runs_after_a_summary(self):
        self.store.set_setting("auto_group", True)
        self.answers = ["Home server: 1, 2"]
        with mock.patch("core.analysis.analyze_chat"), mock.patch("core.analysis.refresh_suggestions"):
            self.app.analyzer._analyze(self.ids["Nginx on the home server"])
        self.assertEqual(self.where()["Backups for the home server"], "Home server")

    def test_a_reply_calls_off_only_the_one_that_runs_by_itself(self):
        self.store.set_setting("auto_group", True)
        for quiet in (True, False):
            self.hold, found = threading.Event(), []
            work = (lambda: found.append(self.app.sorter.file(self.store, self.ids["Optics revision"]))) if quiet else (
                lambda: found.append(self.do("suggest")["plan"]))
            thread = threading.Thread(target=work)
            thread.start()
            self.assertTrue(self.hold.wait(5))
            self.app.sorter.stop(only_quiet=True)
            thread.join(.5)
            self.assertEqual(thread.is_alive(), not quiet)
            self.do("stop")
            thread.join(5)
            self.assertEqual(found, [False if quiet else None])
        self.assertEqual(self.store.groups(), [])


@unittest.skipUnless(executable(), "No system Chromium")
class Screen(Sorting):
    def test_the_dialog(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as engine:
            browser = engine.chromium.launch(executable_path=executable(), args=["--disable-gpu"])
            page = browser.new_page(viewport=dict(width=1300, height=800))
            page.set_default_timeout(8000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{self.app.port}/#/chat/{self.ids[CHATS[0]]}/transcript")
            page.click("#newgroupbtn")
            self.assertEqual([x.strip() for x in page.locator("#popover button").all_inner_texts()], ["New group…", "Auto-group chats…"])
            page.click("#newgroupbtn")
            self.assertFalse(page.locator("#popover").is_visible())
            page.click("#newgroupbtn")
            page.click("#popover [data-act=autogroup]")
            page.wait_for_selector("text=the 5 chats in no group")
            page.locator("[data-sort-auto]").check()
            wait_for(lambda: self.store.settings()["auto_group"])

            self.hold = threading.Event()                          # closing it while the model reads calls it off
            page.click("[data-sort=suggest]")
            self.assertTrue(self.hold.wait(5))
            page.click("#dialog .modal-actions .btn")
            wait_for(lambda: self.app.sorter.cancel is None)
            page.wait_for_timeout(200)
            self.assertFalse(page.locator("#dialog").is_visible())
            self.hold = None

            page.click("#newgroupbtn")
            page.click("#popover [data-act=autogroup]")
            page.click("[data-sort=suggest]")
            page.wait_for_selector(".sort-group")
            self.assertEqual(page.locator("[data-sort=apply]").inner_text(), "Move 4 chats")
            page.locator(".sort-group .input").first.fill("Homelab")
            page.locator(".sort-group label", has_text="Wave").click()
            self.assertEqual(page.locator("[data-sort=apply]").inner_text(), "Move 3 chats")
            page.locator("[data-sort-all]").nth(1).click()         # half ticked: ticks all again
            self.assertEqual(page.locator("[data-sort=apply]").inner_text(), "Move 4 chats")
            page.locator("[data-sort-all]").nth(1).click()
            self.assertEqual(page.locator("[data-sort=apply]").inner_text(), "Move 2 chats")
            page.click("[data-sort=apply]")
            page.wait_for_selector("text=2 chats moved into 1 group")
            self.assertEqual(page.locator("#chats .groupname span").all_inner_texts(), ["Homelab"])
            page.click("[data-sort=undo]")
            page.wait_for_selector("#chats .groupname", state="detached")
            self.assertEqual(self.store.groups(), [])

            page.set_viewport_size(dict(width=375, height=740))
            page.evaluate("Sorting.open()")
            page.click("[data-sort=suggest]")
            page.wait_for_selector(".sort-group")
            self.assertTrue(page.evaluate("(() => { const d = document.querySelector('#dialog'); return d.scrollWidth <= d.clientWidth && document.documentElement.scrollWidth <= innerWidth })()"))
            browser.close()
            self.assertEqual(errors, [])


for name in [n for n in vars(Base) if n.startswith("test_")]:
    for case in (Work, Screen):
        setattr(case, name, None)

if __name__ == "__main__":
    unittest.main()
