"""A folder on this PC that Learn watches: save a paper or handout there and it joins the right course.

The course comes from a code or name in the file's name, then its subfolder, then a code near the top of
its text. A file that fits no course, or several, waits for the user to choose. Files are only read:
nothing in the folder is moved, changed or deleted, and removing one there leaves its copy in Learn."""
import os
from pathlib import Path
import re
import time

from . import course_import, learn, providers
from .store import new_id

SETTLE = 10        # seconds a file must be left alone, so half-finished downloads aren't read
MOST = 500         # files looked at in the folder
BATCH = 40         # files read in one go, so the rest of the app isn't held up
PARTIAL = {".part", ".partial", ".crdownload", ".download", ".tmp", ".opdownload"}
KEY = "learn_folder"


# -- what is remembered ---------------------------------------------------------

def records(store):
    """{path in the folder: {size, at, state, course, materials, note, codes}}. States: added, here, ask, failed, ignored."""
    row = store._row("SELECT value FROM meta WHERE key=?", (KEY,))
    return learn.json.loads(row["value"]) if row else {}


def remember(store, path, record):
    with store.transaction():
        rows = records(store)
        rows[path] = record
        store._exec("INSERT OR REPLACE INTO meta VALUES(?,?)", (KEY, learn.json.dumps(rows)))


def materials(store):
    """Every material that came from the folder."""
    return {mid for r in records(store).values() for mid in r.get("materials", [])}


def choose(store, value):
    """Check the folder the user typed, making it if it's new. "" stops watching."""
    text = str(value or "").strip()
    if not text:
        return ""
    path = Path(text).expanduser()
    if not path.is_absolute():
        raise ValueError("Give the whole path, such as ~/Downloads/h4u.")
    path = Path(os.path.normpath(path))
    home, data = Path.home(), Path(store.path).resolve().parent if store.path != ":memory:" else None
    if home.is_relative_to(path) or path.resolve() == home.resolve():
        raise ValueError("Choose a folder just for course files, not your home folder.")
    if data and (path.resolve().is_relative_to(data) or data.is_relative_to(path.resolve())):
        raise ValueError("That folder holds Automata's own data. Choose another.")
    if not path.exists():
        if not path.parent.is_dir():
            raise ValueError(f"There is no folder {path.parent}.")
        path.mkdir()
    if not path.is_dir() or not os.access(path, os.R_OK | os.X_OK):
        raise ValueError("Automata can't read that folder.")
    return str(path)


# -- which course -------------------------------------------------------------------

def readable(name):
    """Underscores join words for the matching rules, so CSF211_midsem needs them opened up."""
    return re.sub(r"[_+.]+", " ", name)


def fits(names, label):
    """Does something called `label` belong to the course known by `names`? Stricter than course_import.matches,
    which picks from course titles: file names also hold words such as "midsem" and "sample"."""
    theirs, got = course_import.codes(label), course_import._tokens(label)
    ours = {c for name in names for c in course_import.codes(name)}
    if ours and theirs:  # both have codes, so those decide
        return any(n == m and (not d or not e or d == e) for d, n in ours for e, m in theirs)
    for name in names:
        want = course_import._tokens(name)
        strong = sum(any(course_import._same(w, g) for g in got) for w in want)
        if strong and strong >= min(2, len(want)) or course_import._initials(want, label):
            return True
    return False


def known(courses):
    """[(id, names)] for every course; linked sources often carry the code that the course's own name lacks."""
    found = []
    for row in courses.listing():
        links = courses.get(row["id"])["links"]
        found.append((row["id"], [row["name"], *(x["name"] for x in links if str(x["course"]) != "mail" and course_import.codes(x["name"]))]))
    return found


def course_for(options, path, codes=()):
    """The one course a file belongs to, or None. The file's own name counts most, then the nearest folder, then its text."""
    parts = Path(path).parts
    for label in [readable(Path(parts[-1]).stem), *(readable(p) for p in reversed(parts[:-1]))]:
        hits = [cid for cid, names in options if fits(names, label)]
        if len(hits) == 1:
            return hits[0]
        if hits or course_import.codes(label):
            return None  # several fit, or it names a course that isn't in Learn: don't guess from weaker hints
    hits = {cid for cid, names in options for code in codes if fits(names, " ".join(code).strip())}
    return hits.pop() if len(hits) == 1 else None


# -- looking --------------------------------------------------------------------------

def listing(root):
    """([(path, size, modified)], whether some were left out). Links are not followed out of the folder."""
    found = []
    for folder, folders, names in os.walk(root):
        folders[:] = sorted(f for f in folders if not f.startswith(".") and not Path(folder, f).is_symlink())
        for name in sorted(names):
            path = Path(folder, name)
            if name.startswith((".", "~$")) or path.suffix.lower() in PARTIAL or path.is_symlink():
                continue
            try:
                info = path.stat()
            except OSError:
                continue
            if not path.is_file() or not info.st_size or time.time() - info.st_ctime < SETTLE \
                    or any(Path(str(path) + end).exists() for end in (".part", ".crdownload")):
                continue
            if len(found) >= MOST:
                return found, True
            found.append((str(path.relative_to(root)), info.st_size, info.st_mtime_ns // 10**6))
    return found, False


def sort_out(store, profile, items):
    """Material types. File text goes to a model only on this PC."""
    if profile and providers.trusted_local(profile):
        try:
            return learn.categorize_materials(profile, items)
        except (providers.ProviderError, ValueError, KeyError, TypeError, AttributeError):
            pass
    return learn.kinds_by_name(items)


def take(courses, root, path, size, at, cid=None, profile=None, options=None, stop=None):
    """Read one file and add it to its course. Returns its record."""
    store, old = courses.store, records(courses.store).get(path) or {}
    record = dict(size=size, at=at, found=time.time(), course="", materials=[], note="", codes=[])
    if Path(path).suffix.lower() in course_import.UNREADABLE:
        return {**record, "state": "failed", "note": "Learn can't read this kind of file"}
    file = Path(root, path)
    if not file.resolve().is_relative_to(Path(root).resolve()):
        return {**record, "state": "failed", "note": "it is outside the folder"}
    try:
        parts, skipped = course_import.read(file, Path(path).name, stop=stop, reader=learn.handwriting(store, profile))
    except course_import.BAD_FILE as exc:
        return {**record, "state": "failed", "note": course_import.reason(exc)[:200], "materials": old.get("materials", []), "course": old.get("course", "")}
    record["codes"] = [list(c) for c in sorted(course_import.codes(readable(parts[0][1][:600])))][:4]
    present = {c for c, _ in options if c} if options is not None else {r["id"] for r in courses.listing()}
    cid = cid or (old.get("course") if old.get("course") in present else None) or course_for(options or known(courses), path, record["codes"])
    if not cid:
        return {**record, "state": "ask"}
    items = [dict(title=name, name=f"{Path(path).parent}/{name}" if len(Path(path).parts) > 1 else name, body=body, scanned=scanned, raw_size=n)
             for name, body, scanned, n in parts]
    kinds = sort_out(store, profile, items)
    while True:
        with courses.lock:
            course = courses.get(cid)
            if not course["job"].get("busy"):
                mine = [m for m in old.get("materials", []) if old.get("course") == cid]
                with store.transaction():
                    for mid in mine:  # a newer version replaces the old one
                        store._exec("DELETE FROM materials WHERE id=? AND course=?", (mid, cid))
                    for item, kind in zip(items, kinds):
                        if store._row("SELECT id FROM materials WHERE course=? AND body=?", (cid, item["body"])):
                            continue  # the same text is there already, maybe from the LMS or Drive
                        record["materials"].append(new_id())
                        store._exec("INSERT INTO materials VALUES(?,?,?,?,?,?)", (record["materials"][-1], cid, learn.clean(item["title"], 240),
                                                                                kind, item["body"], int(item["scanned"])))
                    if record["materials"] or mine:
                        course["dirty"] = bool(course["topics"])
                        courses.save(course)
                break
        if stop is None or stop.wait(1):  # the course is being built: wait for it, unless Automata is closing
            raise ValueError("Wait for this course to finish generating.")
    kept = sorted({k for i, k in zip(items, kinds)})
    return {**record, "course": cid, "state": "added" if record["materials"] else "here", "kind": ", ".join(kept[:3]),
            "note": "; ".join(skipped)[:200] if record["materials"] else "already in this course"}


def scan(courses, root, profile=None, stop=None):
    """Take in what's new. Returns ([(course id, path, record)] added, [paths that need a course], problem)."""
    store, added, asks = courses.store, [], []
    if not Path(root).is_dir():
        return [], [], f"The folder {root} is missing. Learn will pick it up again when it's back."
    files, cut = listing(root)
    before, options, left = records(store), known(courses), 0
    for path, size, at in files:
        if stop is not None and stop.is_set():
            break
        old = before.get(path)
        same = old and (old["size"], old["at"]) == (size, at)
        # A file without a course is looked at again only once one fits it, such as a course made since.
        waiting = old and (old["state"] == "ask" or old["state"] in ("added", "here") and old["course"] not in {c for c, _ in options})
        if same and not (waiting and course_for(options, path, old.get("codes", []))):
            continue
        if left >= BATCH:
            break
        left += 1
        try:
            record = take(courses, root, path, size, at, None, profile, options, stop)
        except (ValueError, OSError):
            continue  # its course is busy or was just deleted: next look
        remember(store, path, record)
        if record["state"] == "added":
            added.append((record["course"], path, record))
        elif record["state"] == "ask" and not same:
            asks.append(path)
    return added, asks, f"Only the first {MOST} files in {root} are looked at." if cut else ""


def assign(courses, root, path, cid, profile=None):
    """The user's choice for a file: a course, or "" to leave it out."""
    store, old = courses.store, records(courses.store).get(str(path))
    if not old:
        raise ValueError("That file is no longer listed.")
    if not cid:
        remember(store, path, {**old, "state": "ignored"})
        return None
    courses.get(cid)
    file = Path(root, path)
    if not root or not file.is_file():
        raise ValueError("That file is no longer in the folder.")
    info = file.stat()
    record = take(courses, root, path, info.st_size, info.st_mtime_ns // 10**6, cid, profile)
    remember(store, path, record)
    if record["state"] == "failed":
        raise ValueError(f"{path}: {record['note']}")
    return record


def view(store, root):
    """What Learn's page shows about the folder."""
    names = {c["id"]: c["name"] for c in store._rows("SELECT id,name FROM courses ORDER BY name")}
    rows = [dict(path=p, state=r["state"], note=r.get("note", ""), kind=r.get("kind", ""), course=names.get(r.get("course"), ""), at=r.get("found", 0),
                 code=next((" ".join(c).strip() for c in [*sorted(course_import.codes(readable(p)), reverse=True), *r.get("codes", [])]), ""))
            for p, r in records(store).items() if r["state"] != "ignored"] if root else []
    rows.sort(key=lambda r: -r["at"])
    return dict(path=root, courses=[dict(id=i, name=n) for i, n in names.items()], ask=[r for r in rows if r["state"] == "ask"][:50],
                failed=[r for r in rows if r["state"] == "failed"][:20], added=[r for r in rows if r["state"] in ("added", "here") and r["course"]][:20])
