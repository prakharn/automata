"""Exercise automatic checks with real subprocesses in fresh, disposable projects."""

import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from core import providers, sandbox, verification, workspace
from core.server import App


def edit(before, after):
    return "@tool " + json.dumps(dict(tool="edit", arg="app.py", old=before, new=after))


class VerificationTests(unittest.TestCase):
    def test_project_runners(self):
        (self.project / ".venv/bin").mkdir(parents=True)
        (self.project / ".venv/bin/python").touch()
        if os.name != "nt":
            self.assertTrue(verification.discover(self.cfg).startswith(".venv/bin/python "))
        package = self.project / "package.json"
        (self.project / "pnpm-lock.yaml").touch()
        package.write_text(json.dumps({"scripts": {"test": "vitest run"}}))
        self.assertEqual(verification.discover(self.cfg), "pnpm test")
        package.write_text(json.dumps({"scripts": {"test": "vitest run"}, "packageManager": "yarn@4"}))
        self.assertEqual(verification.discover(self.cfg), "yarn test")

    def test_existing_page_without_edit(self):
        import shutil

        if not shutil.which("chromium"):
            self.skipTest("Chromium not installed")
        self.cfg.update(browser=True)
        self.file.unlink()
        self.check.unlink()
        (self.project / "index.html").write_text(
            """<button id="inc" onclick="this.innerText='1'">0</button>"""
        )
        (self.project / "tests").mkdir()
        (self.project / "tests/index.checks.json").write_text(
            json.dumps({"steps": [["click", "#inc"], ["expect", "#inc", "1"]]})
        )
        gen = self.reply("Checked.", question="Test this", test_only=True)
        runs = [a for a in gen.activity if a["tool"] == "test"]
        self.assertEqual([(r["scope"],r["ok"]) for r in runs], [("browser", True)], runs)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = App(str(self.root / "data"), 0)
        self.store = self.app.store
        self.addCleanup(self.store.db.close)
        self.store.save_profile(
            dict(name="Test", kind="openai", model="demo", base_url="http://localhost:1234/v1")
        )
        self.store.set_setting("auto_summary", False)
        self.store.set_setting("answer_quality", "fast")
        self.project = self.root / "project"
        self.project.mkdir()
        self.file = self.project / "app.py"
        self.file.write_text("def double(n):\n    return n\n")
        self.check = self.project / "test_app.py"
        self.check.write_text(
            "import unittest\nfrom app import double\nclass Test(unittest.TestCase):\n"
            "    def test_double(self):\n        self.assertEqual(double(7), 14)\n"
        )
        self.cfg = workspace.validate(dict(files="write", folder=str(self.project)))
        self.calls = []

    def reply(self, *outputs, project=True, question="Fix the function", **opts):
        self.store.set_setting("workspace", self.cfg)
        cid = self.store.create_chat(stay_local=opts.pop("private", False))["id"]
        if project:
            self.store._exec(
                "INSERT INTO code_tasks(chat_id,folder) VALUES(?,?)", (cid, str(self.project))
            )
        replies = iter(outputs)

        def model(profile, system, history, cancel, options):
            self.calls.append((system, history[-1]["content"]))
            yield "text", next(replies)

        with patch.object(providers, "stream_chat", model):
            gen = self.app.begin_reply(cid, question, local=True, **opts)
            gen.thread.join(25)
            if not gen.done:
                gen.cancel.set()
                with gen.cond:
                    gen.cond.notify_all()
                gen.thread.join(2)
        self.assertEqual(gen.final["status"], "ok", gen.final)
        return gen

    def test_automatic_repair_actual_project(self):
        self.assertEqual(self.cfg["guard"], "auto")
        self.assertFalse(self.cfg["review_edits"])
        gen = self.reply(edit("return n", "return n+1"), edit("n+1", "n*2"), "Fixed it.")
        self.assertIn("AssertionError", self.calls[1][1])
        self.assertIn("Project tests passed", self.calls[2][1])
        self.assertEqual([a["ok"] for a in gen.activity if a["tool"] == "test"], [False, True])
        self.assertIn("Project tests passed", gen.final["context_note"])
        self.assertIn("n*2", self.file.read_text())
        self.assertFalse(self.cfg["shell"])

    def test_stale_result_replaced_after_edit_and_limit(self):
        gen = self.reply(
            edit("return n", "return n*2"),
            edit("n*2", "n+1"),
            edit("n+1", "n+2"),
            edit("n+2", "n+3"),
            "Still failing.",
        )
        checks = [a["ok"] for a in gen.activity if a["tool"] == "test"]
        self.assertEqual(checks, [True, False, False, False])
        self.assertIn("Check failed.", gen.final["context_note"])
        self.assertIn("Repair limit reached", self.calls[-1][1])

    def test_prevent_premature_completion(self):
        gen = self.reply(
            edit("return n", "return n+1"), "Everything passed!", edit("n+1", "n*2"), "Fixed."
        )
        self.assertNotIn("Everything passed", gen.text)
        self.assertIn("repair it now", self.calls[2][1])
        self.assertIn("Project tests passed", gen.final["context_note"])

    def test_batch_repairs_real_page(self):
        import shutil

        if not shutil.which("chromium"):
            self.skipTest("Chromium not installed")
        self.cfg.update(browser=True)

        def create(name, text):
            return "@tool " + json.dumps(dict(tool="create", arg=name, text=text))

        (self.project / "tests").mkdir()
        (self.project / "tests" / "counter.checks.json").write_text(
            json.dumps({"steps": [["click", "#inc"], ["expect", "#inc", "1"]]})
        )
        gen = self.reply(
            create("counter.css", "button{color:blue}"),
            create(
                "counter.html",
                '<link rel="stylesheet" href="counter.css"><button id="inc">0</button><script src="counter.js"></script>',
            ),
            create(
                "counter.js", 'document.querySelector("button").onclick=e=>e.target.textContent="2"'
            ),
            "All done!",
            "@tool " + json.dumps(dict(tool="edit", arg="counter.js", old='"2"', new='"1"')),
            "Done now.",
            "Verified.",
        )
        runs = [a for a in gen.activity if a["tool"] == "test"]
        self.assertEqual([a["ok"] for a in runs], [False, True], runs)
        self.assertTrue(all(a["scope"] == "browser" for a in runs))
        self.assertIn("expected '1', got '2'", self.calls[4][1])
        self.assertNotIn("All done!", gen.text)
        self.assertTrue(gen.verification.verified)
        shots = list((self.root / "data/checks").rglob("*.png"))
        self.assertEqual(len(shots), 2)
        self.assertGreater(gen.meter.summary()["tool_s"], 0)
        from core.server import check_image
        from types import SimpleNamespace

        handler = SimpleNamespace(app=self.app, is_local=lambda: True)
        self.assertTrue(check_image(handler, gen.chat_id, shots[0].stem)["png"].startswith("iVBOR"))

    def test_timeout_does_not_consume_repair_budget(self):
        with patch.object(
            verification, "run_command", side_effect=ValueError("Timed out after 300 seconds")
        ) as run:
            gen = self.reply(
                edit("return n", "return n+1"),
                edit("n+1", "n+2"),
                edit("n+2", "n+3"),
                edit("n+3", "n*2"),
                "Checks blocked.",
            )
        self.assertEqual(run.call_count, 1)
        self.assertFalse(gen.verification.verified)
        self.assertEqual(gen.verification.failures, 0)
        self.assertIn("Timed out", gen.text)
        self.assertIn("return n*2", self.file.read_text())

    def test_teacher_sees_actual_change_and_failure(self):
        self.store.set_setting("roles", {"code": "lesson"})
        gen = self.reply(
            "student draft",
            "initial critique",
            edit("return n", "return n+1"),
            "The assertion still fails.",
            edit("n+1", "n*2"),
            "PASS",
            "Fixed and tested.",
        )
        reviews = [msg for role, msg in self.calls if role.startswith("Review the actual diff")]
        self.assertEqual(len(reviews), 2)
        self.assertIn("AssertionError", reviews[0])
        self.assertIn("return n+1", reviews[0])
        self.assertIn("Project tests passed", reviews[1])
        self.assertTrue(gen.verification.verified)

    def test_shutdown_drains_refresh(self):
        started = threading.Event()

        def refresh(cid):
            started.set()
            with self.app.analyzer.cond:
                self.app.analyzer.cond.wait_for(lambda: self.app.analyzer.stopped, 2)
            threading.Event().wait(0.05)
            self.store.set_setting("auto_summary", True)

        worker = self.app.analyzer
        worker.due["test"] = 0
        with patch.object(worker, "_analyze", refresh):
            worker.start()
            self.assertTrue(started.wait(2))
            self.app.shutdown()
            self.assertFalse(worker.thread.is_alive())
            self.assertTrue(self.store.settings()["auto_summary"])

    def test_manual_test_runs_even_if_auto_disabled(self):
        self.cfg["verify"] = False
        self.cfg["test_command"] = "python3 -m unittest test_app"
        gen = self.reply("A test failed.", test_only=True)
        self.assertEqual(gen.activity[0]["arg"], self.cfg["test_command"])
        self.assertIn("Check failed.", gen.final["context_note"])
        self.assertNotIn("- edit:", self.calls[0][0])
        self.assertNotIn("- shell:", self.calls[0][0])

    def test_skipped_and_private(self):
        self.cfg["python"] = False
        gen = self.reply(
            edit("return n", "return n*2"), "Done.", question="Change it without running tests"
        )
        self.assertEqual([a["tool"] for a in gen.activity], ["edit"])
        gen = self.reply(edit("n*2", "n+n"), "Done.", private=True)
        self.assertEqual([a["tool"] for a in gen.activity], ["edit"])
        self.assertIn("unverified", gen.final["context_note"])

    def test_zero_tests_and_no_shell_false_positive(self):
        self.check.write_text("import unittest\n")
        self.cfg.update(shell=True, commands="echo hello")
        self.cfg["test_command"] = "python3 -m unittest discover"
        gen = self.reply(edit("return n", "return n+n"), "Unable to check.", "No tests found.")
        self.assertFalse(gen.activity[-1]["ok"])
        self.assertIn("No tests ran", self.calls[1][1])
        self.assertIn("Check failed.", gen.final["context_note"])

    def test_cancel_runner(self):
        cancel = threading.Event()
        timer = threading.Timer(0.2, cancel.set)
        timer.start()
        with self.assertRaisesRegex(ValueError, "Stopped"):
            verification.run_command(
                str(self.project), 'python3 -c "import time;time.sleep(10)"', cancel
            )
        timer.join()

    @unittest.skipUnless(sandbox.available(), "needs bubblewrap")
    def test_python_status_and_pinned_generated_checks(self):
        self.check.unlink()
        gen = self.reply(
            edit("return n", "return n+1"), "assert double(5) == 10", edit("n+1", "n*2"), "Fixed."
        )
        self.assertEqual([a["ok"] for a in gen.activity if a["tool"] == "test"], [False, True])
        self.assertEqual(sum(system.startswith("Write 2") for system, _ in self.calls), 1)
        prompt = next(content for system, content in self.calls if system.startswith("Write 2"))
        self.assertIn("double(n)", prompt)
        self.assertNotIn("return n+1", prompt)
        self.assertIn("Generated Python checks passed", gen.final["context_note"])
        self.assertNotIn("Project tests passed", gen.final["context_note"])
        gen = self.reply('@tool {"tool":"python","arg":"assert False"}', "Failed.", project=False)
        self.assertFalse(gen.activity[0]["ok"])
        self.assertIn("exit status 1", gen.activity[0]["detail"])

    @unittest.skipUnless(sandbox.available(), "needs bubblewrap")
    def test_chat_repairs_actual_answer(self):
        self.store.set_setting("answer_quality", "auto")
        bad = "```python\ndef double(n):\n    return n+1\n```"
        good = bad.replace("n+1", "2*n")
        gen = self.reply(
            bad, "assert double(5)==10", good, project=False, question="Write a Python function double"
        )
        self.assertEqual(gen.text, good)
        self.assertIn("Answer repaired", gen.final["context_note"])
        self.assertEqual([a["ok"] for a in gen.activity], [False, True])
