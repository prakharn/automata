"""Phone setup: QR codes, the link with every address, and Tailscale through a stand-in program."""
import hashlib
import hmac
import json
import os
import socket
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from core import phone, qr  # noqa: E402
from core.server import App, reachable  # noqa: E402
from test_automata import Client  # noqa: E402

FAKE = """#!{python}
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
state = json.load(open(os.path.join(here, "state.json")))
args = sys.argv[1:]
open(os.path.join(here, "calls"), "a").write(" ".join(args) + "\\n")
if args == ["status", "--json"]:
    print(json.dumps(state["status"])) if state["status"] else sys.exit("not running")
elif args == ["serve", "status", "--json"]:
    print(json.dumps(state.get("serve", {{}})))
elif args[0] == "serve":
    print(state.get("serve_says", "")); sys.exit(state.get("serve_exit", 0))
elif args[0] == "up":
    print("To authenticate, visit:\\n\\n\\thttps://login.tailscale.com/a/abc123\\n", flush=True); time.sleep(state.get("wait", 0))
"""
RUNNING = {"BackendState": "Running", "Self": {"DNSName": "desk.tail1.ts.net.", "TailscaleIPs": ["100.88.1.2", "fd7a::1"]}}


def served(port, host="desk.tail1.ts.net"):
    return {"Web": {host + ":443": {"Handlers": {"/": {"Proxy": f"http://127.0.0.1:{port}"}}}}}


class QrTest(unittest.TestCase):
    def test_known_code(self):
        # Checked with a separate QR reader when it was written; the picture must not change.
        rows = "\n".join("".join("#" if c else "." for c in row) for row in qr.matrix("http://192.168.1.42:8786/pair?code=aB3_-"))
        self.assertEqual(hashlib.sha256(rows.encode()).hexdigest()[:16], "539924d6e5e0f508")

    def test_sizes(self):
        for length, version in ((14, 1), (15, 2), (213, 10), (214, 11), (666, 20)):
            self.assertEqual(len(qr.matrix("a" * length)), version * 4 + 17, length)
        with self.assertRaises(ValueError):
            qr.matrix("a" * 667)


class PairingTest(unittest.TestCase):
    def test_one_link_has_every_address(self):
        link = phone.pairing(["100.88.1.2", "192.168.1.42"], 8786, "co_de-1", "https://desk.tail1.ts.net")["link"]
        self.assertTrue(link.startswith("https://desk.tail1.ts.net/pair?code=co_de-1&"))
        self.assertEqual(parse_qs(urlsplit(link).query)["alt"], ["http://192.168.1.42:8786", "http://100.88.1.2:8786"])

    def test_browser_gets_the_wifi_address_first(self):
        self.assertTrue(phone.pairing(["100.88.1.2", "192.168.1.42"], 8786, "c")["link"].startswith("http://192.168.1.42:8786/pair?code=c&alt="))
        self.assertIsNone(phone.pairing([], 8786, "c"))

    def test_many_addresses_keep_tailscale(self):
        link = phone.pairing(["100.88.1.2"] + [f"172.17.0.{i}" for i in range(9)], 8786, "c")["link"]
        alts = parse_qs(urlsplit(link).query)["alt"]
        self.assertEqual((len(alts), alts[-1]), (3, "http://100.88.1.2:8786"))


@unittest.skipIf(os.name == "nt", "the stand-in is a script")
class TailscaleTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = folder.name
        program = os.path.join(self.dir, "tailscale")
        with open(program, "w") as f:
            f.write(FAKE.format(python=sys.executable))
        os.chmod(program, os.stat(program).st_mode | stat.S_IXUSR)
        self.enterContext(patch.object(phone, "_program", lambda: program))

    def state(self, status, **more):
        with open(os.path.join(self.dir, "state.json"), "w") as f:
            json.dump(dict(status=status, **more), f)

    def calls(self):
        with open(os.path.join(self.dir, "calls")) as f:
            return f.read().splitlines()

    def test_states(self):
        for status, expected in ((None, "stopped"), ({"BackendState": "Stopped"}, "stopped"),
                                 ({"BackendState": "NeedsLogin"}, "signin"), (RUNNING, "ready")):
            self.state(status)
            self.assertEqual(phone.tailscale(8785)["state"], expected)
        with patch.object(phone, "_program", lambda: None):
            self.assertEqual(phone.tailscale(8785)["state"], "missing")

    def test_ready_details(self):
        self.state({**RUNNING, "Peer": {"k": {"OS": "android"}}}, serve=served(8785))
        found = phone.tailscale(8785)
        self.assertEqual((found["ip"], found["name"], found["https"], found["phone"]),
                         ("100.88.1.2", "desk.tail1.ts.net", "https://desk.tail1.ts.net", True))

    def test_another_served_program_is_left_alone(self):
        self.state(RUNNING, serve=served(3000))
        self.assertEqual((phone.tailscale(8785)["https"], phone.tailscale(8785)["https_taken"]), (None, True))
        with self.assertRaisesRegex(ValueError, "left it alone"):
            phone.act("https", 8785)
        self.assertNotIn("serve --bg 8785", self.calls())

    def test_https(self):
        self.state(RUNNING)
        self.assertEqual(phone.act("https", 8785), {})
        self.assertIn("serve --bg 8785", self.calls())
        self.state(RUNNING, serve_exit=1, serve_says="Serve is not enabled on your tailnet.\nTo enable, visit:\n\n https://login.tailscale.com/f/serve?node=n1")
        self.assertEqual(phone.act("https", 8785), {"open": "https://login.tailscale.com/f/serve?node=n1"})
        self.state(RUNNING, serve_exit=1, serve_says="Access denied: serve config denied")
        with patch.object(phone, "LINUX", True), self.assertRaisesRegex(ValueError, "--operator="):
            phone.act("https", 8785)

    def test_sign_in_returns_while_tailscale_waits(self):
        self.state({"BackendState": "NeedsLogin"}, wait=2)
        self.assertEqual(phone.act("signin", 8785), {"open": "https://login.tailscale.com/a/abc123"})


class PhoneServerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = App(folder.name, 0)
        self.addCleanup(self.app.shutdown)
        self.app.start("127.0.0.1")
        self.c = Client(self.app.port)
        self.enterContext(patch.object(phone, "_program", lambda: None))

    def test_only_the_pc_sees_the_code_and_the_pc_can_prove_itself(self):
        nonce = "0123456789abcdef" * 2
        self.assertEqual(self.c.get("/pair/check?n=" + nonce)[0], 404)  # phone access is off
        self.assertIsNone(self.c.get("/api/phone")[1]["pair"])
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.app.store.set_setting("remote_port", s.getsockname()[1])
        self.assertEqual(self.c.req("PUT", "/api/settings", {"remote_enabled": True})[0], 200)
        port, token = self.app.remote_port(), self.app.store.remote_token()
        with patch("core.server.lan_addresses", lambda: ["192.168.1.42"]):
            pair = self.c.get("/api/phone")[1]["pair"]
        self.assertEqual(pair["link"], f"http://192.168.1.42:{port}/pair?code={token}")
        self.assertIn("<svg", pair["qr"])
        status, answer = Client(port, host="192.168.1.42").get("/pair/check?n=" + nonce)
        self.assertEqual((status, answer), (200, {"proof": hmac.new(token.encode(), b"automata-pair:" + nonce.encode(), "sha256").hexdigest()}))
        self.assertEqual(Client(port, host="192.168.1.42").get("/pair/check?n=short")[0], 404)
        paired = Client(port, host="192.168.1.42", token=token)
        self.assertEqual(paired.get("/api/phone")[0], 403)
        self.assertEqual(paired.post("/api/phone", {"action": "https"})[0], 403)

    def test_addresses_a_phone_can_reach(self):
        ips = {"127.0.0.1", "172.17.0.1", "172.18.0.1", "10.0.0.5", "192.168.1.42", "100.88.1.2"}
        self.assertEqual(reachable(ips, "192.168.1.42"), ["100.88.1.2", "192.168.1.42", "10.0.0.5"])
        self.assertEqual(reachable({"172.17.0.1"}, "172.20.1.9"), ["172.20.1.9"])  # a real 172.16-31 network
        self.assertEqual(reachable({"127.0.1.1"}, None), [])

    def test_errors_are_readable(self):
        status, answer = self.c.post("/api/phone", {"action": "https"})
        self.assertEqual((status, answer["error"]), (400, "Tailscale isn't installed on this PC."))


if __name__ == "__main__":
    unittest.main()
