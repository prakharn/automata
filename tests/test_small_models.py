"""Small models and runaway thinking: size detection, the thinking cutoff, and the short prompt."""
import threading
import unittest

import fake_provider
from core import providers, quality
from core.server import SMALL_RULES
from test_automata import Base


class SizeTests(unittest.TestCase):
    def test_sizes_come_from_model_names(self):
        cases = {"qwen3:1.7b": 1.7, "hf.co/mradermacher/VibeThinker-3B-GGUF:Q4_K_M": 3.0, "lfm2.5-thinking:1.2b": 1.2,
                 "gemma3:270m": .27, "gemma3n:e2b": 2.0, "llama3.1:8b": 8.0, "Qwen4-35B-A3B": 35.0,
                 "unbound-1.4": None, "mistral": None, "claude-opus-5-5": None, "gpt-4.1-mini": None}
        for name, size in cases.items():
            self.assertEqual(providers._parse_size(name), size, name)

    def test_small_means_about_four_billion_or_fewer(self):
        small = lambda model: providers.is_small({"kind": "openai", "base_url": "http://127.0.0.1:1/v1", "model": model})
        self.assertTrue(small("qwen3:1.7b"))
        self.assertTrue(small("phi-4-mini-3.8b"))
        self.assertFalse(small("qwen3:8b"))
        self.assertFalse(small("unbound-1.4"))  # unknown size: treated as a normal model

    def test_loops_are_spotted(self):
        fresh = " ".join(f"step {i} considers a different idea about the problem" for i in range(80))
        self.assertFalse(providers.looping(fresh))
        self.assertTrue(providers.looping(fresh + ("Wait, let me recount the digits of the time again. " * 40)))


class CutoffTests(unittest.TestCase):
    """A fake route kind whose model thinks forever unless told not to think."""
    def setUp(self):
        self.calls = []

        def stream(profile, system, messages, cancel, opts):
            self.calls.append(dict(system=system, opts=dict(opts)))
            if opts.get("no_think") and self.obedient:
                yield "text", "Zero."
                return
            for i in range(10_000):
                yield "thinking", f"thought {i} goes somewhere new and different each time. "
        providers._IMPL["fake"] = (stream, None, None)
        self.addCleanup(providers._IMPL.pop, "fake")
        self.obedient = True

    def run_model(self, model):
        profile = {"kind": "fake", "base_url": "http://127.0.0.1:1", "model": model}
        return list(providers._bounded(profile, "Be Clanker.", [], threading.Event(), {"thinking": True, "effort": "high"}))

    def test_a_small_model_that_overthinks_is_asked_for_the_answer(self):
        out = self.run_model("qwen3:1.7b")
        thinking = "".join(c for k, c in out if k == "thinking")
        self.assertLess(len(thinking), providers.THINK_BUDGET_SMALL + 500)
        self.assertIn("Thinking stopped because it ran past its thinking budget", thinking)
        self.assertEqual("".join(c for k, c in out if k == "text"), "Zero.")
        retry = self.calls[1]
        self.assertTrue(retry["system"].endswith(providers.DIRECT))
        self.assertEqual((retry["opts"]["thinking"], retry["opts"]["no_think"], retry["opts"]["effort"]), (False, True, None))

    def test_larger_models_get_a_much_bigger_budget(self):
        out = self.run_model("qwen3:32b")
        self.assertGreater(len("".join(c for k, c in out if k == "thinking")), providers.THINK_BUDGET_SMALL * 5)

    def test_a_model_that_never_answers_fails_plainly(self):
        self.obedient = False
        with self.assertRaises(providers.ProviderError) as caught:
            self.run_model("qwen3:1.7b")
        self.assertEqual(caught.exception.kind, "noanswer")
        self.assertEqual(len(self.calls), 2)  # one retry, never a loop of retries

    def test_thinking_after_the_answer_starts_is_left_alone(self):
        def stream(profile, system, messages, cancel, opts):
            self.calls.append(opts)
            yield "text", "Answer: "
            for i in range(3000):
                yield "thinking", f"aside {i} "
        providers._IMPL["fake"] = (stream, None, None)
        out = self.run_model("qwen3:1.7b")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(out[0], ("text", "Answer: "))


class SmallPromptTests(Base):
    def last_system(self):
        chats = [r for r in fake_provider.received if r["path"].endswith("/chat/completions")]
        return chats[-1]["body"]["messages"][0]["content"]

    def test_small_models_get_the_short_prompt(self):
        cid = self.chat(self.route(model="tiny-1.5b")["id"])
        self.say(cid, "Prove that the sum of two even numbers is even, and compare two approaches")
        system = self.last_system()
        self.assertIn(SMALL_RULES, system)
        self.assertNotIn(quality.GUIDE, system)
        self.assertIn("(Background: today is", system)
        self.assertIn("Use this only when the user's question depends on the date or time.)", system)

    def test_other_models_keep_the_full_rules(self):
        cid = self.chat(self.route()["id"])
        self.say(cid, "Hello")
        system = self.last_system()
        self.assertIn(quality.GUIDE, system)
        self.assertNotIn(SMALL_RULES, system)


if __name__ == "__main__":
    unittest.main()
