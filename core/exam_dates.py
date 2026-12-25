"""Find clearly stated exam dates with rules: no model, nothing leaves the PC.

Only plain cases count: an exam's name with one date beside it. Anything less clear is left to the
model (study_plan.read_dates), whose answers must be backed by a quote.
"""
import calendar as months
from datetime import date
import re

MONTHS = {name.lower(): i for table in (months.month_name, months.month_abbr) for i, name in enumerate(table) if name} | {"sept": 9}
_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
_NUM = r"(?:[ \t_–-]*(?:no\.?[ \t]*)?(?P<n%d>\d{1,2}(?![\d/]|[.:]\d|[ \t]*(?:%%|min|hr|hour|marks|st\b|nd\b|rd\b|th\b))|(?:iii|ii|iv|i|v)\b))?"
NAMES = [  # (title, kind, pattern); the first match at a place wins
    ("Lab Exam", "exam", r"lab(?:oratory)?[\s_-]*(?:compre(?:hensive)?|exam(?:ination)?)"),
    ("Tutorial Test", "quiz", r"tut(?:orial)?s?[\s_-]*tests?"),
    ("Lab Test", "quiz", r"lab[\s_-]*(?:tests?|quiz)"),
    ("Midsem", "exam", r"mid[\s_-]*(?:sem(?:ester)?|term)s?(?:[\s_-]*(?:exam(?:ination)?|test))?"),
    ("Compre", "exam", r"(?:pre[\s_-]*)?compre(?:hensive)?(?:[\s_-]*exam(?:ination)?)?|end[\s_-]*sem(?:ester)?(?:[\s_-]*exam(?:ination)?)?"),
    ("Quiz", "quiz", r"quiz(?:zes)?"),
    ("Assignment", "deadline", r"assignments?"),
    ("Viva", "exam", r"viva"),
]
_NAME = re.compile("|".join(rf"(?P<k{i}>\b(?:{p}){_NUM % i})" for i, (_, _, p) in enumerate(NAMES)), re.I)
_PART = re.compile(r"[\s_-]*(report|seminar|presentation|demo|viva|marks?|grading|papers?)\b", re.I)
_DATE = re.compile(rf"\b(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?[\s,-]*(?:of\s+)?(?P<m1>{_MONTH})\b\.?(?:[\s,'-]*(?P<y1>20\d\d|\d\d(?!\s*[:.]\d|\s*(?:am|pm|a\.m|p\.m))\b))?"
                   rf"|\b(?P<m2>{_MONTH})\.?\s+(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s*(?P<y2>20\d\d))?"
                   r"|(?<![\d.:/])(?P<d3>\d{1,2})(?P<sep>\s?[/.-]\s?)(?P<m3>\d{1,2})(?:(?P=sep)(?P<y3>20\d\d|\d\d))?(?![\d:%])(?P<half>\s*,?\s*\(?(?:FN|AN)\b)?", re.I)
_TIME = r"(\d{1,2})(?:\s?[:.]\s?(\d\d))?\s*([ap]\.?\s?m\b\.?)?"
_SPAN = re.compile(rf"(?<![\d/.:]){_TIME}\s*(?:-|–|to|till|until)\s*{_TIME}(?![\d/])", re.I)
_ONE = re.compile(r"(?<![\d/.:])(\d{1,2})(?:\s?[:.]\s?(\d\d))?\s*([ap]\.?\s?m\b)|\b(?:at|from|time:?)\s+(\d{1,2})[:.](\d\d)\b", re.I)
_ROOM = re.compile(r"\b(?:room|venue|hall)s?(?:\s*(?:no\.?|:|-))?\s*([A-Z]{1,2}\s?-?\s?\d{2,4}[A-Z]?)\b|\bin\s+([A-Z]-?\d{3}[A-Z]?)\b", re.I)
# Sentences about something else that happens around an exam, and ones that move or cancel it.
NOTICE = re.compile(r"distribut|\bforms?\b|sheets?\b|collect|re-?check|discrepan|average|seating arrangement for|uploaded|marks (?:of|for|are|have)|results?\b|solutions?\b|"
                  r"compensat|extra class|answer scripts?", re.I)
CHANGE = re.compile(r"cancel|postpone|preponed?|no longer|resched|not be (?:held|conducted)|instead of|moved|shifted|changed", re.I)
MOVED = re.compile(r"\b(?:moved|shifted|(?:re)?scheduled|postponed|preponed|extended|changed)\s+to\b", re.I)
HELD = re.compile(r"\b(?:dates?|held|scheduled|conducted|on)\b", re.I)


def _year(day, month, given, posted):
    """The full date. Without a year, the one that falls nearest after the post."""
    base = date.fromtimestamp(posted) if posted else date.today()
    years = [int(given) + (2000 if len(given) == 2 else 0)] if given else [base.year - 1, base.year, base.year + 1]
    for year in years:
        try:
            value = date(year, month, day)
        except ValueError:
            continue
        if -30 <= (value - base).days <= 300:
            return value
    return None


def dates_in(text, posted, table=False):
    found = []
    for m in _DATE.finditer(text):
        d, month = m["d1"] or m["d2"] or m["d3"], m["m1"] or m["m2"]
        if m["d3"]:
            # 1.5 is a section and 12-15 is a range: numbers alone need a slash, a year or FN/AN.
            if not (m["y3"] or m["half"] or "/" in m["sep"]):
                continue
            number = int(m["m3"])
        else:
            number = MONTHS[month.lower()]
        value = _year(int(d), number, m["y1"] or m["y2"] or m["y3"], posted)
        if value:
            found.append((m.start(), m.end(), value, (m["half"] or "").strip(" ,(").upper()))
    return found


def names_in(text):
    found = []
    for m in _NAME.finditer(text):
        i = next(i for i in range(len(NAMES)) if m[f"k{i}"])
        title, kind, _ = NAMES[i]
        number = (m[f"n{i}"] or "").lower()
        number = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5"}.get(number, number)
        part = _PART.match(text, m.end())
        word = part[1].lower() if part else ""
        if word in ("report", "seminar", "presentation", "demo", "viva"):
            title, kind = f"{title} {word}", "deadline" if word == "report" else kind
        elif word:
            continue  # "midsem marks", "midsem grading"
        if title in ("Midsem", "Compre"):
            number = ""  # there is only one of each: a number here is a duration or a weight
        found.append((m.start(), m.end(), f"{title} {int(number)}" if number else title, kind))
    return found


def _clock(hour, minute, half, other=""):
    hour, half = int(hour), (half or other or "").lower()[:1]
    if hour > 23 or int(minute or 0) > 59:
        return ""
    if half == "p" and hour < 12 or not half and 1 <= hour <= 7:  # no exam starts at 2 at night
        hour += 12
    elif half == "a" and hour == 12:
        hour = 0
    return f"{hour:02}:{minute or '00'}"


def times_in(text):
    for m in _SPAN.finditer(text):
        a, am, ah, b, bm, bh = m.groups()
        if not (ah or bh or am and bm):
            continue  # "1-5" is a range of something else
        start, end = _clock(a, am, ah), _clock(b, bm, bh)
        if not ah and bh and bh.lower().startswith("p"):  # "2-3 PM" starts in the afternoon, "11.30 - 1.00PM" doesn't
            later = _clock(a, am, "pm")
            start = later if later < end else _clock(a, am, "am")
        if start and end and start < end:
            return start, end
    m = _ONE.search(text)
    return (_clock(m[1] or m[4], m[2] or m[5], m[3]), "") if m else ("", "")


def _event(title, kind, found, around, label, posted, url, quote):
    start, finish = times_in(around)
    room = _ROOM.search(around)
    half = {"FN": "Forenoon", "AN": "Afternoon"}.get(found[3], "")
    return dict(title=title, kind=kind, date=found[2].isoformat(), start=start, finish=finish, place=re.sub(r"\s", "", room[1] or room[2]).upper() if room else "",
                notes="" if start else half, source=label[:200], url=url, quote=" ".join(quote.split())[:400], at=posted or 0, cancelled=False)


def from_post(label, posted, url, title, body):
    """Dates in an announcement or mail."""
    events, own = {}, names_in(title)
    lines = [title] + [part for line in body.splitlines() for part in re.split(r"(?<=[a-z)\]])[.!]\s+(?=[A-Z\[])", line) if part.strip()]
    for i, line in enumerate(lines):
        moved = MOVED.search(line)
        if NOTICE.search(line) or CHANGE.search(line) and not moved:
            continue
        dates, names = dates_in(line, posted), names_in(line)
        if moved:  # "Quiz 2 on 5 March is moved to 9 March": the new date is the one after "to"
            dates = [d for d in dates if d[0] >= moved.end()][:1]
        if len({n[2] for n in names}) > 1 or not names and len(own) == 1 and i and re.match(r"\W*(?:date|exam|test|it|this)\b", line, re.I) and HELD.search(line):
            names = names if names and len(names) == len(dates) else own if not names else []
        if not dates or not names or len(dates) not in (1, len(names)):
            continue
        # A clock time belongs to this line, or to a "Time:" line just below.
        below = " ".join(x for x in lines[i + 1:i + 4] if re.match(r"\W*(?:time|venue|room)\b", x, re.I))
        for n, d in zip(names, dates):
            if d[0] >= n[0] or HELD.search(line):
                around = line if len(dates) == 1 else line[n[0]:d[1] + 40]
                found = _event(n[2], n[3], d, f"{around} {below}", label, posted, url, line)
                if not found["start"]:
                    later = re.search(r"\b(?:starts?|begins?) (?:at|from) " + _TIME, body, re.I)
                    found["start"] = _clock(*later.groups()) if later and (later[2] or later[3]) else ""
                events.setdefault(n[2], found)
    return list(events.values())


def from_handout(label, posted, url, text):
    """Dates in the evaluation scheme: each exam's name is followed by its row."""
    head = re.search(r"evaluation\s+(?:scheme|component|plan)", text, re.I)
    text = text[head.start():][:6000] if head else text[:20000]
    names, dates, events = names_in(text), dates_in(text, posted), {}
    # A PDF table keeps its columns, and a tall date cell can start on the line above the exam's name.
    lines, starts, at = text.split("\n"), [], 0
    for line in lines:
        starts.append(at)
        at += len(line) + 1
    row_of = lambda place: max(i for i, s in enumerate(starts) if s <= place)
    named = {row_of(n[0]): n for n in names}
    for d in list(dates):
        row, column = row_of(d[0]), d[0] - starts[row_of(d[0])]
        name = named.get(row + 1)
        if name and row not in named and column >= 30 and not lines[row][:column].strip():
            cell = " ".join(line[max(0, column - 6):column + d[1] - d[0] + 6] for line in lines[row:row + 5])
            clock = " ".join(re.findall(r"\d{1,2}[.:]\d\d\s*(?:[ap]\.?m\b\.?)?|\d{1,2}\s*[ap]\.?m\b\.?|[-–]|\bto\b", cell[d[1] - d[0]:], re.I))
            events.setdefault(name[2], _event(name[2], name[3], d, clock, label, posted, url, f"{name[2]} … {text[d[0]:d[1]]} {clock}"))
            dates.remove(d)
    for i, name in enumerate(names):
        end = min(names[i + 1][0] if i + 1 < len(names) else len(text), name[1] + 320)
        row = [d for d in dates if name[1] <= d[0] < end]
        between = text[name[1]:row[0][0]] if row else ""
        if row and not re.search(r"\bannounced\b|\bTBA\b", between, re.I) and name[2] not in events:
            around = text[row[0][0]:row[0][1] + 60].split("\n\n")[0]
            events[name[2]] = _event(name[2], name[3], row[0], text[row[0][1]:row[0][1] + 30], label, posted, url, name[2] + " … " + around.split("\n")[0])
    return list(events.values())
