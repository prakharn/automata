"""Full terminal: real shell commands, with sudo asking the user. A stand-in sudo is used throughout."""
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from core import terminal, workspace
from test_workspace import FakeGen, scripted


@unittest.skipIf(os.name == "nt", "bash only")
class Terminal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.work, self.bin = self.root/"work", self.root/"bin"
        self.work.mkdir()
        self.bin.mkdir()
        self.tool("sudo", 'password=$("$SUDO_ASKPASS" "Password:") || { echo "no password was provided"; exit 1; }\n'
                          'echo "password length ${#password}"\nexec "$@"')
        self.tool("zenity", 'printf "%s" "$*" > ' + str(self.root/"asked") + "\necho hunter2")
        env = patch.dict(os.environ, HOME=str(self.root), PATH=f"{self.bin}:{os.environ['PATH']}", EXAMPLE_API_KEY="k123")
        env.start()
        self.addCleanup(env.stop)
        self.cfg = workspace.validate(dict(folder=str(self.work), shell=True, terminal=True, files="write"))

    def tool(self, name, body):
        path = self.bin/name
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o755)

    def run_it(self, command, **kw):
        return terminal.run(command, str(self.work), **kw)

    def test_moves_files_with_shell_syntax_through_the_tool_loop(self):
        for name in ("a b.md", "c.md", "d.txt"):
            (self.work/name).write_text(name)
        gen = FakeGen(self.cfg)
        command = "mkdir -p Notes/Week1 && for f in *.md; do\n  mv -n \"$f\" Notes/Week1/\ndone && ls Notes/Week1 | wc -l"
        provider, seen = scripted([("text", "@tool " + json.dumps(dict(tool="shell", arg=command)))], [("text", "Moved.")])
        list(workspace.stream(gen, "system", [dict(role="user", content="Sort my notes")], {}, provider))
        self.assertIn("any bash command", seen[0][0])
        self.assertIn("Exit 0\n2", seen[1][1][-1]["content"])
        self.assertEqual(sorted(p.name for p in (self.work/"Notes/Week1").iterdir()), ["a b.md", "c.md"])
        self.assertTrue(gen.activity[0]["ok"])
        self.assertEqual(gen.approved[0]["arg"], command)

    def test_sudo_password_goes_from_the_window_to_sudo_only(self):
        # Only runs when the stand-in is what "sudo" means here, so the real one is never called.
        self.assertEqual(self.run_it("command -v sudo"), f"Exit 0\n{self.bin}/sudo")
        self.assertEqual(self.run_it("sudo echo <done>".replace("<done>", "done")), "Exit 0\npassword length 7\ndone")
        self.assertIn("sudo echo done", (self.root/"asked").read_text())
        self.tool("zenity", "exit 1")  # the user pressed Cancel
        self.assertIn("Exit 1\nno password", self.run_it("sudo echo done"))
        self.assertEqual(self.run_it("echo ${SUDO_ASKPASS:-none}"), "Exit 0\nnone")

    def test_environment_and_output(self):
        self.assertEqual(self.run_it("echo [$EXAMPLE_API_KEY]; pwd; exit 3"), f"Exit 3\n[]\n{self.work}")
        self.assertEqual(self.run_it("printf '\\033[31mred\\033[0m 10%%\\r100%%\\n'"), "Exit 0\n100%")
        self.assertEqual(self.run_it("true"), "Exit 0\n(no output)")
        for count in (5000, 60000):
            out = self.run_it(f"seq 1 {count}")
            self.assertLess(len(out), terminal.OUTPUT + 500)
            self.assertIn("Exit 0\n1\n2\n", out)
            self.assertIn("left out", out)
            self.assertTrue(out.endswith(str(count)))

    def test_limits_stop_and_background(self):
        self.assertIn("Stopped after", self.run_it("echo hi; sleep 30", timeout=.4))
        cancel = threading.Event()
        threading.Timer(.3, cancel.set).start()
        start = time.monotonic()
        self.assertIn("Stopped by the user", self.run_it("sleep 30 & sleep 30", cancel=cancel))
        self.assertLess(time.monotonic() - start, 5)
        start = time.monotonic()
        self.assertEqual(self.run_it("nohup sleep 2 >/dev/null 2>&1 & echo started"), "Exit 0\nstarted")
        self.assertLess(time.monotonic() - start, 1.5)

    def test_who_can_use_it(self):
        for change in (dict(shell=False), dict(guard="readonly"), dict(guard="locked")):
            with self.assertRaises(ValueError):
                workspace.execute({**self.cfg, **change}, dict(tool="shell", arg="true"), False)
        with self.assertRaises(ValueError):  # stay-local chats
            workspace.execute(self.cfg, dict(tool="shell", arg="true"), True)
        limited = {**self.cfg, "terminal": False, "commands": "echo hello"}
        with self.assertRaisesRegex(ValueError, "approved list"):
            workspace.execute(limited, dict(tool="shell", arg="ls | wc -l"), False)
        self.assertFalse(workspace.DEFAULTS["terminal"])


if __name__ == "__main__":
    unittest.main()
