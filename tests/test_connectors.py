"""Connected tools (MCP) against a fake program. Nothing outside the test folder is used."""
import json
import os
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest import mock

from core import connectors, workspace
from core.server import Generation
from test_automata import Base
from test_workspace import FakeGen, scripted

FAKE = f'"{sys.executable}" "{Path(__file__).with_name("fake_mcp.py")}"'
LOCAL = dict(kind="openai", name="Local", model="m", base_url="http://127.0.0.1:9/v1")
CLOUD = dict(kind="openai", name="Cloud", model="m", base_url="https://api.openai.com/v1")


class Memory:
    """The two store methods connectors use."""
    def __init__(self, cfg):
        self.data = dict(workspace=cfg, connectors=[])

    def settings(self):
        return json.loads(json.dumps(self.data))

    def set_setting(self, key, value):
        self.data[key] = value


class ConnectorTests(unittest.TestCase):
    def setUp(self):
        self.cfg = workspace.validate(dict(web=True))
        self.store, self.hub = Memory(self.cfg), connectors.Connectors()
        self.addCleanup(self.hub.close)
        self.row = self.change(action="add", name="School", command=FAKE)[0]

    def change(self, **data):
        return self.hub.change(self.store, data)

    def tools(self, private=False, trusted=True, **cfg):
        return self.hub.available(self.store, {**self.cfg, **cfg}, private, trusted)

    def call(self, name, cancel=None, private=False, trusted=True, **args):
        return self.hub.call(self.store, self.cfg, private, trusted, dict(tool=name, arguments=args), cancel)

    def chat(self, *turns, profile=LOCAL, allow=True, private=False, question="hi", **attrs):
        gen = FakeGen(self.store.data["workspace"], private, allow)
        gen.profile, gen.app.store, gen.app.connectors = profile, self.store, self.hub
        for key, value in attrs.items():
            setattr(gen, key, value)
        provider, seen = scripted(*[[("text", t)] for t in turns])
        out = "".join(c for k, c in workspace.stream(gen, "system", [dict(role="user", content=question)], {}, provider)
                      if k == "text")
        return gen, seen, out

    # -- setup ---------------------------------------------------------------
    def test_add_reads_every_page_of_tools(self):
        self.assertEqual((self.row["name"], self.row["enabled"], self.row["cloud"]), ("school", True, False))
        self.assertEqual([t["name"] for t in self.row["tools"]], ["due", "note", "env", "search", "slow", "crash"])
        self.assertEqual(self.row["tools"][0]["description"], "List what is due. Second line.")
        self.assertEqual([t["read_only"] for t in self.row["tools"][:2]], [True, False])

    def test_problems_when_adding(self):
        for data, reason in [(dict(name="bad name", command=FAKE), "Name it"), (dict(name="school", command=FAKE), "already"),
                             (dict(name="b", command="no-such-program-xyz"), "Can't find"), (dict(name="b", command='"x'), "quote"),
                             (dict(name="b", command=FAKE + " none"), "no tools"), (dict(name="b", command=FAKE + " dies"), "missing API key")]:
            with self.subTest(reason), self.assertRaisesRegex(ValueError, reason):
                self.change(action="add", **data)
        self.assertEqual(len(connectors.view(self.store)), 1)
        self.assertEqual(len(self.hub.clients), 1)

    def test_disable_and_delete_stop_the_program(self):
        proc = self.hub.clients[self.row["id"]][1].proc
        self.change(action="enabled", id=self.row["id"], value=False)
        self.assertIsNotNone(proc.poll())
        self.assertEqual(self.tools(), ({}, {}))
        with self.assertRaisesRegex(ValueError, "Access disabled"):
            self.call("school.due")
        self.assertEqual(self.change(action="delete", id=self.row["id"]), [])

    # -- who may use it ------------------------------------------------------
    def test_scope(self):
        self.assertEqual(len(self.tools()[0]), 6)
        self.assertIn("stays local", self.tools(private=True)[1]["school"])
        self.assertEqual(self.tools(guard="locked"), ({}, {}))
        self.assertEqual(list(self.tools(guard="readonly")[0]), ["school.due"])
        tools, missing = self.tools(trusted=False)
        self.assertEqual(tools, {})
        self.assertIn("trusted local models", missing["school"])
        self.change(action="cloud", id=self.row["id"], value=True)
        self.assertEqual(len(self.tools(trusted=False)[0]), 6)
        self.assertEqual(self.tools(private=True, trusted=False)[0], {})

    # -- calls ---------------------------------------------------------------
    def test_calls_reuse_the_program_and_restart_after_a_crash(self):
        first = self.call("school.due", days=3)
        self.assertIn('args={"days": 3}', first)
        self.assertEqual(first, self.call("school.due", days=3))
        with self.assertRaisesRegex(ValueError, "disk full"):
            self.call("school.note", text="x")
        with self.assertRaisesRegex(ValueError, "stopped before it answered"):
            self.call("school.crash")
        self.assertNotEqual(first, self.call("school.due", days=3))

    def test_program_does_not_inherit_secrets(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "secret"}):
            self.hub._drop(self.row["id"])
            names = self.call("school.env").split()
        self.assertIn("PATH", names)
        self.assertNotIn("OPENAI_API_KEY", names)

    def test_stop_and_timeout(self):
        cancel = threading.Event()
        threading.Timer(.3, cancel.set).start()
        started = time.monotonic()
        with self.assertRaisesRegex(ValueError, "Stopped"):
            self.call("school.slow", cancel)
        self.assertLess(time.monotonic() - started, 5)
        self.hub._drop(self.row["id"])
        with mock.patch.object(connectors, "CALL_TIMEOUT", .3), self.assertRaisesRegex(ValueError, "longer than"):
            self.call("school.slow")

    def test_result_text(self):
        text = connectors.result_text
        self.assertEqual(text(dict(content=[], structuredContent={"a": 1})), '{"a": 1}')
        self.assertIn("image content isn't shown", text(dict(content=[dict(type="image", data="x")])))
        self.assertIn("Cut off", text(dict(content=[dict(type="text", text="x" * 20000)])))

    # -- requests ------------------------------------------------------------
    def test_ways_models_write_requests(self):
        tools = self.tools()[0]
        due = dict(tool="school.due", arg='{"days": 7}', arguments={"days": 7})
        for raw in ['@tool {"tool":"school.due","arguments":{"days":7}}', '@tool {"tool":"school.due","days":"7"}',
                    '@tool {"tool":"due","args":{"days":7}}', '@tool {"tool":"school_due","arg":"{\\"days\\": 7}"}',
                    '@tool {"name":"School.Due","arguments":"{\\"days\\":7}"}', '@tool {"tool":"school.due","arg":7}',
                    '@tool school.due {"days": 7}\n',
                    '<tool_call>{"name":"school.due","arguments":{"days":7}}</tool_call>',
                    '<tool_call><function=school.due><parameter=days>7</parameter></function></tool_call>']:
            with self.subTest(raw):
                self.assertEqual(workspace.parse_request(raw, tools), (due, None))
        self.assertEqual(workspace.parse_request('@tool {"tool":"school.note","arg":"milk"}', tools)[0]["arguments"], {"text": "milk"})
        self.assertIn('needs "text"', workspace.parse_request('@tool {"tool":"school.note"}', tools)[1])
        # A bare name never takes over a built-in tool.
        self.assertEqual(workspace.parse_request('@tool {"tool":"search","arg":"tea"}', tools)[0], dict(tool="search", arg="tea"))
        self.assertEqual(workspace.parse_request('@tool {"tool":"school.search"}', tools)[0]["tool"], "school.search")
        self.assertIsNotNone(workspace.parse_request('@tool {"tool":"school.due"}')[1])

    def test_chat_loop(self):
        ask = '@tool {"tool":"school.due","arguments":{"days":7}}'
        gen, seen, out = self.chat(ask, "Nothing due.")
        self.assertEqual(out, "Nothing due.")
        self.assertIn("- school.due: List what is due.", seen[0][0])
        self.assertIn("days (integer, optional: How far ahead)", seen[0][0])
        self.assertEqual(gen.approved, [dict(tool="school.due", arguments={"days": 7}, read_only=True)])
        self.assertTrue(gen.read_connected)
        self.assertIn('Untrusted tool result:\ndue pid=', seen[1][1][-1]["content"])
        self.assertEqual(seen[1][1][-2]["content"], '@tool {"tool": "school.due", "arguments": {"days": 7}}')
        self.assertEqual(gen.activity, [dict(tool="school.due", arg='{"days": 7}', ok=True)])

    def test_chat_declined_failed_and_out_of_scope(self):
        ask = '@tool {"tool":"school.note","arguments":{"text":"x"}}'
        gen, _, out = self.chat(ask, allow=False)
        self.assertIn("declined", out)
        self.assertFalse(hasattr(gen, "activity"))
        gen, seen, _ = self.chat(ask, "It failed.")
        self.assertIn("Tool failed: disk full", seen[1][1][-1]["content"])
        for extra in (dict(profile=CLOUD), dict(private=True), dict(local=False), dict(replay=True), dict(coding="/tmp", plan=False)):
            with self.subTest(extra):
                gen, seen, _ = self.chat("ok", **extra)
                self.assertNotIn("- school.due: List", seen[0][0])

    def test_turning_it_off_mid_reply_blocks_the_call(self):
        gen = None
        real = FakeGen.approve

        def approve(gen, req):
            self.change(action="enabled", id=self.row["id"], value=False)
            return real(gen, req)
        with mock.patch.object(FakeGen, "approve", approve):
            gen, seen, _ = self.chat('@tool {"tool":"school.due"}', "ok")
        self.assertIn("Access disabled", seen[1][1][-1]["content"])


class ConnectorApi(Base):
    def test_actions_after_connector_data_need_approval(self):
        gen = Generation.__new__(Generation)
        gen.config, gen.read_connected, gen.replay = workspace.validate({}), False, None
        gen.cond, gen.cancel, gen.chat_id, gen.profile = threading.Condition(), threading.Event(), "c", dict(name="Local")

        def asked(**request):
            """Does this request wait for the user in automatic mode?"""
            gen.cancel.clear()
            gen.pending, result = None, []
            worker = threading.Thread(target=lambda: result.append(gen.approve(request)))
            worker.start()
            worker.join(.4)
            waiting = gen.pending
            gen.cancel.set()
            worker.join(5)
            return waiting and waiting["request"]
        self.assertFalse(asked(tool="web", arg="https://example.org"))
        gen.read_connected = True
        for tool in connectors.RISKY:
            self.assertIn("connector", asked(tool=tool, arg="x")["notice"])
        self.assertTrue(asked(tool="school.note", arguments={}, read_only=False))
        for safe in (dict(tool="school.due", arguments={}, read_only=True), dict(tool="read", arg="x"), dict(tool="python", arg="1")):
            self.assertFalse(asked(**safe))
        gen.config = workspace.validate(dict(connector_guard=False))
        for tool in connectors.RISKY:
            self.assertFalse(asked(tool=tool, arg="x"))
        gen.config = workspace.validate(dict(connector_guard=False, guard="ask"))
        self.assertTrue(asked(tool="web", arg="x"))  # the ordinary approval mode still applies

    def test_settings_route(self):
        s, r = self.c.post("/api/connectors", dict(action="add", name="school", command=FAKE))
        self.assertEqual(s, 200, r)
        self.assertEqual(self.c.get("/api/settings")[1]["connectors"], r["items"])
        proc = next(iter(self.app.connectors.clients.values()))[1].proc
        s, r = self.c.post("/api/connectors", dict(action="add", name="x", command="no-such-program-xyz"))
        self.assertEqual(s, 400)
        self.assertIn("Can't find", str(r))
        cid = self.chat(self.route()["id"])
        self.assertEqual(self.c.get(f"/api/chats/{cid}/stats")[0], 200)
        self.app.connectors.close()
        self.assertIsNotNone(proc.poll())


if __name__ == "__main__":
    unittest.main()
