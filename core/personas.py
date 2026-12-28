"""Personas: AI characters the user makes. Each has a name, a picture, a way of thinking and talking,
and optionally its own model. A chat can be answered by one, or by several at once (core/council.py)."""
import base64
import binascii
import hashlib
import json
import re

from .store import new_id, now

MOST = 30
PICTURE_BYTES = 600_000  # the browser sends a 256-pixel square; this only stops something else
OWN = ("user", "automata")  # pictures that don't belong to a persona
ID = re.compile(r"[0-9a-f]{16}")
STARTERS = (
    ("Sage", "Patient teacher", "Explain from first principles, with one concrete example and clear steps. Check that "
     "the idea behind an answer is understood, not only the answer. Warm and unhurried."),
    ("Rivet", "Practical engineer", "Care about what can be built and kept working. Prefer simple solutions, name the "
     "edge cases and say how to test them. Blunt, brief and good-humoured."),
    ("Thorn", "Sceptic", "Look for the weakest assumption and the counterexample. Separate what is known from what is "
     "guessed, and say what evidence would change your mind. Dry, never cruel. Agree plainly when something holds up."),
    ("Lumen", "Scientist", "Compare hypotheses and evidence, give rough numbers and uncertainty, and suggest the "
     "quickest test that would settle the question. Curious and precise."),
    ("Atlas", "Strategist", "Weigh costs, timing and what can't be undone. Rank the options and recommend a next step "
     "that is easy to reverse. Calm and decisive."),
)


def image_type(data):
    for magic, mime in ((b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"),
                        (b"GIF87a", "image/gif"), (b"GIF89a", "image/gif")):
        if data.startswith(magic):
            return mime
    return "image/webp" if data[:4] == b"RIFF" and data[8:12] == b"WEBP" else None


def seed(store):
    """A few personas to begin with, once. Deleting them all doesn't bring them back."""
    with store.lock:
        if store._row("SELECT 1 FROM meta WHERE key='personas_seeded'"):
            return
        for name, about, brief in STARTERS:
            if not get(store, starter_id(name)):
                save(store, dict(id=starter_id(name), name=name, about=about, brief=brief))
        store._exec("INSERT INTO meta(key,value) VALUES('personas_seeded','1')")


def starter_id(name):
    """The same on every PC, so a backup's chats find them."""
    return hashlib.sha1(b"automata persona " + name.encode()).hexdigest()[:16]


def untouched(persona):
    return (persona["name"], persona["about"], persona["brief"]) in STARTERS


def get(store, pid):
    return store._row("SELECT * FROM personas WHERE id=?", (pid,)) if pid else None


def every(store):
    return store._rows("SELECT *, rowid AS place FROM personas ORDER BY created_at, rowid")


def view(store):
    """What every screen needs: no instructions, and pictures only as a version number."""
    drawn = {r["id"]: r["version"] for r in store._rows("SELECT id,version FROM pictures")}
    return dict(personas=[dict(id=p["id"], name=p["name"], about=p["about"], profile_id=p["profile_id"],
                               picture=drawn.get(p["id"], 0),
                               hue=int(p["place"] * 137.5) % 360)  # neighbours get clearly different colours
                          for p in every(store)],
                pictures={key: drawn.get(key, 0) for key in OWN})


def _text(data, key, limit, label):
    value = data.get(key) or ""
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{label} can be up to {limit:,} characters.")
    return value.strip()


def save(store, data, pid=None):
    name = " ".join(_text(data, "name", 40, "The name").split())
    if not name:
        raise ValueError("Give the persona a name.")
    about = " ".join(_text(data, "about", 120, "The short description").split())
    brief = _text(data, "brief", 6000, "Instructions")
    route = data.get("profile_id") or None
    if route is not None and (not isinstance(route, str) or not store.profile(route)):
        raise ValueError("That model route no longer exists.")
    with store.transaction():
        clash = store._row("SELECT id FROM personas WHERE name=? COLLATE NOCASE", (name,))
        if name.lower() == "automata" or clash and clash["id"] != pid:
            raise ValueError(f"There is already a persona called {name}.")
        if pid is None:
            if store._row("SELECT COUNT(*) n FROM personas")["n"] >= MOST:
                raise ValueError(f"You can have up to {MOST} personas.")
            pid = data.get("id") if isinstance(data.get("id"), str) and ID.fullmatch(data["id"]) else new_id()
            store._exec("INSERT INTO personas(id,name,about,brief,profile_id,created_at) VALUES(?,?,?,?,?,?)",
                        (pid, name, about, brief, route, now()))
        else:
            if not get(store, pid):
                raise ValueError("That persona was deleted.")
            store._exec("UPDATE personas SET name=?,about=?,brief=?,profile_id=? WHERE id=?",
                        (name, about, brief, route, pid))
    return get(store, pid)


def delete(store, pid):
    with store.transaction():
        store._exec("DELETE FROM personas WHERE id=?", (pid,))
        store._exec("DELETE FROM pictures WHERE id=?", (pid,))
        store._exec("UPDATE chats SET persona_id=NULL WHERE persona_id=?", (pid,))


def set_picture(store, key, encoded):
    """Store a picture sent as base64, or remove it (None)."""
    if key not in OWN and not get(store, key):
        raise ValueError("That persona was deleted.")
    if encoded is None:
        store._exec("DELETE FROM pictures WHERE id=?", (key,))
        return
    try:
        data = base64.b64decode(encoded, validate=True) if isinstance(encoded, str) else b""
    except (binascii.Error, ValueError):
        data = b""
    if not data or len(data) > PICTURE_BYTES or not image_type(data):
        raise ValueError("Use a PNG, JPEG, WebP or GIF picture.")
    store._exec("INSERT OR REPLACE INTO pictures(id,data,version) VALUES(?,?,?)", (key, data, int(now() * 1000)))


def picture(store, key):
    row = store._row("SELECT data FROM pictures WHERE id=?", (key,))
    return row and row["data"]


# ---------------------------------------------------------------- in replies
def voice(persona):
    about = f" {persona['about'].rstrip('.')}." if persona["about"] else ""
    return (f"You are {persona['name']}, an AI persona in Automata, a workspace where the user keeps long-running "
            f"conversations.{about}\n{persona['brief']}\nKeep this character in how you talk and in what you notice. "
            "Accuracy and the user's request come before the character. Use Markdown when it helps.")


def chat_voice(store, chat):
    """The instructions of the persona that answers in this chat, or None for Automata's own."""
    persona = get(store, chat and chat.get("persona_id"))
    return voice(persona) if persona else None


def stamp(persona):
    """Kept with a message, so it still says who wrote it after the persona is renamed or deleted."""
    return json.dumps(dict(id=persona["id"], name=persona["name"]), ensure_ascii=False) if persona else ""


def check_stamp(value):
    """A stamp from another device or a backup, or '' when it isn't one."""
    try:
        data = json.loads(value) if isinstance(value, str) and len(value) < 400 else None
    except ValueError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("name"), str) or not data["name"].strip() \
            or not isinstance(data.get("id"), str) or not ID.fullmatch(data["id"]):
        return ""
    return stamp(dict(id=data["id"], name=data["name"].strip()[:40]))


def author(message, fallback="Automata"):
    try:
        return json.loads(message.get("persona") or "{}").get("name") or fallback
    except ValueError:
        return fallback


# ---------------------------------------------------------------- backups
def dump(store):
    pictures = {r["id"]: base64.b64encode(r["data"]).decode() for r in store._rows("SELECT id,data FROM pictures")}
    return dict(personas=[{k: p[k] for k in ("id", "name", "about", "brief")} | dict(picture=pictures.get(p["id"]))
                          for p in every(store)],
                pictures={key: pictures[key] for key in OWN if key in pictures})


def restore(store, data):
    """Add what a backup has and this PC doesn't. Only starter personas nobody edited are replaced."""
    def draw(key, encoded):
        if encoded and picture(store, key) is None:
            try:
                set_picture(store, key, encoded)
            except ValueError:
                pass
    for item in data.get("personas") if isinstance(data.get("personas"), list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not ID.fullmatch(item["id"]):
            continue
        here = get(store, item["id"])
        if here and not untouched(here):
            continue
        try:
            made = save(store, {k: item.get(k) for k in ("id", "name", "about", "brief")}, here and here["id"])
        except ValueError:
            continue
        draw(made["id"], item.get("picture"))
    own = data.get("pictures") if isinstance(data.get("pictures"), dict) else {}
    for key in OWN:
        draw(key, own.get(key))
