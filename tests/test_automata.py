"""End-to-end tests for Automata's server against a fake model provider.

Run: .venv\\Scripts\\python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import fake_provider  # noqa: E402
from core import analysis, providers  # noqa: E402
from core.server import App  # noqa: E402
from core.store import Store  # noqa: E402


class Client:
    def __init__(self, port, host="localhost", header=True, token=None):
        self.base = f"http://127.0.0.1:{port}"
        self.host, self.header, self.token = f"{host}:{port}", header, token

    def req(self, method, path, body=None, raw=False):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(self.base + path, data=data, method=method)
        r.add_header("Host", self.host)
        if self.header:
            r.add_header("X-Automata", "1")
        if data is not None:
            r.add_header("Content-Type", "application/json")
        if self.token:
            r.add_header("Cookie", f"automata_token={self.token}")
        try:
            resp = urllib.request.urlopen(r, timeout=30)
            status, payload = resp.status, resp.read()
        except urllib.error.HTTPError as e:
            status, payload = e.code, e.read()
        if raw:
            return status, payload.decode()
        try:
            return status, json.loads(payload or b"{}")
        except ValueError:
            return status, payload.decode()

    def get(self, p):
        return self.req("GET", p)

    def post(self, p, b=None):
        return self.req("POST", p, b if b is not None else {})

    def sse(self, path, body):
        status, text = self.req("POST", path, body, raw=True)
        events = []
        for block in text.split("\n\n"):
            ev = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line and not line.startswith(":"))
            if "event" in ev:
                events.append((ev["event"], json.loads(ev["data"])))
        return status, events


def wait_for(fn, timeout=15, every=0.05):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(every)
    raise AssertionError("timed out waiting")


providers.RETRY_WAITS = (0.01, 0.01, 0.01, 0.01)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = fake_provider.serve()
        cls.fport = cls.fake.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.fake.shutdown()

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="automata-test-")
        self.app = App(self.dir, 0)
        self.app.store.set_setting("predict_next", False)  # tests/test_next_message.py turns it on
        self.app.start()
        self.c = Client(self.app.port)

    def tearDown(self):
        self.app.shutdown()
        self.app.store.db.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    # helpers ------------------------------------------------------------
    def route(self, kind="openai", **kw):
        urls = {"openai": f"http://127.0.0.1:{self.fport}/v1", "ollama": f"http://127.0.0.1:{self.fport}",
                "anthropic": f"http://127.0.0.1:{self.fport}"}
        models = {"openai": "fake-gpt", "ollama": "fake-llama", "anthropic": "claude-opus-5-5"}
        body = {"name": f"Fake {kind}", "kind": kind, "base_url": urls[kind], "model": models[kind],
                "api_key": "test-key" if kind != "ollama" else ""}
        body.update(kw)
        s, r = self.c.post("/api/profiles", body)
        self.assertEqual(s, 200, r)
        return r["profile"]

    def chat(self, profile_id=None):
        s, r = self.c.post("/api/chats", {"profile_id": profile_id} if profile_id else {})
        self.assertEqual(s, 200, r)
        return r["chat"]["id"]

    def say(self, cid, text):
        s, events = self.c.sse(f"/api/chats/{cid}/send", {"content": text})
        self.assertEqual(s, 200, events)
        names = [e[0] for e in events]
        self.assertEqual(names[0], "user")
        self.assertEqual(names[-1], "done")
        return events[-1][1]["message"], "".join(e[1]["text"] for e in events if e[0] == "delta")

    def analyzed(self, cid, upto=None):
        def check():
            _, v = self.c.get(f"/api/chats/{cid}")
            ch = v["chat"]
            if ch["analysis_state"] == "error":
                raise AssertionError(ch["analysis_error"])
            ok = ch["analysis_state"] == "idle" and ch["analyzed_at"] and \
                (upto is None or ch["analyzed_upto"] >= upto)
            return v if ok else None
        return wait_for(check, 20)


class AutomataTest(Base):
    # security -------------------------------------------------------------
    def test_csrf_header_and_host_checks(self):
        s, r = Client(self.app.port, header=False).get("/api/state")
        self.assertEqual(s, 403)
        s, r = Client(self.app.port, host="evil.example").get("/api/state")
        self.assertEqual(s, 401)  # DNS-rebinding style Host is refused
        s, r = self.c.get("/api/state")
        self.assertEqual(s, 200)
        s, html = Client(self.app.port, host="evil.example").req("GET", "/", raw=True)
        self.assertEqual(s, 401)
        s, html = self.c.req("GET", "/", raw=True)
        self.assertEqual(s, 200)
        self.assertIn("<title>Automata", html)
        s, _ = self.c.req("GET", "/../core/store.py", raw=True)
        self.assertIn(s, (200, 404))
        self.assertNotIn("sqlite3", _)

    def test_profiles_mask_keys_and_list_models(self):
        p = self.route("anthropic")
        self.assertNotIn("api_key", p)
        self.assertTrue(p["has_key"])
        self.assertTrue(p["local"])
        s, st = self.c.get("/api/state")
        self.assertNotIn("test-key", json.dumps(st))
        self.assertEqual(st["default_profile"], p["id"])
        for kind, expected in (("anthropic", "claude-opus-5-5"), ("openai", "fake-gpt"), ("ollama", "fake-llama")):
            prof = self.route(kind) if kind != "anthropic" else p
            s, r = self.c.post("/api/profiles/models", {"id": prof["id"], "kind": kind})
            self.assertEqual(s, 200, r)
            self.assertIn(expected, r["models"])
        # A bad key on an unsaved form is reported, not crashed on.
        s, r = self.c.post("/api/profiles/models", {"kind": "anthropic", "api_key": "nope",
                                                    "base_url": f"http://127.0.0.1:{self.fport}"})
        self.assertEqual(s, 400)
        self.assertEqual(r["kind"], "auth")
        # Editing without a key keeps the saved key.
        s, r = self.c.req("PATCH", f"/api/profiles/{p['id']}", {"name": "Renamed"})
        self.assertEqual(r["profile"]["name"], "Renamed")
        self.assertEqual(self.app.store.profile(p["id"])["api_key"], "test-key")
        s, r = self.c.post("/api/profiles/test", {"id": p["id"], "kind": "anthropic"})
        self.assertEqual(s, 200, r)
        self.assertIn("Copy that", r["reply"])

    # chat flow -------------------------------------------------------------
    def test_chat_flow_for_every_route_type(self):
        for kind in ("openai", "ollama", "anthropic"):
            with self.subTest(kind=kind):
                p = self.route(kind)
                cid = self.chat(p["id"])
                msg, text = self.say(cid, "How do I reach my Ollama model from my phone?")
                self.assertEqual(msg["status"], "ok", msg)
                self.assertIn("You said: How do I reach", msg["content"])
                self.assertEqual(text, msg["content"])
                self.assertEqual(msg["model"], p["model"])
                msg2, _ = self.say(cid, "And the cloud route?")
                self.assertIn("History: 3 messages", msg2["content"])
                v = self.analyzed(cid, 4)
                self.assertEqual(v["chat"]["title"], "How do I")
                ids = {m["id"] for m in v["messages"]}
                self.assertTrue(v["events"])
                for e in v["events"]:
                    self.assertIn(e["message_id"], ids)
                self.assertIn("asked about", v["chat"]["summary"])

    def test_notepad_reaches_the_model(self):
        p = self.route()
        cid = self.chat(p["id"])
        s, r = self.c.req("PUT", f"/api/chats/{cid}/note", {"body": "Budget is 40 dollars", "version": 0})
        self.assertEqual(s, 200, r)
        self.assertFalse(r["conflict"])
        msg, _ = self.say(cid, "What's my budget?")
        self.assertIn("Your notepad says: Budget is 40 dollars", msg["content"])

    def test_note_conflict_keeps_both_versions(self):
        cid = self.chat()
        _, a = self.c.req("PUT", f"/api/chats/{cid}/note", {"body": "phone edit", "version": 0})
        _, b = self.c.req("PUT", f"/api/chats/{cid}/note", {"body": "pc edit", "version": 0})
        self.assertTrue(b["conflict"])
        self.assertIn("phone edit", b["note"]["body"])
        self.assertIn("pc edit", b["note"]["body"])
        self.assertEqual(b["note"]["version"], 2)

    def test_suggestions_linking_and_context(self):
        p = self.route()
        a, b, c = self.chat(p["id"]), self.chat(p["id"]), self.chat(p["id"])
        self.say(a, "I want to use my local Ollama model from my phone")
        self.say(b, "Can my phone app talk to a cloud model provider directly?")
        self.say(c, "My tomato garden needs better soil")
        self.analyzed(a), self.analyzed(b), self.analyzed(c)
        _, va = self.c.get(f"/api/chats/{a}")
        sugg = [l for l in va["links"] if l["status"] == "suggested"]
        self.assertEqual([l["other"] for l in sugg], [b], va["links"])
        self.assertTrue(sugg[0]["reason"].startswith("Both chats"))
        self.assertFalse(any(l["other"] == c for l in va["links"]))
        # Before acceptance nothing from b reaches a's model.
        msg, _ = self.say(a, "anything else?")
        self.assertNotIn("Linked chat", msg["content"])
        # Accept: lanes come back and b's summary joins the context.
        s, r = self.c.post("/api/links", {"a": a, "b": b, "status": "linked"})
        self.assertEqual(r["link"]["status"], "linked")
        _, va = self.c.get(f"/api/chats/{a}")
        lane = next(l for l in va["links"] if l["other"] == b)
        self.assertTrue(lane["events"])
        msg, _ = self.say(a, "and now?")
        self.assertIn("Linked chat:", msg["content"])
        # Re-analysis never overrides a decision.
        self.c.post(f"/api/chats/{a}/analyze")
        self.analyzed(a)
        self.assertEqual(self.app.store.link(a, b)["status"], "linked")
        # Unlink returns it to a suggestion; dismiss sticks; undo restores.
        self.c.post("/api/links", {"a": a, "b": b, "status": "suggested"})
        self.assertEqual(self.app.store.link(a, b)["status"], "suggested")
        self.c.post("/api/links", {"a": b, "b": a, "status": "dismissed"})
        self.c.post(f"/api/chats/{a}/analyze")
        self.analyzed(a)
        self.assertEqual(self.app.store.link(a, b)["status"], "dismissed")
        msg, _ = self.say(a, "still linked?")
        self.assertNotIn("Linked chat", msg["content"])

    def test_graph_connects_topics_to_sources(self):
        p = self.route()
        a, b = self.chat(p["id"]), self.chat(p["id"])
        self.say(a, "Pick a font and colour palette for the design")
        self.say(b, "Design the phone layout")
        self.analyzed(a), self.analyzed(b)
        _, g = self.c.get("/api/graph")
        design = [n for n in g["nodes"] if n["type"] == "topic" and n["label"] == "Design"]
        self.assertEqual(len(design), 1)
        edges = [e for e in g["edges"] if e["b"] == design[0]["id"] and e["a"].startswith("c:")]
        self.assertEqual({e["a"] for e in edges}, {"c:" + a, "c:" + b})
        for e in g["edges"]:
            self.assertTrue(e["sources"], e)
            for s in e["sources"]:
                self.assertTrue(s["message"] or s["note"])
        self.assertTrue(any(n["type"] == "decision" for n in g["nodes"]))

    def test_stop_keeps_partial_reply(self):
        import threading
        for kind in ("openai", "ollama", "anthropic"):
            with self.subTest(kind=kind):
                p = self.route(kind)
                cid = self.chat(p["id"])
                result = {}
                t = threading.Thread(target=lambda: result.update(r=self.c.sse(f"/api/chats/{cid}/send",
                                                                               {"content": "slow please " * 3})))
                t.start()
                wait_for(lambda: len(self.app.generations.get(cid).text) > 10 if cid in self.app.generations else False)
                s, _ = self.c.post(f"/api/chats/{cid}/send", {"content": "again"})
                self.assertEqual(s, 409)
                started = time.time()
                self.c.post(f"/api/chats/{cid}/stop")
                t.join(10)
                self.assertLess(time.time() - started, 2.5)  # stops at the next chunk, not the end
                final = result["r"][1][-1][1]["message"]
                self.assertEqual(final["status"], "stopped")
                self.assertTrue(final["content"].startswith("Copy that"))
                self.assertNotIn("History", final["content"])

    def test_errors_and_retry(self):
        p = self.route()
        cid = self.chat(p["id"])
        msg, _ = self.say(cid, "please explode")
        self.assertEqual(msg["status"], "error")
        self.assertIn("HTTP 500", msg["error"])
        self.assertIn("exploded", msg["error"])
        # Retry after switching the chat to a working route.
        p2 = self.route("ollama")
        self.c.req("PATCH", f"/api/chats/{cid}", {"profile_id": p2["id"]})
        self.app.store.update_message(self.app.store.messages(cid)[0]["id"], content="fine now")
        s, ev = self.c.sse(f"/api/chats/{cid}/retry", {})
        final = ev[-1][1]["message"]
        self.assertEqual(final["status"], "ok", final)
        self.assertEqual(len(self.app.store.messages(cid)), 2)
        msg, _ = self.say(cid, "silent")
        self.assertEqual(msg["status"], "error")
        self.assertIn("empty", msg["error"])

    def test_claude_refusal_and_missing_route(self):
        cid = self.chat()
        s, r = self.c.post(f"/api/chats/{cid}/send", {"content": "hi"})
        self.assertEqual(s, 400)
        self.assertEqual(r["kind"], "config")
        self.assertEqual(self.app.store.messages(cid), [])  # text stays in the composer
        p = self.route("anthropic")
        msg, _ = self.say(cid, "please refuse")
        self.assertEqual(msg["status"], "error")
        self.assertIn("declined", msg["error"])
        self.assertEqual(self.app.store.chat(cid)["profile_id"], p["id"])

    def test_per_chat_model_choice(self):
        p = self.route()
        cid = self.chat(p["id"])
        s, r = self.c.req("PATCH", f"/api/chats/{cid}", {"model": "fake-mini"})
        self.assertEqual(r["chat"]["model"], "fake-mini")
        msg, _ = self.say(cid, "hello")
        self.assertEqual(msg["model"], "fake-mini")
        self.assertEqual(self.app.store.profile(p["id"])["model"], "fake-gpt")  # the route is unchanged
        # Switching route drops the old route's model choice.
        p2 = self.route("ollama")
        _, r = self.c.req("PATCH", f"/api/chats/{cid}", {"profile_id": p2["id"]})
        self.assertIsNone(r["chat"]["model"])
        msg, _ = self.say(cid, "again")
        self.assertEqual(msg["model"], "fake-llama")
        # New chats can start on a chosen model.
        _, r = self.c.post("/api/chats", {"profile_id": p["id"], "model": "fake-mini"})
        self.assertEqual(r["chat"]["model"], "fake-mini")

    def test_models_without_system_instructions_still_work(self):
        self.app.store.set_setting("workspace", {"web": False})
        p = self.route(model="nosys-preview")
        cid = self.chat(p["id"])
        msg, _ = self.say(cid, "hello there")
        self.assertEqual(msg["status"], "ok", msg)
        self.assertIn("instructions folded", msg["content"])
        self.analyzed(cid)  # the summary call falls back the same way

    def test_rename_locks_title_and_delete_cascades(self):
        p = self.route()
        cid = self.chat(p["id"])
        self.c.req("PATCH", f"/api/chats/{cid}", {"title": "My own name"})
        self.say(cid, "Talk about garden seeds")
        v = self.analyzed(cid)
        self.assertEqual(v["chat"]["title"], "My own name")
        s, _ = self.c.req("DELETE", f"/api/chats/{cid}")
        self.assertEqual(s, 200)
        self.assertEqual(self.app.store.messages(cid), [])
        self.assertEqual(self.app.store.facts(cid), [])
        s, _ = self.c.get(f"/api/chats/{cid}")
        self.assertEqual(s, 404)

    def test_samples_load_once(self):
        _, r = self.c.post("/api/samples")
        self.assertEqual(len(r["ids"]), 4)
        _, r2 = self.c.post("/api/samples")
        self.assertEqual(r2["ids"], [])
        _, st = self.c.get("/api/state")
        self.assertEqual(len(st["chats"]), 4)
        _, v = self.c.get(f"/api/chats/{r['ids'][0]}")
        self.assertEqual(len(v["events"]), 4)
        self.assertEqual(v["links"][0]["status"], "suggested")
        _, g = self.c.get("/api/graph")
        self.assertEqual(len([n for n in g["nodes"] if n["type"] == "topic"]), 5)

    def test_change_feed(self):
        _, st = self.c.get("/api/state")
        v = st["version"]
        start = time.time()
        import threading
        threading.Timer(0.3, lambda: self.app.bump()).start()
        _, r = self.c.get(f"/api/changes?since={v}")
        self.assertGreater(r["version"], v)
        self.assertLess(time.time() - start, 5)

    def test_phone_access_requires_pairing(self):
        import socket
        with socket.socket() as sk:
            sk.bind(("127.0.0.1", 0))
            free = sk.getsockname()[1]
        self.app.store.set_setting("remote_port", free)
        s, r = self.c.req("PUT", "/api/settings", {"remote_enabled": True})
        self.assertEqual(s, 200, r)
        self.assertTrue(r["remote"]["running"], r)
        port = r["remote"]["port"]
        token = self.app.store.remote_token()
        anon = Client(port, host="192.168.1.20")
        s, _ = anon.get("/api/state")
        self.assertEqual(s, 401)
        s, html = anon.req("GET", "/", raw=True)
        self.assertEqual(s, 401)
        self.assertIn("Pair this device", html)
        s, _ = Client(port, host="localhost").get("/api/state")
        self.assertEqual(s, 401)  # the phone listener never trusts Host alone
        paired = Client(port, host="192.168.1.20", token=token)
        s, st = paired.get("/api/state")
        self.assertEqual(s, 200)
        # A phone paired before the rename still sends the old cookie and header.
        old = urllib.request.Request(f"http://127.0.0.1:{port}/api/state", headers={
            "Host": f"192.168.1.20:{port}", "X-Engram": "1", "Cookie": f"engram_token={token}"})
        self.assertEqual(urllib.request.urlopen(old, timeout=10).status, 200)
        s, sv = paired.get("/api/settings")
        self.assertNotIn("pair_links", sv["remote"])
        s, _ = paired.req("PUT", "/api/settings", {"remote_enabled": False})
        self.assertEqual(s, 403)
        # Pair link sets an HttpOnly cookie.
        r = urllib.request.Request(f"http://127.0.0.1:{port}/pair?code={token}")

        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a):
                return None
        try:
            urllib.request.build_opener(NoRedirect).open(r)
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 303)
            self.assertIn("HttpOnly", e.headers["Set-Cookie"])
        # Code, Research Lab and Learn: on for paired phones until the PC turns them off.
        self.assertTrue(st["modes"])
        self.assertFalse(st["on_pc"])
        self.assertIn("lab_chats", st)
        # Learn's calendar and assistant work there; accounts, folders and checks stay on the PC.
        for action in ("settings", "drive", "check", "create"):
            self.assertEqual(paired.post("/api/learn/plan", {"action": action, "name": "X"})[0], 403)
        s, plan = paired.get("/api/learn/plan")
        self.assertEqual((s, plan["settings"]), (200, {}))
        self.assertEqual(paired.get("/api/learn/home/chat")[0], 200)
        self.assertTrue(sv["remote"]["modes"])
        s, r = paired.get("/api/learn")
        self.assertEqual(s, 200, r)
        s, r = paired.req("POST", "/api/approval", {})
        self.assertNotEqual(s, 403, r)
        s, r = paired.req("PUT", "/api/workspace", {"folder": "/"})
        self.assertEqual((s, r.get("error")), (403, "Use Automata on this PC."))  # tools stay on the PC
        s, _ = paired.req("PUT", "/api/settings", {"phone_modes": False})
        self.assertEqual(s, 403)
        s, r = self.c.req("PUT", "/api/settings", {"phone_modes": False})
        self.assertEqual((s, r["remote"]["modes"]), (200, False))
        s, r = paired.get("/api/learn")
        self.assertEqual(s, 403)
        self.assertIn("Phone access", r["error"])
        s, st = paired.get("/api/state")
        self.assertFalse(st["modes"])
        self.assertNotIn("lab_chats", st)
        s, st = self.c.get("/api/state")
        self.assertTrue(st["modes"])  # the PC itself always may
        # Turning it off closes the door.
        self.c.req("PUT", "/api/settings", {"remote_enabled": False})
        time.sleep(0.3)
        with self.assertRaises(Exception):
            urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2)


class SyncTest(Base):
    def test_snapshot_has_everything_but_keys(self):
        p = self.route("anthropic")
        cid = self.chat(p["id"])
        self.say(cid, "Plan the garden soil")
        self.analyzed(cid)
        _, snap = self.c.get("/api/snapshot")
        self.assertNotIn("test-key", json.dumps(snap))
        self.assertEqual(snap["state"]["profiles"], [])
        self.assertEqual(len(snap["views"][cid]["messages"]), 2)
        self.assertTrue(snap["graph"]["nodes"])
        self.assertIn("Automata", snap["persona"])

    def test_sync_applies_away_work_once(self):
        p = self.route()
        a, b = self.chat(p["id"]), self.chat(p["id"])
        self.say(a, "I want my phone to reach the model on my PC")
        self.say(b, "Can my phone use a cloud model provider directly?")
        self.analyzed(a), self.analyzed(b)
        self.c.req("PUT", f"/api/chats/{a}/note", {"body": "base", "version": 0})
        # Meanwhile the PC edits the note too.
        self.c.req("PUT", f"/api/chats/{a}/note", {"body": "pc version", "version": 1})
        t = time.time()
        away = {
            "chats": [{"id": "abcdef0123456789", "title": "New chat", "created_at": t}],
            "messages": [
                {"id": "1111111111111111", "chat_id": a, "role": "user", "content": "from the phone", "created_at": t, "status": "ok"},
                {"id": "2222222222222222", "chat_id": a, "role": "assistant", "content": "cloud answer", "created_at": t + 1, "status": "ok", "model": "claude-opus-5-5"},
                {"id": "3333333333333333", "chat_id": "abcdef0123456789", "role": "user", "content": "new on phone", "created_at": t, "status": "ok"},
                {"id": "nothex", "chat_id": a, "role": "user", "content": "bad id is skipped", "created_at": t},
            ],
            "notes": {a: {"body": "phone version", "version": 1}},
            "links": [{"a": a, "b": b, "status": "linked"}],
        }
        s, r = self.c.post("/api/sync", away)
        self.assertEqual(s, 200, r)
        self.assertEqual(r["note_conflicts"], [a])
        msgs = self.app.store.messages(a)
        self.assertEqual([m["content"] for m in msgs][-2:], ["from the phone", "cloud answer"])
        self.assertEqual(len(msgs), 4)
        note = self.app.store.note(a)["body"]
        self.assertIn("pc version", note)
        self.assertIn("phone version", note)
        self.assertEqual(self.app.store.link(a, b)["status"], "linked")
        self.assertEqual(self.app.store.chat("abcdef0123456789")["message_count"], 1)
        # Sending the same batch again changes nothing.
        s, r = self.c.post("/api/sync", away)
        self.assertEqual(len(self.app.store.messages(a)), 4)
        # The synced chat gets a fresh summary with its own route.
        v = self.analyzed(a, 4)
        self.assertIn(msgs[-1]["id"], {m["id"] for m in v["messages"]})

    def test_picking_a_route_catches_up_the_summary(self):
        s, r = self.c.post("/api/sync", {"chats": [{"id": "0123456789abcdef", "title": "Phone chat"}],
                                         "messages": [{"id": "4444444444444444", "chat_id": "0123456789abcdef", "role": "user",
                                                       "content": "garden tomato plan", "created_at": time.time()}]})
        self.assertEqual(s, 200)
        p = self.route()
        self.c.req("PATCH", "/api/chats/0123456789abcdef", {"profile_id": p["id"]})
        v = self.analyzed("0123456789abcdef", 1)
        self.assertTrue(v["events"])


class SettingsTest(Base):
    def last_post(self, path_part, analysis=False):
        for r in reversed(fake_provider.received):
            text = json.dumps(r["body"])
            if path_part in r["path"] and (("reading view" in text) == analysis):
                return r["body"]
        raise AssertionError("no request seen")

    def test_settings_are_validated(self):
        for body in ({"effort": "huge"}, {"temperature": 3}, {"max_tokens": 5}, {"auto_summary": "yes"},
                     {"summary_profile": "nope"}, {"context_messages": -1}):
            s, r = self.c.req("PUT", "/api/settings", body)
            self.assertEqual(s, 400, body)
        s, r = self.c.req("PUT", "/api/settings", {"effort": "high", "temperature": 0, "max_tokens": 2048,
                                                   "about_user": "  I'm Sam  ", "context_messages": 20})
        self.assertEqual(s, 200, r)
        self.assertEqual((r["effort"], r["temperature"], r["max_tokens"], r["about_user"], r["context_messages"]),
                         ("high", 0, 2048, "I'm Sam", 20))
        s, r = self.c.req("PUT", "/api/settings", {"temperature": None, "effort": None})
        self.assertEqual((r["temperature"], r["effort"]), (None, None))

    def test_reply_options_reach_each_provider(self):
        self.c.req("PUT", "/api/settings", {"effort": "xhigh", "temperature": 0, "max_tokens": 2048,
                                            "about_user": "Call me Sam."})
        p = self.route()
        self.say(self.chat(p["id"]), "hi")
        body = self.last_post("/chat/completions")
        self.assertEqual((body["temperature"], body["max_tokens"], body["reasoning_effort"]), (0, 2048, "high"))
        self.assertIn("Call me Sam.", body["messages"][0]["content"])
        # Newer OpenAI models want max_completion_tokens instead.
        p2 = self.route(model="newgpt-1")
        msg, _ = self.say(self.chat(p2["id"]), "hi")
        self.assertEqual(msg["status"], "ok", msg)
        body = self.last_post("/chat/completions")
        self.assertEqual(body.get("max_completion_tokens"), 2048)
        self.assertNotIn("max_tokens", body)
        # Claude: effort and length, never temperature.
        p3 = self.route("anthropic")
        self.say(self.chat(p3["id"]), "hi")
        body = self.last_post("/v1/messages")
        self.assertEqual(body["output_config"], {"effort": "xhigh"})
        self.assertEqual(body["max_tokens"], 2048)
        self.assertNotIn("temperature", body)
        self.assertIn("Call me Sam.", body["system"])
        # Ollama: temperature and length as options.
        p4 = self.route("ollama")
        self.say(self.chat(p4["id"]), "hi")
        body = self.last_post("/api/chat")
        self.assertEqual(body["options"], {"temperature": 0, "num_predict": 2048})

    def test_history_limit(self):
        self.c.req("PUT", "/api/settings", {"context_messages": 2, "auto_summary": False})
        p = self.route()
        cid = self.chat(p["id"])
        for i in range(3):
            msg, _ = self.say(cid, f"message {i}")
        self.assertIn("History: 2 messages", msg["content"])  # the previous reply + this message, not all 5

    def test_auto_summary_and_titles_can_be_turned_off(self):
        self.c.req("PUT", "/api/settings", {"auto_summary": False, "auto_title": False})
        p = self.route()
        cid = self.chat(p["id"])
        self.say(cid, "Plan the garden soil")
        time.sleep(4)
        chat = self.app.store.chat(cid)
        self.assertIsNone(chat["analyzed_at"])
        self.assertEqual(chat["analysis_state"], "idle")
        self.c.post(f"/api/chats/{cid}/analyze")  # asking explicitly still works
        v = self.analyzed(cid)
        self.assertTrue(v["events"])
        self.assertEqual(v["chat"]["title"], "New chat")

    def test_dedicated_summary_model(self):
        chat_route = self.route()
        summary_route = self.route("ollama")
        self.c.req("PUT", "/api/settings", {"summary_profile": summary_route["id"], "summary_model": "fake-qwen"})
        cid = self.chat(chat_route["id"])
        self.say(cid, "garden plan")
        self.analyzed(cid)
        body = self.last_post("/api/chat", analysis=True)
        self.assertEqual(body["model"], "fake-qwen")
        # Deleting that route puts summaries back on each chat's own model.
        self.c.req("DELETE", f"/api/profiles/{summary_route['id']}")
        _, r = self.c.get("/api/settings")
        self.assertIsNone(r["summary_profile"])

    def test_backup_round_trip(self):
        _, r = self.c.post("/api/samples")
        self.route()
        a, b = r["ids"][0], r["ids"][1]
        self.c.post("/api/links", {"a": a, "b": b, "status": "linked"})
        _, exported = self.c.get("/api/export")
        before = {c["chat"]["id"]: (len(c["messages"]), len(c["events"]), c["note"]["body"]) for c in exported["chats"]}
        for cid in before:
            self.c.req("DELETE", f"/api/chats/{cid}")
        self.assertEqual(self.app.store.chats(), [])
        s, res = self.c.post("/api/import", exported)
        self.assertEqual((s, res["added"], res["skipped"]), (200, 4, 0), res)
        _, again = self.c.get("/api/export")
        after = {c["chat"]["id"]: (len(c["messages"]), len(c["events"]), c["note"]["body"]) for c in again["chats"]}
        self.assertEqual(before, after)
        self.assertEqual(self.app.store.link(a, b)["status"], "linked")
        _, res = self.c.post("/api/import", exported)
        self.assertEqual((res["added"], res["skipped"]), (0, 4))
        s, _ = self.c.post("/api/import", {"something": "else"})
        self.assertEqual(s, 400)
        # A copy of a chat under a new id whose message ids clash still comes in whole.
        src = next(c for c in exported["chats"] if c["chat"]["id"] == a)
        copy = json.loads(json.dumps(src).replace(a, "feedfacecafe0001"))
        _, res = self.c.post("/api/import", {"app": "Automata", "chats": [copy], "links": []})
        self.assertEqual(res["added"], 1)
        _, v = self.c.get("/api/chats/feedfacecafe0001")
        self.assertEqual(len(v["messages"]), len(src["messages"]))
        self.assertEqual(len(v["events"]), len(src["events"]))
        self.assertTrue(all(e["message_id"] in {m["id"] for m in v["messages"]} for e in v["events"]))


class BannerTest(Base):
    PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64

    def upload(self, data, ctype="image/png"):
        r = urllib.request.Request(self.c.base + "/api/banner", data=data, method="POST")
        r.add_header("Host", self.c.host)
        r.add_header("X-Automata", "1")
        r.add_header("Content-Type", ctype)
        try:
            resp = urllib.request.urlopen(r, timeout=10)
            return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_banner_settings_upload_and_removal(self):
        _, st = self.c.get("/api/state")
        self.assertEqual(st["banner"]["style"], "art")
        for bad in ({"banner_style": "video"}, {"banner_height": "huge"}, {"banner_x": 140}):
            s, _ = self.c.req("PUT", "/api/settings", bad)
            self.assertEqual(s, 400, bad)
        s, r = self.c.req("PUT", "/api/settings", {"banner_layout": "full", "banner_height": "tall", "banner_x": 20})
        self.assertEqual(s, 200, r)
        _, st = self.c.get("/api/state")
        self.assertEqual((st["banner"]["layout"], st["banner"]["height"], st["banner"]["x"]), ("full", "tall", 20))
        # Not an image: refused, nothing stored.
        s, r = self.upload(b"<script>alert(1)</script>", "image/png")
        self.assertEqual(s, 415)
        s, _ = self.c.req("GET", "/banner", raw=True)
        self.assertEqual(s, 404)
        # A real image switches the banner to it and resets the focus point.
        s, r = self.upload(self.PNG)
        self.assertEqual(s, 200, r)
        self.assertEqual((r["banner"]["style"], r["banner"]["x"]), ("image", None))
        self.assertGreater(r["banner"]["version"], 0)
        resp = urllib.request.urlopen(urllib.request.Request(self.c.base + "/banner", headers={"Host": self.c.host}))
        self.assertEqual(resp.headers["Content-Type"], "image/png")
        self.assertEqual(resp.read(), self.PNG)
        # Unpaired hosts can't read it.
        s, _ = Client(self.app.port, host="evil.example").req("GET", "/banner", raw=True)
        self.assertEqual(s, 401)
        # Removing it falls back to the artwork.
        s, r = self.c.req("DELETE", "/api/banner")
        self.assertEqual((r["banner"]["style"], r["banner"]["version"]), ("art", 0))
        s, _ = self.c.req("GET", "/banner", raw=True)
        self.assertEqual(s, 404)


class ThinkingTest(Base):
    def stream(self, cid, text):
        s, events = self.c.sse(f"/api/chats/{cid}/send", {"content": text})
        self.assertEqual(s, 200, events)
        return events

    def test_thinking_streams_and_is_kept_for_every_route_type(self):
        cases = [("anthropic", "claude-opus-5-5"), ("ollama", "qwen3"), ("openai", "reasoner"),
                 ("openai", "lmstudio-oss"), ("openai", "router-r1"), ("openai", "tagthink-qwq")]
        for kind, model in cases:
            with self.subTest(kind=kind, model=model):
                p = self.route(kind, model=model)
                cid = self.chat(p["id"])
                events = self.stream(cid, "why is the sky blue")
                names = [e[0] for e in events]
                self.assertIn("thinking", names)
                # thinking arrives before the answer
                self.assertLess(names.index("thinking"), names.index("delta"))
                live = "".join(d["text"] for e, d in events if e == "thinking")
                self.assertTrue(live.startswith("Considering what the user means"), live)
                final = events[-1][1]["message"]
                self.assertEqual(final["thinking"], live)
                self.assertNotIn("<think>", final["content"])
                self.assertTrue(final["content"].startswith("Copy that"), final["content"])
                self.assertIsNotNone(final["thought_for"])
                stored = self.app.store.message(final["id"])
                self.assertEqual(stored["thinking"], live)

    def test_thinking_is_never_sent_back(self):
        p = self.route("anthropic")
        cid = self.chat(p["id"])
        self.stream(cid, "first question")
        self.stream(cid, "second question")
        body = next(r["body"] for r in reversed(fake_provider.received) if r["path"].startswith("/v1/messages"))
        self.assertNotIn("Considering what the user means", json.dumps(body["messages"]))
        self.assertEqual(body["thinking"], {"type": "adaptive", "display": "summarized"})

    def test_models_that_cannot_think_still_answer(self):
        for kind, model in (("anthropic", "oldclaude-1"), ("ollama", "nothink-llama")):
            with self.subTest(model=model):
                p = self.route(kind, model=model)
                final = self.stream(self.chat(p["id"]), "hello")[-1][1]["message"]
                self.assertEqual(final["status"], "ok", final)
                self.assertEqual(final["thinking"], "")
                self.assertIsNone(final["thought_for"])

    def test_turning_thinking_off(self):
        self.c.req("PUT", "/api/settings", {"show_thinking": False})
        p = self.route("anthropic")
        final = self.stream(self.chat(p["id"]), "hello")[-1][1]["message"]
        self.assertEqual(final["thinking"], "")
        body = next(r["body"] for r in reversed(fake_provider.received) if r["path"].startswith("/v1/messages"))
        self.assertNotIn("thinking", body)
        p2 = self.route("ollama")
        self.stream(self.chat(p2["id"]), "hello")
        body = next(r["body"] for r in reversed(fake_provider.received) if r["path"] == "/api/chat")
        self.assertNotIn("think", body)

    def test_busy_model_retries_with_status(self):
        p = self.route("openai")
        events = self.stream(self.chat(p["id"]), "busybusy please")
        notes = [d["text"] for e, d in events if e == "status"]
        self.assertTrue(any("busy (503)" in n and "1 of 4" in n for n in notes), notes)
        self.assertEqual(notes[-1], "")  # cleared once the reply starts
        self.assertEqual(events[-1][1]["message"]["status"], "ok")

    def test_overloaded_error_is_readable(self):
        p = self.route("openai")
        cid = self.chat(p["id"])
        # Overloaded for longer than Automata keeps retrying: the error is shown plainly.
        fake_provider.busy_counts["busybusy x"] = -10
        final = self.stream(cid, "busybusy x")[-1][1]["message"]
        self.assertEqual(final["status"], "error")
        self.assertIn("overloaded right now (503)", final["error"])
        self.assertIn("high demand", final["error"])
        self.assertNotIn('[{"error"', final["error"])

    def test_thinking_survives_sync_and_import(self):
        _, r = self.c.post("/api/sync", {"chats": [{"id": "0123456789abcdee", "title": "Phone"}], "messages": [
            {"id": "5555555555555555", "chat_id": "0123456789abcdee", "role": "user", "content": "q", "created_at": time.time()},
            {"id": "6666666666666666", "chat_id": "0123456789abcdee", "role": "assistant", "content": "a",
             "created_at": time.time() + 1, "thinking": "pondering", "thought_for": 2.5}]})
        m = self.app.store.message("6666666666666666")
        self.assertEqual((m["thinking"], m["thought_for"]), ("pondering", 2.5))
        _, exported = self.c.get("/api/export")
        self.c.req("DELETE", "/api/chats/0123456789abcdee")
        self.c.post("/api/import", exported)
        m = self.app.store.message("6666666666666666")
        self.assertEqual((m["thinking"], m["thought_for"]), ("pondering", 2.5))


class EmptyReplyTest(Base):
    def send(self, kind, model, text="hello"):
        p = self.route(kind, model=model)
        s, events = self.c.sse(f"/api/chats/{self.chat(p['id'])}/send", {"content": text})
        self.assertEqual(s, 200, events)
        return events

    def test_only_thinking_then_nothing_retries_without_thinking(self):
        events = self.send("ollama", "onlythinks-gemma")
        names = [e[0] for e in events]
        self.assertIn("reset", names)
        notes = [d["text"] for e, d in events if e == "status"]
        self.assertTrue(any("without it" in n for n in notes), notes)
        final = events[-1][1]["message"]
        self.assertEqual(final["status"], "ok", final)
        self.assertTrue(final["content"].startswith("Copy that"))
        self.assertEqual(final["thinking"], "")  # the junk scrap from the first try is gone
        # the second request went without thinking
        body = next(r["body"] for r in reversed(fake_provider.received) if r["path"] == "/api/chat")
        self.assertNotIn("think", body)

    def test_cut_off_stream_explains_itself_and_leaves_a_log(self):
        final = self.send("openai", "cutoff-model")[-1][1]["message"]
        self.assertEqual(final["status"], "error")
        self.assertIn("connection ended before the model answered", final["error"])
        log = open(os.path.join(self.dir, "last-failed-reply.log"), encoding="utf-8").read()
        self.assertIn("model: cutoff-model", log)
        self.assertIn('reasoning_content', log)
        self.assertNotIn("test-key", log)

    def test_bare_json_error_mid_stream(self):
        final = self.send("openai", "midfail-model")[-1][1]["message"]
        self.assertEqual(final["status"], "error")
        self.assertIn("Internal error mid-stream", final["error"])

    def test_safety_stop_is_named(self):
        final = self.send("openai", "unsafe-model")[-1][1]["message"]
        self.assertEqual(final["status"], "error")
        self.assertIn("safety filter", final["error"])
        self.assertIn("SAFETY", final["error"])

    def test_content_parts_with_thought_flags(self):
        final = self.send("openai", "partsy-model")[-1][1]["message"]
        self.assertEqual((final["status"], final["content"], final["thinking"]), ("ok", "Answer in parts.", "pondering"))


class GroupTest(Base):
    def test_groups_bulk_and_merged_timeline(self):
        _, r = self.c.post("/api/samples")
        a, b, c, d = r["ids"]
        # create a group with two chats
        s, g = self.c.post("/api/groups", {"name": "  Design work  ", "chat_ids": [a, c]})
        self.assertEqual(s, 200, g)
        gid = g["group"]["id"]
        self.assertEqual((g["group"]["name"], g["group"]["chat_count"]), ("Design work", 2))
        _, st = self.c.get("/api/state")
        self.assertEqual([x["id"] for x in st["groups"]], [gid])
        self.assertEqual({x["id"]: x["group_id"] for x in st["chats"]}[a], gid)
        # merged timeline: every event of both chats, in time order, tagged with its chat
        _, v = self.c.get(f"/api/groups/{gid}")
        self.assertEqual({x["id"] for x in v["chats"]}, {a, c})
        self.assertEqual(len(v["events"]), 8)
        times = [e["at"] for e in v["events"]]
        self.assertEqual(times, sorted(times))
        self.assertEqual({e["chat_id"] for e in v["events"]}, {a, c})
        # move one chat in, one out, rename
        self.c.req("PATCH", f"/api/chats/{d}", {"group_id": gid})
        self.c.req("PATCH", f"/api/chats/{a}", {"group_id": None})
        s, r = self.c.req("PATCH", f"/api/groups/{gid}", {"name": "Layout"})
        self.assertEqual(r["group"]["name"], "Layout")
        _, v = self.c.get(f"/api/groups/{gid}")
        self.assertEqual({x["id"] for x in v["chats"]}, {c, d})
        s, _ = self.c.req("PATCH", f"/api/chats/{a}", {"group_id": "ffffffffffffffff"})
        self.assertEqual(s, 400)
        # bulk: group into a new group, ungroup, delete
        s, r = self.c.post("/api/chats/bulk", {"ids": [a, b], "action": "group", "new_group": "Phones"})
        self.assertEqual((s, r["count"], r["group"]["name"]), (200, 2, "Phones"))
        g2 = r["group"]["id"]
        s, r = self.c.post("/api/chats/bulk", {"ids": [b], "action": "ungroup"})
        self.assertIsNone(self.app.store.chat(b)["group_id"])
        s, r = self.c.post("/api/chats/bulk", {"ids": [a, b], "action": "explode"})
        self.assertEqual(s, 400)
        # link-all makes every pair in the group share context
        s, r = self.c.post(f"/api/groups/{gid}/link-all")
        self.assertEqual(r["linked"], 1)
        self.assertEqual(self.app.store.link(c, d)["status"], "linked")
        # export → wipe → import keeps the groups
        _, exported = self.c.get("/api/export")
        self.assertEqual({x["name"] for x in exported["groups"]}, {"Layout", "Phones"})
        s, r = self.c.post("/api/chats/bulk", {"ids": [a, b, c, d], "action": "delete"})
        self.assertEqual(r["count"], 4)
        self.assertEqual(self.app.store.chats(), [])
        # deleting a group keeps its chats (none left here) and removes the group
        self.c.req("DELETE", f"/api/groups/{g2}")
        self.c.req("DELETE", f"/api/groups/{gid}")
        self.assertEqual(self.app.store.groups(), [])
        self.c.post("/api/import", exported)
        self.assertEqual({g["name"] for g in self.app.store.groups()}, {"Layout", "Phones"})
        self.assertEqual(self.app.store.chat(c)["group_id"], gid)
        self.assertEqual(self.app.store.chat(a)["group_id"], g2)

    def test_deleting_a_group_keeps_its_chats(self):
        _, r = self.c.post("/api/samples")
        _, g = self.c.post("/api/groups", {"name": "Temp", "chat_ids": r["ids"][:2]})
        self.c.req("DELETE", f"/api/groups/{g['group']['id']}")
        self.assertEqual(len(self.app.store.chats()), 4)
        self.assertTrue(all(c["group_id"] is None for c in self.app.store.chats()))


class UnitTest(unittest.TestCase):
    def test_think_splitter(self):
        cases = [(["<think>plan", " it</th", "ink>Answer ", "here"], "plan it", "Answer here"),
                 (["Hi <", "thou", "ght>x</thought>", " done"], "x", "Hi  done"),
                 (["plain <b>bold</b>"], "", "plain <b>bold</b>"),
                 (["x <", "y"], "", "x <y")]
        for pieces, thinking, text in cases:
            t = providers.ThinkSplitter()
            out = [o for piece in pieces for o in t.feed(piece)] + t.flush()
            self.assertEqual("".join(v for k, v in out if k == "thinking"), thinking)
            self.assertEqual("".join(v for k, v in out if k == "text"), text)

    def test_parse_json(self):
        self.assertEqual(providers.parse_json('Sure!\n```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(providers.parse_json('noise {"a": "}"} tail'), {"a": "}"})
        with self.assertRaises(ValueError):
            providers.parse_json("no json here")

    def test_parse_json_with_latex_the_model_did_not_escape(self):
        got = providers.parse_json(r'{"a": "$\alpha + \frac{1}{2} \times \{x\}$", "b": "one\ntwo \"q\" \u00e9 C:\\new"}')
        self.assertEqual(got, {"a": r"$\alpha + \frac{1}{2} \times \{x\}$", "b": 'one\ntwo "q" é C:\\new'})
        self.assertEqual(providers.parse_json(r'{"a": "if $x \neq \nu$", "b": "x = 1\neq = 2"}'),
                         {"a": r"if $x \neq \nu$", "b": "x = 1\neq = 2"})
        # Replies that were right already stay as they are.
        fine = {"a": r"$\alpha \frac{1}{2} \neq \nu$", "b": "line\nnext\ttab", "c": "```python\nprint('{')\n```"}
        self.assertEqual(providers.parse_json(json.dumps(fine)), fine)
        self.assertEqual(providers.parse_json("Here:\n```json\n" + json.dumps(dict(a=1, b="x")) + "\n```"), dict(a=1, b="x"))

    def test_parse_json_never_takes_a_piece_for_the_whole(self):
        cut = '{"problems": [{"kind": "a", "question": "ok"}, {"kind": "b", "ques'
        with self.assertRaises(ValueError):
            providers.parse_json(cut, ("problems", "cards"))
        wrapped = '{"result": {"problems": [], "cards": []}}'
        self.assertEqual(providers.parse_json(wrapped, ("problems", "cards")), dict(problems=[], cards=[]))

    def test_an_unreadable_reply_is_asked_for_again(self):
        schema = dict(type="object", properties=dict(problems={}))
        replies = iter(['{"problems": [{"kind": "a"}, {"kind"', '{"problems": [1]}'])
        call = lambda *a: next(replies)
        with patch.dict(providers._IMPL, openai=(None, call, None)):
            got = providers.complete_json(dict(kind="openai", model="m", base_url="http://127.0.0.1:9/v1"), "s", "p", schema)
        self.assertEqual(got, dict(problems=[1]))

    def test_validate_drops_bad_sources(self):
        msgs = [{"id": "x1", "created_at": 1, "seq": 1}, {"id": "x2", "created_at": 2, "seq": 2}]
        raw = {"title": "“A title.”", "summary": "S", "topics": [{"label": "Model Access", "sources": ["m1", "m9"]}],
               "events": [{"title": "Later", "detail": "d", "source": "m2", "topic": "Model Access"},
                          {"title": "Bogus", "detail": "d", "source": "m7", "topic": "x"},
                          {"title": "First", "detail": "d", "source": "1", "topic": "model access"}],
               "decisions": [{"label": "Use notes", "source": "note", "topic": "Notes"}]}
        out = analysis.validate(raw, {"m1": "x1", "m2": "x2"}, msgs)
        self.assertEqual(out["title"], "A title")
        self.assertEqual([e["title"] for e in out["events"]], ["First", "Later"])
        topics = [f for f in out["facts"] if f["kind"] == "topic"]
        self.assertEqual([f["message_id"] for f in topics], ["x1"])
        dec = [f for f in out["facts"] if f["kind"] == "decision"][0]
        self.assertTrue(dec["from_note"])

    def test_restart_marks_unfinished_replies(self):
        d = tempfile.mkdtemp()
        try:
            s = Store(os.path.join(d, "x.db"))
            c = s.create_chat("t")
            m = s.add_message(c["id"], "assistant", "half", status="streaming")
            s.db.close()
            s2 = Store(os.path.join(d, "x.db"))
            self.assertEqual(s2.message(m["id"])["status"], "stopped")
            s2.db.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_claude_turns_alternate(self):
        out = providers._claude_messages([{"role": "assistant", "content": "a"}, {"role": "user", "content": "b"},
                                          {"role": "user", "content": "c"}])
        self.assertEqual(out, [{"role": "user", "content": "b\n\nc"}])


class AttachmentTest(Base):
    def test_long_files_become_documents_and_short_ones_are_pasted(self):
        cid = self.chat(self.route()["id"])
        book = "\n\n".join(f"[p. {n}]\n" + "Words on this page. " * 200 for n in range(1, 101))
        s, events = self.c.sse(f"/api/chats/{cid}/send", {"content": "", "files": [
            {"name": "todo.txt", "detail": "9 chars", "text": "buy bread"},
            {"name": "Book.pdf", "detail": "100 pages", "text": book}]})
        self.assertEqual(s, 200, events)
        user = events[0][1]["message"]["content"]
        self.assertIn("[todo.txt · 9 chars]\nbuy bread", user)
        self.assertIn("[Book.pdf · 100 pages · document 1, too long to paste: read it with the doc tool]", user)
        self.assertLess(len(user), 2000)
        self.assertEqual(events[-1][1]["message"]["status"], "ok")
        docs = self.app.store.docs(cid)
        self.assertEqual([(d["number"], d["name"], d["pages"], d["chars"]) for d in docs],
                         [(1, "Book.pdf", 100, len(book))])
        # Deleting the message deletes its documents.
        self.app.store.delete_message(events[0][1]["message"]["id"])
        self.assertEqual(self.app.store.docs(cid), [])

    def test_bad_attachments_are_refused_with_the_reason(self):
        cid = self.chat(self.route()["id"])
        s, r = self.c.post(f"/api/chats/{cid}/send", {"content": "x", "files": [{"name": "a", "text": ""}] * 13})
        self.assertEqual((s, r["error"]), (400, "Attach up to 12 files per message."))

    def test_extracting_documents(self):
        import base64, io, zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("word/document.xml", '<w:document xmlns:w="urn:w"><w:body><w:p><w:r><w:t>Hello docx</w:t>'
                                            '</w:r></w:p></w:body></w:document>')
        s, r = self.c.post("/api/extract", {"name": "a.docx", "data": base64.b64encode(buf.getvalue()).decode()})
        self.assertEqual((s, r["text"].strip()), (200, "Hello docx"))
        s, r = self.c.post("/api/extract", {"name": "scan.pdf", "data": base64.b64encode(b"<html>nope").decode()})
        self.assertEqual(s, 400)
        self.assertIn("isn't a real PDF", r["error"])
        s, r = self.c.post("/api/extract", {"name": "broken.pdf", "data": base64.b64encode(b"%PDF-1.4 garbage").decode()})
        self.assertEqual(s, 400)
        self.assertTrue(r["error"].startswith("Couldn't read broken.pdf: "), r["error"])


class ReplayTest(Base):
    def setUp(self):
        super().setUp()
        self.store = self.app.store
        self.store.set_setting("auto_summary", False)
        self.profile = self.route()
        self.cid = self.chat(self.profile["id"])
        self.base = f"/api/chats/{self.cid}"

    def seed(self):
        self.store.update_chat(self.cid, title="Test topic", stay_local=1, model="chosen-model")
        self.store.save_note(self.cid, "Original note", None)
        user = self.store.add_message(self.cid, "user", "First prompt")
        self.store._exec("INSERT INTO media VALUES(?,?)", (user["id"], json.dumps(["/9j/abcd"])))
        self.store.add_message(self.cid, "assistant", "Old reply", thinking="private reasoning")
        second = self.store.add_message(self.cid, "user", "Second prompt")
        self.store.add_doc(self.cid, second["id"], "notes.txt", "late evidence")
        self.store._exec("UPDATE docs SET number=4 WHERE message_id=?", (second["id"],))
        self.store.add_message(self.cid, "assistant", "Old second reply")

    def test_scoped_export_restores_media(self):
        self.seed()
        self.store.add_message(self.chat(), "user", "unrelated material")
        status, backup = self.c.get(self.base + "/export")
        self.assertEqual(status, 200)
        self.assertNotIn("unrelated material", json.dumps(backup))
        self.assertNotIn("test-key", json.dumps(backup))
        self.assertEqual(len(backup["chats"]), 1)
        self.assertEqual(backup["chats"][0]["messages"][0]["images"], ["/9j/abcd"])
        self.assertEqual(self.c.post("/api/import", backup)[1]["skipped"], 1)
        self.c.req("DELETE", self.base)
        self.assertEqual(self.c.post("/api/import", backup)[1]["added"], 1)
        self.assertEqual(self.store.doc(self.cid, 4)["body"], "late evidence")
        self.assertEqual(self.c.get(self.base + "/export")[1]["chats"][0]["messages"][0]["images"], ["/9j/abcd"])
        self.assertEqual(self.store.note(self.cid)["body"], "Original note")

    def test_entire_chat_with_fresh_history(self):
        self.seed()
        before = self.store.messages(self.cid)
        status, data = self.c.post(self.base + "/regenerate")
        self.assertEqual(status, 200, data)
        cid = data["chat"]["id"]
        self.assertNotEqual(cid, self.cid)
        self.assertEqual(data["total"], 2)
        wait_for(lambda: cid not in self.app.generations)
        after = self.store.messages(cid)
        self.assertEqual([m["role"] for m in after], ["user","assistant"]*2)
        self.assertEqual([m["status"] for m in after], ["ok"]*4, after)
        self.assertEqual(after[1]["model"], "chosen-model")
        self.assertIn("History: 1 messages", after[1]["content"])
        self.assertIn("History: 3 messages", after[3]["content"])
        self.assertIn("Original note", after[1]["content"])
        self.assertEqual(self.store.doc(cid, 4)["message_id"], after[2]["id"])
        self.assertTrue(self.store.chat(cid)["stay_local"])
        self.assertEqual(self.store.messages(self.cid), before)
        self.assertIn("Regenerated all 2", after[3]["context_note"])
        history = fake_provider.received[-1]["body"]["messages"]
        self.assertIn(after[1]["content"], str(history))
        self.assertNotIn("Old reply", str(history))
        self.assertIn("/9j/abcd", str(fake_provider.received[-2]["body"]))
        self.assertNotIn("notes.txt (13 characters)", str(fake_provider.received[-2]["body"]))

    def test_selected_export_has_only_internal_links(self):
        second, third = self.chat(), self.chat()
        self.store.set_link(self.cid, second, "linked")
        self.store.set_link(self.cid, third, "linked")
        status, data = self.c.post("/api/chats/bulk", {"ids":[second,self.cid,second], "action":"export"})
        self.assertEqual(status, 200, data)
        self.assertEqual([item["chat"]["id"] for item in data["chats"]], [second,self.cid])
        self.assertEqual(len(data["links"]), 1)
        self.assertNotIn(third, json.dumps(data))

    def test_replay_stop_and_busy(self):
        self.assertEqual(self.c.post(self.base + "/regenerate")[0], 400)
        self.store.add_message(self.cid, "user", "slow")
        self.store.add_message(self.cid, "assistant", "Original")
        self.store.add_message(self.cid, "user", "Next")
        status, response = self.c.post(self.base + "/regenerate", {"model":"wrong"})
        self.assertEqual(status, 409, response)
        self.assertEqual(len(self.store.chats()), 1)
        status, response = self.c.post(self.base + "/regenerate")
        self.assertEqual(status, 200, response)
        cid = response["chat"]["id"]
        base = f"/api/chats/{cid}"
        self.assertEqual(self.c.get(base)[1]["replay"], {"current":1,"total":2})
        self.assertEqual(self.c.post(base + "/regenerate")[0], 409)
        self.assertEqual(self.c.post(base + "/send", {"content":"Interrupted"})[0], 409)
        self.c.post(base + "/stop")
        wait_for(lambda: cid not in self.app.generations)
        msgs = self.store.messages(cid)
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[-1]["status"], "stopped")
        self.assertEqual(len(self.store.messages(self.cid)), 3)



class RenameTest(unittest.TestCase):
    def test_an_install_from_before_the_rename_keeps_its_database(self):
        from core.store import Store
        folder = tempfile.mkdtemp(prefix="automata-test-")
        try:
            old = Store(os.path.join(folder, "engram.db"))
            old.create_chat("Kept from Engram")
            old.db.close()
            app = App(folder, 0)
            try:
                self.assertTrue(app.store.path.endswith("engram.db"))
                self.assertEqual([c["title"] for c in app.store.chats()], ["Kept from Engram"])
            finally:
                app.store.db.close()
            fresh = tempfile.mkdtemp(prefix="automata-test-")
            app = App(fresh, 0)
            self.assertTrue(app.store.path.endswith("automata.db"))
            app.store.db.close()
            shutil.rmtree(fresh, ignore_errors=True)
        finally:
            shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
