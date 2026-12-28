"""Short equations and topic names from course text, for Void to sort while Learn works. No model involved."""
import re

MOST = 28
MATH = re.compile(r"(?<![\\$])\$([^$\n]{4,64})\$(?!\$)")
LEAD = re.compile(r"^(?:\\(?:Rightarrow|Leftrightarrow|implies|iff|therefore|because|to)\b|[=,:]|\s)+")
KINDS = ("theorem|lemma|equation|equations|inequality|identity|formula|principle|criterion|transform|series|condition|"
         "conditions|algorithm|method|curvature|sort|tree|trees|law|problem|surface|mapping|distribution|join|normal form")
NAMED = re.compile(rf"\b((?:(?:D['’])?[A-Z][a-z]{{2,}}(?:[-–][A-Z][a-z]+)?(?:['’]s)?[ \t]){{1,3}}(?:{KINDS}))\b", re.I)
# A line of its own in notes, such as "Stereographic Projection" or "Euler's theorem :-".
HEADING = re.compile(r"^[ \t#*]*(?:\d+[.)][ \t]*)?([A-Z][A-Za-z'’-]{2,}(?:[ \t]+[A-Za-z'’-]+){1,4})[ \t*]*(?::-?|\.)?[ \t*]*$", re.M)
# Words that begin a sentence rather than a name: "Using the equation", "This theorem".
LOOSE = set("""the this that these those using from given consider find solve show prove state write use by for and with then
let thus hence since where when which what each any every our your following above below same first second third next last
previous such some all both other another only also into of in on to is are be has have one two three new general main
apply derive explain discuss determine compute verify obtain under called corresponding required it its an as if so we
not does can will but see define generalise generalize estimating searching modifying better exercise method
proof example solution answer question note remark drawing diagram page handwritten corollary here now recall
hence similarly therefore also converse claim step case works
we get gives becomes says means put take say thus shown called denote used gave""".split())
JOINING = {"of", "and", "the", "for", "on", "in", "to", "with", "a", "by", "under"}


def _clean_math(tex):
    tex = LEAD.sub("", tex.strip())
    if len(tex) < 4 or tex[-1] in "=+-" or tex.count("{") != tex.count("}") or re.search(r"\\(?:begin|end|text|text\w+|quad|boxed|href|url|color)\b|unclear|[.,;]$", tex):
        return ""
    return tex if re.search(r"=|\\(?:to|leq|geq|le|ge|neq|approx|equiv|in|subset)\b", tex) else ""  # says something


def _name(match):
    words = match[1].split()
    while words and words[0].lower() in LOOSE:
        words.pop(0)
    if len(words) < 2 or words[0].isupper() or not words[0][0].isupper() or any(w.lower() in LOOSE for w in words):
        return ""
    name = " ".join(words)
    return name if len(name) <= 38 else ""


def _heading(words):
    """A title rather than a piece of a sentence, such as "Differentiating both sides we get"."""
    return (len(" ".join(words)) <= 38 and not words[0].endswith("ing") and words[-1][-1].isalpha()
            and not any(w.lower() in LOOSE and w.lower() not in JOINING for w in words)
            and words[-1].lower() not in JOINING)


def sparks(text, source="", most=MOST):
    """Up to `most` findings spread over the text, each [topic, equation]. An equation goes with the topic
    named closest before it, or just after it, or else with the source. A topic alone has "" for its equation."""
    names = [(m.start(), name) for m in NAMED.finditer(text) if (name := _name(m))]
    spelled, found, seen, at = {}, [], set(), 0
    for _, name in names:
        spelled.setdefault(name.casefold(), name)
    # Headings only say what the equations below them are about; alone they could be anything.
    names += [(m.start(), m[1]) for m in HEADING.finditer(text) if _heading(m[1].split())]
    names.sort()
    for m in MATH.finditer(text):
        tex = _clean_math(m[1])
        key = re.sub(r"\s+", "", tex)
        if not tex or key in seen:
            continue
        seen.add(key)
        while at < len(names) and names[at][0] < m.start():
            at += 1
        topic = source
        if at and m.start() - names[at - 1][0] < 2500:
            topic = names[at - 1][1]
        elif at < len(names) and names[at][0] - m.end() < 300:
            topic = names[at][1]
        if topic:
            found.append([spelled.get(topic.casefold(), topic), f"${tex}$"])
    used = {topic.casefold() for topic, _ in found}
    found += [[name, ""] for key, name in spelled.items() if key not in used]
    step = max(1.0, len(found) / most)
    return [found[int(i * step)] for i in range(min(most, len(found)))]


def add(old, text, source=""):
    """The newest findings first, without repeats."""
    fresh = sparks(text, source, 10)
    return (fresh + [f for f in old if f not in fresh])[:MOST]
