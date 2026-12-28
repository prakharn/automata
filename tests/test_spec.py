"""Acceptance tests for the engineering review (Automata-spec.md): T01, T04–T13, T15–T17, T19.

T02, T03, T14 and T18 exercise the phone client and are checked in the browser.
Run: .venv\\Scripts\\python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import unittest
import urllib.parse
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import fake_provider  # noqa: E402
from core import analysis, providers  # noqa: E402
from core.server import App  # noqa: E402
from core.store import Store  # noqa: E402
from test_automata import Base, Client, wait_for  # noqa: E402

providers.RETRY_WAITS = (0.01, 0.01, 0.01, 0.01)


def cloud_patch(cloud_port):
    """Treat requests to the second fake server as going to a cloud provider."""
    real = providers.destination

    def destination(profile):
        if urllib.parse.urlparse(providers.base_url(profile)).port == cloud_port:
            return "cloud"
        return real(profile)
    return mock.patch.object(providers, "destination", destination)


class PolicyBase(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cloud_srv = fake_provider.serve()
        cls.cport = cls.cloud_srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.cloud_srv.shutdown()
        super().tearDownClass()

    def setUp(self):
        super().setUp()
        self.patch = cloud_patch(self.cport)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        super().tearDown()

    def cloud_route(self, **kw):
        body = {"name": "Cloud stand-in", "kind": "openai", "base_url": f"http://127.0.0.1:{self.cport}/v1",
                "model": "fake-gpt", "api_key": "test-key"}
        body.update(kw)
        s, r = self.c.post("/api/profiles", body)
        self.assertEqual(s, 200, r)
        self.assertFalse(r["profile"]["trusted"])
        return r["profile"]

    def cloud_requests(self, since=0):
        return [r for r in fake_provider.received[since:] if r.get("port") == self.cport]

    def mark(self):
        return len(fake_provider.received)


class T01PolicySurvives(PolicyBase):
    def test_protection_round_trips_and_unknown_destinations_get_nothing(self):
        local = self.route()  # 127.0.0.1: trusted local
        cid = self.chat(local["id"])
        self.assertEqual(self.app.store.chat(cid)["stay_local"], 0)  # not protected by default
        self.c.req("PUT", "/api/settings", {"protect_local_chats": True})
        self.assertEqual(self.app.store.chat(self.chat(local["id"]))["stay_local"], 1)  # protected when turned on
        self.c.req("PATCH", f"/api/chats/{cid}", {"stay_local": True})
        self.say(cid, "PRIVATE_MARKER plans")
        # restart
        self.app.shutdown()
        self.app.store.db.close()
        self.app = App(self.dir, 0)
        self.app.start()
        self.c = Client(self.app.port)
        self.assertEqual(self.app.store.chat(cid)["stay_local"], 1)
        # export → delete → import
        _, exported = self.c.get("/api/export")
        self.assertEqual(next(c for c in exported["chats"] if c["chat"]["id"] == cid)["chat"]["stay_local"], 1)
        self.c.req("DELETE", f"/api/chats/{cid}")
        self.c.post("/api/import", exported)
        self.assertEqual(self.app.store.chat(cid)["stay_local"], 1)
        # the phone's snapshot carries it
        _, snap = self.c.get("/api/snapshot")
        self.assertEqual(snap["views"][cid]["chat"]["stay_local"], 1)
        self.assertEqual(next(c for c in snap["state"]["chats"] if c["id"] == cid)["stay_local"], 1)
        # a destination whose location is unknown receives nothing
        before = self.mark()
        s, r = self.c.post("/api/profiles", {"name": "Somewhere", "kind": "openai", "model": "fake-gpt",
                                             "base_url": "http://automata-test-box.example:9911/v1"})
        unknown = r["profile"]
        self.assertEqual((unknown["destination"], unknown["trusted"]), ("unknown", False))
        self.c.req("PATCH", f"/api/chats/{cid}", {"profile_id": unknown["id"]})
        s, r = self.c.post(f"/api/chats/{cid}/send", {"content": "hello"})
        self.assertEqual((s, r["kind"]), (400, "policy"))
        # summaries can't go there either
        self.c.post(f"/api/chats/{cid}/analyze")
        wait_for(lambda: self.app.store.chat(cid)["analysis_state"] == "waiting")
        self.assertEqual(fake_provider.received[before:], [])
        # an unknown host the user explicitly trusts is allowed
        s, r = self.c.req("PATCH", f"/api/profiles/{unknown['id']}", {"trusted_local": True})
        self.assertTrue(r["profile"]["trusted"])
        # a known cloud host can never be trusted
        s, r = self.c.post("/api/profiles", {"name": "OpenAI", "kind": "openai", "model": "x",
                                             "base_url": "https://api.openai.com/v1", "trusted_local": True})
        self.assertFalse(r["profile"]["trusted"])


class T04T05SummaryRouting(PolicyBase):
    def test_t04_protected_chat_summaries_never_reach_the_cloud(self):
        local, cloud = self.route(), self.cloud_route()
        self.c.req("PUT", "/api/settings", {"summary_profile": cloud["id"]})
        cid = self.chat(local["id"])
        self.c.req("PATCH", f"/api/chats/{cid}", {"stay_local": True})
        self.c.req("PUT", f"/api/chats/{cid}/note", {"body": "NOTE_SECRET_7781", "version": 0})
        before = self.mark()
        self.say(cid, "TRANSCRIPT_SECRET_4410 garden")
        self.analyzed(cid)  # automatic refresh
        self.c.post(f"/api/chats/{cid}/analyze")  # manual refresh
        self.analyzed(cid)
        self.assertEqual(self.cloud_requests(before), [])
        local_bodies = json.dumps([r["body"] for r in fake_provider.received[before:]])
        self.assertIn("TRANSCRIPT_SECRET_4410", local_bodies)
        # with no trusted route at all, the summary waits instead of going anywhere
        self.c.req("PATCH", f"/api/chats/{cid}", {"profile_id": cloud["id"]})
        before = self.mark()
        self.c.post(f"/api/chats/{cid}/analyze")
        wait_for(lambda: self.app.store.chat(cid)["analysis_state"] == "waiting")
        self.assertIn("waits for a trusted local route", self.app.store.chat(cid)["analysis_error"])
        self.assertEqual(self.cloud_requests(before), [])

    def test_t05_policy_is_checked_when_the_job_runs(self):
        local, cloud = self.route(), self.cloud_route()
        cid = self.chat(local["id"])
        self.c.req("PATCH", f"/api/chats/{cid}", {"stay_local": False})
        self.say(cid, "garden soil plan")
        self.analyzed(cid)
        self.c.req("PUT", "/api/settings", {"summary_profile": cloud["id"]})
        # queue a note refresh, then protect the chat before it runs
        before = self.mark()
        self.c.req("PUT", f"/api/chats/{cid}/note", {"body": "NOTE_LATE_MARKER", "version": 0})
        self.app.analyzer.schedule(cid, delay=0.6, quiet=True)
        self.c.req("PATCH", f"/api/chats/{cid}", {"stay_local": True})
        time.sleep(1.2)
        self.analyzed(cid)
        self.assertEqual(self.cloud_requests(before), [])
        # sync new messages while the PC model is unavailable
        self.c.req("PATCH", f"/api/profiles/{local['id']}", {"base_url": "http://127.0.0.1:1"})
        before = self.mark()
        self.c.post("/api/sync", {"messages": [
            {"id": "7777777777777777", "chat_id": cid, "role": "user", "content": "SYNC_MARKER", "created_at": time.time()}]})
        wait_for(lambda: self.app.store.chat(cid)["analysis_state"] == "error", 20)
        self.assertEqual(self.cloud_requests(before), [])
        # once the local model is back, the pending update goes through and clears
        self.c.req("PATCH", f"/api/profiles/{local['id']}", {"base_url": f"http://127.0.0.1:{self.fport}/v1"})
        self.c.post(f"/api/chats/{cid}/analyze")
        v = self.analyzed(cid)
        self.assertIsNone(v["chat"]["analysis_error"])
        self.assertEqual(self.cloud_requests(before), [])


class T06T07LinkedContext(PolicyBase):
    def test_t06_protected_link_material_stays_out_of_cloud_prompts(self):
        local, cloud = self.route(), self.cloud_route()
        p = self.chat(local["id"])
        self.c.req("PATCH", f"/api/chats/{p}", {"stay_local": True, "title": "TITLE_MARK_P"})
        self.say(p, "local planning")
        self.analyzed(p)
        mid = self.app.store.messages(p)[0]["id"]
        self.app.store.replace_analysis(p, summary="SUMMARY_MARK_P", title=None, analyzed_upto=2, facts=[],
                                        events=[{"title": "EVENT_MARK_P", "short": "detail", "message_id": mid}])
        q = self.chat(cloud["id"])
        self.c.req("PATCH", f"/api/chats/{q}", {"stay_local": False})
        self.c.post("/api/links", {"a": p, "b": q, "status": "linked"})
        before = self.mark()
        msg, _ = self.say(q, "what did we decide?")
        cloud_bodies = json.dumps([r["body"] for r in self.cloud_requests(before)])
        self.assertTrue(cloud_bodies)
        for marker in ("TITLE_MARK_P", "SUMMARY_MARK_P", "EVENT_MARK_P", "local planning"):
            self.assertNotIn(marker, cloud_bodies)
        self.assertIn("Left out for privacy", msg["context_note"])
        self.assertIn("TITLE_MARK_P", msg["context_note"])  # shown to the user, not sent
        # both timelines stay navigable locally
        _, vq = self.c.get(f"/api/chats/{q}")
        lane = next(l for l in vq["links"] if l["other"] == p)
        self.assertEqual(lane["status"], "linked")
        self.assertEqual(lane["events"][0]["title"], "EVENT_MARK_P")

    def test_t06_derived_material_is_tracked(self):
        local, cloud = self.route(), self.cloud_route()
        p = self.chat(local["id"])
        self.c.req("PATCH", f"/api/chats/{p}", {"stay_local": True})
        self.say(p, "DERIVED_SECRET garden")
        self.analyzed(p)
        b = self.chat(local["id"])
        self.c.req("PATCH", f"/api/chats/{b}", {"stay_local": False})
        self.c.post("/api/links", {"a": p, "b": b, "status": "linked"})
        tainted, _ = self.say(b, "summarise the linked chat")  # local route: may see P, so it carries P
        self.assertEqual(self.app.store.message(tainted["id"])["derived_from"], p)
        # B now goes to the cloud: the tainted reply and P's context are left out
        self.c.req("PATCH", f"/api/chats/{b}", {"profile_id": cloud["id"]})
        before = self.mark()
        msg, _ = self.say(b, "and next?")
        body = json.dumps([r["body"] for r in self.cloud_requests(before)])
        self.assertNotIn(tainted["content"][:40], body)
        self.assertIn("local-only material left out", msg["context_note"])

    def test_t07_only_accepted_links_add_context(self):
        r = self.route()
        a, b = self.chat(r["id"]), self.chat(r["id"])
        for cid in (a, b):
            self.c.req("PATCH", f"/api/chats/{cid}", {"stay_local": False})
        self.say(a, "phone model access")
        self.say(b, "phone cloud provider access")
        self.analyzed(a), self.analyzed(b)
        title_b = self.app.store.chat(b)["title"]
        self.c.post("/api/groups", {"name": "G", "chat_ids": [a, b]})

        def context_has_b():
            before = self.mark()
            self.say(a, "next")
            body = json.dumps([x["body"] for x in fake_provider.received[before:] if "chat/completions" in x["path"]])
            return f'linked_chat title=\\"{title_b}' in body
        self.assertFalse(context_has_b())  # grouped only
        self.c.get(f"/api/chats/{b}")  # preview
        self.c.post("/api/links", {"a": a, "b": b, "status": "dismissed"})
        self.assertFalse(context_has_b())
        self.c.post("/api/links", {"a": a, "b": b, "status": "suggested"})  # restore
        self.assertFalse(context_has_b())
        self.c.post("/api/links", {"a": a, "b": b, "status": "linked"})
        self.assertTrue(context_has_b())
        self.c.post("/api/links", {"a": a, "b": b, "status": "suggested"})  # unlink
        self.assertFalse(context_has_b())
        self.assertGreater(len(self.app.store.messages(b)), 0)


# ---------------------------------------------------------------- long chats
LINE = re.compile(r"^\[(m\d+)\] (User|Assistant)(?: \(part (\d+) of (\d+)\))?( \(context\))?: (.*)$", re.M | re.S)


class Recorder:
    """A deterministic stand-in model for analysis requests."""

    def __init__(self, fail_marker=None):
        self.prompts, self.fail_marker, self.requests = [], fail_marker, 0

    def lines(self, prompt):
        """(alias, text) for every transcript line in the prompt."""
        body = prompt.split("<transcript>", 1)[-1]
        return [(m.group(1), m.group(2)) for m in re.finditer(
            r"^\[(m\d+)\] [^:\n]*: (.*?)(?=\n\n\[m\d+\] |\n</transcript>)", body, re.M | re.S)]

    def __call__(self, profile, system, prompt, schema):
        self.requests += 1
        self.prompts.append(prompt)
        if self.fail_marker and self.fail_marker in prompt:
            raise providers.ProviderError("the test model failed this part")
        props = schema["properties"]
        out = {}
        if "title" in props:
            out.update(title="Long chat", summary="A long conversation.")
        if "events" in props:
            seen = list(dict.fromkeys(a for a, _ in self.lines(prompt)))
            out["events"] = [{"title": f"Moment {a}", "detail": "d", "source": a, "topic": "Topic"} for a in seen]
            out["topics"] = [{"label": "Topic", "sources": seen[:1]}] if seen else []
            out["decisions"] = [{"label": "Decided the marker", "source": a, "topic": "Topic"}
                                for a, text in self.lines(prompt) if "DECISION_MARKER" in text][:1]
            notepad = prompt.split("<notepad>", 1)[1].split("</notepad>", 1)[0] if "<notepad>" in prompt else ""
            out["decisions"] += [{"label": n, "source": "note", "topic": "Topic"}
                                 for n in re.findall(r"NOTE_DECISION_\w+", notepad)]
        elif "topics" in props:
            out["topics"] = [{"label": "Note Topic", "sources": ["note"]}]
            out["decisions"] = [{"label": n, "source": "note", "topic": "Note Topic"}
                                for n in re.findall(r"NOTE_DECISION_\w+", prompt)]
        return out


LOCAL = {"name": "Local", "kind": "ollama", "base_url": "http://127.0.0.1:11434", "model": "m"}


class LongChatBase(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.cid = self.store.create_chat("Long")["id"]

    def add(self, n, size=1700, marker_at=None, role_cycle=("user", "assistant")):
        ids = []
        for i in range(n):
            text = "x" * size
            if marker_at is not None and i == marker_at:
                text = "DECISION_MARKER " + text
            ids.append(self.store.add_message(self.cid, role_cycle[i % 2], text, created_at=1000 + len(
                self.store.messages(self.cid)))["id"])
        return ids


class T08T09Coverage(LongChatBase):
    def test_t08_every_message_reaches_analysis_before_full_coverage(self):
        ids = self.add(80, marker_at=20)
        rec = Recorder()
        analysis.analyze_chat(self.store, self.cid, LOCAL, call=rec)
        sections = self.store.sections(self.cid)
        sent = set()
        for row in sections.values():
            self.assertEqual(row["status"], "done")
            sent |= set(json.loads(row["msg_ids"]))
        self.assertEqual(sent, set(ids))
        self.assertTrue(any("DECISION_MARKER" in p for p in rec.prompts))
        self.assertGreater(len(sections), 1)
        self.assertEqual(self.store.chat(self.cid)["analyzed_upto"], 80)
        decisions = [f for f in self.store.facts(self.cid) if f["kind"] == "decision"]
        self.assertEqual([d["message_id"] for d in decisions], [ids[20]])
        # nothing was clipped: each 1,700-character message went out whole
        self.assertTrue(all(p.count("x" * 1700) >= 1 for p in rec.prompts if "<transcript>" in p))

    def test_t09_late_decision_in_a_long_reply_and_overlap(self):
        with mock.patch.object(analysis, "SECTION_BUDGET", 5000), mock.patch.object(analysis, "PART_LIMIT", 3000):
            ids = self.add(3, size=1200)
            long_reply = "y" * 2400 + "\n" + "z " * 900 + "DECISION_MARKER here " + "w " * 1500
            self.assertGreater(long_reply.index("DECISION_MARKER"), 1800)
            ids.append(self.store.add_message(self.cid, "assistant", long_reply, created_at=2000)["id"])
            ids.append(self.store.add_message(self.cid, "user", "u" * 1500, created_at=2001)["id"])
            ids.append(self.store.add_message(self.cid, "assistant", "a" * 1500, created_at=2002)["id"])
            rec = Recorder()
            analysis.analyze_chat(self.store, self.cid, LOCAL, call=rec)
        decisions = [f for f in self.store.facts(self.cid) if f["kind"] == "decision"]
        self.assertEqual([d["message_id"] for d in decisions], [ids[3]])  # resolves to the original reply
        self.assertTrue(any("(context)" in p for p in rec.prompts))  # sections overlap
        events = self.store.events(self.cid)
        cited = [e["message_id"] for e in events]
        self.assertEqual(len(cited), len(set(cited)))  # one event per message despite the overlap
        self.assertEqual(set(cited), set(ids))
        self.assertEqual(self.store.chat(self.cid)["analyzed_upto"], len(ids))


class T10T11Merging(LongChatBase):
    def test_t10_early_decision_survives_growth(self):
        ids = self.add(10, marker_at=1)
        rec = Recorder()
        analysis.analyze_chat(self.store, self.cid, LOCAL, call=rec)
        self.add(70)
        analysis.analyze_chat(self.store, self.cid, LOCAL, call=rec)
        analysis.analyze_chat(self.store, self.cid, LOCAL, call=rec)
        decisions = [f for f in self.store.facts(self.cid) if f["kind"] == "decision"]
        self.assertEqual([d["message_id"] for d in decisions], [ids[1]])
        event = [e for e in self.store.events(self.cid) if e["message_id"] == ids[1]]
        self.assertEqual(len(event), 1)  # timeline and graph open the same source, once
        before_events = len(self.store.events(self.cid))
        before_requests = rec.requests
        analysis.analyze_chat(self.store, self.cid, LOCAL, call=rec)
        self.assertEqual(len(self.store.events(self.cid)), before_events)
        self.assertEqual(rec.requests, before_requests)  # nothing changed, nothing re-read

    def test_t11_failed_middle_section_reports_a_gap_and_retry_closes_it(self):
        ids = self.add(60)
        analysis.analyze_chat(self.store, self.cid, LOCAL, call=Recorder())  # a complete view first
        complete_events = {e["message_id"] for e in self.store.events(self.cid)}
        self.assertEqual(complete_events, set(ids))
        sections = sorted(self.store.sections(self.cid).values(), key=lambda r: r["key"])
        middle = json.loads(sorted(sections, key=lambda r: ids.index(json.loads(r["msg_ids"])[0]))[1]["msg_ids"])
        # change the middle section's text and make the model fail on it
        victim = middle[1]
        self.store.delete_message(victim)
        target = middle[2]
        self.store.update_message(target, content="FAIL_ME " + "x" * 1700)
        with self.assertRaises(providers.ProviderError):
            analysis.analyze_chat(self.store, self.cid, LOCAL, call=Recorder(fail_marker="FAIL_ME"))
        chat = self.store.chat(self.cid)
        self.assertEqual(chat["analysis_state"], "error")
        self.assertIn("incomplete", chat["analysis_error"])
        self.assertLess(chat["analyzed_upto"], 59)
        still = {e["message_id"] for e in self.store.events(self.cid)}
        self.assertTrue((complete_events - {victim}) <= still)  # the earlier view is still readable
        rec = Recorder()
        analysis.analyze_chat(self.store, self.cid, LOCAL, call=rec)
        self.assertEqual(self.store.chat(self.cid)["analyzed_upto"], 59)
        self.assertLessEqual(rec.requests, 3)  # only the gap (and the overview), not the whole history
        cited = [e["message_id"] for e in self.store.events(self.cid)]
        self.assertEqual(len(cited), len(set(cited)))
        self.assertNotIn(victim, cited)


class T12T13SourceIntegrity(LongChatBase):
    def test_t12_only_citations_inside_the_section_count(self):
        ids = self.add(4, size=200)

        def call(profile, system, prompt, schema):
            out = {"title": "T", "summary": "S", "topics": [{"label": "Topic", "sources": ["m1", "m40"]}],
                   "decisions": [{"label": "Outside", "source": "m40", "topic": "Topic"},
                                 {"label": "Raw id", "source": ids[2], "topic": "Topic"}],
                   "events": [{"title": "Inside", "detail": "d", "source": "m1", "topic": "Topic"},
                              {"title": "Outside", "detail": "d", "source": "m40", "topic": "Topic"}]}
            return out
        analysis.analyze_chat(self.store, self.cid, LOCAL, call=call)
        self.assertEqual([e["title"] for e in self.store.events(self.cid)], ["Inside"])
        self.assertFalse([f for f in self.store.facts(self.cid) if f["kind"] == "decision"])
        self.assertEqual([f["message_id"] for f in self.store.facts(self.cid)], [ids[0]])

    def test_t13_stale_results_are_discarded(self):
        ids = self.add(4, size=200)
        self.store.save_note(self.cid, "NOTE_DECISION_old", None)

        def racing(profile, system, prompt, schema):
            # the user deletes a message and edits the note while this request is out
            self.store.delete_message(ids[1])
            self.store.save_note(self.cid, "NOTE_DECISION_new", None)
            return Recorder()(profile, system, prompt.replace("NOTE_DECISION_old", "NOTE_DECISION_old"), schema)
        with self.assertRaises(analysis.StaleAnalysis):
            analysis.analyze_chat(self.store, self.cid, LOCAL, call=racing)
        self.assertNotIn(ids[1], [e["message_id"] for e in self.store.events(self.cid)])
        self.assertFalse(self.store.facts(self.cid))  # nothing from the stale reply was stored
        analysis.analyze_chat(self.store, self.cid, LOCAL, call=Recorder())
        labels = {f["label"] for f in self.store.facts(self.cid) if f["from_note"]}
        self.assertIn("NOTE_DECISION_new", labels)
        self.assertNotIn("NOTE_DECISION_old", labels)
        cited = {e["message_id"] for e in self.store.events(self.cid)}
        self.assertEqual(cited, {ids[0], ids[2], ids[3]})


# ---------------------------------------------------------------- note edits & sync
class NoteEditTests(Base):
    def put(self, cid, body, version, edit_id=None):
        return self.c.req("PUT", f"/api/chats/{cid}/note", {"body": body, "version": version,
                                                            **({"edit_id": edit_id} if edit_id else {})})

    def test_t15_replayed_conflicting_edit_applies_once(self):
        cid = self.chat()
        self.put(cid, "start", 0, "aaaaaaaaaaaaaaa1")
        s, pc = self.put(cid, "PC_EDIT", 1, "aaaaaaaaaaaaaaa2")
        self.assertEqual(pc["version"], 2)
        s1, r1 = self.put(cid, "PHONE_EDIT", 1, "bbbbbbbbbbbbbbb1")
        s2, r2 = self.put(cid, "PHONE_EDIT", 1, "bbbbbbbbbbbbbbb1")
        self.assertEqual((s1, s2), (200, 200))
        self.assertEqual((r1["version"], r2["version"]), (3, 3))
        self.assertEqual((r1["conflict"], r2["conflict"]), (True, True))
        self.assertTrue(r2["replay"])
        note = self.app.store.note(cid)
        self.assertEqual(note["version"], 3)
        for text in ("PC_EDIT", "PHONE_EDIT", "Edited on another device"):
            self.assertEqual(note["body"].count(text), 1, text)

    def test_t16_receipts_survive_restart_and_reuse_is_refused(self):
        cid = self.chat()
        s, r = self.put(cid, "COMMITTED", 0, "ccccccccccccccc1")
        self.app.shutdown()
        self.app.store.db.close()
        self.app = App(self.dir, 0)
        self.app.start()
        self.c = Client(self.app.port)
        s, again = self.put(cid, "COMMITTED", 0, "ccccccccccccccc1")
        self.assertEqual((s, again["version"], again["replay"]), (200, r["version"], True))
        s, bad = self.put(cid, "DIFFERENT", 0, "ccccccccccccccc1")
        self.assertEqual((s, bad["kind"]), (409, "edit_reused"))
        self.assertEqual(self.app.store.note(cid)["body"], "COMMITTED")
        self.assertEqual(self.app.store.note(cid)["version"], 1)

    def test_t17_distinct_offline_edits_retried_in_reverse(self):
        cid = self.chat()
        self.put(cid, "base", 0, "ddddddddddddddd0")
        edits = [{"edit_id": "ddddddddddddddd1", "chat_id": cid, "body": "EDIT_ONE", "base_version": 1},
                 {"edit_id": "ddddddddddddddd2", "chat_id": cid, "body": "EDIT_TWO", "base_version": 1}]
        s, r = self.c.post("/api/sync", {"edits": edits})
        self.assertTrue(all(r["results"][f"edit:{e['edit_id']}"]["ok"] for e in edits))
        s, r2 = self.c.post("/api/sync", {"edits": list(reversed(edits))})
        self.assertTrue(all(r2["results"][f"edit:{e['edit_id']}"]["replay"] for e in edits))
        note = self.app.store.note(cid)
        self.assertEqual(note["version"], 3)
        self.assertEqual((note["body"].count("EDIT_ONE"), note["body"].count("EDIT_TWO")), (1, 1))

    def test_chained_offline_edits_are_not_conflicts(self):
        cid = self.chat()
        self.put(cid, "base", 0, "eeeeeeeeeeeeeee0")
        edits = [{"edit_id": "eeeeeeeeeeeeeee1", "chat_id": cid, "body": "base + a", "base_version": 1},
                 {"edit_id": "eeeeeeeeeeeeeee2", "chat_id": cid, "body": "base + a + b", "base_version": 1,
                  "parent": "eeeeeeeeeeeeeee1"}]
        s, r = self.c.post("/api/sync", {"edits": edits})
        self.assertEqual(r["note_conflicts"], [])
        self.assertEqual(self.app.store.note(cid)["body"], "base + a + b")

    def test_t19_orphaned_edit_is_reported_and_the_chat_stays_deleted(self):
        keep, gone = self.chat(), self.chat()
        self.c.req("DELETE", f"/api/chats/{gone}")
        s, r = self.c.post("/api/sync", {
            "chats": [{"id": gone, "title": "zombie"}],
            "edits": [{"edit_id": "fffffffffffffff1", "chat_id": keep, "body": "VALID", "base_version": 0},
                      {"edit_id": "fffffffffffffff2", "chat_id": gone, "body": "ORPHAN", "base_version": 0}],
            "messages": [{"id": "fffffffffffffff3", "chat_id": gone, "role": "user", "content": "lost?"}]})
        res = r["results"]
        self.assertTrue(res["edit:fffffffffffffff1"]["ok"])
        self.assertEqual(res["edit:fffffffffffffff2"]["error"], "chat_deleted")
        self.assertIn("deleted on the PC", res["edit:fffffffffffffff2"]["message"])
        self.assertEqual(res["message:fffffffffffffff3"]["error"], "chat_deleted")
        self.assertEqual(res[f"chat:{gone}"]["error"], "chat_deleted")
        self.assertIsNone(self.app.store.chat(gone))
        self.assertEqual(self.app.store.note(keep)["body"], "VALID")


if __name__ == "__main__":
    unittest.main()
