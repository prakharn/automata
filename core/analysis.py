"""Summaries, timelines, topics, related-chat suggestions and the knowledge graph."""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from itertools import combinations

from . import memory, personas, providers, extensions, user_profile
from .store import DEFAULT_PERSONA

# ----------------------------------------------------------------- prompts
ANALYSIS_SYSTEM = (
    "You maintain the reading view of a chat workspace. You read one conversation between "
    "the user and an AI assistant, plus the user's notepad for that chat, and "
    "describe it for someone reopening it later. Write plainly and concretely, from what BOTH "
    "speakers actually said. Never invent facts. Reply with one JSON object only."
)

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["title", "summary", "events", "topics", "decisions"],
    "properties": {
        "title": {"type": "string"},
        "summary": {"type": "string"},
        "events": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["title", "detail", "source", "topic"],
            "properties": {"title": {"type": "string"}, "detail": {"type": "string"},
                           "source": {"type": "string"}, "topic": {"type": "string"}}}},
        "topics": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["label", "sources"],
            "properties": {"label": {"type": "string"},
                           "sources": {"type": "array", "items": {"type": "string"}}}}},
        "decisions": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["label", "source", "topic"],
            "properties": {"label": {"type": "string"}, "source": {"type": "string"},
                           "topic": {"type": "string"}}}},
    },
}

INSTRUCTIONS = """Return JSON with exactly these keys:
- "title": 2 to 4 words naming the conversation (no quotes, no trailing period).
- "summary": 1 or 2 sentences (max 45 words) on where the conversation stands, covering what the user wanted and what the assistant answered.
- "events": the key moments in order, 2 to {max_events} items. Each has "title" (2 to 6 words), "detail" (one sentence, max 22 words), "source" (the id of the single message where that moment starts, like "m3") and "topic" (one of your topic labels).
- "topics": 1 to 8 subjects discussed. Each has "label" (1 to 3 words, Title Case, general enough to recur in other chats, e.g. "Model Access") and "sources" (message ids, or "note" if it comes from the notepad).
- "decisions": 0 to 6 things the user decided or settled on. Each has "label" (max 10 words), "source" (a message id or "note") and "topic" (one of your topic labels).
Use only ids that appear in the transcript."""

SECTION_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["events", "topics", "decisions"],
    "properties": {k: SCHEMA["properties"][k] for k in ("events", "topics", "decisions")},
}
NOTE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["topics", "decisions"],
    "properties": {k: SCHEMA["properties"][k] for k in ("topics", "decisions")},
}
OVERVIEW_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["title", "summary"],
    "properties": {"title": {"type": "string"}, "summary": {"type": "string"}},
}

SECTION_INSTRUCTIONS = """This is part {n} of {total} of a long conversation. Return JSON with exactly these keys:
- "events": the key moments in this part, 0 to 6 items. Each has "title" (2 to 6 words), "detail" (one sentence, max 22 words), "source" (the id of the single message where that moment starts, like "m3") and "topic" (one of your topic labels).
- "topics": 0 to 6 subjects discussed here. Each has "label" (1 to 3 words, Title Case, general enough to recur in other chats) and "sources" (message ids from this part).
- "decisions": 0 to 6 things the user decided or settled on here. Each has "label" (max 10 words), "source" (a message id from this part) and "topic".
Use only ids that appear below. Lines marked (context) repeat the end of the previous part; cite them only for a moment that starts there."""

NOTE_INSTRUCTIONS = """This is the user's notepad for a conversation. Return JSON with exactly these keys:
- "topics": 0 to 6 subjects in the notepad. Each has "label" (1 to 3 words, Title Case) and "sources": ["note"].
- "decisions": 0 to 6 things the notepad records as decided. Each has "label" (max 10 words), "source": "note" and "topic"."""

OVERVIEW_INSTRUCTIONS = """Below are the key moments of a long conversation between the user and an AI assistant, in order, followed by its most recent messages. Return JSON with exactly these keys:
- "title": 2 to 4 words naming the conversation (no quotes, no trailing period).
- "summary": 1 or 2 sentences (max 45 words) on where the conversation stands now, covering what the user wanted and what the assistant answered."""

# Long chats are read in sections so nothing is skipped; long messages are split into parts.
SECTION_BUDGET = 16000  # characters of transcript per request
PART_LIMIT = 6000       # longest slice of a single message


class StaleAnalysis(Exception):
    """The chat changed while a section was being read; the result was thrown away."""

STOPWORDS = set("""a an the and or but if then of to in on at by for with from about into over
after before is are was were be been being do does did can could should would will shall may might
must this that these those it its it's i me my we our you your he she they them their what which who
how why when where not no yes so as up out more most very just also than too via vs new chat chats
using use thing things way ways get set make made""".split())

WORD = re.compile(r"[a-z0-9][a-z0-9+#.-]*")


# ---------------------------------------------------------------- text bits
def tokens(text: str) -> list[str]:
    out = []
    for w in WORD.findall((text or "").lower()):
        w = w.strip(".-")
        if len(w) < 2 or w in STOPWORDS:
            continue
        if len(w) > 4 and w.endswith("ies"):
            w = w[:-3] + "y"
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return out


def norm(label: str) -> str:
    toks = tokens(label)
    return " ".join(sorted(set(toks))) if toks else (label or "").strip().lower()


def clip(text, limit: int) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(",;:") + "…"


def clean_title(text: str) -> str:
    t = clip(str(text or "").strip().strip("\"'“”‘’").rstrip("."), 48)
    return t


# --------------------------------------------------------------- the prompt
def eligible(messages: list[dict]) -> list[dict]:
    return [m for m in messages if m["status"] in ("ok", "stopped") and m["content"].strip()]


def _spans(text: str, limit: int) -> list[tuple[int, int]]:
    """Cut text into pieces of at most `limit` characters, preferring line or word breaks."""
    spans, start = [], 0
    while start < len(text):
        end = min(len(text), start + limit)
        if end < len(text):
            cut = text.rfind("\n", start + limit // 2, end)
            if cut <= start:
                cut = text.rfind(" ", start + limit // 2, end)
            if cut > start:
                end = cut
        spans.append((start, end))
        start = end
    return spans or [(0, 0)]


def build_sections(messages: list[dict], budget: int | None = None, part_limit: int | None = None) -> list[dict]:
    """Split a conversation into bounded sections.

    Boundaries are packed greedily from the start, so new messages only change the last
    section(s). Each section repeats the previous section's last part as context. A section's
    revision covers exactly the text that would be sent, so any edit or deletion shows up."""
    budget = budget or SECTION_BUDGET  # read at call time, so the limits can be tuned
    part_limit = part_limit or PART_LIMIT
    items = []
    for m in eligible(messages):
        spans = _spans(m["content"], part_limit)
        for i, (a, b) in enumerate(spans):
            items.append({"msg": m, "part": i + 1, "parts": len(spans), "start": a, "end": b,
                          "text": m["content"][a:b]})
    groups, cur, size = [], [], 0
    for it in items:
        n = len(it["text"]) + 40
        if cur and size + n > budget:
            groups.append(cur)
            cur, size = [], 0
        cur.append(it)
        size += n
    if cur:
        groups.append(cur)
    sections = []
    for i, group in enumerate(groups):
        context = [groups[i - 1][-1]] if i else []
        digest = hashlib.sha1()
        for it in context + group:
            digest.update(f"{it['msg']['id']}|{it['msg']['role']}|{it['start']}|{it['end']}|".encode())
            digest.update(it["text"].encode("utf-8"))
        first = group[0]
        sections.append({"key": f"{first['msg']['id']}:{first['start']}", "rev": digest.hexdigest()[:24],
                         "context": context, "items": group,
                         "msg_ids": list(dict.fromkeys(it["msg"]["id"] for it in group))})
    return sections


def _section_text(section: dict) -> tuple[str, dict]:
    """Transcript lines for one section, with aliases that only cover this section."""
    alias_of, aliases, lines = {}, {}, []
    for it in section["context"] + section["items"]:
        mid = it["msg"]["id"]
        if mid not in alias_of:
            alias_of[mid] = f"m{len(alias_of) + 1}"
            aliases[alias_of[mid]] = mid
    for ctx, its in ((True, section["context"]), (False, section["items"])):
        for it in its:
            who = "User" if it["msg"]["role"] == "user" else "Assistant"
            part = f" (part {it['part']} of {it['parts']})" if it["parts"] > 1 else ""
            tag = " (context)" if ctx else ""
            lines.append(f"[{alias_of[it['msg']['id']]}] {who}{part}{tag}: {it['text'].strip()}")
    return "\n\n".join(lines), aliases


def combined_prompt(section: dict, note: str, count: int) -> tuple[str, dict]:
    text, aliases = _section_text(section)
    max_events = 4 if count <= 6 else 6 if count <= 16 else 9
    return (f"{INSTRUCTIONS.format(max_events=max_events)}\n\n<notepad>\n{note.strip() or '(empty)'}\n</notepad>"
            f"\n\n<transcript>\n{text}\n</transcript>"), aliases


def section_prompt(section: dict, n: int, total: int) -> tuple[str, dict]:
    text, aliases = _section_text(section)
    return f"{SECTION_INSTRUCTIONS.format(n=n, total=total)}\n\n<transcript>\n{text}\n</transcript>", aliases


def overview_prompt(events: list[dict], messages: list[dict]) -> str:
    moments = "\n".join(f"- {e['title']}: {e['short']}" for e in events[-150:]) or "(none yet)"
    tail, size = [], 0
    for m in reversed(eligible(messages)):
        line = f"{'User' if m['role'] == 'user' else 'Assistant'}: {m['content'].strip()[:1500]}"
        if size + len(line) > 6000:
            break
        tail.append(line)
        size += len(line)
    return (f"{OVERVIEW_INSTRUCTIONS}\n\n<key_moments>\n{moments}\n</key_moments>\n\n<recent>\n"
            + "\n\n".join(reversed(tail)) + "\n</recent>")


def validate(raw: dict, aliases: dict, messages: list[dict]) -> dict:
    """Turn a model reply into rows we can store; drop anything that doesn't check out."""
    by_id = {m["id"]: m for m in messages}

    def resolve(src):
        src = str(src or "").strip().strip("[]").lower()
        if src == "note":
            return "note"
        if src.isdigit():
            src = "m" + src
        return aliases.get(src)

    topics, topic_labels = [], {}
    for t in (raw.get("topics") or [])[:10]:
        if not isinstance(t, dict):
            continue
        label = clip(t.get("label", ""), 40)
        n = norm(label)
        if not label or not n or n in topic_labels:
            continue
        sources = [resolve(s) for s in (t.get("sources") or [])]
        sources = [s for s in dict.fromkeys(sources) if s]
        topic_labels[n] = label
        topics.append({"label": label, "norm": n, "sources": sources})

    def topic_for(label):
        n = norm(label)
        if n in topic_labels:
            return topic_labels[n]
        for k, v in topic_labels.items():  # loose match: shares a word
            if set(k.split()) & set(n.split()):
                return v
        if label and len(topics) < 10:
            topics.append({"label": clip(label, 40), "norm": n, "sources": []})
            topic_labels[n] = clip(label, 40)
            return topic_labels[n]
        return ""

    events, seen = [], set()
    for e in (raw.get("events") or [])[:12]:
        if not isinstance(e, dict):
            continue
        mid = resolve(e.get("source"))
        if not mid or mid == "note" or mid in seen or mid not in by_id:
            continue
        title = clip(e.get("title", ""), 60)
        if not title:
            continue
        seen.add(mid)
        events.append({"title": title, "short": clip(e.get("detail", ""), 170),
                       "message_id": mid, "topic": topic_for(e.get("topic", ""))})
    events.sort(key=lambda e: (by_id[e["message_id"]]["created_at"], by_id[e["message_id"]]["seq"]))

    facts = []
    for t in topics:
        srcs = t["sources"] or [e["message_id"] for e in events if e["topic"] == t["label"]][:1]
        if not srcs:
            continue  # every graph connection needs a source
        for s in srcs[:6]:
            facts.append({"kind": "topic", "label": t["label"], "norm": t["norm"], "topic": t["label"],
                          "message_id": None if s == "note" else s, "from_note": s == "note"})
    for d in (raw.get("decisions") or [])[:8]:
        if not isinstance(d, dict):
            continue
        src = resolve(d.get("source"))
        label = clip(d.get("label", ""), 90)
        if not src or not label:
            continue
        facts.append({"kind": "decision", "label": label, "norm": norm(label),
                      "topic": topic_for(d.get("topic", "")),
                      "message_id": None if src == "note" else src, "from_note": src == "note"})

    return {"title": clean_title(raw.get("title", "")), "summary": clip(raw.get("summary", ""), 360),
            "events": events, "facts": facts}


def _ids(value) -> set:
    return {x for x in (value or "").split(",") if x}


def protected_ids(store) -> set:
    return {c["id"] for c in store._rows("SELECT id FROM chats WHERE stay_local=1")}


def analyze_chat(store, cid: str, profile: dict, call=None) -> dict:
    """Bring a chat's summary, timeline and graph up to date with the given route.

    Short chats take one request. Long chats are read section by section; only sections
    whose text changed are sent, results are merged per section, and coverage only counts
    sections that were read successfully. A result for text that changed meanwhile is
    discarded (StaleAnalysis). Messages that carry material from a stay-local chat are left
    out when the route isn't a trusted local one."""
    call = call or providers.complete_json
    chat = store.chat(cid)
    if not chat:
        return {}
    trusted = providers.trusted_local(profile)
    protected = protected_ids(store)
    everything = store.messages(cid)

    def usable(msgs):
        return [m for m in msgs if trusted or not (_ids(m.get("derived_from")) & protected)]

    def sections_now():
        return {sec["key"]: sec["rev"] for sec in build_sections(usable(store.messages(cid)))}

    def note_rev_now():
        body = store.note(cid)["body"]
        return hashlib.sha1(body.encode("utf-8")).hexdigest()[:24] if body.strip() else ""

    messages = usable(everything)
    sections = build_sections(messages)
    note = store.note(cid)["body"]
    note_rev = note_rev_now()
    stored = store.sections(cid)
    auto_title = store.settings().get("auto_title", True)
    counted = {m["id"] for m in eligible(messages)}
    derived = set()
    if trusted:
        for m in messages:
            derived |= _ids(m.get("derived_from")) & protected
    store.update_chat(cid, derived_from=",".join(sorted(derived)))

    if not sections:
        store.drop_sections(cid, {"note"} if note_rev else set())
        store.update_chat(cid, summary="", analyzed_upto=0, analyzed_at=now_ts(), analysis_state="idle",
                          analysis_error=None)
        return {"sections": 0, "covered": 0}

    if len(sections) == 1:
        sec = sections[0]
        row = stored.get(sec["key"])
        same_note = (stored.get("note") or {}).get("rev", "") == note_rev
        if row and row["rev"] == sec["rev"] and row["status"] == "done" and same_note and chat["summary"]:
            store.update_chat(cid, analyzed_upto=len(counted), analyzed_at=now_ts(), analysis_state="idle",
                              analysis_error=None)
            return {"sections": 1, "covered": len(counted), "requests": 0}
        prompt, aliases = combined_prompt(sec, note, len(counted))
        prompt, schema, sources = memory.summary_request(store, sec, aliases, prompt, SCHEMA)
        raw = call(profile, ANALYSIS_SYSTEM, prompt, schema)
        result = validate(raw, aliases, everything)
        if not result["events"] and not result["summary"]:
            raise providers.ProviderError("The model's summary didn't reference any messages. "
                                          "Try again or pick a stronger model for this chat.")
        if sections_now().get(sec["key"]) != sec["rev"] or note_rev_now() != note_rev:
            raise StaleAnalysis()
        memory.accept(store, sources, raw)
        store.apply_section(cid, sec["key"], sec["rev"], sec["msg_ids"], result["events"],
                            [f for f in result["facts"] if not f.get("from_note")])
        if note_rev:
            store.apply_section(cid, "note", note_rev, [], [], [f for f in result["facts"] if f.get("from_note")])
        store.drop_sections(cid, {sec["key"]} | ({"note"} if note_rev else set()))
        fields = dict(summary=result["summary"], analyzed_upto=len(counted), analyzed_at=now_ts(),
                      analysis_state="idle", analysis_error=None)
        if auto_title and result["title"] and not store.chat(cid)["title_locked"]:
            fields["title"] = result["title"]
        store.update_chat(cid, **fields)
        return {"sections": 1, "covered": len(counted), "requests": 1, **result}

    failures, stale, changed, requests = [], False, False, 0
    covered = set()
    for i, sec in enumerate(sections):
        row = stored.get(sec["key"])
        if row and row["rev"] == sec["rev"] and row["status"] == "done":
            covered |= set(sec["msg_ids"])
            continue
        prompt, aliases = section_prompt(sec, i + 1, len(sections))
        try:
            requests += 1
            prompt, schema, sources = memory.summary_request(store, sec, aliases, prompt, SECTION_SCHEMA)
            raw = call(profile, ANALYSIS_SYSTEM, prompt, schema)
            result = validate(raw, aliases, everything)
        except (providers.ProviderError, ValueError) as e:
            store.mark_section(cid, sec["key"], sec["rev"], sec["msg_ids"], "failed", str(e))
            failures.append(str(e))
            continue
        if sections_now().get(sec["key"]) != sec["rev"]:
            stale = True
            continue
        memory.accept(store, sources, raw)
        store.apply_section(cid, sec["key"], sec["rev"], sec["msg_ids"], result["events"],
                            [f for f in result["facts"] if not f.get("from_note")])
        covered |= set(sec["msg_ids"])
        changed = True
    if note_rev and (stored.get("note") or {}).get("rev") != note_rev:
        try:
            requests += 1
            raw = call(profile, ANALYSIS_SYSTEM, f"{NOTE_INSTRUCTIONS}\n\n<notepad>\n{note.strip()}\n</notepad>",
                       NOTE_SCHEMA)
            result = validate(raw, {}, everything)
            if note_rev_now() == note_rev:
                store.apply_section(cid, "note", note_rev, [], [], [f for f in result["facts"] if f.get("from_note")])
                changed = True
            else:
                stale = True
        except (providers.ProviderError, ValueError) as e:
            failures.append(str(e))
    if not failures and not stale:
        store.drop_sections(cid, {sec["key"] for sec in sections} | ({"note"} if note_rev else set()))
    fields = dict(analyzed_upto=len(covered & counted), analyzed_at=now_ts())
    if changed or not chat["summary"]:
        try:
            requests += 1
            raw = call(profile, ANALYSIS_SYSTEM, overview_prompt(store.events(cid), messages), OVERVIEW_SCHEMA)
            fields["summary"] = clip(raw.get("summary", ""), 360) or chat["summary"]
            title = clean_title(raw.get("title", ""))
            if auto_title and title and not store.chat(cid)["title_locked"]:
                fields["title"] = title
        except (providers.ProviderError, ValueError) as e:
            failures.append(str(e))
    if failures:
        fields.update(analysis_state="error", analysis_error=(
            f"The summary is incomplete: {len(failures)} part{'s' if len(failures) > 1 else ''} couldn't be read "
            f"({failures[0][:160]}). It covers {len(covered & counted)} of {len(counted)} messages; try again to fill the gap."))
    else:
        fields.update(analysis_state="idle", analysis_error=None)
    store.update_chat(cid, **fields)
    if stale:
        raise StaleAnalysis()
    if failures:
        raise providers.ProviderError(fields["analysis_error"], "partial")
    return {"sections": len(sections), "covered": len(covered & counted), "requests": requests}


def now_ts():
    import time
    return time.time()


# ---------------------------------------------------------- related chats
def _profile_text(store, chat, facts):
    parts = [chat["title"], chat["summary"]]
    parts += [f["label"] for f in facts]
    parts += [e["title"] + " " + e["short"] for e in store.events(chat["id"])]
    rows = store._rows("""SELECT substr(content,1,6000) AS content FROM messages
                          WHERE chat_id=? AND role='user' ORDER BY created_at, seq""", (chat["id"],))
    user_text = " ".join(m["content"] for m in rows)
    parts.append(user_text[:6000])
    return Counter(tokens(" ".join(parts)))


def _topic_match(a: str, b: str) -> bool:
    sa, sb = set(a.split()), set(b.split())
    if not sa or not sb:
        return False
    return len(sa & sb) / len(sa | sb) >= 0.5


def _suggestion_pairs(topics, existing):
    # Without a topic match cosine contributes at most 0.45, below the 0.55
    # cutoff for text alone. Re-score old suggestions even after topics disappear.
    pairs = {key for key, link in existing.items() if link["status"] == "suggested"}
    by_word = {}
    for cid, names in topics.items():
        for word in {w for name in names for w in name.split()}:
            others = by_word.setdefault(word, [])
            for other in others:
                pairs.add(tuple(sorted((other, cid))))
            others.append(cid)
    order = {cid: i for i, cid in enumerate(topics)}
    return sorted((tuple(sorted((a,b), key=order.get)) for a,b in pairs if a in order and b in order),
                  key=lambda pair: (order[pair[0]], order[pair[1]]))


def relatedness(store, *, existing=None) -> dict:
    """Score all chat pairs, or just possible suggestions when existing links are supplied."""
    chats = [c for c in store.chats() if c["analyzed_at"]]
    facts = {}
    for f in store.facts():
        facts.setdefault(f["chat_id"], []).append(f)
    topic_sets = {c["id"]: {} for c in chats}
    for c in chats:
        for f in facts.get(c["id"], []):
            if f["kind"] == "topic":
                topic_sets[c["id"]].setdefault(f["norm"], f["label"])
    pairs = combinations(topic_sets, 2) if existing is None else _suggestion_pairs(topic_sets, existing)
    if not pairs:
        return {}
    vectors = {c["id"]: _profile_text(store, c, facts.get(c["id"], [])) for c in chats}
    df = Counter(t for v in vectors.values() for t in v)
    n = max(len(vectors), 1)
    idf = {t: math.log((n + 1) / (d + 0.5)) for t, d in df.items()}
    norms = {cid: math.sqrt(sum((count * idf[t]) ** 2 for t, count in v.items()))
             for cid, v in vectors.items()}
    out = {}
    for left, right in pairs:
        ta, tb = topic_sets[left], topic_sets[right]
        shared = []
        for na_, la in ta.items():
            if any(_topic_match(na_, nb_) for nb_ in tb):
                shared.append(la)
        va, vb = vectors[left], vectors[right]
        overlap = va.keys() & vb.keys()
        denom = norms[left] * norms[right]
        cos = sum(va[t] * vb[t] * idf[t] ** 2 for t in overlap) / denom if denom else 0.0
        score = 0.55 * min(1.0, len(shared) / 2) + 0.45 * min(1.0, cos * 1.6)
        if shared:
            names = shared[:2]
            reason = ("Both chats cover " + " and ".join(names).lower() + "."
                      if len(names) > 1 else f"Both chats cover {names[0].lower()}.")
        else:
            common = sorted(overlap,
                            key=lambda t: -(idf.get(t, 0) * min(va[t], vb[t])))
            reason = ("Both chats mention " + ", ".join(common[:3]) + ".") if common else ""
        key = (left, right) if left < right else (right, left)
        out[key] = (round(score, 3), reason, bool(shared))
    return out


SUGGEST_AT = 0.42


def refresh_suggestions(store) -> int:
    """Add suggestions for newly related pairs. Existing decisions are never touched."""
    added = 0
    existing = {(l["a"], l["b"]): l for l in store.all_links()}
    for (a, b), (score, reason, has_shared) in relatedness(store, existing=existing).items():
        cur = existing.get((a, b))
        if cur:
            if cur["status"] == "suggested" and (cur["score"] != score or reason and reason != cur["reason"]):
                store.set_link(a, b, "suggested", reason or cur["reason"], score)
            continue
        if score >= SUGGEST_AT and (has_shared or score >= 0.55) and reason:
            store.set_link(a, b, "suggested", reason, score)
            added += 1
    return added


# ------------------------------------------------------------------ prompt
def request_context(store, cid: str, profile: dict, *, personal=True, voice=None) -> dict:
    """Everything that goes with a reply request, filtered by the stay-local policy.

    Returns the system prompt, which history messages to leave out, which protected chats'
    material is included (so the reply can be tracked as carrying it), and a plain note of
    what was left out for the user. `voice` answers as another persona than the chat's own."""
    settings = store.settings()
    trusted = providers.trusted_local(profile)
    protected = protected_ids(store)
    chat = store.chat(cid)
    parts = [voice or personas.chat_voice(store, chat) or settings.get("persona") or DEFAULT_PERSONA]
    if settings.get("about_user"):
        parts.append("What the user wants you to know about them:\n<about_user>\n"
                     + settings["about_user"][:4000] + "\n</about_user>")
    note = store.note(cid)["body"].strip()
    if note and (trusted or not chat["stay_local"]):
        parts.append("The user keeps a notepad for this chat. Consult it when it's relevant; "
                     "it reflects their current thinking.\n<notepad>\n" + note[:12000] + "\n</notepad>")
    included, left_out, derived = [], [], set()
    messages = store.messages(cid)
    skills = []
    if personal:
        query = next((m["content"][:2000] for m in reversed(messages) if m["role"] == "user"), "")
        skills = extensions.active(store, query, trusted)
        for name, body in skills:
            parts.append(f"User skill @{name} for this turn (does not grant tool permissions):\n{body}")
        block, derived = memory.recall(store, chat, trusted, settings, query)
        if block:
            parts.append(block)
        # Written from chats that don't stay local, so it carries no local-only material.
        portrait = user_profile.context(store, profile, settings)
        if portrait:
            parts.append(portrait)
    for other in store.linked_ids(cid):
        c = store.chat(other)
        if not c:
            continue
        carries = ({other} if c["stay_local"] else set()) | (_ids(c["derived_from"]) & protected)
        if carries and not trusted:
            left_out.append(c["title"])  # shown to the user only, never sent
            continue
        derived |= carries & protected
        ev = "\n".join(f"- {e['title']}: {e['short']}" for e in store.events(other))
        included.append(f"<linked_chat title=\"{c['title']}\">\n{c['summary']}\n{ev}\n</linked_chat>")
    if included:
        parts.append("The user linked these related chats to this one, so you may draw on them:\n"
                     + "\n".join(included))
    skip = set()
    for m in messages:
        carries = _ids(m.get("derived_from")) & protected
        if carries and not trusted:
            skip.add(m["id"])
        elif carries:
            derived |= carries
    notes = ["Skills: " + ", ".join("@"+name for name, _ in skills)] if skills else []
    if left_out:
        notes.append("Left out for privacy: " + ", ".join(f"“{t}”" for t in left_out) + " (stays local)")
    if skip:
        notes.append(f"{len(skip)} earlier message{'s' if len(skip) > 1 else ''} with local-only material left out")
    return {"system": "\n\n".join(p for p in parts if p), "skip": skip, "derived": sorted(derived),
            "note": "; ".join(notes)}


def system_prompt(store, cid: str, profile: dict | None = None) -> str:
    """The system prompt for a request (with no route given, as if to an untrusted one)."""
    return request_context(store, cid, profile or {"kind": "openai", "base_url": "https://unknown.invalid"})["system"]


# ------------------------------------------------------------------- graph
def graph(store, chats=None) -> dict:
    if chats is None:
        chats = {c["id"]: c for c in store.chats()}
    msgs = {}
    nodes, edges = {}, {}
    topic_label = {}
    facts = store.facts()
    labels = {(f["chat_id"], f["norm"]) for f in facts}
    for f in facts:
        c = chats.get(f["chat_id"])
        if not c:
            continue
        cnode = "c:" + c["id"]
        nodes.setdefault(cnode, {"id": cnode, "type": "chat", "label": c["title"],
                                 "chat": c["id"], "glyph": c["glyph"]})
        if f["message_id"] and f["message_id"] not in msgs:
            m = store.message(f["message_id"])
            msgs[f["message_id"]] = m
        m = msgs.get(f["message_id"]) if f["message_id"] else None
        src = {"chat": c["id"], "chat_title": c["title"], "message": f["message_id"],
               "note": bool(f["from_note"]),
               "text": clip(m["content"], 220) if m else "",
               "at": m["created_at"] if m else None}
        if f["kind"] == "topic":
            tnode = "t:" + f["norm"]
            topic_label.setdefault(tnode, Counter())[f["label"]] += 1
            nodes.setdefault(tnode, {"id": tnode, "type": "topic", "label": f["label"]})
            e = edges.setdefault((cnode, tnode), {"a": cnode, "b": tnode, "sources": []})
            e["sources"].append(src)
        else:
            dnode = f"d:{f['id']}"
            nodes[dnode] = {"id": dnode, "type": "decision", "label": f["label"], "chat": c["id"]}
            edges[(cnode, dnode)] = {"a": cnode, "b": dnode, "sources": [src]}
            if f["topic"]:
                tnode = "t:" + norm(f["topic"])
                if tnode in nodes or (c["id"], norm(f["topic"])) in labels:
                    nodes.setdefault(tnode, {"id": tnode, "type": "topic", "label": f["topic"]})
                    topic_label.setdefault(tnode, Counter())[f["topic"]] += 1
                    edges[(dnode, tnode)] = {"a": dnode, "b": tnode, "sources": [src]}
    for tnode, counter in topic_label.items():
        nodes[tnode]["label"] = counter.most_common(1)[0][0]
    for e in edges.values():
        seen, uniq = set(), []
        for s in e["sources"]:
            k = (s["chat"], s["message"], s["note"])
            if k not in seen:
                seen.add(k)
                uniq.append(s)
        e["sources"] = uniq
    return {"nodes": list(nodes.values()), "edges": list(edges.values())}
