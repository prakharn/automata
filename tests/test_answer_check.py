"""Practice answers are compared with a program's result, written without seeing the key."""
import unittest
from unittest.mock import patch

from core import answer_check, learn, learn_chat, providers, workspace
from core.store import Store

LOCAL = dict(kind="openai", base_url="http://127.0.0.1:8080/v1", model="m")


def problem(question="What is 6*7?", answer="42", fmt="blank", choices=()):
    return dict(question=question, answer=answer, format=fmt, choices=list(choices), solution="SECRET WORKING")


def row(question, answer, fmt="blank", choices=()):
    return dict(kind="Sums", difficulty=3, question=question, hint="Add.", solution="Work.", format=fmt,
                choices=list(choices), answer=answer)


def program(expression):
    return f"```python\nprint('ANSWER:', {expression})\n```"


class CompareTests(unittest.TestCase):
    def test_equal_answers_in_different_notation(self):
        for key, result in (("42", "42"), ("x = 3", "3"), ("$\\frac{3}{2}$", "1.5"), ("1,234", "1234"), ("0.33", "1/3"),
                            ("$2x+1$", "1 + 2*x"), ("$\\sqrt{2}$", "2**0.5"), ("$\\{1, 2\\}$", "1, 2"), ("(1, -2)", "[1, -2]"),
                            ("1.5e-3", "0.0015"), ("$e^{-x}$", "exp(-x)"), ("7 N", "7.0"), ("$9.8\\text{ m/s}^2$", "9.8"),
                            ("50%", "50"), ("$x^{2}\\cdot 3$", "3*x**2")):
            self.assertIs(answer_check.compare(key, result), True, (key, result))

    def test_different_numbers(self):
        for key, result in (("42", "41"), ("$\\frac{1}{2}$", "1/3"), ("-3", "3"), ("100", "101"), ("$\\sqrt{2}$", "3")):
            self.assertIs(answer_check.compare(key, result), False, (key, result))

    def test_anything_doubtful_is_left_open(self):
        for key, result in (("5 m/s", "18"), ("1, 3", "3, 1"), ("two pivots", "2"), ("yes", "1"), ("x+1", "x+2"),
                            ("3.14", "3.17"), ("O(n)", "n"), ("", "4"), ("50%", "0.5"), ("1, 2", "1")):
            self.assertIsNone(answer_check.compare(key, result), (key, result))


@unittest.skipUnless(answer_check.sandbox.available(), "needs bubblewrap")
class RunTests(unittest.TestCase):
    def check(self, problems, *replies):
        self.prompts, replies = [], iter(replies)

        def fake(profile, system, messages, cancel=None, options=None):
            self.prompts.append(system + messages[0]["content"])
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            yield "text", reply
        with patch.object(providers, "stream_chat", fake):
            return answer_check.run(LOCAL, problems, lambda _: None)

    def test_a_matching_answer_is_checked_without_showing_the_key(self):
        kept = self.check([problem()], program("6*7"))
        self.assertEqual(kept[0]["check"], "passed")
        self.assertNotIn("42", self.prompts[0])
        self.assertNotIn("SECRET", self.prompts[0])

    def test_two_contradicting_programs_drop_the_problem(self):
        self.assertEqual(self.check([problem(answer="41")], program("6*7"), program("7*6")), [])

    def test_one_contradiction_only_leaves_it_unchecked(self):
        kept = self.check([problem()], program("6*8"), program("6*7"))
        self.assertEqual(kept[0]["check"], "")

    def test_multiple_choice(self):
        pick = "[i for i, v in enumerate([40, 42], 1) if v == 6*7][0]"
        self.assertEqual(self.check([problem(answer="42", fmt="mcq", choices=["40", "42"])], program(pick))[0]["check"], "passed")
        self.assertEqual(self.check([problem(answer="40", fmt="mcq", choices=["40", "42"])], program(pick), program(pick)), [])

    def test_answers_code_did_not_settle_stay_unchecked(self):
        for reply in ("UNCHECKABLE", program("42"), "```python\nx = 6*7\nprint('ANSWER: 42')\n```",
                      "```python\nx = 6*7\na = '42'\nprint('ANSWER:', a)\n```", "```python\nprint(6*7\n```", "```python\nx = 6*7\n```",
                      providers.ProviderError("down")):
            kept = self.check([problem()], reply)
            self.assertEqual([p["check"] for p in kept], [""], reply)

    def test_no_time_left_keeps_everything(self):
        self.assertEqual(answer_check.run(LOCAL, [problem()], lambda _: None, deadline=1)[0]["check"], "")

    def test_it_follows_the_tool_settings(self):
        cfg = workspace.validate({})
        self.assertTrue(answer_check.available(cfg, LOCAL))
        for change in (dict(python=False), dict(verify=False), dict(guard="ask"), dict(guard="locked")):
            self.assertFalse(answer_check.available({**cfg, **change}, LOCAL))
        self.assertFalse(answer_check.available(cfg, dict(kind="anthropic", model="m")))


class PracticeTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.db.close)
        self.course = learn.Courses(self.store).create({"name": "Sums"})
        self.topic = dict(name="Sums", explanation="Adding.", types=["Sums"], sources=[1], problems=[], cards=[])

    def practice(self, check, *answers):
        with patch("core.learn.generate", side_effect=answers) as self.generate:
            learn.practice({}, self.topic, [dict(name="Quiz", kind="PYQ", body="Add.")], 8000, lambda _: None, "", "Quiz",
                           self.course, check)
        return [(p["question"], p["check"]) for p in self.topic["problems"]]

    @staticmethod
    def check(profile, problems, progress, deadline):
        kept = [p for p in problems if "wrong" not in p["question"]]
        for p in kept:
            p["check"] = "passed"
        return kept

    def test_a_dropped_problem_is_replaced_once(self):
        first = dict(problems=[row("good", "1"), row("wrong", "2")], cards=[dict(front="Sum", back="Total")])
        got = self.practice(self.check, first, dict(problems=[row("new", "3"), row("extra", "4")], cards=[]))
        self.assertEqual(got, [("good", "passed"), ("new", "passed")])
        self.assertIn("exactly 1 new problem and no cards", self.generate.call_args.args[1])
        self.assertEqual(len(self.topic["cards"]), 1)

    def test_a_failed_replacement_keeps_the_good_problems(self):
        first = dict(problems=[row("good", "1"), row("wrong", "2")], cards=[])
        self.assertEqual(self.practice(self.check, first, ValueError("bad reply")), [("good", "passed")])

    def test_nothing_is_added_when_every_answer_fails(self):
        bad = dict(problems=[row("wrong", "2")], cards=[])
        with self.assertRaisesRegex(ValueError, "nothing was added"):
            self.practice(self.check, bad, bad)
        self.assertEqual(self.topic["problems"], [])

    def test_without_the_check_problems_are_marked_unchecked(self):
        self.assertEqual(self.practice(None, dict(problems=[row("good", "1")], cards=[])), [("good", "")])

    def test_editing_a_key_removes_the_label(self):
        course = dict(assessments=[dict(name="Quiz")])
        old = dict(problem(), id="p", exam="Quiz", kind="Sums", difficulty=3, hint="h", attempts=[], check="passed")
        edit = next(v._problem for v in vars(learn_chat).values() if hasattr(v, "_problem"))
        self.assertEqual(edit(None, course, dict(answer="43"), old)["check"], "")
        self.assertEqual(edit(None, course, dict(hint="Think."), old)["check"], "passed")


if __name__ == "__main__":
    unittest.main()
