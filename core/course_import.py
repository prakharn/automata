"""Find and import course material from connected programs: an LMS, Classroom, shared Drive folders.

A connector takes part by offering the tools in connectors.LEARN. A Learn course keeps a list of
linked sources, and which files it took from each in which version, so later checks can point out
only what's new.
"""
from pathlib import Path
import re
import threading
import time
import xml.etree.ElementTree as ET
import zipfile

from . import learn, providers
from .connectors import ConnectorError
from .store import new_id

MAX_FILES = 400
MAX_LINKS = 40
UNREADABLE = {".xlsx", ".xls", ".xlsm", ".doc", ".odt", ".odp", ".mp4", ".mkv", ".avi", ".mov", ".webm", ".mp3", ".wav",
              ".m4a", ".exe", ".iso", ".gz", ".tar", ".gif", ".svg"}
# Mark lists, seating plans and similar: not study material, and they can name other students.
ADMIN = re.compile(r"\bmarks?\b|seating|\bre ?check|(?:quiz|paper|script)(?: \d+)? distribution|room allocation|roll number|"
                   r"class cancel|attendance|intimation")
BAD_FILE = (ValueError, OSError, zipfile.BadZipFile, ET.ParseError, UnicodeDecodeError)


def link_of(course, connector, remote):
    return next((x for x in course["links"] if x["connector"] == connector and str(x["course"]) == str(remote)), None)


def available(hub, store, mail=False):
    """Every course the connected programs offer."""
    found, problems, sources = [], [], hub.sources(store)
    for row in sources:
        try:
            data = hub.materials(store, row["name"], "materials_courses", {})
        except ConnectorError as exc:
            problems.append(f"{row['name']}: {exc}")
            continue
        found += [dict(connector=row["name"], id=c["id"], name=learn.clean(c.get("name"), 200))
                  for c in data.get("courses") or [] if isinstance(c, dict) and isinstance(c.get("id"), (int, str)) and c.get("name")
                  and (mail or c.get("kind") != "mail")]
    if problems and not found:
        raise ValueError(" ".join(problems))
    return dict(connected=len(sources), courses=found, problems=problems)


def files(hub, store, course, connector, remote):
    """The remote course's files, each with a state: what adding it would mean for this course."""
    if not isinstance(connector, str) or not isinstance(remote, (int, str)) or len(str(remote)) > 100:
        raise ValueError("Choose a course first.")
    data = hub.materials(store, connector, "materials_files", dict(courseid=remote))
    known = (link_of(course, connector, remote) or {}).get("files", {})
    present = {m["id"] for m in course["materials"]}
    names = {m["name"].casefold() for m in course["materials"]}
    rows = []
    for f in (data.get("files") or [])[:2000]:
        if not isinstance(f, dict) or not isinstance(f.get("id"), str) or not 0 < len(f["id"]) <= 100 or not f.get("name"):
            continue
        row = dict(id=f["id"], **{k: str(f.get(k) or "")[:240] for k in ("name", "section", "item", "folder")},
                   **{k: f[k] if isinstance(f.get(k), int) else 0 for k in ("size", "modified")})
        old = known.get(row["id"])
        if old and "Run OCR on it first" in old.get("error", "") and not old.get("materials"):
            old = None  # refused by versions that didn't read long scans; offer it again
        if old:
            row["state"] = ("passed" if old.get("passed") == row["modified"]
                            else "removed" if old.get("materials") and not present.intersection(old["materials"])
                            else "updated" if old.get("modified") != row["modified"]
                            else "skipped" if old.get("error") else "added")
            row["error"] = old.get("error", "")
        else:
            row["state"] = ("here" if row["name"].casefold() in names
                            else "unreadable" if Path(row["name"]).suffix.lower() in UNREADABLE
                            else "notice" if ADMIN.search(learn._words(Path(row["name"]).stem)) else "new")
        rows.append(row)
    return rows


def read(path, name, progress=None, stop=None, reader=None):
    """[(name, text, scanned, size)] and skipped notes for one downloaded file."""
    size = path.stat().st_size
    learn.size_check("Textbook", size)
    raw = path.read_bytes()
    if Path(name).suffix.lower() not in learn.ARCHIVES:
        body, scanned = learn.extract(name, raw, auto=True, progress=progress, stop=stop, reader=reader)
        return [(name, body, scanned, size)], []
    parts, skipped = [], []
    members, notes = learn.unpack_archive(name, raw)
    skipped += notes
    for member, data in members:
        top = Path(name).stem + "/"
        label = (member if member.startswith(top) else top + member)[-240:]
        try:
            if Path(member).suffix.lower() in learn.ARCHIVES:
                raise ValueError("archives inside archives are skipped")
            body, scanned = learn.extract(member, data, auto=True, progress=progress, stop=stop, reader=reader)
            parts.append((label, body, scanned, len(data)))
        except BAD_FILE as exc:
            if stop is not None and stop.is_set():
                raise
            skipped.append(f"{label}: {reason(exc)}")
    if not parts:
        raise ValueError("; ".join(skipped[:2]) or "The archive has no readable files.")
    return parts, skipped


def reason(exc):
    return "not a readable document" if isinstance(exc, (UnicodeDecodeError, zipfile.BadZipFile, ET.ParseError)) else str(exc)


def join(course, connector, remote, name):
    """The course's link to a source, added if it's new."""
    link = link_of(course, connector, remote)
    if not link:
        if len(course["links"]) >= MAX_LINKS:
            raise ValueError(f"A course can have up to {MAX_LINKS} linked sources.")
        link = dict(connector=connector, course=remote, files={}, since=time.time())
        course["links"].append(link)
    link["name"] = learn.clean(name, 200)
    return link


def start(courses, hub, cid, data):
    """Link the course and import the chosen files in the background."""
    store = courses.store
    connector, remote, chosen = data.get("connector"), data.get("course"), data.get("files")
    if not isinstance(chosen, list) or not chosen or not all(isinstance(i, str) for i in chosen):
        raise ValueError("Choose at least one file.")
    if len(chosen) > MAX_FILES:
        raise ValueError(f"Import up to {MAX_FILES} files at a time.")
    listed = files(hub, store, courses.get(cid), connector, remote)
    rows = [r for r in listed if r["id"] in set(chosen)]
    # New files the user saw and left unticked aren't announced again until they change.
    passed = data.get("passed") if isinstance(data.get("passed"), list) else []
    left = [r for r in listed if r["id"] in passed and r["id"] not in chosen and r["state"] in ("new", "updated")]
    if not rows:
        raise ValueError("Those files are no longer in the course. Check again.")
    profile = store.profile(data["profile"]) if isinstance(data.get("profile"), str) and data["profile"] else None
    stop = threading.Event()
    with courses.lock:
        course = courses.get(cid)
        if course["job"].get("busy"):
            raise ValueError("Wait for this course to finish generating.")
        if data.get("revision") != course["revision"]:
            raise ValueError("Course changed in another tab. Refresh before continuing.")
        link = join(course, connector, remote, data.get("name") or str(remote))
        for row in left:
            link["files"][row["id"]] = {**link["files"].get(row["id"], dict(modified=0, materials=[])), "passed": row["modified"]}
        courses.save(course)
        courses.jobs[cid] = dict(busy=True, importing=True, message="Starting", target=link["name"])
        courses.stops[cid] = stop

    background(courses, cid, stop, lambda progress: run(courses, hub, cid, connector, remote, rows, profile, stop, progress))
    return courses.get(cid)


def background(courses, cid, stop, task, then=None):
    """Run a job that shows its progress on the course. `then` runs after it ends well,
    and returns True if it started the course's next job."""
    def progress(message):
        with courses.lock:
            courses.jobs[cid] = dict(courses.jobs.get(cid, {}), message=message)

    def worker():
        try:
            result = dict(busy=False, notice=task(progress))
        except Exception as exc:
            result = dict(busy=False, error=(str(exc) or "The import failed. Try again.")[:500])
        started = False
        if then and "error" not in result and not stop.is_set():
            try:
                started = then(result["notice"])  # its own job takes over, with no idle moment between
            except Exception as exc:
                result["error"] = str(exc)[:500]
        with courses.lock:
            courses.stops.pop(cid, None)
            if not started:
                courses.jobs[cid] = result
    threading.Thread(target=worker, daemon=True, name="learn-import-" + cid).start()


def run(courses, hub, cid, connector, remote, rows, profile, stop, progress):
    store, items, skipped, seen, refused = courses.store, [], [], {}, 0
    by_model = learn.handwriting(store, profile)

    def reader(picture, stop=None):  # show pieces of each page as it is read
        text = by_model(picture, stop)
        courses.found(cid, (row["name"], text))
        return text
    for i, row in enumerate(rows, 1):
        if stop.is_set():
            break
        reading = f"Reading {i} of {len(rows)}: {row['name']}"
        progress(reading)
        try:
            got = hub.materials(store, connector, "materials_download", dict(courseid=remote, fileid=row["id"]), stop)
            path = Path(str(got.get("path") or ""))
            if not path.is_absolute() or not path.is_file():
                raise ValueError("the connector didn't save the file")
            parts, notes = read(path, row["name"], lambda note: progress(f"{reading} · {note}"), stop, by_model and reader)
            courses.found(cid, *((name, body[:200_000]) for name, body, _, _ in parts[:60]))
        except ConnectorError as exc:
            if stop.is_set():
                break
            refused += 1
            if refused >= 3 and not items:  # signed out or offline: every file would fail the same way
                raise
            skipped.append(f"{row['name']}: {exc}")
            continue  # not remembered, so the next check offers it again
        except BAD_FILE as exc:
            if stop.is_set():
                break  # not remembered, so the next check offers it again
            skipped.append(f"{row['name']}: {reason(exc)}")
            seen[row["id"]] = dict(modified=row["modified"], error=reason(exc)[:200], materials=[])
            continue
        skipped += notes
        seen[row["id"]] = dict(modified=row["modified"], materials=[])
        for name, body, scanned, size in parts:
            # The section and item names say a lot about what a file is, so sorting sees them too.
            items.append(dict(file=row["id"], title=name, name=f"{row['section']}/{row['item']}/{name}", body=body,
                              scanned=scanned, raw_size=size))
    by_name = ""
    if items:
        progress(f"Sorting {len(items)} files")
        try:
            kinds = learn.categorize_materials(profile, items) if profile else None
        except (providers.ProviderError, ValueError, KeyError, TypeError, AttributeError):
            kinds, by_name = None, f" {profile['name']} couldn't sort them, so they were sorted by name. Check the categories."
        kinds = kinds or learn.kinds_by_name(items)
    with courses.lock:
        course = courses.get(cid)
        link = link_of(course, connector, remote)
        if not link:
            raise ValueError("That source was unlinked while its files were being read.")
        with store.transaction():
            for fid in seen:  # a newer version replaces the old one
                for mid in link["files"].get(fid, {}).get("materials", []) if seen[fid].get("error") is None else []:
                    store._exec("DELETE FROM materials WHERE id=? AND course=?", (mid, cid))
            for item, kind in zip(items, kinds if items else []):
                mid = new_id()
                seen[item["file"]]["materials"].append(mid)
                store._exec("INSERT INTO materials VALUES(?,?,?,?,?,?)",
                            (mid, cid, learn.clean(item["title"], 240), kind, item["body"], int(item["scanned"])))
            for fid, record in seen.items():
                if record.get("error"):  # keep the older version if the new one can't be read
                    record["materials"] = link["files"].get(fid, {}).get("materials", [])
            link["files"].update(seen)
            if items:
                course["dirty"] = bool(course["topics"])
            courses.save(course)
    notice = f"Added {len(items)} file{'' if len(items) == 1 else 's'} from {link['name']}." + by_name
    if stop.is_set():
        notice = "Stopped. " + notice
    if skipped:
        notice += f" Skipped {len(skipped)}: " + "; ".join(skipped[:6]) + ("; …" if len(skipped) > 6 else "")
    return notice


# -- finding a course's sources --------------------------------------------

CODE = re.compile(r"\b([A-Z]{2,5}(?:\s*/\s*[A-Z]{2,5})*)?[\s_-]*([A-Z]\d{3})[A-Z]?\b")
BARE = re.compile(r"\b([A-Z]{2,5})[\s_-]*(\d{3})\b")  # a code typed without its letter: "math 343" for MATH F343
MINOR = {"introduction", "intro", "to", "and", "of", "the", "for", "in", "a", "an", "on", "course", "with", "i", "ii", "iii"}


def codes(name):
    """Course codes such as MATH F311 as {("MATH", "F311")}; the department is "" when it isn't given."""
    return {(d.strip(), m[2]) for m in CODE.finditer(name.upper()) for d in (m[1] or "").split("/")}


def _tokens(name):
    return [w for w in learn._words(re.sub(CODE, " ", name)).split() if w not in MINOR and not w.isdigit()]


def _slip(a, b):
    """One extra, missing or swapped letter in a long word, such as "differrential". A different
    letter doesn't count: macroeconomics isn't microeconomics."""
    short, long = sorted((a, b), key=len)
    if len(short) < 7 or short[0] != long[0]:
        return False
    if len(long) == len(short) + 1:
        return any(long[:i] + long[i + 1:] == short for i in range(len(long)))
    return len(long) == len(short) and any(a[:i] + a[i + 1] + a[i] + a[i + 2:] == b for i in range(len(a) - 1))


def _same(a, b):
    short, long = sorted((a, b), key=len)
    return a == b or (len(short) >= 4 and long.startswith(short)) or _slip(a, b)


def _initials(words, text):
    """Is `text` (or a word in it) the initials of these words, such as OOP or DSA?"""
    short = "".join(w[0] for w in words).upper()
    return len(short) >= 2 and short in re.split(r"[^A-Za-z]+", text if len(short) == 2 else text.upper())


def matches(names, label):
    """Does a course or folder called `label` belong to the course known by `names`?"""
    theirs = codes(label)
    for name in names:
        ours = codes(name)
        if any(n == m and (not d or not e or d == e) for d, n in ours for e, m in theirs):
            return True
        bare = set(BARE.findall(name.upper()))  # before the next check, which reads MATH343 as MAT H343
        if any(n[1:] == digits and (not d or d == dept) for dept, digits in bare for d, n in theirs):
            return True
        if ours and theirs:
            continue  # both have codes and they differ
        if bare and all(w.upper() in {dept for dept, _ in bare} for w in _tokens(name)):
            continue  # "math" alone would fit every maths folder
        want, got = _tokens(name), _tokens(label)
        strong = sum(any(_same(w, g) for g in got) for w in want)
        if strong and (strong == len(want) or strong >= 2 and all(  # "Computer Science" as "COMPUTER SC"
                any(_same(w, g) or w.startswith(g) and len(g) > 1 for g in got) for w in want)):
            return True
        if _initials(want, label) or _initials(got, name):
            return True
    return False


def ask_matches(profile, name, options):
    """Let the model point out matches that rules miss, such as nicknames."""
    if not profile or not options:
        return []
    goal = ("Which of these numbered course or folder names hold material for the given university course? "
            "Include nicknames and abbreviations, but check what each one stands for. "
            "If a folder fits, give only that folder, not the ones inside it. "
            "Leave out other courses, even related ones. Return an empty list if none fit.")
    data = dict(course=name, names={i: o["name"] for i, o in enumerate(options[:400])})
    try:
        answer = learn.generate(profile, goal, learn.obj(matches=learn.array(learn.INT)), learn.json.dumps(data, ensure_ascii=False),
                                options={"effort": "low"})  # without thinking it took PoE for PDE
        picked = {n for n in learn.items(answer, "matches") if isinstance(n, int) and 0 <= n < len(options)}
    except (providers.ProviderError, ValueError, TypeError, AttributeError):
        return []
    return [options[n] for n in sorted(picked)][:6]


def drive_folders(hub, store):
    """Folders inside every Drive link the user added in Learn, as options to match."""
    options, problems = [], []
    readers = hub.sources(store, "materials_folders")
    for drive in (store.settings().get("learn_sources") or {}).get("drives", []):
        if not readers:
            problems.append("Drive folders need the Google connector.")
            break
        try:
            data = hub.materials(store, readers[0]["name"], "materials_folders", dict(link=drive["url"]))
        except ConnectorError as exc:
            problems.append(f"{drive['name']}: {exc}")
            continue
        top = str(data.get("name") or drive["name"])[:200]
        options.append(dict(connector=readers[0]["name"], id=str(data.get("id")), name=top, path=top))
        options += [dict(connector=readers[0]["name"], id=f["id"], name=f"{top}/{f['path']}"[-200:], path=f"{top}/{f['path']}")
                    for f in data.get("folders") or [] if isinstance(f, dict) and isinstance(f.get("id"), str) and f.get("path")]
        if data.get("truncated"):
            problems.append(f"{top} is very large, so only part of it was searched.")
    return options, problems


def find(hub, store, name, profile=None, progress=lambda message: None):
    """Sources for a course: ([{connector, id, name}], words for mail, problems)."""
    progress("Looking through your LMS and Classroom courses")
    data = available(hub, store, mail=True)
    problems, courses = list(data["problems"]), data["courses"]
    mail = [c for c in courses if str(c["id"]) == "mail"]
    courses = [c for c in courses if c not in mail]
    found = [c for c in courses if matches([name], c["name"])] or ask_matches(profile, name, courses)
    names = [name, *(c["name"] for c in found)]
    if any(codes(n) for n in names):  # codes are exact, so use them for the rest
        found += [c for c in courses if c not in found and any(codes(c["name"]) & codes(n) for n in names)]
    progress("Looking through your Drive folders")
    options, trouble = drive_folders(hub, store)
    problems += trouble
    folders = [o for o in options if matches(names, o["path"].rsplit("/", 1)[-1])]
    if not folders and options:
        folders = ask_matches(profile, " / ".join(names), [o for o in options if o["path"].count("/") <= 4])
    top = [f for f in folders if not any(f is not g and f["path"].startswith(g["path"] + "/") for g in folders)]
    found += [dict(connector=f["connector"], id=f["id"], name=f["name"]) for f in top[:12]]
    words = {f"{d} {n}".strip() for one in names for d, n in codes(one)}
    words |= {" ".join(re.sub(CODE, " ", one).split()).strip(" -/") for one in names}
    return found, mail, sorted(w for w in words if len(w) > 3)[:12], problems


def gather(courses, hub, cid, profile, stop, progress, chosen=None):
    """Link every source found for a course and import its new files."""
    store = courses.store
    name = courses.get(cid)["name"]
    found, mail, words, problems = find(hub, store, name, profile, progress)
    with courses.lock:
        course = courses.get(cid)
        for source in found:
            join(course, source["connector"], source["id"], source["name"])
        for source in mail:
            join(course, source["connector"], source["id"], source["name"])["words"] = words
        courses.save(course)
    added, notes, taken, room = [], [], set(), MAX_FILES
    for source in found:
        if stop.is_set():
            break
        progress(f"Listing files in {source['name']}")
        try:
            rows = files(hub, store, courses.get(cid), source["connector"], source["id"])
        except (ConnectorError, ValueError) as exc:
            problems.append(f"{source['name']}: {exc}")
            continue
        fresh = [r for r in rows if r["state"] == "new" and (r["name"].casefold(), r["size"]) not in taken]
        taken |= {(r["name"].casefold(), r["size"]) for r in fresh}
        if len(fresh) > room:
            problems.append(f"{source['name']}: {len(fresh) - room} files left out; import more in Materials.")
        fresh, room = fresh[:room], room - min(room, len(fresh))
        if fresh:
            try:
                notes.append(run(courses, hub, cid, source["connector"], source["id"], fresh, profile, stop, progress))
            except (ConnectorError, ValueError) as exc:
                problems.append(f"{source['name']}: {exc}")
        added.append(source["name"])
    if not found:
        notes.append(f"Nothing matching “{name}” was found." if available(hub, store)["connected"] else
                     "No sources are connected yet. Add your connectors in Settings → Add-ons → Connectors.")
    return " ".join(notes + problems)


def handle(courses, hub, cid, data):
    store, action = courses.store, data.get("action")
    if action == "courses":
        return available(hub, store)
    if action == "folder":
        readers = hub.sources(store, "materials_folders")
        if not readers:
            raise ValueError("Drive folders need the Google connector. Add it in Settings → Add-ons → Connectors.")
        found = hub.materials(store, readers[0]["name"], "materials_folders", dict(link=data.get("link")))
        return dict(connector=readers[0]["name"], id=found.get("id"), name=found.get("name"))
    if action == "files":
        return dict(files=files(hub, store, courses.get(cid), data.get("connector"), data.get("course")))
    if action == "import":
        return start(courses, hub, cid, data)
    if action == "stop":
        with courses.lock:
            if cid in courses.stops:
                courses.stops[cid].set()
        return dict(ok=True)
    if action == "unlink":
        with courses.lock:
            course = courses.get(cid)
            if course["job"].get("busy"):
                raise ValueError("Wait for the import to finish.")
            link = link_of(course, data.get("connector"), data.get("course"))
            course["links"] = [x for x in course["links"] if x is not link]
            courses.save(course)
            return courses.get(cid)
    raise ValueError("Unknown import action.")
