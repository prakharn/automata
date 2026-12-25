"""Learn's checks while Automata is closed: `python automata.py --check`, meant for a timer.

One run gives due reminders and, when a check is due, looks at every linked course, then exits.
It leaves everything to Automata when that is open. Nothing here prints course or mail text,
because a timer's output ends up in the system log.
"""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import time

try:
    import fcntl
except ImportError:  # Windows: no locks, so don't schedule this there
    fcntl = None

RECENT = 2 * 86400


def hold(path, shared=False, wait=False):
    """An open file holding a lock on `path`, or None if another process has it. Closing it lets go."""
    handle = open(path, "a")
    if fcntl:
        try:
            fcntl.flock(handle, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            handle.close()
            return None
    return handle


def app_lock(data_dir):
    """Held by Automata for as long as it is open."""
    return hold(os.path.join(data_dir, "automata.lock"), shared=True, wait=True)


def check_lock(store):
    """Held during a check, so the app and the timer never do the same one twice."""
    return hold(store.path + ".check.lock") if store.path != ":memory:" else open(os.devnull)


def seen(store):
    """Whether the timer has run lately."""
    row = store._row("SELECT value FROM meta WHERE key='learn_background'")
    return bool(row and time.time() - float(row["value"]) < RECENT)


def run(data_dir):
    """Returns one line saying what happened."""
    if not fcntl:
        return "Background checks aren't supported on this system."
    paths = [p for name in ("automata.db", "engram.db") if (p := Path(data_dir, name)).is_file()]
    if not paths:
        return "Nothing to check yet."
    probe = hold(os.path.join(data_dir, "automata.lock"))
    if not probe:
        return "Automata is open and does its own checks."
    probe.close()  # not kept: Automata may start during a check
    # Opening the store updates its tables, so look first and leave an unused one alone.
    with closing(sqlite3.connect(paths[0].resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='learn_events'").fetchone():
            return "Learn has no linked courses yet."

    from . import connectors, learn, study_plan
    from .store import Store
    store, hub = Store(str(paths[0])), connectors.Connectors()
    try:
        store._exec("INSERT OR REPLACE INTO meta VALUES('learn_background',?)", (str(time.time()),))
        watcher = study_plan.Watcher(learn.Courses(store), hub)
        watcher.remind()
        watcher.folder()
        if not watcher.due():
            return "No check is due."
        result = watcher.check()
        return f"Checked: {len(result['lines'])} updates, {len(result['problems'])} problems."
    finally:
        hub.close()
        store.db.close()
