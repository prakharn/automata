"""Phone access: one QR code with every address of this PC, and Tailscale set up with buttons.

A phone on the same Wi-Fi needs nothing else. Tailscale makes the PC reachable from anywhere, and its
`serve` adds HTTPS, which browsers require before they keep a copy of the app for when the PC is off.
"""
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from urllib.parse import quote

from . import qr

LINUX = sys.platform.startswith("linux")
_PLACES = (r"C:\Program Files\Tailscale\tailscale.exe", "/Applications/Tailscale.app/Contents/MacOS/Tailscale")
_LINK = re.compile(r"https://login\.tailscale\.com/\S+")


def _program():
    return shutil.which("tailscale") or next((p for p in _PLACES if os.path.isfile(p)), None)


def _run(args, timeout=8):
    """(exit code, output) of a command; exit code None when it had to be stopped."""
    hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        done = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=timeout, encoding="utf-8", errors="replace", **hidden)
        return done.returncode, done.stdout.strip()
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or b""
        return None, (out.decode("utf-8", "replace") if isinstance(out, bytes) else out).strip()
    except OSError as exc:
        return 1, str(exc)


def _json(args):
    code, out = _run(args)
    start = out.find("{")
    try:
        value = json.loads(out[start:]) if code == 0 and start >= 0 else None
    except ValueError:
        value = None
    return value if isinstance(value, dict) else None


def _served(program, port):
    """(HTTPS address that leads to Automata, whether something else uses the HTTPS port)."""
    web = (_json([program, "serve", "status", "--json"]) or {}).get("Web") or {}
    other = False
    for host, site in web.items():
        name, _, number = host.rpartition(":")
        if number != "443":
            continue
        target = (((site or {}).get("Handlers") or {}).get("/") or {}).get("Proxy", "")
        if re.fullmatch(rf"https?://(?:127\.0\.0\.1|localhost):{port}/?", target):
            return "https://" + name, False
        other = True
    return None, other


def tailscale(port):
    """state is missing, stopped, signin or ready."""
    program = _program()
    if not program:
        return dict(state="missing")
    info = _json([program, "status", "--json"])
    state = (info or {}).get("BackendState")
    if state in (None, "NoState", "Stopped"):
        return dict(state="stopped")
    if state != "Running":
        return dict(state="signin")
    me = info.get("Self") or {}
    https, other = _served(program, port)
    peers = [p for p in (info.get("Peer") or {}).values() if isinstance(p, dict)]
    return dict(state="ready", name=str(me.get("DNSName") or "").rstrip("."), https=https, https_taken=other,
                ip=next((ip for ip in me.get("TailscaleIPs") or [] if "." in ip), None),
                phone=any(str(p.get("OS", "")).lower() in ("android", "ios") for p in peers))


def pairing(addresses, port, code, https=None):
    """One link for every address. A browser opens the first; the Android app tries them all."""
    urls = [f"http://{ip}:{port}" for ip in addresses]
    home = [u for u in urls if not u.startswith("http://100.")]
    urls = ([https] if https else []) + home + [u for u in urls if u not in home]
    if not urls:
        return None
    # A few are plenty, and fewer squares scan more easily. Keep the Tailscale address, which is last.
    others = urls[1:] if len(urls) <= 4 else urls[1:3] + urls[-1:]
    link = f"{urls[0]}/pair?code={quote(code, safe='')}" + "".join("&alt=" + quote(u, safe="") for u in others)
    return dict(link=link, qr=qr.svg(link))


def view(app, addresses):
    settings = app.store.settings()
    net = tailscale(app.port)
    active = bool(settings.get("remote_enabled") and app.remote_server)
    return dict(tailscale=net, linux=LINUX, setup=setup_command() if LINUX else None,
                pair=pairing(addresses, app.remote_port(), app.store.remote_token(), net.get("https")) if active else None)


def setup_command():
    """What a Linux PC needs once: the service running, and this user allowed to manage it."""
    return f"systemctl enable --now tailscaled && tailscale set --operator={getpass.getuser()}"


def act(action, port):
    """Do one step. Returns {} or {"open": a tailscale.com page}; ValueError has a message for the user."""
    program = _program()
    if not program:
        raise ValueError("Tailscale isn't installed on this PC.")
    if action == "start":
        if not LINUX:
            raise ValueError("Open the Tailscale app on this PC to start it.")
        asker = shutil.which("pkexec")
        code, out = _run([asker, "sh", "-c", setup_command()], 120) if asker else (1, "")
        if code != 0:
            raise ValueError(f"Tailscale didn't start. Run this in a terminal: sudo sh -c '{setup_command()}'")
        return {}
    if action == "signin":
        return _sign_in(program)
    if action == "https":
        if _served(program, port)[1]:
            raise ValueError("Tailscale already serves something else over HTTPS on this PC. Automata left it alone.")
        return _finish(*_run([program, "serve", "--bg", str(port)], 25))
    raise ValueError("Unknown step.")


def _finish(code, out):
    link = _LINK.search(out)
    if link:  # HTTPS has to be allowed once for the Tailscale account
        return dict(open=link[0])
    if code != 0:
        if "denied" in out.lower() and LINUX:
            raise ValueError("Tailscale needs permission first. Run this in a terminal: "
                             f"sudo tailscale set --operator={getpass.getuser()}")
        raise ValueError("Tailscale couldn't do that. " + (out.splitlines()[-1][:300] if out else "It didn't answer."))
    return {}


def _sign_in(program):
    """`tailscale up` prints a sign-in page and then waits, so it keeps running until that is done."""
    args = [program, "up", "--timeout=600s"] + ([f"--operator={getpass.getuser()}"] if LINUX else [])
    hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                encoding="utf-8", errors="replace", **hidden)
    except OSError as exc:
        raise ValueError(f"Tailscale couldn't start: {exc}")
    lines, ready = [], threading.Event()

    def read():
        with proc.stdout:
            for line in proc.stdout:
                lines.append(line)
                if _LINK.search(line):
                    ready.set()
        proc.wait()
        ready.set()

    threading.Thread(target=read, daemon=True, name="tailscale-up").start()
    if not ready.wait(20):
        proc.terminate()
        raise ValueError("Tailscale didn't answer. Try again.")
    return _finish(proc.poll(), "".join(lines).strip())
