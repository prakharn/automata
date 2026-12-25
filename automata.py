"""Start Automata: python automata.py [--port 8785] [--data DIR] [--no-browser | --chromium | --software | --check]"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
import threading
import webbrowser


def app_runtime():
    """Choose only an interpreter shipped with this app or created beside this script."""
    root = Path(__file__).resolve().parent
    candidates = (("runtime/python.exe", ".venv/Scripts/python.exe") if os.name == "nt"
                  else (".venv/bin/python", ".venv/bin/python3"))
    return next((root / name for name in candidates
                 if (root / name).is_file() and os.access(root / name, os.X_OK)), None)


def select_runtime():
    python = app_runtime()
    if not python:
        return
    # Compare prefixes, not resolved executables. Linux venv binaries are usually symlinks.
    bundled = python.parent.name == "runtime"
    if (bundled and Path(sys.executable) == python) or (
            not bundled and Path(sys.prefix).resolve() == python.parent.parent.resolve()):
        return
    marker = "AUTOMATA_BOOTSTRAP_PID"
    if os.environ.get(marker) == str(os.getpid()):
        raise SystemExit(f"Cannot activate Automata runtime at {python}. Recreate the app environment.")
    env = os.environ.copy()
    for name in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV"):
        env.pop(name, None)
    env[marker] = str(os.getpid())
    args = [str(python), "-B", "-u", str(Path(__file__).resolve()), *sys.argv[1:]]
    if os.name == "nt":
        # Windows emulates exec by spawning a new process with a different PID.
        env[marker] = "windows"
        if os.environ.get(marker) == "windows":
            raise SystemExit(f"Cannot activate Automata runtime at {python}.")
    os.execve(python, args, env)


def default_data_dir() -> str:
    if os.environ.get("LOCALAPPDATA"):
        legacy = os.path.join(os.environ["LOCALAPPDATA"], "Engram Automata")  # before the rename
        current = os.path.join(os.environ["LOCALAPPDATA"], "Automata")
        return legacy if os.path.isdir(legacy) and not os.path.exists(current) else current
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), ".data")


def chromium_command(url, data_dir, software=False):
    from core.chromium import executable
    import shutil
    exe = executable() or shutil.which("chromium-browser") or "chromium"
    if not software:
        return [exe, url]
    # Chromium forwards URLs to a running instance with the same profile,
    # ignoring new process switches. Keep this profile separate and persistent.
    profile = os.path.join(data_dir, "software-browser")
    return [exe, f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
            "--disable-gpu", "--disable-gpu-compositing", "--disable-accelerated-2d-canvas",
            url + "/?software=1"]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Automata chat workspace")
    parser.add_argument("--port", type=int, default=int(os.environ.get("AUTOMATA_PORT", 8785)))
    parser.add_argument("--data", default=os.environ.get("AUTOMATA_DATA") or default_data_dir(),
                        help="database folder (.data on Linux, %%LOCALAPPDATA%%\\Automata on Windows)")
    browser = parser.add_mutually_exclusive_group()
    browser.add_argument("--no-browser", action="store_true", help="don't open a browser window")
    browser.add_argument("--chromium", action="store_true", help="open Chromium instead of the system browser")
    browser.add_argument("--software", action="store_true",
                         help="use a separate Chromium profile with software rendering")
    browser.add_argument("--check", action="store_true",
                         help="run Learn's reminders and checks once if they are due, then exit (for a timer)")
    args = parser.parse_args(argv)

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if args.check:
        from core import background
        print(background.run(os.path.abspath(args.data)))
        return 0
    from core.server import App

    app = App(os.path.abspath(args.data), args.port)
    try:
        app.start()
    except OSError as e:
        print(f"Automata couldn't use port {args.port}: {e.strerror or e}.")
        print(f"Is Automata already running? Open http://localhost:{args.port} or start with --port 8795.")
        return 1
    url = f"http://localhost:{app.port}"
    print(f"Automata is running at {url}")
    print(f"Data: {app.data_dir}")
    print("Close this window (or press Ctrl+C) to stop it.")
    if args.chromium or args.software:
        try:
            if args.software:
                print("Software rendering enabled. This browser profile has separate preferences and drafts.")
            subprocess.Popen(chromium_command(url, app.data_dir, args.software),
                             stdout=subprocess.DEVNULL)
        except OSError as e:
            print(f"Could not start Chromium ({e}). Open {url} manually.")
    elif not args.no_browser:
        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
    stop = threading.Event()
    try:
        while not stop.wait(1):
            pass
    except KeyboardInterrupt:
        print("\nStopping Automata…")
    finally:
        app.shutdown()
    return 0


if __name__ == "__main__":
    select_runtime()
    print(f"Automata runtime: {sys.executable}", flush=True)
    sys.exit(main())
