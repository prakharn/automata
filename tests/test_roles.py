import json
import unittest
from unittest.mock import Mock, patch
from core import roles, learn


class RolesTest(unittest.TestCase):
    def setUp(self):
        self.route = dict(model="student", kind="ollama", base_url="http://localhost:11434")
        self.store = Mock()
        self.store.profile.side_effect = lambda pid: dict(self.route, model=pid)
        self.cfg = {}
        self.store.settings.return_value = {"roles": self.cfg}
        self.calls = []

    def fake(self, route, system, messages, *args):
        self.calls.append((route["model"], system, json.loads(messages[0]["content"])))
        yield "thinking", "private"
        yield "text", "answer " + route["model"]

    def run_mode(self, mode):
        with patch.object(roles.providers, "stream_chat", self.fake):
            return roles.prepare(self.store, mode, self.route, "base", "task")

    def test_solo(self):
        self.cfg.update(workspaceVoice="mentor")
        self.assertIn("first principles", self.run_mode("workspace"))
        self.assertEqual(self.run_mode("lab"), "base")
        self.assertFalse(self.calls)

    def test_teacher(self):
        self.cfg.update(code="lesson", teacher="expert")
        result = self.run_mode("code")
        self.assertEqual(self.calls[1][2]["draft"], "answer student")
        self.assertIn("answer expert", result)
        self.assertIn("Revise", result)
        self.assertNotIn("private", result)

    def test_council(self):
        self.cfg.update(lab="council", first="a", second="b", third="c")
        result = self.run_mode("lab")
        self.assertEqual([x[0] for x in self.calls], list("abc"))
        self.assertEqual(len({x[1] for x in self.calls}), 3)
        for model, _, data in self.calls:
            self.assertEqual(data, dict(task="task"))
            self.assertIn("answer " + model, result)

    def test_learn(self):
        self.cfg.update(learn="lesson")
        with (
            patch.object(roles.providers, "stream_chat", self.fake),
            patch.object(roles.providers, "complete_json") as final,
        ):
            learn.generate(
                dict(self.route, _role_store=self.store), "map", learn.obj(topics={}), "material"
            )
        self.assertIn("Revise", final.call_args.args[1])
        self.assertEqual(len(self.calls), 2)

    def test_invalid_settings(self):
        for data in (
            {"workspace": "bad"},
            {"teacherVoice": "bad"},
            {"teacher": 42},
            {"unexpected": True},
        ):
            with self.assertRaises(ValueError):
                roles.validate(data, self.store)
