"""Locate an installed Chromium browser for sessions, rendering, tests and PDF export."""

import os
from pathlib import Path
import shutil


def executable():
    names = ("chromium", "google-chrome")
    if os.name == "nt":
        names += ("chrome", "msedge")
    for name in names:
        if path := shutil.which(name):
            return path
    if os.name != "nt":
        return None
    for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        if os.environ.get(key):
            for suffix in (
                "Google/Chrome/Application/chrome.exe",
                "Microsoft/Edge/Application/msedge.exe",
            ):
                path = Path(os.environ[key]) / suffix
                if path.is_file():
                    return str(path)
    return None
