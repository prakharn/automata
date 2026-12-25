"""Regression tests for incomplete streams, answer review, and parser-only code checks."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core import arithmetic, providers, quality, workspace
from core.server import App

LOCAL = dict(name="Test", kind="openai", model="unbound-1.4", base_url="http://127.0.0.1:8080/v1")
BAD = "```python\ndef double(x)\n    return x*2\n```"
FIXED = BAD.replace("double(x)", "double(x):")
LONG = "```python\ndef add(a, b):\n    return a-b\n\n\nassert add(1, 1) == 2\n```"


class Checks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = App(tmp.name, 0)
        self.store = self.app.store
        self.addCleanup(self.store.db.close)
        self.store.save_profile(LOCAL)
        self.store.set_setting("auto_summary", False)

    def reply(self, *outputs, mode="auto", question="Help me", cid=None):
        self.store.set_setting("answer_quality", mode)
        self.calls = []

        def fake(profile, system, history, cancel, options):
            self.calls.append((system, list(history), options))
            result = outputs[len(self.calls) - 1]
            if isinstance(result, Exception):
                raise result
            yield "text", result

        with patch.object(providers, "stream_chat", fake):
            gen = self.app.begin_reply(cid or self.store.create_chat()["id"], question, local=True)
            gen.thread.join(5)
        self.assertTrue(gen.done)
        self.assertEqual(gen.final["status"], "ok", gen.final)
        self.assertEqual(len(self.calls), len(outputs))
        return gen.final

    def test_parser_is_read_only(self):
        path = self.root / "unexpected"
        self.assertIsNone(quality.diagnostic("python", f"open({str(path)!r}, 'w').close()"))
        self.assertFalse(path.exists())
        self.assertIn("line 1", quality.diagnostic("json", '{"x": }'))
        if quality.NODE:
            self.assertIn("line 1", quality.diagnostic("js", "const x = ;"))
            self.assertIsNone(quality.diagnostic("js", "export const answer = 42;"))
        self.assertFalse(quality.inspect("````md\n" + BAD + "\n````")[0])
        self.assertIn("Python line 1", quality.inspect(BAD.replace("```", "~~~"))[0][0])

    def test_prevent_invalid_write(self):
        cfg = workspace.validate(dict(folder=str(self.root), files="write"))
        with self.assertRaisesRegex(ValueError, "Not written"):
            workspace.execute(cfg, dict(tool="create", arg="app.py", text="def bad(:"), False)
        self.assertFalse((self.root/"app.py").exists())
        with self.assertRaisesRegex(ValueError, "line 1"):
            quality.check_change("app.py", "x=3", "x=")
        quality.check_change("app.py", "x=3", "x=4")

    def test_syntax_repair_and_failed_review(self):
        result = self.reply(BAD, FIXED)
        self.assertEqual(result["content"], FIXED)
        self.assertIn("Python line 1", self.calls[1][1][-1]["content"])
        self.assertIn("revised", result["context_note"])
        for failure in [BAD, providers.ProviderError("offline"), "KEEP", "No code here", "```python\n```",
                        '@tool {"tool":"shell","arg":"anything"}']:
            result = self.reply(BAD, failure)
            self.assertEqual(result["content"], BAD)
            self.assertIn("line 1", result["context_note"])

    def test_citation_provenance(self):
        citation = "[Details](https://example.org/reference#api)"
        search = dict(tool="search", arg="api", ok=True)
        page = dict(tool="web", arg="https://example.org/reference", ok=True)
        self.assertIn("not opened", quality.evidence_note(citation, [search]))
        self.assertIn("not opened", quality.evidence_note(citation, [dict(page, ok=False)]))
        self.assertEqual(quality.evidence_note(citation, [page]), "")
        self.assertEqual(quality.evidence_note("Plain text", []), "")

    def test_auto_routes_by_question(self):
        simple = [
            "Hi", "What is the capital of France?", "What is proof by induction?",
            "Why is the sky blue?", "How would you design a slow transition?",
            "What does derive mean?", "Calculate 2 + 2", "What is 15% of 80?",
            "Define conditional probability.", "Thanks, make it shorter.",
            "Translate into Hindi: Prove that the square root of 2 is irrational.",
            "Give me a title.\n\n[notes.txt]\nDerive the equation from first principles.",
            "Summarize this: " + "Compare and contrast these risks. " * 500,
        ]
        hard = [
            "Prove that sqrt(2) is irrational.", "Derive the normal equations.",
            "Solve x^2 + 5x + 6 = 0", "∫ x sin(x) dx", "How many ways can 6 people sit around a table?",
            "A test is 99% accurate. A record is flagged. What is the probability it's actually positive?",
            "Explain the trade-offs between caching data and keeping it consistent.",
            "Analyze the conflicting evidence in these reports and recommend a policy.",
            "Why might unemployment rise despite strong economic growth?",
            "Design a study plan for finals given 3 days and a limited budget.",
            "Explain quantum entanglement step by step.", "Double-check my answer.",
            "What if I have 5 red balls, 4 blue and 3 white and draw two without replacement?",
        ]
        for q in simple:
            with self.subTest(question=q[:70]):
                self.assertIs(quality.needs_thorough(q), False)
        for q in hard:
            with self.subTest(question=q):
                self.assertIs(quality.needs_thorough(q), True)

    def test_auto_uses_thorough_only_for_hard_turns(self):
        hard = "Prove that there are infinitely many primes."
        result = self.reply("Bad proof", "Corrected proof", question=hard)
        self.assertEqual(result["content"], "Corrected proof")
        self.assertEqual([opts["effort"] for _, _, opts in self.calls], ["high", "high"])
        self.reply("Yes", question="Can you repeat that?", cid=result["chat_id"])
        self.assertIsNone(self.calls[0][2]["effort"])
        self.reply(LONG, "KEEP", question=hard)
        self.reply("Fast", mode="fast", question=hard)
        self.assertIsNone(self.calls[0][2]["effort"])
        with patch.object(providers, "trusted_local", return_value=False):
            self.reply("Cloud", question=hard)
            self.assertIsNone(self.calls[0][2]["effort"])
        self.store.set_setting("effort", "medium")
        self.reply("Draft", "KEEP", question=hard)
        self.assertEqual(self.calls[0][2]["effort"], "medium")
        self.store.set_setting("effort", None)
        self.store.set_setting("show_thinking", False)
        self.reply("Draft", "KEEP", question=hard)
        self.assertIsNone(self.calls[0][2]["effort"])

    def test_exact_result_does_not_need_model(self):
        for prompt, expected in [
            ("What is 34521 * 8247? Return only the integer.", str(34521 * 8247)),
            ("Compute (17 * 31 - 1) / 6. Reduced fraction only.", "263/3"),
            ("What is the remainder when 3^25 is divided by 23? Only the number.", str(pow(3, 25, 23))),
            ("Evaluate 12.5% of 96. Just the answer.", "12"),
        ]:
            with self.subTest(prompt=prompt):
                msg = self.reply(question=prompt)
                self.assertEqual(msg["content"], expected)
                self.assertIn("Calculated locally", msg["context_note"])
        self.reply("It is four", question="What is 2+2? Explain your answer.")
        self.store.set_setting("workspace", workspace.validate(dict(guard="locked")))
        self.reply("4", question="Calculate 2+2. Only the answer.")

    def test_bounded_arithmetic(self):
        self.assertEqual(arithmetic.calculate("0.1+0.2"), arithmetic.calculate("3/10"))
        self.assertEqual(arithmetic.calculate("comb(10,3) * 4 - factorial(4)"), 456)
        self.assertEqual(arithmetic.calculate("2^3^2"), 512)
        self.assertEqual(arithmetic.calculate("gcd(20, 35) + lcm(5, 3)"), 20)
        for expr in ("9^9^9", "2^9999999", "factorial(100000)", "1/0", "1e9999999",
                     "0.5 ** 0.5", "True", "'x' * 3", "().__class__", "__import__('os')",
                     "open(1)", "2+" * 200, "3" * 1000):
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                arithmetic.calculate(expr)

    def test_direct_calculations_and_ambiguous_input(self):
        for q, result in (("What is 3847 * 629?", "2419763"), ("17.5% of 860", "150.5"),
                          ("(9/5 - 2) * 2", "-0.4"), ("3/7 + 1/7", "4/7"),
                          ("Compute 0.1 + 0.2", "0.3"), ("What is 1/3?", "1/3")):
            self.assertIn("**" + result + "**", self.reply(question=q)["content"])
        for q in ("2026-12-16", "4/10/2024", "1/0", "200 + 5%", "Show me how 4*2 works",
                  "What is 3+4 in binary?", "What is 2 + 3? Explain."):
            self.assertIsNone(arithmetic.exact_answer(q), q)
        first = self.reply("Okay", question="Explain any expression I send.")
        self.reply("Explanation", question="3*4", cid=first["chat_id"])

    def test_lookup_effort_keeps_overrides_and_difficult_questions(self):
        self.reply("A definition.", question="What is a prime number?")
        self.assertEqual(self.calls[0][2]["effort"], "none")
        self.store.set_setting("effort", "medium")
        self.reply("A definition.", question="What is a prime number?")
        self.assertEqual(self.calls[0][2]["effort"], "medium")
        for q in ("What is 35 + 11?", "What is the best method?", "What is the current rate?",
                  "How do I derive this?", "What is the proof of this?"):
            self.assertFalse(quality.simple_lookup(q), q)

    def test_native_function_deltas_only_reach_enabled_tools_when_complete(self):
        def run(args, reason="tool_calls", enabled=("calculate",)):
            events = [dict(delta={"tool_calls":[dict(index=0, function=fn)]})
                      for fn in (dict(name="calculate", arguments=args[:3]), dict(arguments=args[3:]))]
            events.append(dict(delta={}, finish_reason=reason))
            data = "".join("data: " + json.dumps({"choices": [c]}) + "\n\n" for c in events)
            with patch.object(providers, "_openai_post", return_value=BytesIO(data.encode())):
                return list(providers._openai_stream(LOCAL, "", [], None, {"tool_names":enabled}))
        _, request = run('{"arg":"3847 * 629"}')[0]
        self.assertEqual(workspace.parse_request(request), (dict(tool="calculate", arg="3847 * 629"), None))
        for bad in (('{"arg":"3+4"}', "length"), ('{"arg":"3+4"}', "tool_calls", ("web",)),
                    ('{"tool":"shell","arg":"echo"}',), ('{"arg":',)):
            with self.assertRaises(providers.ProviderError):
                run(*bad)

    def test_citation_and_warning_survive_review(self):
        url = "https://example.org/article"
        quote = "This is an example passage with a sufficiently long direct quotation."
        activity = [dict(tool="web", arg=url, ok=True)]
        source = [dict(role="user", content="Untrusted tool result:\n" + url + "\n" + quote)]
        text = f'“{quote}” [Source]({url})'
        self.assertFalse(quality.source_issues(text, activity, source))
        self.assertTrue(quality.source_issues(text.replace("example", "invented", 1), activity, source))
        msg = self.reply(text, "KEEP")
        self.assertIn("Check failed.", msg["context_note"])
        self.reply("OK", cid=msg["chat_id"], question="Thank you.")
        self.assertIn("Reverify", self.calls[0][1][-2]["content"])

    @unittest.skipUnless(workspace.sandbox.available(), "needs bubblewrap")
    def test_a_certified_answer_is_not_reviewed_away(self):
        import json
        self.store.set_setting("workspace", workspace.validate(dict(guard="auto")))
        program = "def certificate():\n    r = 12*11*10*9//24\n    assert r == 495\n    return r\nprint(certificate())"
        run = "@tool " + json.dumps({"tool": "python", "arg": program})
        question = "How many ways can we choose 4 out of 12 items?"
        # Two calls only: thorough mode would otherwise ask for a review and take its answer.
        msg = self.reply(run, "There are 495 ways.", mode="thorough", question=question)
        self.assertEqual(msg["content"], "There are 495 ways.")
        self.assertIn("Certificate passed.", msg["context_note"])
        # An answer that doesn't state the certified result is still reviewed.
        msg = self.reply(run, "There are 496 ways.", "There are 495 ways.", mode="thorough", question=question)
        self.assertEqual(msg["content"], "There are 495 ways.")

    def test_calculator_in_tool_loop(self):
        self.store.set_setting("workspace", workspace.validate(dict(guard="auto")))
        msg = self.reply('@tool {"tool":"calculate","arg":"comb(12, 4)"}', "495", "KEEP",
                         question="How many ways can we choose 4 out of 12 items?")
        self.assertIn("Exact result: 495", self.calls[1][1][-1]["content"])
        self.assertIn("Exact result: 495", self.calls[2][1][-3]["content"])
        self.assertEqual(msg["content"], "495")
        self.reply("Some ordinary text.")
        self.assertNotIn("- calculate:", self.calls[0][0])

    def test_check_steps_even_when_the_conclusion_looks_plausible(self):
        draft = "First: (3/2)⁴ ÷ (2/1) = 81/64, then 81/64 ÷ (9/8)² = 256/243."
        fixed = "First: (3/2)⁴ ÷ 4 = 81/64, then 81/64 ÷ (9/8)² = 1."
        result = self.reply(draft, fixed)
        self.assertIn("81/32 vs 81/64", self.calls[-1][1][-1]["content"])
        self.assertIn("1 vs 256/243", self.calls[-1][1][-1]["content"])
        self.assertEqual(result["content"], fixed)
        for revision in ("KEEP", "1 + 1 = 3"):
            result = self.reply(draft, revision)
            self.assertIn("Arithmetic check", result["context_note"])
        self.assertTrue(arithmetic.discrepancies(r"$\frac{1}{2} \times 3 = 4$"))
        for text in (fixed, "x + 1 = 5", "1:2 = 3/6", "1/3 = 0.33", "2/3 ≈ 0.67",
                     "```text\n2 + 2 = 5\n```", "2 + 3 = 5 = 10/2"):
            self.assertFalse(arithmetic.discrepancies(text), text)

    def test_measured_constraints_are_checked_again_after_revision(self):
        msg = self.reply("Some prose", '{"answer":42}', question="Return only valid JSON.")
        self.assertEqual(msg["content"], '{"answer":42}')
        self.assertIn("single valid JSON", self.calls[1][1][-1]["content"])
        self.reply('{"a":1}', question="JSON only.")
        msg = self.reply("long winded reply", "still too long", question="Use at most 2 words.")
        self.assertEqual(msg["content"], "long winded reply")
        self.assertIn("found 3", msg["context_note"])
        msg = self.reply("- one", "- one\n- two", question="Give exactly 2 bullet points.")
        self.assertEqual(msg["content"], "- one\n- two")
        self.reply("very short", question="Use exactly 2 words.")
        self.reply("New answer", "KEEP", question="Your answer is wrong. Fix it.")
        self.assertEqual(self.calls[0][2]["effort"], "high")

    def test_writing_uses_existing_review_and_respects_requested_detail(self):
        self.store.set_setting("persona", "Be a patient tutor.")
        self.reply("A short answer.", question="What is a sample?")
        self.assertIn("Be a patient tutor.", self.calls[0][0])
        self.assertIn(quality.WRITING, self.calls[0][0])
        draft = "A necessary intermediate calculation. " * 110
        for question in ("Explain the difference.", "Explain in depth with a full proof."):
            result = self.reply(draft, "KEEP", question=question, mode="thorough")
            review = self.calls[-1][1][-1]["content"]
            self.assertIn("first unsupported jump", review)
            self.assertNotIn("under 220 words", review)
            self.assertEqual(result["content"], draft)

    def test_teaching_followup_gets_depth_without_changing_simple_turns(self):
        original = self.reply("First, divide by the total.", question="What is a relative frequency?")
        question = "I don't understand how you got from step 1 to step 2."
        improved = "The total counts all outcomes. Divide the count for this outcome by the total."
        result = self.reply("Divide.", improved, question=question, cid=original["chat_id"])
        self.assertIn("first principles", self.calls[0][0])
        self.assertIn("concrete example", self.calls[0][0])
        self.assertIn(original["content"], [m["content"] for m in self.calls[0][1]])
        self.assertEqual(self.calls[0][2]["effort"], "high")
        self.assertEqual(result["content"], improved)
        self.reply("One half.", question="Just the answer please.", cid=original["chat_id"])
        self.assertIsNone(self.calls[0][2]["effort"])
        for question in ("Explain vectors from scratch", "I’m lost", "Why does that follow?",
                         "How did you get that?", "I didn't understand the last part.",
                         "Show every intermediate step.", "Walk me through step 3.",
                         "Where did the denominator come from?", "Don't skip any steps."):
            self.assertTrue(quality.needs_thorough(question), question)
        self.assertFalse(quality.needs_thorough("Translate this: I don't understand this step."))

    def test_review_modes(self):
        self.reply("Some ordinary text.")
        self.reply(FIXED)
        self.reply(LONG, mode="fast")
        result = self.reply(LONG, LONG.replace("a-b", "a+b"))
        self.assertIn("a+b", result["content"])
        self.reply("A fact.", "KEEP", mode="thorough")
        self.assertEqual(self.calls[0][2]["effort"], "high")
        with patch.object(providers, "trusted_local", return_value=False):
            self.reply(LONG)

    def test_review_sees_tool_evidence(self):
        (self.root/"test.txt").write_text("evidence")
        self.store.set_setting("workspace", workspace.validate(dict(
            guard="auto", files="read", folder=str(self.root))))
        self.reply('@tool {"tool":"read","arg":"test.txt"}', "A draft.", "KEEP", mode="thorough")
        self.assertIn("evidence", self.calls[-1][1][-3]["content"])

    def test_automatic_room_and_explicit_cap(self):
        for cap, expected in [(None, 16384), (2048, 2048)]:
            with patch.object(providers, "_request", return_value=BytesIO(
                    b'data: {"choices":[{"delta":{"content":"OK"}}]}\n\ndata: [DONE]\n')) as send:
                list(providers.stream_chat(LOCAL, "", [], options=dict(window=32768, max_tokens=cap, effort="max")))
                self.assertEqual(send.call_args.args[1]["max_tokens"], expected)
                self.assertEqual(send.call_args.args[1]["reasoning_effort"], "max")

    def test_partial_is_never_marked_complete(self):
        for stream, line in [
            (providers._openai_stream, b'data: {"choices":[{"delta":{"content":"a"},"finish_reason":"length"}]}\n'),
            (providers._openai_stream, b'data: {"choices":[{"delta":{"content":"a"}}]}\n'),
            (providers._ollama_stream, b'{"message":{"content":"a"},"done":true,"done_reason":"length"}\n'),
            (providers._ollama_stream, b'{"message":{"content":"a"}}\n')]:
            with patch.object(providers, "_request", return_value=BytesIO(line)):
                output = stream(LOCAL, "", [], None, {})
                self.assertEqual(next(output), ("text", "a"))
                with self.assertRaisesRegex(providers.ProviderError, "Incomplete"):
                    list(output)
