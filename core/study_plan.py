"""Exam dates, news and background checks for Learn.

Dates come from four places: due dates the LMS or Classroom states outright, plainly worded text
(exam_dates.py, on this PC), text a model reads because the rules found nothing in it (each date must
be quoted from the text, or it's dropped), and what the user types. News are posts,
mail, deadlines and new files since the last check; the watcher looks for them while Automata runs,
and background.py does when it's closed.
"""
import calendar as months
from datetime import date, datetime, timedelta
import hashlib
import html
import os
import re
import shutil
import subprocess
import threading
import time

from . import background, course_folder, course_import, exam_dates, learn, providers
from .connectors import ConnectorError
from .store import new_id

DEFAULTS = dict(drives=[], every=6, notify=True, auto_add=False, google_calendar=False, mail=False, folder="", profile="")
EVERY = (0, 1, 3, 6, 12, 24)
KINDS = ("exam", "quiz", "deadline", "other")
BACK = 150 * 86400  # how far back a new course's posts and mail are read for dates
MONTHS = {name.lower(): i for table in (months.month_name, months.month_abbr) for i, name in enumerate(table) if name} | {"sept": 9}
DAYS = {name.lower(): i for table in (months.day_name, months.day_abbr) for i, name in enumerate(table)}
DATED = re.compile(r"\b\d{1,2}\s*[-/.]\s*\d{1,2}\b|\b\d{1,2}(?:st|nd|rd|th)?[\s,-]*(?:of\s+)?(?:" + "|".join(MONTHS) + r")\b|\b(?:"
                   + "|".join(MONTHS) + r")\.?\s+\d{1,2}\b|\b(?:today|tomorrow|tonight|" + "|".join(DAYS) + r")\b", re.I)
EXAMS = re.compile(r"\b(?:mid[- ]?sem|mid[- ]?term|compre|end[- ]?sem|exam|quiz|test|viva|evaluat|assignment|deadline|submi|due\b)", re.I)
EVENT = learn.obj(title=learn.STR, kind={"type": "string", "enum": list(KINDS)}, date=learn.STR, start=learn.STR, end=learn.STR,
                  place=learn.STR, note=learn.STR, text=learn.INT, quote=learn.STR, cancelled={"type": "boolean"})


# -- settings ---------------------------------------------------------------

def config(store):
    saved = store.settings().get("learn_sources")
    saved = saved if isinstance(saved, dict) else {}
    return {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS}}


def configure(store, data):
    cfg = config(store)
    for key in ("notify", "auto_add", "google_calendar", "mail"):
        if key in data:
            cfg[key] = data[key] is True
    if "every" in data:
        if data["every"] not in EVERY:
            raise ValueError("Choose how often to check.")
        cfg["every"] = data["every"]
    if "profile" in data:
        cfg["profile"] = data["profile"] if store.profile(str(data["profile"])) else ""
    if "folder" in data:
        cfg["folder"] = course_folder.choose(store, data["folder"])
    if "drives" in data:
        rows = data["drives"]
        if not isinstance(rows, list) or len(rows) > 20:
            raise ValueError("Add up to 20 Drive folders.")
        cfg["drives"] = [dict(url=learn.clean(d.get("url"), 500), name=learn.clean(d.get("name") or "Drive folder", 120)) for d in rows]
        for d in cfg["drives"]:
            if not re.match(r"https://drive\.google\.com/\S+$", d["url"]):
                raise ValueError("Paste a drive.google.com folder link.")
    store.set_setting("learn_sources", cfg)
    return cfg


def add_drive(hub, store, link):
    """Save a Drive folder. With Google connected, a link that can't be opened is refused right away."""
    link, name = learn.clean(link, 500), "Drive folder"
    cfg = config(store)
    if any(d["url"] == link for d in cfg["drives"]):
        raise ValueError("That folder is already in the list.")
    readers = hub.sources(store, "materials_folders")
    if readers and link.startswith("https://drive.google.com/"):
        name = hub.materials(store, readers[0]["name"], "materials_folders", dict(link=link)).get("name") or name
    configure(store, dict(drives=[*cfg["drives"], dict(url=link, name=name)]))


def route(store, course=None):
    """The model used without asking: the course's own, the one chosen for checks, or the default."""
    for pid in ((course or {}).get("profile"), config(store)["profile"], store.settings().get("default_profile")):
        profile = store.profile(pid) if pid else None
        if profile and profile.get("model"):
            return profile
    return None


def may_read(hub, store, connector, profile):
    """Mail and posts go to a cloud route only when its connector allows that, as in chats."""
    if not profile:
        return False
    row = next((r for r in hub.sources(store) if r["name"] == connector), None)
    return providers.trusted_local(profile) or bool(row and row["cloud"])


# -- dates ------------------------------------------------------------------

def _when(value):
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except ValueError:
        return None


def _clock(value):
    m = re.fullmatch(r"([01]?\d|2[0-3])[:.]([0-5]\d)", str(value or "").strip())
    return f"{int(m[1]):02}:{m[2]}" if m else ""


def _flat(text):
    return re.sub(r"\s+", " ", str(text)).strip().casefold()


def supported(day, quote, posted):
    """Does the quoted text really say this date? Models get dates wrong, and a wrong exam date is worse than none."""
    words = quote.casefold()
    for a, b in re.findall(r"\b(\d{1,2})\s*[-/.]\s*(\d{1,2})\b", words):
        if {int(a), int(b)} == {day.day, day.month} or (int(a), int(b)) == (day.day, day.month):
            return True
    names = "|".join(MONTHS)
    spoken = re.findall(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?[\s,-]*(?:of\s+)?({names})\b", words) + [
        (d, m) for m, d in re.findall(rf"\b({names})\.?\s+(\d{{1,2}})(?!\d)", words)]
    if spoken:
        return any(int(d) == day.day and MONTHS[m] == day.month for d, m in spoken)
    if f"{day.isoformat()}" in words:
        return True
    if not posted:
        return False
    base = date.fromtimestamp(posted)
    if re.search(r"\b(?:today|tonight)\b", words) and day == base or "tomorrow" in words and day == base + timedelta(1):
        return True
    return any(DAYS[d] == day.weekday() for d in re.findall("|".join(rf"\b{d}\b" for d in DAYS), words)) and 0 <= (day - base).days <= 13


def key_of(title):
    """The same exam under different names: Mid-Sem, Midsemester Exam and Midterm are one event."""
    words = learn._words(title)
    words = re.sub(r"\bmid ?(?:sem(?:ester)?|term)s?\b", "midsem", words)
    words = re.sub(r"\b(?:comprehensive|compre|end ?sem(?:ester)?|finals?)\b", "compre", words)
    words = re.sub(r"\b(?:tut(?:orial)?s? tests?|tt)\b", "tutorialtest", words)
    roman = dict(i="1", ii="2", iii="3", iv="4", v="5")
    drop = {"exam", "exams", "examination", "test", "date", "the", "of", "for", "component", "part", "paper", "open", "closed", "book"}
    kept = [roman.get(w, w) for w in words.split() if w not in drop and not re.fullmatch(r"[a-z]{2,5}|f|\d{3}", w) or w in ("quiz", "lab", "viva")
            or w in roman]
    return " ".join(kept)[:80] or words[:80]


def passages(text, room=6000):
    """Only the lines near something that looks like a date, those that also name an exam first."""
    lines = [l.strip()[:600] for l in text.splitlines() if l.strip()]
    near = {i: range(max(0, i - 2), min(len(lines), i + 3)) for i, line in enumerate(lines) if DATED.search(line)}
    keep, used = set(), 0
    for exams in (True, False):
        for i, around in near.items():
            if exams and not EXAMS.search(" ".join(lines[j] for j in around)):
                continue
            extra = [j for j in around if j not in keep]
            used += sum(len(lines[j]) for j in extra)
            if used > room:
                break
            keep.update(extra)
    return "\n".join(lines[i] for i in sorted(keep))


def read_dates(profile, name, texts):
    """Dated events in [(label, posted, url, text)], each backed by a quote from its text."""
    texts = [(label, posted, url, part) for label, posted, url, text in texts if (part := passages(text))]
    found = []
    while texts:
        batch, size = [], 0
        while texts and len(batch) < 15 and size + len(texts[0][3]) < 16000 or texts and not batch:
            batch.append(texts.pop(0))
            size += len(batch[-1][3])
        goal = """List the dated events a student must know about: exams, quizzes, tests, vivas, assignment deadlines and
rescheduled ones. Ignore paper distribution, marks, lectures, holidays and other notices. Use the course's own short names
such as Midsem, Quiz 1 or Compre. date is YYYY-MM-DD; work out the year from when the text was posted. start and end are
24-hour HH:MM, or empty if the text gives no clock time. Never guess a time or date. text is the number of the text it came
from. quote is the exact words from that text that state the date. note is one short line on coverage or rules, or empty.
Set cancelled to true only if the text says this event won't happen."""
        data = dict(course=name, today=date.today().isoformat(), texts=[
            dict(number=i, title=label, posted=datetime.fromtimestamp(posted).strftime("%Y-%m-%d %A") if posted else "unknown", text=body)
            for i, (label, posted, _, body) in enumerate(batch)])
        answer = learn.generate(profile, goal, learn.obj(events=learn.array(EVENT)), learn.json.dumps(data, ensure_ascii=False),
                                options=learn._fast_json_options(profile))
        for row in answer.get("events") or []:
            if not isinstance(row, dict) or not isinstance(row.get("text"), int) or not 0 <= row["text"] < len(batch):
                continue
            label, posted, url, body = batch[row["text"]]
            day, quote, title = _when(row.get("date")), str(row.get("quote") or "").strip(), str(row.get("title") or "").strip()[:140]
            if not EXAMS.search(title + " " + quote) or exam_dates.NOTICE.search(quote):
                continue
            if not day or not title or len(quote) < 3 or _flat(quote) not in _flat(body) or not supported(day, quote, posted):
                continue
            if not -30 <= (day - (date.fromtimestamp(posted) if posted else date.today())).days <= 300:
                continue
            numbers = set(re.findall(r"\d+", body))

            def clock(value):
                value = _clock(value)  # keep a time only if its hour is in the text
                return value if value and {str(int(value[:2])), value[:2], str((int(value[:2]) - 1) % 12 + 1)} & numbers else ""
            found.append(dict(title=title, kind=row.get("kind") if row.get("kind") in KINDS else "other", date=day.isoformat(),
                              start=clock(row.get("start")), finish=clock(row.get("end")), place=str(row.get("place") or "").strip()[:140],
                              notes=str(row.get("note") or "").strip()[:400], source=label[:200], url=url, quote=quote[:400],
                              at=posted or 0, cancelled=row.get("cancelled") is True))
    return found


def describe(event):
    day = _when(event["date"])
    return f"{day.day} {day:%b %Y}" + (f", {event['start']}" if event.get("start") else "")


def merge(store, cid, found):
    """Save events. Newer sources win over older ones; dates the user set are never changed.
    Returns what changed, in words for a notification."""
    changes, today = [], date.today().isoformat()
    for e in sorted(found, key=lambda e: e["at"]):
        key = e.get("key") or key_of(e["title"])
        rows = store._rows("SELECT * FROM learn_events WHERE course IS ? AND key=? ORDER BY date DESC", (cid, key))
        same = next((r for r in rows if r["date"] == e["date"]), None)
        old = same or (rows[0] if rows and (key.startswith("id:") or not rows[0]["date"] < min(today, e["date"]) or
                                            abs((_when(rows[0]["date"]) - _when(e["date"])).days) < 21) else None)
        if e.get("cancelled"):
            if old and not old["edited"] and not old["hidden"] and e["at"] >= old["at"]:
                store._exec("UPDATE learn_events SET hidden=1, at=? WHERE id=?", (e["at"], old["id"]))
                changes.append(f"{old['title']} on {describe(old)} was cancelled")
            continue
        if not old:
            store._exec("INSERT INTO learn_events(id,course,key,title,kind,date,start,finish,place,notes,source,url,quote,at) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (new_id(), cid, key, *(e[k] for k in (
                            "title", "kind", "date", "start", "finish", "place", "notes", "source", "url", "quote", "at"))))
            if e["date"] >= today:
                changes.append(f"{e['title']}: {describe(e)}")
            continue
        if e["at"] < old["at"] or old["hidden"] and same:
            continue
        moved = (old["date"], old["start"]) != (e["date"], e["start"] or (old["start"] if same else ""))
        if old["edited"]:
            if moved and e["date"] >= today and e["at"] > old["at"]:
                store._exec("UPDATE learn_events SET at=? WHERE id=?", (e["at"], old["id"]))
                changes.append(f"{e['source']} says {old['title']} is on {describe(e)}, but you set {describe(old)}")
            continue
        fresh = {k: e[k] or (old[k] if same else "") for k in ("start", "finish", "place", "notes")}
        store._exec("UPDATE learn_events SET date=?,start=?,finish=?,place=?,notes=?,source=?,url=?,quote=?,at=?,hidden=0,reminded=? WHERE id=?",
                    (e["date"], fresh["start"], fresh["finish"], fresh["place"], fresh["notes"], e["source"], e["url"], e["quote"], e["at"],
                     "" if moved else old["reminded"], old["id"]))
        if moved and e["date"] >= today:
            changes.append(f"{old['title']} moved from {describe(old)} to {describe({**e, **fresh})}")
    return changes


def events(store, cid=None, past=True):
    rows = store._rows("SELECT e.*, c.name AS course_name FROM learn_events e LEFT JOIN courses c ON c.id=e.course WHERE hidden=0"
                       + (" AND (course=? OR course IS NULL)" if cid else "") + " ORDER BY date, start", (cid,) if cid else ())
    today = date.today().isoformat()
    return [r for r in rows if past or r["date"] >= today]


def edit_event(store, data, cid=None):
    """Add or change an event by hand. Those are marked so checks leave them alone."""
    old = store._row("SELECT * FROM learn_events WHERE id=?", (data.get("id"),)) if data.get("id") else None
    if data.get("id") and not old:
        raise ValueError("That event no longer exists.")
    row = {**(old or dict(title="", kind="exam", date="", start="", finish="", place="", notes="")),
           **{k: data[k] for k in ("title", "kind", "date", "start", "finish", "place", "notes") if data.get(k) is not None}}
    row["title"] = learn.clean(row["title"], 140)
    if not _when(row["date"]):
        raise ValueError("Give the date as YYYY-MM-DD.")
    row["date"] = _when(row["date"]).isoformat()
    for k in ("start", "finish"):
        if row[k] and not _clock(row[k]):
            raise ValueError("Give times as HH:MM.")
        row[k] = _clock(row[k])
    if row["kind"] not in KINDS:
        row["kind"] = "other"
    place, notes = str(row["place"])[:140], str(row["notes"])[:400]
    if old:
        store._exec("UPDATE learn_events SET title=?,kind=?,date=?,start=?,finish=?,place=?,notes=?,edited=1,reminded='' WHERE id=?",
                    (row["title"], row["kind"], row["date"], row["start"], row["finish"], place, notes, old["id"]))
        return old["id"]
    if cid and not store._row("SELECT id FROM courses WHERE id=?", (cid,)):
        raise ValueError("Course not found.")
    eid = new_id()
    store._exec("INSERT INTO learn_events(id,course,key,title,kind,date,start,finish,place,notes,source,at,edited) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,1)",
                (eid, cid or None, key_of(row["title"]), row["title"], row["kind"], row["date"], row["start"], row["finish"], place, notes,
                 "You", time.time()))
    return eid


def hide_event(store, eid):
    """Hidden, not deleted, so the next check doesn't bring it back."""
    if store._exec("UPDATE learn_events SET hidden=1, edited=1 WHERE id=?", (eid,)).rowcount != 1:
        raise ValueError("That event no longer exists.")


def span(event):
    """(start, end) for calendars: whole days as dates, times with this PC's offset. The end is one hour later if unknown."""
    day = _when(event["date"])
    if not event["start"]:
        return day.isoformat(), (day + timedelta(1)).isoformat()
    start = datetime.fromisoformat(f"{event['date']}T{event['start']}").astimezone()
    end = datetime.fromisoformat(f"{event['date']}T{event['finish']}").astimezone() if event["finish"] else start + timedelta(hours=1)
    return start.isoformat(), (end if end > start else start + timedelta(hours=1)).isoformat()


def _label(e):
    return f"{e['course_name']}: {e['title']}" if e.get("course_name") else e["title"]


def ics(store):
    def esc(text):
        return re.sub(r"([\;,])", r"\\\1", str(text)).replace("\r", "").replace("\n", "\\n")

    def fold(line):
        raw, out = line.encode(), []
        while len(raw) > 73:
            cut = 73
            while raw[cut] & 0xC0 == 0x80:
                cut -= 1
            out.append(raw[:cut])
            raw = b" " + raw[cut:]
        return b"\r\n".join([*out, raw])
    stamp = datetime.now().astimezone()
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Automata//Learn//EN", "X-WR-CALNAME:Automata exams"]

    def utc(value):
        return datetime.fromisoformat(value).astimezone(tz=__import__("datetime").timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for e in events(store):
        a, b = span(e)
        lines += ["BEGIN:VEVENT", f"UID:{e['id']}@automata", f"DTSTAMP:{utc(stamp.isoformat())}",
                  *([f"DTSTART;VALUE=DATE:{a.replace('-', '')}", f"DTEND;VALUE=DATE:{b.replace('-', '')}"] if not e["start"]
                    else [f"DTSTART:{utc(a)}", f"DTEND:{utc(b)}"]),
                  f"SUMMARY:{esc(_label(e))}", *([f"LOCATION:{esc(e['place'])}"] if e["place"] else []),
                  *([f"DESCRIPTION:{esc(_note(e))}"] if _note(e) else []),
                  "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{esc(_label(e))}", "TRIGGER:-P1D", "END:VALARM", "END:VEVENT"]
    return b"\r\n".join(fold(line) for line in [*lines, "END:VCALENDAR", ""])


def _note(e):
    return "\n".join(filter(None, (e["notes"], f"From: {e['source']}" if e["source"] and e["source"] != "You" else "")))


def push_calendar(hub, store):
    """Copy the events to the connector's own Google calendar, when the user turned that on."""
    if not config(store)["google_calendar"]:
        return
    row = next(iter(hub.sources(store, "calendar_sync")), None)
    if not row:
        raise ConnectorError("Google Calendar needs the Google connector.")
    since = (date.today() - timedelta(30)).isoformat()
    rows = []
    for e in events(store):
        if e["date"] >= since:
            start, end = span(e)
            rows.append(dict(id=e["id"], title=_label(e), start=start, end=end, place=e["place"], notes=_note(e)))
    hub.materials(store, row["name"], "calendar_sync", dict(name="Automata exams", events=rows))


# -- news -------------------------------------------------------------------

def news(store, cid=None, limit=60):
    return store._rows("SELECT n.*, c.name AS course_name FROM learn_news n LEFT JOIN courses c ON c.id=n.course "
                       + ("WHERE n.course=? " if cid else "") + "ORDER BY n.seen, coalesce(nullif(n.at,0),n.found) DESC LIMIT ?", (cid, limit) if cid else (limit,))


def unread(store):
    from . import inbox
    return store._row("SELECT count(*) AS n FROM learn_news WHERE seen=0")["n"] + inbox.unread(store)


def mark_seen(store):
    for table in ("learn_news", "learn_mail"):
        store._exec(f"UPDATE {table} SET seen=1 WHERE seen=0")


def add_news(store, cid, kind, title, body="", source="", url="", at=0, ref="", seen=False):
    """Save an item. True when it's new, or changed since it was last seen."""
    nid = hashlib.sha256(f"{cid}|{source}|{ref or new_id()}".encode()).hexdigest()[:24]
    digest = hashlib.sha256(f"{title}|{body}".encode()).hexdigest()[:24]
    old = store._row("SELECT digest FROM learn_news WHERE id=?", (nid,))
    if old and old["digest"] == digest:
        return False
    url = url if re.match(r"https://", str(url)) else ""
    store._exec("INSERT OR REPLACE INTO learn_news(id,course,kind,title,body,source,url,at,digest,found,seen) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (nid, cid, kind, str(title)[:240], str(body)[:6000], source, url, at or 0, digest, time.time(), int(seen)))
    return True


def repeats(store, cid, title, at):
    """Whether a mail only announces a post that's already listed, as an LMS does for each of its posts."""
    said = _flat(title)
    return not said.startswith(("re:", "fwd:", "fw:")) and any(len(post := _flat(n["title"])) > 3 and said.endswith(post) for n in store._rows(
        "SELECT title FROM learn_news WHERE course=? AND kind NOT IN ('mail','file','date') AND abs(at-?)<172800", (cid, at)))


def scan(hub, store, cid, profile=None, first=False, progress=lambda message: None):
    """Read what's new in a course's linked sources: posts, mail, deadlines, dates and new files.
    Returns (lines worth telling the user, problems). The first scan of a course is silent background."""
    course = learn.upgrade(learn.json.loads(store._row("SELECT data FROM courses WHERE id=?", (cid,))["data"]))
    profile = profile or route(store, course)
    lines, problems, texts, dated, held = [], [], [], [], set()
    saved = store._row("SELECT value FROM meta WHERE key=?", ("learn_checked:" + cid,))
    checked = learn.json.loads(saved["value"]) if saved else {}
    for link in course["links"]:
        progress(f"Checking {link['name']}")
        ref = f"{link['connector']}|{link['course']}"
        started = time.time()
        try:
            # A little overlap: posts can appear late. Saved ids stop repeats.
            since = int(started - BACK if ref not in checked else checked[ref] - 86400)
            data = hub.materials(store, link["connector"], "materials_updates",
                                 dict(courseid=link["course"], since=since, **({"words": link.get("words", [])} if link.get("words") else {})))
        except ConnectorError as exc:
            if "Refresh tools" not in str(exc) or not first:
                problems.append(f"{link['name']}: {exc}")
            data, started = {}, None
        if isinstance(data.get("note"), str) and data["note"]:  # for example, mail that Google held back
            problems.append(f"{link['name']}: {data['note'][:300]}")
        for item in data.get("items") or []:
            if not isinstance(item, dict) or not item.get("id") or not item.get("title"):
                continue
            title, body = str(item["title"]), str(item.get("text") or "")
            if item.get("done"):
                store._exec("UPDATE learn_events SET hidden=1 WHERE course=? AND key=? AND edited=0", (cid, f"id:{link['connector']}:{item['id']}"))
            due, at = (item[k] if isinstance(item.get(k), int) else 0 for k in ("due", "at"))
            quiet = first or ref not in checked
            if item.get("kind") == "mail" and repeats(store, cid, title, at):
                continue
            if due and not item.get("done"):
                day = datetime.fromtimestamp(due)
                dated.append(dict(key=f"id:{link['connector']}:{item['id']}", title=title[:140], date=day.date().isoformat(),
                                  kind="quiz" if re.search(r"\bquiz", title, re.I) else "deadline", start=day.strftime("%H:%M"), finish="",
                                  place="", notes="", source=link["name"], url=str(item.get("url") or ""), quote="", at=at or time.time()))
            fresh = add_news(store, cid, str(item.get("kind") or "post")[:20], title, body, link["name"], item.get("url"), at, str(item["id"]), quiet)
            if fresh and not due:
                label, whole = f"{title} ({link['name']})", f"{title}\n{body}"
                plain = exam_dates.from_post(label, at, str(item.get("url") or ""), title, body)
                dated += plain
                if not plain and DATED.search(whole) and EXAMS.search(whole) and not exam_dates.NOTICE.search(title):
                    if may_read(hub, store, link["connector"], profile):
                        texts.append((link["connector"], label, at, str(item.get("url") or ""), whole))
                    else:
                        held.add(link["connector"])
            if fresh and not quiet and not due:
                lines.append(title)
        if started:
            checked[ref] = started
        if not first and str(link["course"]) != "mail":
            try:
                rows = course_import.files(hub, store, {**course, "materials": store._rows("SELECT id,name FROM materials WHERE course=?", (cid,))},
                                           link["connector"], link["course"])
                for f in rows:
                    if f["state"] in ("new", "updated") and add_news(
                            store, cid, "file", f"{'Updated' if f['state'] == 'updated' else 'New'} file: {f['name']}", f"{f['section']} {f['item']}".strip(),
                            link["name"], "", f["modified"], f"file:{f['id']}:{f['modified']}"):
                        lines.append(f["name"] + (" (updated)" if f["state"] == "updated" else ""))
            except (ConnectorError, ValueError) as exc:
                if started:
                    problems.append(f"{link['name']}: {exc}")
    changes = []
    # Texts the model couldn't be reached for last time, if this one may read them.
    later = []
    for connector, *text in checked.pop("unread", []):
        if not connector or may_read(hub, store, connector, profile):
            texts.append((connector, *text))
        else:
            held.add(connector)
            later.append((connector, *text))
    # The handout has the evaluation scheme with the exam dates. Each one is read once.
    read = checked.setdefault("handouts", [])
    handouts = [m for m in store._rows("SELECT id,name,body FROM materials WHERE course=? AND kind='Handout' ORDER BY rowid", (cid,)) if m["id"] not in read][:6]
    if handouts:
        uploaded = {mid: f.get("modified", 0) for link in course["links"] for f in link["files"].values() for mid in f.get("materials", [])}
        # Shared drives keep handouts of earlier years. One from the course itself, or added by hand, is the current one.
        shared = {mid for link in course["links"] if str(link["course"]).startswith("drive:") for f in link["files"].values() for mid in f.get("materials", [])}
        shared |= course_folder.materials(store)
        current = any(m["id"] not in shared for m in store._rows("SELECT id FROM materials WHERE course=? AND kind='Handout'", (cid,)))
        oldest = (date.today() - timedelta(seconds=BACK)).isoformat()
        for m in handouts:
            read.append(m["id"])
            if current and m["id"] in shared:
                continue
            label, at = f"{m['name']} (course handout)", uploaded.get(m["id"], 0)
            plain = exam_dates.from_handout(label, at, "", m["body"])
            dated += [e for e in plain if e["date"] >= oldest]
            if not plain:
                texts.insert(0, ("", label, at, "", m["body"][:60000]))
    if texts and profile:
        progress("Looking for exam dates")
        try:
            dated += read_dates(profile, course["name"], [text[1:] for text in texts])
        except (providers.ProviderError, ValueError, TypeError, AttributeError) as exc:
            problems.append(f"Couldn't read dates, will try again: {exc}")
            later += texts
    if later:
        checked["unread"] = later[-40:]
    for connector in sorted(held):
        problems.append(f"Dates in {connector} posts weren't read, because “{profile['name'] if profile else 'no model'}” isn't a trusted local "
                        f"route. Allow cloud routes for {connector} in Settings → Add-ons → Connectors to include them.")
    with store.transaction():
        changes = merge(store, cid, dated)
        store._exec("INSERT OR REPLACE INTO meta VALUES(?,?)", ("learn_checked:" + cid, learn.json.dumps(checked)))
    if not first:
        for change in changes:
            add_news(store, cid, "date", change, source="Calendar", at=time.time())
    return [*changes, *lines], problems


# -- notifications and the watcher --------------------------------------------

def notify(title, body):
    """A desktop notification. Returns False where that isn't available."""
    program = shutil.which("notify-send")
    if not program:
        return False
    try:
        subprocess.run([program, "--app-name=Automata", "--icon=x-office-calendar", "--", title[:120], html.escape(body[:600], quote=False)],
                       timeout=10, capture_output=True, check=True)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def reminders(store):
    """Exams a week and a day away, once each."""
    lines, today = [], date.today()
    for e in events(store, past=False):
        left = (_when(e["date"]) - today).days
        mark = "1" if left <= 1 else "7" if left <= 7 else ""
        if mark and mark not in e["reminded"].split(","):
            store._exec("UPDATE learn_events SET reminded=? WHERE id=?", (",".join(filter(None, (e["reminded"], mark))), e["id"]))
            lines.append(f"{_label(e)} {('today', 'tomorrow')[left] if left <= 1 else f'in {left} days'}" + (f", {e['start']}" if e["start"] else ""))
    return lines


class Watcher:
    """Checks every linked course now and then while Automata runs."""

    def __init__(self, courses, hub, changed=lambda: None, notify=notify):
        self.courses, self.store, self.hub = courses, courses.store, hub
        self.changed, self.notify = changed, notify
        self.stop, self.lock, self.busy, self.mailing = threading.Event(), threading.Lock(), False, False
        self.foldering, self.folder_problem = False, ""
        self.thread = threading.Thread(target=self._loop, daemon=True, name="learn-watcher")

    def status(self):
        saved = self.store._row("SELECT value FROM meta WHERE key='learn_checked'")
        info = learn.json.loads(saved["value"]) if saved else {}
        return dict(busy=self.busy, mailing=self.mailing, at=info.get("at", 0), problems=info.get("problems", []), background=background.seen(self.store))

    def due(self):
        every = config(self.store)["every"]
        return bool(every) and time.time() - self.status()["at"] >= every * 3600

    def _loop(self):
        while not self.stop.wait(60):
            try:
                self.remind()
                self.folder()
                if self.due():
                    self.check()
            except Exception as exc:  # a failed check must not end the watcher
                print(f"Learn check failed: {type(exc).__name__}: {exc}")

    def remind(self):
        lines = reminders(self.store)
        if lines and config(self.store)["notify"]:
            self.notify("Coming up", "\n".join(lines))

    def folder(self):
        """Take in files saved to the folder the user chose. Cheap when nothing changed, so it runs every minute."""
        cfg = config(self.store)
        with self.lock:
            if not cfg["folder"] or self.foldering:
                return []
            # The timer and the app must not both add the same file.
            held = background.hold(self.store.path + ".folder.lock") if self.store.path != ":memory:" else open(os.devnull)
            if not held:
                return []
            self.foldering = True
        try:
            added, asks, self.folder_problem = course_folder.scan(self.courses, cfg["folder"], route(self.store), self.stop)
            names = {c["id"]: c["name"] for c in self.courses.listing()}
            told = {}
            for cid, path, record in added:
                add_news(self.store, cid, "file", f"Added {path}", record["kind"], "Folder", at=time.time(), ref=f"{path}:{record['at']}")
                told.setdefault(names.get(cid, ""), []).append(path)
        except Exception as exc:  # it runs every minute beside the other checks, so it must not stop them
            self.folder_problem = f"The watched folder couldn't be read: {exc}"[:300]
            return []
        finally:
            self.foldering = False
            held.close()
        if cfg["notify"]:
            for name, paths in told.items():
                self.notify(f"{name}: added {len(paths)} file{'s' * (len(paths) != 1)}", "\n".join(paths[:5]) + (f"\nand {len(paths) - 5} more" if len(paths) > 5 else ""))
            if asks:
                self.notify(f"{len(asks)} file{'s need' if len(asks) != 1 else ' needs'} a course", "\n".join(asks[:5]) + "\nChoose it in Learn.")
        if added or asks:
            self.changed()
        return added

    def start_folder(self):
        """A look right now, without waiting for the next minute. Scanned pages can take a while to read."""
        threading.Thread(target=self.folder, daemon=True, name="learn-folder").start()

    def check(self, only=None):
        """Look at every linked course and the inbox (or one course, or only "mail") and tell the user what's new."""
        from . import inbox
        with self.lock:
            if self.busy:
                return dict(lines=[], problems=["A check is already running."])
            held = background.check_lock(self.store)
            if not held:
                return dict(lines=[], problems=["A background check is already running."])
            self.busy = True
        told, problems, actions = [], [], []
        try:
            cfg = config(self.store)
            for row in self.courses.listing():
                if self.stop.is_set():
                    break
                course = self.courses.get(row["id"])
                if only and row["id"] != only or not course["links"] or course["job"].get("busy"):
                    continue
                lines, trouble = scan(self.hub, self.store, row["id"])
                problems += [f"{row['name']}: {t}" for t in trouble]
                if lines:
                    told.append((row["name"], lines))
                if cfg["auto_add"]:
                    self.add_files(row["id"], problems)
            if cfg["mail"] and only in (None, "mail") and not self.stop.is_set():
                actions, trouble = inbox.check(self.hub, self.store)
                problems += trouble
            try:
                push_calendar(self.hub, self.store)
            except ConnectorError as exc:
                problems.append(f"Google Calendar: {exc}")
        finally:
            before = self.status()["problems"]
            self.store._exec("INSERT OR REPLACE INTO meta VALUES('learn_checked',?)",
                             (learn.json.dumps(dict(at=time.time() if not only else self.status()["at"],
                                                   problems=list(dict.fromkeys([*(before if only == "mail" else []), *problems]))[:12])),))
            self.busy = False
            held.close()
        if cfg["notify"]:
            for name, lines in told:
                self.notify(f"{name}: {len(lines)} update{'s' * (len(lines) != 1)}", "\n".join(lines[:5]) + (f"\nand {len(lines) - 5} more" if len(lines) > 5 else ""))
            if actions:
                self.notify(f"Mail: {len(actions)} need{'s' * (len(actions) == 1)} action", "\n".join(actions[:5]) + (f"\nand {len(actions) - 5} more" if len(actions) > 5 else ""))
            fresh = [p for p in problems if p not in before]  # say it once, not at every check
            if fresh and not only:
                self.notify("Learn couldn't check everything", "\n".join(fresh[:3]))
        self.changed()
        return dict(lines=[f"{name}: {line}" for name, lines in [*told, ("Mail", actions)] for line in lines], problems=problems)

    def start_mail(self):
        """The first look at the inbox, in the background: it can take a minute."""
        if self.mailing:
            return
        self.mailing = True

        def work():
            try:
                while self.busy and not self.stop.wait(1):
                    pass
                self.check(only="mail")
            finally:
                self.mailing = False
                self.changed()
        threading.Thread(target=work, daemon=True, name="learn-mail").start()

    def add_files(self, cid, problems):
        course = self.courses.get(cid)
        for link in course["links"]:
            if str(link["course"]) == "mail":
                continue
            try:
                rows = [r["id"] for r in course_import.files(self.hub, self.store, self.courses.get(cid), link["connector"], link["course"])
                        if r["state"] in ("new", "updated")][:course_import.MAX_FILES]
                if rows:
                    profile = route(self.store, course)
                    course_import.start(self.courses, self.hub, cid, dict(
                        connector=link["connector"], course=link["course"], name=link["name"], files=rows,
                        profile=profile["id"] if profile else "", revision=self.courses.get(cid)["revision"]))
                    while self.courses.jobs.get(cid, {}).get("busy") and not self.stop.wait(.5):
                        pass
            except (ConnectorError, ValueError) as exc:
                problems.append(f"{link['name']}: {exc}")


def create(courses, hub, name, profile=None, build=True, personal=False, cid=None, changed=lambda: None):
    """Make a course (or refresh one) from everything the connected sources have on it."""
    store = courses.store
    if profile:
        providers._check(profile)
    cid = cid or courses.create(dict(name=name))["id"]
    stop = threading.Event()
    with courses.lock:
        if courses.jobs.get(cid, {}).get("busy"):
            raise ValueError("Wait for this course to finish generating.")
        courses.jobs[cid] = dict(busy=True, importing=True, message="Starting", target=courses.get(cid)["name"])
        courses.stops[cid] = stop

    def task(progress):
        notice = course_import.gather(courses, hub, cid, profile, stop, progress)
        if stop.is_set():
            return "Stopped. " + notice
        changes, problems = scan(hub, store, cid, profile, first=True, progress=progress)
        try:
            push_calendar(hub, store)
        except ConnectorError as exc:
            problems.append(f"Google Calendar: {exc}")
        dates = [c for c in changes if c]
        changed()
        return " ".join(filter(None, (notice, f"Dates found: {'; '.join(dates[:8])}." if dates else "", *problems)))[:3000]

    def then(notice):
        course = courses.get(cid)
        if build and profile and course["materials"] and (not course["topics"] or course["dirty"]):
            course.update(profile=profile["id"], route=learn.identity(profile))
            courses.generate(course, profile, None, "", "", personal=personal, notice=notice)
            return True
    course_import.background(courses, cid, stop, task, then)
    return courses.get(cid)
