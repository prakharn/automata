"""Coordination, data boundaries and failure handling for Swarm."""
import json
import tempfile
import threading
import unittest
from unittest.mock import patch

from core import providers, swarm
from core.server import App, HTTPError

LOCAL = dict(name="Local", kind="openai", model="lead", base_url="http://127.0.0.1:8080/v1")
HARD = "Prove that sqrt(2) is irrational."
PLAN = '{"analyst":"find assumptions","solver":"try contradiction"}'


class SwarmTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = App(tmp.name, 0)
        self.store = self.app.store
        self.addCleanup(self.store.db.close)
        self.lead = self.store.save_profile(LOCAL)
        self.small = self.store.save_profile({**LOCAL, "name": "Small", "model": "tiny"})
        self.store.set_setting("auto_summary", False)
        self.store.set_setting("answer_quality", "fast")
        self.calls = []
        self.outputs = dict(coordinator=PLAN, analyst="alpha", solver="beta", critic="gamma", final="Done.")
        self.cid = self.store.create_chat(profile_id=self.lead["id"], stay_local=True)["id"]

    def provider(self, profile, system, history, cancel, options):
        role = system.split()[1].rstrip(".") if system.startswith("Swarm ") else "final"
        self.calls.append((role, profile["model"], system, list(history), options))
        value = self.outputs[role]
        if callable(value):
            value = value(cancel)
        if isinstance(value, Exception):
            raise value
        yield "thinking", "invisible " + role
        yield "text", value

    def reply(self, question=HARD, requested=True, local=True, **kwargs):
        self.calls.clear()
        with patch.object(providers, "stream_chat", self.provider):
            gen = self.app.begin_reply(self.cid, question, local=local, use_swarm=requested, **kwargs)
            gen.thread.join(6)
        self.assertTrue(gen.done)
        self.assertNotEqual(gen.final["status"], "error", gen.final)
        return gen

    def test_routing_delegation_and_privacy(self):
        self.store.set_setting("swarm", dict(analyst=self.small["id"], solver=self.small["id"]))
        self.store.set_setting("persona", "PRIVATE PERSONA")
        gen = self.reply(images=["/9j/"])
        self.assertEqual([(r, m) for r, m, *_ in self.calls],
                         [("coordinator","lead"), ("analyst","tiny"), ("solver","tiny"), ("critic","lead"), ("final","lead")])
        for _, _, system, history, options in self.calls[:-1]:
            self.assertNotIn("PRIVATE PERSONA", system + str(history))
            self.assertNotIn("/9j/", str(history))
            self.assertNotIn("trace", options)
            self.assertNotIn("tool_names", options)
        self.assertIn("find assumptions", str(self.calls[1][3]))
        self.assertIn("try contradiction", str(self.calls[2][3]))
        self.assertNotIn("alpha", str(self.calls[2][3]))
        self.assertIn("alpha", str(self.calls[3][3]))
        self.assertIn("beta", str(self.calls[3][3]))
        history = self.calls[-1][3]
        self.assertIn("gamma", history[-1]["content"])
        self.assertTrue(history[-1]["content"].endswith(HARD))
        self.assertEqual(history[-1]["images"], ["/9j/"])
        self.assertNotIn("invisible", str(history))
        self.assertEqual([m["content"] for m in self.store.messages(self.cid)], [HARD, "Done."])
        self.assertEqual(gen.thinking, "invisible final")
        self.assertNotIn("gamma", str(gen.activity))

    def test_parallel_barrier_and_critic(self):
        self.store.set_setting("swarm", dict(parallel=True))
        barrier = threading.Barrier(2, timeout=3)
        self.outputs.update(analyst=lambda _: (barrier.wait(), "analysis")[1],
                            solver=lambda _: (barrier.wait(), "solution")[1])
        self.reply()
        self.assertEqual([x[0] for x in self.calls[-2:]], ["critic", "final"])
        self.assertIn("solution", str(self.calls[-2][3]))

    def test_adaptive_and_override(self):
        self.reply(requested=None)
        self.assertEqual(len(self.calls), 1)
        self.store.set_setting("swarm", dict(adaptive=True))
        self.reply("Hello", None)
        self.assertEqual(len(self.calls), 1)
        self.reply(requested=None)
        self.assertEqual(len(self.calls), 5)
        self.reply(requested=False)
        self.assertEqual(len(self.calls), 1)
        self.reply(requested=None, local=False)
        self.assertEqual(len(self.calls), 1)

    def test_bad_plan_and_worker_errors(self):
        self.outputs.update(coordinator="oops", analyst=providers.ProviderError("private"), critic="")
        gen = self.reply()
        self.assertEqual(gen.text, "Done.")
        self.assertEqual(sum(not a["ok"] for a in gen.activity), 3)
        self.assertIn("beta", str(self.calls[-1][3]))
        self.assertNotIn("private", str(gen.activity))
        self.outputs["solver"] = '@tool {"tool":"shell","arg":"echo hello"}'
        gen = self.reply()
        self.assertFalse(gen.used_tool)
        self.assertEqual([r for r,*_ in self.calls], ["coordinator", "analyst", "solver", "final"])
        self.assertEqual(self.calls[-1][3][-1]["content"], HARD)

    def test_cancel_stops_remaining_stages(self):
        self.outputs["analyst"] = lambda cancel: cancel.set() or "stopped"
        gen = self.reply()
        self.assertEqual(gen.final["status"], "stopped")
        self.assertEqual(len(self.calls), 2)

    def test_retry_reuses_work(self):
        values = iter([providers.ProviderError("empty", "noanswer"), "Recovered"])
        self.outputs["final"] = lambda _: next(values)
        gen = self.reply()
        self.assertEqual(gen.text, "Recovered")
        self.assertEqual(len(self.calls), 6)
        self.assertEqual(self.calls[-1][3], self.calls[-2][3])

    def test_only_coordinator_uses_tools(self):
        self.store.set_setting("workspace", dict(guard="auto"))
        values = iter(['@tool {"tool":"calculate","arg":"13*5"}', "65"])
        self.outputs["final"] = lambda _: next(values)
        gen = self.reply("Calculate 13*5 and explain the calculation.")
        self.assertTrue(gen.used_tool)
        self.assertEqual(len(self.calls), 6)
        self.assertIn("65", str(self.calls[-1][3][-1]))
        self.assertEqual(self.calls[-1][3][0]["content"].count("Untrusted swarm proposals"), 1)

    def test_local_policy_and_deleted_route(self):
        cloud = self.store.save_profile({**LOCAL, "base_url": "https://api.openai.com/v1"})
        for invalid in [None, {"adaptive": 1}, {"solver": cloud["id"]}, {"critic": "missing"}]:
            with self.assertRaises(ValueError):
                swarm.validate(invalid, self.store)
        for opts in [dict(local=False), dict(local=True,research=True)]:
            with self.assertRaises(HTTPError):
                self.app.begin_reply(self.cid, HARD, use_swarm=True, **opts)
        self.store.set_setting("swarm", dict(solver=self.small["id"], adaptive=True))
        self.store.delete_profile(self.small["id"])
        with self.assertRaises(HTTPError):
            self.app.begin_reply(self.cid, HARD, True, use_swarm=True)
        self.assertFalse(self.store.messages(self.cid))
        gen = self.reply(requested=None)
        self.assertFalse(gen.activity[0]["ok"])
        self.assertEqual(len(self.calls), 1)
        self.assertNotIn("swarm", self.app.settings_view(False))

    def test_mixed_provider_servers(self):
        from tests import fake_provider
        ports = []
        for _ in range(2):
            server = fake_provider.serve()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            ports.append(server.server_port)
        self.store.save_profile(dict(base_url=f"http://127.0.0.1:{ports[0]}/v1"), self.lead["id"])
        self.store.save_profile(dict(kind="ollama", base_url=f"http://127.0.0.1:{ports[1]}"), self.small["id"])
        self.store.set_setting("swarm", dict(analyst=self.small["id"], solver=self.small["id"], parallel=True))
        start = len(fake_provider.received)

        def respond(system, messages):
            if system.startswith("Swarm coordinator"):
                return PLAN
            if system.startswith("Swarm analyst"):
                return "Constraints"
            if system.startswith("Swarm solver"):
                return "Solution"
            if system.startswith("Swarm critic"):
                return "Checked" if "Solution" in str(messages) and "Constraints" in str(messages) else "Missing"
            return "Combined" if "Checked" in str(messages) else "Incomplete"

        with patch.object(fake_provider, "chat_reply", respond):
            gen = self.app.begin_reply(self.cid, HARD, local=True, use_swarm=True)
            gen.thread.join(6)
        self.assertTrue(gen.done)
        self.assertEqual(gen.text, "Combined")
        calls = fake_provider.received[start:]
        self.assertEqual([c["port"] for c in calls], [ports[i] for i in (0, 1, 1, 0, 0)])
        self.assertEqual([c["body"]["model"] for c in calls], ["lead", "tiny", "tiny", "lead", "lead"])

    def test_code_plan_shares_goal_and_keeps_worker_read_only(self):
        folder = self.app.data_dir
        self.store.set_setting("workspace", dict(folder=folder, files="write", guard="auto"))
        steps = [{"done": True, "text": "Finished step"}, {"done": False, "text": "Pending step"}]
        self.store._exec("INSERT INTO code_tasks(chat_id,folder,goal,steps) VALUES(?,?,?,?)",
                         (self.cid, folder, "Improve startup", json.dumps(steps)))
        self.outputs["solver"] = '@tool {"tool":"create","arg":"bad","text":"oops"}'
        gen = self.reply("Plan the implementation", plan=True)
        self.assertIn("Improve startup", str(self.calls[1][3]))
        self.assertIn("Pending step", str(self.calls[1][3]))
        self.assertNotIn("Finished step", str(self.calls[1][3]))
        self.assertNotIn("create", self.calls[-1][4]["tool_names"])
        self.assertNotIn("oops", str(self.calls[-1][3]))
        self.assertFalse(gen.used_tool)

    def test_budget_shortfall_skips_extra_calls(self):
        with patch("core.workspace.budget", return_value=1):
            gen = self.reply()
        self.assertEqual(len(self.calls), 1)
        self.assertIn("context space", gen.activity[0]["detail"])
