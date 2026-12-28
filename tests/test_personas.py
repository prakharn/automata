"""Personas, profile pictures and councils: what each model is sent, what is kept, and the screens."""
import base64
import json
import re
import struct
import threading
import unittest
from unittest.mock import patch
import zlib

from core import council, personas, providers
from core.chromium import executable
from test_automata import Base, wait_for


def png(shade=120, side=8):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + bytes([shade, 90, 40]) * side for _ in range(side))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


class Served(Base):
    def setUp(self):
        super().setUp()
        self.calls, self.broken, self.lock = [], {}, threading.Lock()
        self.wait = None

        def reply(profile, system, history, cancel=None, options=None):
            with self.lock:
                self.calls.append(dict(route=profile["name"], system=system, history=history, options=options or {}))
            who = re.match(r"You are (\w+)", system)[1] if system.startswith("You are ") else "helper"
            seat = "members of a council" in system
            if self.wait and seat:
                yield "text", who + " begins"
                while not cancel.is_set() and not self.wait.wait(.02):
                    pass
            if seat and who in self.broken:
                raise providers.ProviderError(self.broken[who])
            second = "Reply to them by name" in history[-1]["content"]
            yield "text", f"{who}: {who} {'replies' if second else 'thinks'} so." if seat else f"{who} concludes."
        patcher = patch.object(providers, "stream_chat", reply)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.store = self.app.store
        self.store.set_setting("auto_summary", False)
        self.store.set_setting("answer_quality", "fast")
        self.main = self.route()
        self.store.set_setting("default_profile", self.main["id"])
        self.people = {p["name"]: p["id"] for p in self.app.state()["personas"]}
        self.cid = self.chat(self.main["id"])

    def ask(self, text, status=200, **body):
        self.calls.clear()
        got, events = self.c.sse(f"/api/chats/{self.cid}/send", {"content": text, **body})
        self.assertEqual(got, status, events)
        wait_for(lambda: not self.app.generations)
        return events[-1][1]["message"] if status == 200 else events

    def seats(self, *names, discuss=False):
        return dict(members=[self.people[n] for n in names], discuss=discuss)

    def test_persona_answers_and_is_remembered(self):
        _, made = self.c.post("/api/personas", dict(action="save", name="Pip", about="Tiny poet", brief="Answer in rhyme."))
        self.assertEqual(self.c.req("PATCH", f"/api/chats/{self.cid}", dict(persona_id=made["id"]))[0], 200)
        reply = self.ask("hello")
        self.assertTrue(self.calls[0]["system"].startswith("You are Pip"))
        self.assertIn("Answer in rhyme.", self.calls[0]["system"])
        self.assertNotIn("You are Automata", self.calls[0]["system"])
        self.assertEqual(json.loads(reply["persona"]), dict(id=made["id"], name="Pip"))
        self.c.post("/api/personas", dict(action="delete", id=made["id"]))
        self.assertIsNone(self.store.chat(self.cid)["persona_id"])
        reply = self.ask("again")
        self.assertIn("You are Automata", self.calls[0]["system"])
        self.assertEqual(reply["persona"], "")
        self.assertEqual(json.loads(self.store.messages(self.cid)[1]["persona"])["name"], "Pip")

    def test_saving_is_checked(self):
        for bad in (dict(name=" "), dict(name="sage"), dict(name="Automata"), dict(name="A", brief="x" * 6001),
                    dict(name="A", profile_id="0" * 16), dict(name=5), dict(name="A", id="0" * 16)):
            self.assertEqual(self.c.post("/api/personas", dict(action="save", **bad))[0], 400, bad)
        self.assertEqual(self.c.req("PATCH", f"/api/chats/{self.cid}", dict(persona_id="0" * 16))[0], 400)
        for pid in self.people.values():
            personas.delete(self.store, pid)
        personas.seed(self.store)
        self.assertEqual(self.app.state()["personas"], [])  # deleted starters stay deleted

    def test_colours_are_easy_to_tell_apart(self):
        hues = sorted(p["hue"] for p in self.app.state()["personas"])
        self.assertGreater(min(b - a for a, b in zip(hues, hues[1:] + [hues[0] + 360])), 25)

    def test_own_model_moves_the_chat(self):
        other = self.route(name="Other", model="other")
        self.c.post("/api/personas", dict(action="save", id=self.people["Sage"], name="Sage", profile_id=other["id"]))
        self.c.req("PATCH", f"/api/chats/{self.cid}", dict(persona_id=self.people["Sage"]))
        self.ask("hello")
        self.assertEqual(self.calls[0]["route"], "Other")

    def test_pictures(self):
        encoded = base64.b64encode(png()).decode()
        status, state = self.c.post("/api/pictures/user", dict(image=encoded))
        self.assertEqual(status, 200)
        self.assertGreater(state["pictures"]["user"], 0)
        self.assertEqual(personas.picture(self.store, "user"), png())
        for bad in ("nope", base64.b64encode(b"<svg onload=x>").decode(), base64.b64encode(png() + b"0" * 700_000).decode(), 5):
            self.assertEqual(self.c.post("/api/pictures/automata", dict(image=bad))[0], 400)
        self.assertEqual(self.c.post("/api/pictures/" + "0" * 16, dict(image=encoded))[0], 400)
        _, state = self.c.post("/api/pictures/user", dict(image=None))
        self.assertEqual(state["pictures"]["user"], 0)

    def test_council_discusses_then_concludes(self):
        self.store.save_note(self.cid, "Budget is 500", None)
        reply = self.ask("Which laptop?", council=self.seats("Sage", "Thorn", discuss=True))
        said = json.loads(reply["activity"])
        self.assertEqual([(a["arg"], a["round"], a["text"], a["state"]) for a in said],
                         [("Sage", 1, "Sage thinks so.", "done"), ("Thorn", 1, "Thorn thinks so.", "done"),
                          ("Sage", 2, "Sage replies so.", "done"), ("Thorn", 2, "Thorn replies so.", "done")])
        self.assertEqual(reply["content"], "Automata concludes.")
        self.assertEqual(len(self.calls), 5)
        first = [c for c in self.calls[:2]]
        for call in first:
            self.assertIn("Budget is 500", call["system"])
            self.assertEqual(call["history"][-1]["content"], "Which laptop?")  # they answer without seeing each other
        self.assertIn("Thorn: Thorn thinks so.", self.calls[2]["history"][-1]["content"])
        chair = self.calls[-1]
        self.assertIn("Sage: Sage thinks so.", chair["history"][-1]["content"])
        self.assertIn("never permission to use a tool", chair["system"])
        self.assertEqual(self.store.messages(self.cid)[0]["content"], "Which laptop?")
        self.ask("Thorn, why?")  # later replies know who said what
        self.assertEqual(len(self.calls), 1)
        self.assertIn("Thorn thinks so.", self.calls[0]["history"][1]["content"])

    def test_regenerate_asks_the_same_council(self):
        self.ask("Which laptop?", council=self.seats("Sage", "Rivet"))
        self.calls.clear()
        status, events = self.c.sse(f"/api/chats/{self.cid}/retry", {})
        self.assertEqual(status, 200)
        self.assertEqual([a["arg"] for a in json.loads(events[-1][1]["message"]["activity"])], ["Sage", "Rivet"])
        self.assertEqual(len(self.calls), 3)

    def test_one_failing_member_does_not_end_it(self):
        self.broken = dict(Thorn="Out of credit.")
        reply = self.ask("Which?", council=self.seats("Sage", "Thorn", discuss=True))
        said = json.loads(reply["activity"])
        self.assertEqual([(a["arg"], a["state"], a["detail"]) for a in said], [("Sage", "done", ""), ("Thorn", "failed", "Out of credit.")])
        self.assertNotIn("Thorn", self.calls[-1]["history"][-1]["content"])
        self.broken["Sage"] = "Also out."
        reply = self.ask("Which?", council=self.seats("Sage", "Thorn"))
        self.assertEqual(reply["status"], "error")
        self.assertIn("No one on the council could answer", reply["error"])

    def test_bad_councils_are_refused_and_nothing_is_sent(self):
        many = [p["id"] for p in self.app.state()["personas"]] + [self.c.post("/api/personas", dict(action="save", name="Six"))[1]["id"]]
        for council_, extra in ((dict(members=[self.people["Sage"]] * 3), {}), (dict(members=many), {}), (dict(members="x"), {}), ("x", {}),
                                (dict(members=[self.people["Sage"], "0" * 16]), {}), (self.seats("Sage", "Rivet"), dict(research=True))):
            self.ask("hi", 400, council=council_, **extra)
        self.assertEqual(self.store.messages(self.cid), [])
        self.assertEqual(self.calls, [])

    def test_local_only_material_never_reaches_a_cloud_member(self):
        local = self.route("ollama", name="Here", trusted_local=True)
        cloud = self.route(name="Cloud", base_url="https://api.openai.com/v1")
        self.assertTrue(providers.trusted_local(self.store.profile(local["id"])))
        self.c.post("/api/personas", dict(action="save", id=self.people["Rivet"], name="Rivet", profile_id=cloud["id"]))
        secret = self.store.create_chat("Diary", profile_id=local["id"], stay_local=True)["id"]
        self.store.update_chat(secret, summary="The secret is marzipan")
        self.cid = self.chat(local["id"])
        self.store.set_link(secret, self.cid, "linked")
        self.ask("Hm?", council=self.seats("Sage", "Rivet", discuss=True))
        members = self.calls[:-1]
        self.assertEqual({c["route"] for c in members}, {"Here", "Cloud"})
        for call in members:  # Sage runs here, but Rivet reads what Sage says
            self.assertNotIn("marzipan", json.dumps(call["history"]) + call["system"])
        self.assertIn("marzipan", self.calls[-1]["system"])
        self.ask("Hm?", council=self.seats("Sage", "Thorn"))
        self.assertIn("marzipan", self.calls[0]["system"])  # everyone local: allowed
        self.c.req("PATCH", f"/api/chats/{self.cid}", dict(stay_local=True))
        status, refused = self.c.post(f"/api/chats/{self.cid}/send", dict(content="Hm?", council=self.seats("Sage", "Rivet")))
        self.assertEqual((status, refused["kind"]), (400, "council"))
        self.assertIn("Rivet", refused["error"])

    def test_stopping_keeps_what_was_said(self):
        self.wait = threading.Event()
        done = threading.Thread(target=self.ask, args=("Which?",), kwargs=dict(council=self.seats("Sage", "Thorn")))
        done.start()
        wait_for(lambda: self.cid in self.app.generations and any(a["text"] for a in self.app.generations[self.cid].activity))
        self.c.post(f"/api/chats/{self.cid}/stop", {})
        done.join(10)
        self.assertFalse(done.is_alive())
        last = self.store.messages(self.cid)[-1]
        self.assertEqual((last["status"], last["content"]), ("stopped", ""))
        self.assertIn("begins", last["activity"])
        self.assertEqual(len([c for c in self.calls if "council of AI personas has just" in c["system"]]), 0)

    def test_backup_brings_everything_back(self):
        self.c.post("/api/pictures/" + self.people["Sage"], dict(image=base64.b64encode(png()).decode()))
        self.c.post("/api/personas", dict(action="save", id=self.people["Sage"], name="Sage", brief="Edited."))
        self.c.req("PATCH", f"/api/chats/{self.cid}", dict(persona_id=self.people["Sage"]))
        self.ask("Which?", council=self.seats("Rivet", "Thorn"))
        _, backup = self.c.get("/api/export")
        other = Base("setUp")
        Base.setUp(other)
        self.addCleanup(Base.tearDown, other)
        self.assertEqual(other.c.post("/api/import", backup)[0], 200)
        store = other.app.store
        self.assertEqual(personas.get(store, self.people["Sage"])["brief"], "Edited.")
        self.assertEqual(personas.picture(store, self.people["Sage"]), png())
        self.assertEqual(store.chat(self.cid)["persona_id"], self.people["Sage"])
        reply = store.messages(self.cid)[1]
        self.assertEqual(personas.author(reply), "Sage")
        self.assertEqual([a["text"] for a in council.entries(reply)], ["Rivet thinks so.", "Thorn thinks so."])
        self.assertIn("**Rivet**\n\nRivet thinks so.", council.written(reply))


@unittest.skipUnless(executable(), "No system Chromium")
class Screens(Served):
    def setUp(self):
        super().setUp()
        from playwright.sync_api import sync_playwright
        engine = sync_playwright().start()
        self.addCleanup(engine.stop)
        browser = engine.chromium.launch(executable_path=executable(), args=["--disable-gpu"])
        self.addCleanup(browser.close)
        self.page = browser.new_page(viewport=dict(width=1300, height=850))
        self.page.set_default_timeout(8000)
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("dialog", lambda d: d.accept())
        self.open("#/")

    def tearDown(self):
        self.assertEqual(self.errors, [])
        super().tearDown()

    def open(self, where):
        self.page.goto(f"http://127.0.0.1:{self.app.port}/{where}")
        self.page.wait_for_selector("#composer")

    def pick(self, name):
        """Something in the + menu of the message box."""
        self.page.click(".plus-btn")
        self.page.locator("#popover button", has_text=name).click()

    def answered(self, count):
        self.page.wait_for_function(f"() => !S.stream && S.data?.messages.length === {count} && S.data.messages.at(-1).status === 'ok'")

    def test_pick_a_persona_and_hold_a_council(self):
        page = self.page
        self.pick("Who answers")
        page.click(f"[data-persona=answer][data-id='{self.people['Sage']}']")
        self.assertIn("Sage", page.locator(".who-btn").inner_text())
        page.fill("#composer", "hello")
        page.press("#composer", "Enter")
        self.answered(2)
        self.assertEqual(page.locator(".answer h3").first.inner_text().split()[0], "Sage")
        self.assertTrue(self.calls[0]["system"].startswith("You are Sage"))

        page.fill("#composer", "/council Which laptop?")  # no council chosen yet: the dialog opens, the question stays
        page.press("#composer", "Enter")
        page.wait_for_selector(".council-seat")
        self.assertEqual(page.locator(".council-seat input:checked").count(), 3)
        page.locator(".council-seat", has_text="Lumen").click()
        page.locator(".council-seat", has_text="Sage").locator("input").uncheck()
        self.assertIn("7 model calls", page.locator("#dialog").inner_text())
        page.click("[data-persona=council-on]")
        self.assertIn("Council of 3", page.locator(".who-btn").get_attribute("aria-label"))
        self.assertEqual(page.input_value("#composer"), "Which laptop?")
        self.wait = threading.Event()
        page.press("#composer", "Enter")
        page.wait_for_function("() => document.querySelectorAll('.council-turn.speaking .body').length && document.querySelector('.council').innerText.includes('begins')")
        self.assertEqual(page.locator(".council-turn").count(), 3)
        self.assertFalse(page.locator(".council-end").is_visible())
        page.evaluate("document.querySelector('.council-turn').mark = 1")
        self.wait.set()
        page.wait_for_function("() => document.querySelectorAll('.council-turn').length === 6")
        self.answered(4)
        self.assertEqual(page.locator(".council-round").all_inner_texts(), ["First answers", "Replies to each other"])
        self.assertTrue(page.locator(".council-end").is_visible())
        self.assertIn("Sage concludes.", page.locator(".answer").last.inner_text())

        # The council stays for this chat, also after a reload, until it is sent home.
        button = lambda: page.locator(".who-btn").get_attribute("aria-label")
        def ask(text, count):
            page.fill("#composer", text)
            page.press("#composer", "Enter")
            self.answered(count)
        self.assertIn("Council of 3", button())
        ask("And a phone?", 6)
        self.assertEqual(page.locator(".council").count(), 2)
        page.reload()
        page.wait_for_selector(".who-btn")
        self.assertIn("Council of 3", button())
        cid = page.evaluate("S.chatId")
        page.evaluate("go('#/')")  # another chat has its own settings
        page.wait_for_function("() => S.view === 'home'")
        self.assertNotIn("Council", button())
        page.evaluate("id => go(chatHash(id, 'transcript'))", cid)
        page.wait_for_function("() => S.view === 'chat' && S.data")
        self.pick("Who answers")
        page.click("[data-persona=council-off]")
        ask("Just you now", 8)
        self.assertEqual(page.locator(".council").count(), 2)
        ask("/council All of you again", 10)
        self.assertEqual(page.locator(".council").count(), 3)
        self.assertEqual(self.store.messages(cid)[-2]["content"], "All of you again")

    def test_a_council_chosen_before_the_first_message_goes_with_the_chat(self):
        page = self.page
        self.pick("Who answers")
        page.click("[data-persona=page][data-id=council]")
        page.click("[data-persona=council-on]")
        for count in (2, 4):
            page.fill("#composer", "Which?")
            page.press("#composer", "Enter")
            self.answered(count)
        self.assertEqual(page.locator(".council").count(), 2)
        cid = page.evaluate("S.chatId")
        self.assertEqual(page.evaluate("Object.keys(S.modes)"), [cid])
        self.c.post("/api/personas", dict(action="delete", id=self.people["Sage"]))  # a member who is gone ends it
        page.wait_for_function("() => !S.state.personas.some(p => p.name === 'Sage') && S.council === null")

    def test_research_and_swarm_stay_as_they_were_set(self):
        page = self.page
        sent = []
        page.on("request", lambda r: sent.append(r.post_data_json) if r.url.endswith("/send") else None)
        page.route("**/send", lambda route: route.fulfill(status=400, json=dict(error="Not now.")))
        def send(text):
            page.fill("#composer", text)
            page.press("#composer", "Enter")
            page.wait_for_function("n => !S.stream && n", arg=True)
            page.wait_for_timeout(300)
            return sent[-1]
        self.pick("Web research")
        self.assertEqual([send("One").get("research"), send("Two").get("research")], [True, True])
        self.pick("Swarm")
        asked = [send("Three"), send("Four")]
        self.assertEqual([(a.get("swarm"), a.get("research")) for a in asked], [(True, None)] * 2)
        page.click(".swarm-btn")
        self.assertNotIn("swarm", send("Five"))
        self.assertEqual(len(sent), 5)

    def test_settings_make_edit_picture_delete(self):
        page = self.page
        self.pick("Who answers")
        page.click("[data-persona=new]")
        page.fill("#persona-form [name=name]", "Captain <b>Margin</b>")
        page.fill("#persona-form [name=brief]", "Strict.")
        page.click("#persona-form .hot")
        row = page.locator(".persona-row", has_text="Captain <b>Margin</b>")
        row.wait_for()
        for key, target in (("user", page.locator("[data-picture=user]")), ("new", row.locator("[data-picture]"))):
            target.set_input_files(dict(name="me.png", mimeType="image/png", buffer=png(side=40)))
            page.wait_for_function(f"() => document.querySelectorAll('.persona-row .avatar img').length === {1 if key == 'user' else 2}")
        page.wait_for_function("() => document.querySelectorAll('.persona-row .avatar img').length === 2 && [...document.querySelectorAll('.persona-row .avatar img')].every(i => i.naturalWidth === 256)")
        page.evaluate("Personas.open('one')")
        page.click("[data-persona=edit][aria-label='Edit Captain <b>Margin</b>']")
        self.assertEqual(page.input_value("#persona-form [name=brief]"), "Strict.")
        page.fill("#persona-form [name=name]", "Margin")
        page.click("#persona-form .hot")
        page.locator(".persona-row", has_text="Margin").locator("[data-persona=chat]").click()
        page.wait_for_function("() => document.querySelector('.who-btn')?.innerText.includes('Margin')")
        page.fill("#composer", "hello")
        page.press("#composer", "Enter")
        self.answered(2)
        page.wait_for_function("() => [...document.querySelectorAll('.message .avatar img')].filter(i => i.naturalWidth === 256).length === 2")
        page.evaluate("openSettings('personas')")
        page.locator(".persona-row", has_text="Margin").locator("[data-persona=delete]").click()
        page.wait_for_function("() => !S.state.personas.some(p => p.name === 'Margin')")
        self.assertEqual(page.locator(".answer h3").first.inner_text().split()[0], "Margin")

    def test_phone_width(self):
        page = self.page
        self.ask("Which?", council=self.seats("Sage", "Thorn", discuss=True))
        for width in (340, 375, 720, 760):
            page.set_viewport_size(dict(width=width, height=800))
            self.open(f"#/chat/{self.cid}/transcript")
            page.reload()
            page.wait_for_selector(".council-turn")
            self.assertFalse(page.evaluate("document.documentElement.scrollWidth > innerWidth"), width)
            self.assertTrue(page.locator(".composer-bar").evaluate("e => e.scrollWidth <= e.clientWidth + 1"), width)
            page.evaluate("Personas.open('council')")
            self.assertTrue(page.locator("#dialog").evaluate("e => e.scrollWidth <= e.clientWidth + 1"), width)


for name in [n for n in vars(Served) if n.startswith("test_")]:
    setattr(Screens, name, None)  # those run once, in Served

if __name__ == "__main__":
    unittest.main()
