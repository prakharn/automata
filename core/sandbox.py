"""Run a short Python program the model wrote, isolated from this PC.

bubblewrap gives it a private, empty view of the system: the Python runtime read-only,
a throwaway /tmp, no home folder, no network, no other processes. CPU time, memory,
file size and output are capped. Without bubblewrap the tool is simply not offered.
"""
import os
import shutil
import subprocess
import sys

BWRAP = shutil.which("bwrap")
PYTHON = "/usr/bin/python3"
SECONDS = 20
MEMORY = 1024 * 1024 * 1024
OUTPUT = 12000
SOURCE = 20000


def available():
    return bool(BWRAP) and os.path.exists(PYTHON) and sys.platform.startswith("linux")


def _limits():
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (SECONDS, SECONDS))
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024 * 1024,) * 2)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def command():
    cmd = [BWRAP, "--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
           "--dir", "/work", "--chdir", "/work", "--unshare-all", "--die-with-parent", "--new-session",
           "--clearenv", "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/work",
           "--setenv", "PYTHONDONTWRITEBYTECODE", "1"]
    for name in ("bin", "lib", "lib64", "sbin"):  # merged-/usr systems link these into /usr
        path = "/" + name
        if os.path.islink(path):
            cmd += ["--symlink", os.readlink(path), path]
        elif os.path.isdir(path):
            cmd += ["--ro-bind", path, path]
    return cmd + [PYTHON, "-I", "-"]


def run(code):
    return run_result(code)[1]


def run_result(code):
    """Keep process status separate from arbitrary program output."""
    if not available():
        raise ValueError("the Python sandbox needs bubblewrap (bwrap) on Linux")
    if len(code) > SOURCE:
        raise ValueError(f"the program is over {SOURCE:,} characters")
    try:
        done = subprocess.run(command(), input=code.encode(), capture_output=True, timeout=SECONDS + 5,
                              preexec_fn=_limits)
    except subprocess.TimeoutExpired:
        raise ValueError(f"the program ran for over {SECONDS} seconds and was stopped") from None
    out = done.stdout.decode("utf8", "replace")
    err = done.stderr.decode("utf8", "replace")
    if done.returncode < 0 or done.returncode in (137, 152):
        err += f"\n(stopped: it went over the {SECONDS} s CPU or {MEMORY // 2**20} MB memory limit)"
    text = out + (("\n" if out and not out.endswith("\n") else "") + err if err.strip() else "")
    if len(text) > OUTPUT:
        text = text[:OUTPUT // 2] + f"\n… ({len(text) - OUTPUT:,} characters cut) …\n" + text[-OUTPUT // 2:]
    status = "" if done.returncode == 0 else f" (exit status {done.returncode})"
    if not text.strip():
        text = "(no output: use print() to show results)"
    return done.returncode, "Program output" + status + ":\n" + text
