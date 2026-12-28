"""SQLite storage for Automata.

One connection guarded by a re-entrant lock. Every public method is safe to call
from any thread. Rows come back as plain dicts so they can be JSON-encoded.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import threading
import time
import uuid

SCHEMA = """
CREATE TABLE IF NOT EXISTS courses(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, data TEXT NOT NULL,
  revision INTEGER NOT NULL, updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS learn_events(
  id TEXT PRIMARY KEY, course TEXT REFERENCES courses(id) ON DELETE CASCADE,
  key TEXT NOT NULL, title TEXT NOT NULL, kind TEXT NOT NULL, date TEXT NOT NULL,
  start TEXT NOT NULL DEFAULT '', finish TEXT NOT NULL DEFAULT '', place TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '',
  quote TEXT NOT NULL DEFAULT '', at REAL NOT NULL DEFAULT 0, edited INTEGER NOT NULL DEFAULT 0,
  hidden INTEGER NOT NULL DEFAULT 0, reminded TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS learn_news(
  id TEXT PRIMARY KEY, course TEXT REFERENCES courses(id) ON DELETE CASCADE,
  kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '',
  url TEXT NOT NULL DEFAULT '', at REAL NOT NULL DEFAULT 0, digest TEXT NOT NULL DEFAULT '',
  found REAL NOT NULL, seen INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS learn_mail(
  id TEXT PRIMARY KEY, connector TEXT NOT NULL, sender TEXT NOT NULL, title TEXT NOT NULL,
  summary TEXT NOT NULL, task TEXT NOT NULL DEFAULT '', sort TEXT NOT NULL, model INTEGER NOT NULL DEFAULT 0,
  moved INTEGER NOT NULL DEFAULT 0, deadline TEXT NOT NULL DEFAULT '', start TEXT NOT NULL DEFAULT '',
  quote TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '', warning TEXT NOT NULL DEFAULT '',
  at REAL NOT NULL, found REAL NOT NULL,
  seen INTEGER NOT NULL DEFAULT 0, done INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS learn_chat(
  id TEXT PRIMARY KEY, course TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL,
  changes TEXT NOT NULL DEFAULT '[]', undo TEXT NOT NULL DEFAULT '', at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS materials(
  id TEXT PRIMARY KEY, course TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
  name TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL, scanned INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS course_materials ON materials(course);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS chats(
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL DEFAULT 'New chat',
  title_locked INTEGER NOT NULL DEFAULT 0,
  glyph TEXT NOT NULL DEFAULT 'chats',
  profile_id TEXT,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  summary TEXT NOT NULL DEFAULT '',
  analyzed_upto INTEGER NOT NULL DEFAULT 0,
  analysis_state TEXT NOT NULL DEFAULT 'idle',
  analysis_error TEXT,
  analyzed_at REAL,
  sample INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS code_tasks(
  chat_id TEXT PRIMARY KEY REFERENCES chats(id) ON DELETE CASCADE,
  folder TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS code_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id TEXT NOT NULL REFERENCES code_tasks(chat_id) ON DELETE CASCADE,
  tool TEXT NOT NULL, arg TEXT NOT NULL, detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages(
  id TEXT PRIMARY KEY,
  chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
  seq INTEGER NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('user','assistant')),
  content TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL,
  model TEXT,
  profile_id TEXT,
  status TEXT NOT NULL DEFAULT 'ok',
  error TEXT
);
CREATE TABLE IF NOT EXISTS voids(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, color TEXT NOT NULL, job TEXT NOT NULL,
  chat_id TEXT REFERENCES chats(id) ON DELETE SET NULL, profile_id TEXT,
  web INTEGER NOT NULL DEFAULT 1, calendar INTEGER NOT NULL DEFAULT 0, connectors TEXT NOT NULL DEFAULT '[]',
  schedule TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, notes TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL, last_at REAL, fails INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS void_runs(
  id TEXT PRIMARY KEY, void_id TEXT NOT NULL REFERENCES voids(id) ON DELETE CASCADE,
  at REAL NOT NULL, ended REAL, status TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '',
  activity TEXT NOT NULL DEFAULT '[]', message_id TEXT, seen INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS void_runs_void ON void_runs(void_id, at);
CREATE TABLE IF NOT EXISTS papers(
 id TEXT PRIMARY KEY, project TEXT COLLATE NOCASE NOT NULL, filename TEXT NOT NULL,
 title TEXT NOT NULL, digest TEXT NOT NULL, content BLOB NOT NULL,
 status TEXT NOT NULL DEFAULT 'Unread', idea TEXT NOT NULL DEFAULT '', novelty TEXT NOT NULL DEFAULT '',
 contribution TEXT NOT NULL DEFAULT '', relevance TEXT NOT NULL DEFAULT '',
 created REAL NOT NULL, updated REAL NOT NULL, UNIQUE(project,digest)
);
CREATE TABLE IF NOT EXISTS lab_history(
  message_id TEXT PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
  chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS lab_runs(
  message_id TEXT PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
  state TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS messages_chat ON messages(chat_id, created_at, seq);
CREATE TABLE IF NOT EXISTS personal_memory(
  id TEXT PRIMARY KEY, topic TEXT NOT NULL, value TEXT NOT NULL,
  source TEXT REFERENCES messages(id) ON DELETE CASCADE,
  private INTEGER NOT NULL, updated REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS memory_source ON personal_memory(source);
CREATE TABLE IF NOT EXISTS memory_flags(
  id TEXT PRIMARY KEY REFERENCES personal_memory(id) ON DELETE CASCADE,
  state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS extensions(
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL, body TEXT NOT NULL,
  keywords TEXT NOT NULL, cloud INTEGER NOT NULL, enabled INTEGER NOT NULL,
  description TEXT NOT NULL, UNIQUE(kind,name)
);
CREATE TABLE IF NOT EXISTS memory_pending(
  source TEXT PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
  typed_length INTEGER NOT NULL, private INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS media(
  message_id TEXT PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
  images TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS docs(
  id TEXT PRIMARY KEY,
  chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
  message_id TEXT NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
  number INTEGER NOT NULL,
  name TEXT NOT NULL,
  pages INTEGER NOT NULL DEFAULT 0,
  body TEXT NOT NULL,
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS docs_chat ON docs(chat_id, number);
CREATE TABLE IF NOT EXISTS compacted(
  chat_id TEXT PRIMARY KEY REFERENCES chats(id) ON DELETE CASCADE,
  boundary TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notes(
  chat_id TEXT PRIMARY KEY REFERENCES chats(id) ON DELETE CASCADE,
  body TEXT NOT NULL DEFAULT '',
  version INTEGER NOT NULL DEFAULT 0,
  updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
  pos INTEGER NOT NULL,
  title TEXT NOT NULL,
  short TEXT NOT NULL DEFAULT '',
  message_id TEXT NOT NULL,
  topic TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS events_chat ON events(chat_id, pos);
CREATE TABLE IF NOT EXISTS facts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK(kind IN ('topic','decision')),
  label TEXT NOT NULL,
  norm TEXT NOT NULL,
  topic TEXT NOT NULL DEFAULT '',
  message_id TEXT,
  from_note INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS facts_chat ON facts(chat_id);
CREATE TABLE IF NOT EXISTS links(
  a TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
  b TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
  status TEXT NOT NULL CHECK(status IN ('suggested','linked','dismissed')),
  reason TEXT NOT NULL DEFAULT '',
  score REAL NOT NULL DEFAULT 0,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  PRIMARY KEY(a, b),
  CHECK(a < b)
);
CREATE INDEX IF NOT EXISTS links_b_status ON links(b, status);
CREATE INDEX IF NOT EXISTS links_a_status ON links(a, status);
CREATE INDEX IF NOT EXISTS messages_by_role ON messages(chat_id, role);
CREATE TABLE IF NOT EXISTS profiles(
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('ollama','openai','anthropic')),
  base_url TEXT NOT NULL DEFAULT '',
  api_key TEXT NOT NULL DEFAULT '',
  model TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS analysis_sections(
  chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
  key TEXT NOT NULL,
  rev TEXT NOT NULL,
  msg_ids TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'done',
  error TEXT,
  updated_at REAL NOT NULL,
  PRIMARY KEY(chat_id, key)
);
CREATE TABLE IF NOT EXISTS note_edits(
  edit_id TEXT PRIMARY KEY,
  chat_id TEXT NOT NULL,
  body_hash TEXT NOT NULL,
  base_version INTEGER,
  parent TEXT,
  result_version INTEGER NOT NULL,
  conflict INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS deleted_chats(id TEXT PRIMARY KEY, deleted_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS groups(
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS personas(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, about TEXT NOT NULL, brief TEXT NOT NULL,
  profile_id TEXT, created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS pictures(id TEXT PRIMARY KEY, data BLOB NOT NULL, version INTEGER NOT NULL);
"""

DEFAULT_PERSONA = (
    "You are Automata, the assistant in a workspace where the user keeps long-running conversations. "
    "Be warm, clear and straightforward, like a friend who knows the subject well."
)

DEFAULT_SETTINGS = {
    "workspace": {},
    "connectors": [],          # MCP programs and the tools they offered when added (core/connectors.py)
    "pointer": {},             # Void on the desktop (core/pointer.py)
    "learn_sources": {},       # Drive folders, checks and notifications (core/study_plan.py)
    "swarm": {},
    "roles": {},
    "default_profile": None,
    "persona": DEFAULT_PERSONA,
    "remote_enabled": False,
    "phone_modes": True,       # paired phones may use Code, Research Lab and Learn
    "remote_port": None,
    "remote_token": None,
    "memory_use": True, "memory_learn": True, "memory_cloud": False,
    "about_user": None,        # appended to the instructions, like "custom instructions" elsewhere
    "user_profile": None,      # {text, built_at, ...}: written from chat summaries (core/user_profile.py)
    "auto_summary": True,      # write summaries/timelines after replies (off: only on request)
    "auto_title": True,        # let summaries rename chats
    "auto_group": False,       # file chats into groups after their summary (core/grouping.py)
    "predict_next": True,      # guess the user's next message after a reply (core/next_message.py)
    "summary_profile": None,   # None: each chat's own route; otherwise this route (+ summary_model)
    "summary_model": None,
    "context_messages": 0,     # how many recent messages go to the model (0: all)
    "answer_quality": "auto",
    "temperature": None,       # None: the model's default
    "max_tokens": None,        # None: provider default
    "effort": None,            # low | medium | high | xhigh | max (reasoning models only)
    "show_thinking": True,     # ask models to show their reasoning, and keep it with the reply
    "protect_local_chats": False,  # True: new chats that start on a trusted local route stay local
    "banner_style": "art",     # art | image | gradient | none
    "banner_layout": "side",   # side | full
    "banner_height": "regular",  # compact | regular | tall
    "banner_x": None,          # focus point, percent (None: the artwork's own default)
    "banner_y": None,
    "banner_version": 0,       # bumps when a new image is uploaded (cache-busting)
}

GLYPHS = ("chats", "layers", "spark", "timeline", "phone", "note", "graph", "cpu")


class EditReused(Exception):
    """A note edit id came back with different text."""


def now() -> float:
    return time.time()


def new_id() -> str:
    return uuid.uuid4().hex[:16]


def pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


class Store:
    def __init__(self, path: str):
        self.path = path
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        with self.lock:
            self.db.execute("PRAGMA foreign_keys=ON")
            if path != ":memory:":
                self.db.execute("PRAGMA journal_mode=WAL")
            if self._row("SELECT 1 FROM sqlite_master WHERE name='dots'") and not self._row("SELECT 1 FROM sqlite_master WHERE name='voids'"):
                self.db.executescript("""ALTER TABLE dots RENAME TO voids; ALTER TABLE dot_runs RENAME TO void_runs;
                    ALTER TABLE void_runs RENAME COLUMN dot_id TO void_id; DROP INDEX IF EXISTS dot_runs_dot;""")  # their first name
            self.db.executescript(SCHEMA)
            cols = {r[1] for r in self.db.execute("PRAGMA table_info(chats)")}
            if "model" not in cols:  # added after the first release: a per-chat model choice
                self.db.execute("ALTER TABLE chats ADD COLUMN model TEXT")
            if "group_id" not in cols:  # chats can sit in one user-made group
                self.db.execute("ALTER TABLE chats ADD COLUMN group_id TEXT")
            self._add_column("chats", "group_locked", "INTEGER NOT NULL DEFAULT 0")  # taken out of a group: don't file it again
            # Privacy policy: a chat that stays local only talks to trusted local routes.
            self._add_column("chats", "stay_local", "INTEGER NOT NULL DEFAULT 0")
            # Protected chats whose material went into this chat's summary (comma separated ids).
            self._add_column("chats", "derived_from", "TEXT NOT NULL DEFAULT ''")
            self._add_column("profiles", "trusted_local", "INTEGER NOT NULL DEFAULT 0")
            # Protected chats whose material was in the prompt that produced a reply.
            self._add_column("messages", "derived_from", "TEXT NOT NULL DEFAULT ''")
            # What was left out of a reply's context for privacy, shown under the reply.
            self._add_column("messages", "context_note", "TEXT NOT NULL DEFAULT ''")
            # Tools a reply used (searches, pages read, files), as JSON, shown under the reply.
            self._add_column("messages", "activity", "TEXT NOT NULL DEFAULT ''")
            # Timings and token counts of the model calls behind a reply, as JSON (the chat's stats panel).
            self._add_column("messages", "stats", "TEXT NOT NULL DEFAULT ''")
            # Who answers in a chat, and who wrote a reply ({id, name}; empty: Automata). See core/personas.py.
            self._add_column("chats", "persona_id", "TEXT")
            self._add_column("messages", "persona", "TEXT NOT NULL DEFAULT ''")
            # The analysis section a timeline item or graph fact came from.
            self._add_column("events", "section", "TEXT NOT NULL DEFAULT ''")
            self._add_column("facts", "section", "TEXT NOT NULL DEFAULT ''")
            mcols = {r[1] for r in self.db.execute("PRAGMA table_info(messages)")}
            if "thinking" not in mcols:  # the model's visible reasoning, shown above a reply
                self.db.execute("ALTER TABLE messages ADD COLUMN thinking TEXT NOT NULL DEFAULT ''")
            if "thought_for" not in mcols:  # seconds spent thinking
                self.db.execute("ALTER TABLE messages ADD COLUMN thought_for REAL")
            # What the model wrote when the user had the chat compacted (core/compacting.py).
            for column in ("keep", "kept", "summary"):
                self._add_column("compacted", column, "TEXT NOT NULL DEFAULT ''")
            self._add_column("code_tasks", "goal", "TEXT NOT NULL DEFAULT ''")
            self._add_column("code_tasks", "steps", "TEXT NOT NULL DEFAULT '[]'")
            if self.db.execute("PRAGMA user_version").fetchone()[0] < 1:
                self._rename_assistant()
                self.db.execute("PRAGMA user_version=1")
            # A previous run may have died mid-reply or mid-summary.
            self.db.execute(
                "UPDATE messages SET status='stopped' WHERE status='streaming'")
            self.db.execute(
                "UPDATE chats SET analysis_state='idle' WHERE analysis_state IN ('pending','running')")

    def _rename_assistant(self):
        """The assistant once had a name of its own. Summaries, its picture and settings go by Automata now; messages stay as they are."""
        old, new = "Clanker", "Automata"
        for table, column in (("chats", "summary"), ("events", "title"), ("events", "short"), ("facts", "label")):
            self.db.execute(f"UPDATE {table} SET {column}=REPLACE({column},?,?) WHERE instr({column},?)", (old, new, old))
        self.db.execute("UPDATE facts SET norm=REPLACE(norm,?,?) WHERE instr(norm,?)", (old.lower(), new.lower(), old.lower()))
        self.db.execute("UPDATE settings SET value=REPLACE(value,?,?) WHERE key IN ('user_profile','persona') AND instr(value,?)", (old, new, old))
        if not self.db.execute("SELECT 1 FROM pictures WHERE id=?", (new.lower(),)).fetchone():
            self.db.execute("UPDATE pictures SET id=? WHERE id=?", (new.lower(), old.lower()))

    # ------------------------------------------------------------------ helpers
    def _add_column(self, table, column, decl):
        cols = {r[1] for r in self.db.execute(f"PRAGMA table_info({table})")}
        if column not in cols:
            self.db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")

    def _rows(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def _row(self, sql, args=()):
        with self.lock:
            r = self.db.execute(sql, args).fetchone()
            return dict(r) if r else None

    def _exec(self, sql, args=()):
        with self.lock:
            return self.db.execute(sql, args)

    def transaction(self):
        return _Tx(self)

    # ----------------------------------------------------------------- settings
    def settings(self) -> dict:
        out = dict(DEFAULT_SETTINGS)
        for r in self._rows("SELECT key, value FROM settings"):
            try:
                out[r["key"]] = json.loads(r["value"])
            except ValueError:
                pass
        return out

    def set_setting(self, key: str, value):
        if key not in DEFAULT_SETTINGS:
            raise KeyError(key)
        self._exec("INSERT INTO settings(key,value) VALUES(?,?) "
                   "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (key, json.dumps(value)))

    def remote_token(self) -> str:
        with self.lock:
            token = self.settings().get("remote_token")
            if not token:
                token = secrets.token_urlsafe(24)
                self.set_setting("remote_token", token)
            return token

    # ----------------------------------------------------------------- profiles
    def profiles(self) -> list[dict]:
        return self._rows("SELECT * FROM profiles ORDER BY created_at")

    def profile(self, pid) -> dict | None:
        if not pid:
            return None
        return self._row("SELECT * FROM profiles WHERE id=?", (pid,))

    def save_profile(self, data: dict, pid: str | None = None) -> dict:
        with self.lock:
            if pid:
                cur = self.profile(pid)
                if not cur:
                    raise KeyError(pid)
                merged = {**cur, **{k: v for k, v in data.items() if k in
                                    ("name", "kind", "base_url", "api_key", "model", "trusted_local")}}
                self._exec("UPDATE profiles SET name=?,kind=?,base_url=?,api_key=?,model=?,trusted_local=? WHERE id=?",
                           (merged["name"], merged["kind"], merged["base_url"],
                            merged["api_key"], merged["model"], int(bool(merged.get("trusted_local"))), pid))
                return self.profile(pid)
            pid = new_id()
            self._exec("INSERT INTO profiles(id,name,kind,base_url,api_key,model,trusted_local,created_at) "
                       "VALUES(?,?,?,?,?,?,?,?)",
                       (pid, data["name"], data["kind"], data.get("base_url", ""),
                        data.get("api_key", ""), data.get("model", ""), int(bool(data.get("trusted_local"))), now()))
            if not self.settings().get("default_profile"):
                self.set_setting("default_profile", pid)
            return self.profile(pid)

    def delete_profile(self, pid: str):
        with self.lock:
            self._exec("DELETE FROM profiles WHERE id=?", (pid,))
            self._exec("UPDATE chats SET profile_id=NULL WHERE profile_id=?", (pid,))
            if self.settings().get("summary_profile") == pid:
                self.set_setting("summary_profile", None)
                self.set_setting("summary_model", None)
            if self.settings().get("default_profile") == pid:
                rest = self.profiles()
                self.set_setting("default_profile", rest[0]["id"] if rest else None)

    # -------------------------------------------------------------------- chats
    CHAT_LIST_SQL = """
      SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.chat_id=c.id) AS message_count,
             (SELECT COUNT(*) FROM messages m WHERE m.chat_id=c.id AND m.role='user') AS prompt_count,
             (SELECT COUNT(*) FROM links l WHERE (l.a=c.id OR l.b=c.id) AND l.status='linked') AS linked_count,
             (SELECT COUNT(*) FROM links l WHERE (l.a=c.id OR l.b=c.id) AND l.status='suggested') AS suggested_count
      FROM chats c"""

    def _revision(self):
        return self.db.total_changes, self.db.execute("PRAGMA data_version").fetchone()[0]

    def chats(self) -> list[dict]:
        # Invalidate on local writes and on commits by other connections. Never cache
        # an intermediate result from a transaction that might be rolled back.
        query = self.CHAT_LIST_SQL + " ORDER BY c.updated_at DESC"
        with self.lock:
            if self.db.in_transaction:
                return self._rows(query)
            version = self._revision()
            if version != getattr(self, "_chat_version", None):
                self._chat_rows = {row["id"]: row for row in self._rows(query)}
                self._chat_version = version
            return [row.copy() for row in self._chat_rows.values()]

    def chat(self, cid: str) -> dict | None:
        with self.lock:
            if not self.db.in_transaction and getattr(self, "_chat_version", None) == self._revision():
                row = self._chat_rows.get(cid)
                return row.copy() if row else None
            return self._row(self.CHAT_LIST_SQL + " WHERE c.id=?", (cid,))

    def chat_profile(self, chat: dict | None) -> dict | None:
        """The chat's route, with the chat's own model choice applied."""
        p = self.profile(chat and chat.get("profile_id"))
        if p and chat.get("model"):
            p = {**p, "model": chat["model"]}
        return p

    def create_chat(self, title: str = "New chat", profile_id=None, glyph=None,
                    created_at=None, sample=False, cid=None, model=None, stay_local=False) -> dict:
        t = created_at or now()
        cid = cid or new_id()
        with self.lock:
            if glyph not in GLYPHS:
                count = self._row("SELECT COUNT(*) n FROM chats")["n"]
                glyph = GLYPHS[count % len(GLYPHS)]
            self._exec("INSERT INTO chats(id,title,glyph,profile_id,model,created_at,updated_at,sample) "
                       "VALUES(?,?,?,?,?,?,?,?)",
                       (cid, title.strip()[:120] or "New chat", glyph, profile_id, model or None, t, t, int(sample)))
            self._exec("INSERT INTO notes(chat_id,body,version,updated_at) VALUES(?,?,0,?)",
                       (cid, "", t))
            if stay_local:
                self._exec("UPDATE chats SET stay_local=1 WHERE id=?", (cid,))
        return self.chat(cid)

    def update_chat(self, cid: str, **fields):
        allowed = {"title", "title_locked", "profile_id", "model", "group_id", "stay_local", "derived_from", "persona_id",
                   "summary", "analyzed_upto",
                   "analysis_state", "analysis_error", "analyzed_at", "updated_at", "glyph"}
        keys = [k for k in fields if k in allowed]
        if not keys:
            return
        if fields.get("group_id", "") is None:
            self._exec("UPDATE chats SET group_locked=1 WHERE id=? AND group_id IS NOT NULL", (cid,))
        self._exec(f"UPDATE chats SET {', '.join(k + '=?' for k in keys)} WHERE id=?",
                   [fields[k] for k in keys] + [cid])

    def touch(self, cid: str):
        self._exec("UPDATE chats SET updated_at=? WHERE id=?", (now(), cid))

    def delete_chat(self, cid: str):
        with self.transaction():
            self._exec("DELETE FROM chats WHERE id=?", (cid,))
            # Remember it, so a device that still has it queued can't bring it back.
            self._exec("INSERT OR REPLACE INTO deleted_chats(id,deleted_at) VALUES(?,?)", (cid, now()))

    def was_deleted(self, cid: str) -> bool:
        return bool(self._row("SELECT 1 AS x FROM deleted_chats WHERE id=?", (cid,)))

    # ------------------------------------------------------------------- groups
    def groups(self) -> list[dict]:
        return self._rows("""SELECT g.*, (SELECT COUNT(*) FROM chats c WHERE c.group_id=g.id) AS chat_count
                             FROM groups g ORDER BY g.created_at""")

    def group(self, gid) -> dict | None:
        if not gid:
            return None
        return self._row("""SELECT g.*, (SELECT COUNT(*) FROM chats c WHERE c.group_id=g.id) AS chat_count
                            FROM groups g WHERE g.id=?""", (gid,))

    def create_group(self, name: str, gid: str | None = None, created_at=None) -> dict:
        gid = gid or new_id()
        self._exec("INSERT INTO groups(id,name,created_at) VALUES(?,?,?)",
                   (gid, name.strip()[:80] or "Group", created_at or now()))
        return self.group(gid)

    def rename_group(self, gid: str, name: str):
        self._exec("UPDATE groups SET name=? WHERE id=?", (name.strip()[:80], gid))

    def delete_group(self, gid: str):
        """Remove a group; its chats stay, just ungrouped."""
        with self.transaction():
            self._exec("UPDATE chats SET group_id=NULL,group_locked=1 WHERE group_id=?", (gid,))
            self._exec("DELETE FROM groups WHERE id=?", (gid,))

    def group_chats(self, gid: str) -> list[dict]:
        return self._rows(self.CHAT_LIST_SQL + " WHERE c.group_id=? ORDER BY c.created_at", (gid,))

    # ----------------------------------------------------------------- messages
    def messages(self, cid: str) -> list[dict]:
        return self._rows("SELECT * FROM messages WHERE chat_id=? ORDER BY created_at, seq", (cid,))

    def message(self, mid: str) -> dict | None:
        return self._row("SELECT * FROM messages WHERE id=?", (mid,))

    def add_message(self, cid: str, role: str, content: str, status="ok", model=None,
                    profile_id=None, created_at=None, mid=None, error=None, thinking="",
                    thought_for=None, derived_from="", context_note="", persona="") -> dict:
        with self.lock:
            seq = self._row("SELECT COALESCE(MAX(seq),0)+1 n FROM messages WHERE chat_id=?", (cid,))["n"]
            mid = mid or new_id()
            t = created_at or now()
            self._exec("INSERT INTO messages(id,chat_id,seq,role,content,created_at,model,profile_id,status,error,"
                       "thinking,thought_for,derived_from,context_note,persona) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (mid, cid, seq, role, content, t, model, profile_id, status, error, thinking or "",
                        thought_for, derived_from or "", context_note or "", persona or ""))
            self._exec("UPDATE chats SET updated_at=? WHERE id=?", (max(t, now()), cid))
            return self.message(mid)

    def update_message(self, mid: str, **fields):
        allowed = {"content", "status", "error", "model", "thinking", "thought_for", "derived_from", "context_note",
                   "activity", "stats"}
        keys = [k for k in fields if k in allowed]
        if keys:
            self._exec(f"UPDATE messages SET {', '.join(k + '=?' for k in keys)} WHERE id=?",
                       [fields[k] for k in keys] + [mid])

    def delete_message(self, mid: str):
        # Timeline items and graph links that cite it go too, so nothing points at a gone message.
        with self.transaction():
            self._exec("DELETE FROM events WHERE message_id=?", (mid,))
            self._exec("DELETE FROM facts WHERE message_id=?", (mid,))
            self._exec("DELETE FROM messages WHERE id=?", (mid,))

    # -------------------------------------------------------------------- docs
    # Attachments too big to paste into a message are kept here; the model reads them in parts.
    def docs(self, cid: str) -> list[dict]:
        """A chat's documents without their text: number, name and size."""
        return self._rows("SELECT id, number, name, pages, length(body) chars, message_id FROM docs "
                          "WHERE chat_id=? ORDER BY number", (cid,))

    def doc(self, cid: str, number: int) -> dict | None:
        return self._row("SELECT * FROM docs WHERE chat_id=? AND number=?", (cid, number))

    def next_doc(self, cid: str) -> int:
        return self._row("SELECT COALESCE(MAX(number),0)+1 n FROM docs WHERE chat_id=?", (cid,))["n"]

    def add_doc(self, cid: str, mid: str, name: str, body: str, pages: int = 0) -> int:
        with self.lock:
            number = self.next_doc(cid)
            self._exec("INSERT INTO docs(id,chat_id,message_id,number,name,pages,body,created_at) VALUES(?,?,?,?,?,?,?,?)",
                       (new_id(), cid, mid, number, name, pages, body, now()))
            return number

    # -------------------------------------------------------------------- notes
    def note(self, cid: str) -> dict:
        return self._row("SELECT * FROM notes WHERE chat_id=?", (cid,)) or {
            "chat_id": cid, "body": "", "version": 0, "updated_at": 0}

    def note_edit(self, edit_id: str) -> dict | None:
        return self._row("SELECT * FROM note_edits WHERE edit_id=?", (edit_id,))

    def apply_note_edit(self, cid: str, body: str, base_version, edit_id: str | None = None,
                        parent: str | None = None) -> dict:
        """Apply one note edit exactly once.

        The note and the edit's receipt are written in the same transaction, so a retried
        edit (same id, same text) returns the stored outcome instead of applying twice.
        Reusing an id with different text raises EditReused. Genuine conflicts keep both texts."""
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        with self.transaction():
            if edit_id:
                seen = self.note_edit(edit_id)
                if seen:
                    if seen["chat_id"] != cid or seen["body_hash"] != digest:
                        raise EditReused(edit_id)
                    return {"note": self.note(cid), "conflict": bool(seen["conflict"]), "replay": True,
                            "version": seen["result_version"]}
            cur = self.note(cid)
            clean = base_version is None or int(base_version) == cur["version"]
            if not clean and parent:
                prior = self.note_edit(parent)
                # Follows an edit we already applied, and nothing else changed since: not a conflict.
                clean = bool(prior) and prior["chat_id"] == cid and prior["result_version"] == cur["version"]
            conflict = not clean and body != cur["body"]
            if body == cur["body"]:
                version = cur["version"]
            else:
                if conflict:
                    body = (cur["body"].rstrip() + "\n\n--- Edited on another device at the same time ---\n"
                            + body.lstrip())
                version = cur["version"] + 1
                self._exec("INSERT INTO notes(chat_id,body,version,updated_at) VALUES(?,?,?,?) "
                           "ON CONFLICT(chat_id) DO UPDATE SET body=excluded.body, "
                           "version=excluded.version, updated_at=excluded.updated_at",
                           (cid, body, version, now()))
            if edit_id:
                self._exec("INSERT INTO note_edits(edit_id,chat_id,body_hash,base_version,parent,result_version,"
                           "conflict,created_at) VALUES(?,?,?,?,?,?,?,?)",
                           (edit_id, cid, digest, base_version, parent, version, int(conflict), now()))
            return {"note": self.note(cid), "conflict": conflict, "replay": False, "version": version}

    def save_note(self, cid: str, body: str, base_version: int | None) -> tuple[dict, bool]:
        """Save a note without an edit id (older clients). If someone else saved since `base_version`, keep both."""
        r = self.apply_note_edit(cid, body, base_version)
        return r["note"], r["conflict"]

    # ---------------------------------------------------------- events & facts
    def events(self, cid: str) -> list[dict]:
        return self._rows("""SELECT e.*, m.created_at AS at FROM events e
                             LEFT JOIN messages m ON m.id=e.message_id
                             WHERE e.chat_id=? ORDER BY COALESCE(m.created_at, 0), m.seq, e.pos""", (cid,))

    def facts(self, cid: str | None = None) -> list[dict]:
        if cid:
            return self._rows("SELECT * FROM facts WHERE chat_id=? ORDER BY id", (cid,))
        return self._rows("SELECT * FROM facts ORDER BY id")

    # ------------------------------------------------------- analysis sections
    def sections(self, cid: str) -> dict:
        return {r["key"]: r for r in self._rows("SELECT * FROM analysis_sections WHERE chat_id=?", (cid,))}

    def mark_section(self, cid: str, key: str, rev: str, msg_ids, status: str, error: str | None = None):
        self._exec("INSERT INTO analysis_sections(chat_id,key,rev,msg_ids,status,error,updated_at) VALUES(?,?,?,?,?,?,?) "
                   "ON CONFLICT(chat_id,key) DO UPDATE SET rev=excluded.rev, msg_ids=excluded.msg_ids, "
                   "status=excluded.status, error=excluded.error, updated_at=excluded.updated_at",
                   (cid, key, rev, json.dumps(list(msg_ids)), status, error, now()))

    def apply_section(self, cid: str, key: str, rev: str, msg_ids, events: list[dict], facts: list[dict]):
        """Replace what one section contributed, keeping every other section's items.

        Items another section already holds (the same message, or the same fact for the
        same source) are skipped, so overlapping sections give one entry each."""
        with self.transaction():
            if not self.chat(cid):
                return
            self._exec("DELETE FROM events WHERE chat_id=? AND section=?", (cid, key))
            self._exec("DELETE FROM facts WHERE chat_id=? AND section=?", (cid, key))
            have = {r["message_id"] for r in self._rows("SELECT message_id FROM events WHERE chat_id=?", (cid,))}
            known = {(r["kind"], r["norm"], r["message_id"], r["from_note"]) for r in
                     self._rows("SELECT kind,norm,message_id,from_note FROM facts WHERE chat_id=?", (cid,))}
            alive = {r["id"] for r in self._rows("SELECT id FROM messages WHERE chat_id=?", (cid,))}
            for pos, e in enumerate(events):
                if e["message_id"] in have or e["message_id"] not in alive:
                    continue
                have.add(e["message_id"])
                self._exec("INSERT INTO events(chat_id,pos,title,short,message_id,topic,section) VALUES(?,?,?,?,?,?,?)",
                           (cid, pos, e["title"], e.get("short", ""), e["message_id"], e.get("topic", ""), key))
            for f in facts:
                mid = f.get("message_id")
                k = (f["kind"], f["norm"], mid, int(bool(f.get("from_note"))))
                if k in known or (mid and mid not in alive):
                    continue
                known.add(k)
                self._exec("INSERT INTO facts(chat_id,kind,label,norm,topic,message_id,from_note,section) "
                           "VALUES(?,?,?,?,?,?,?,?)",
                           (cid, f["kind"], f["label"], f["norm"], f.get("topic", ""), mid,
                            int(bool(f.get("from_note"))), key))
            self.mark_section(cid, key, rev, msg_ids, "done")

    def drop_sections(self, cid: str, keep):
        """Forget sections (and what they contributed) that no longer exist."""
        keep = set(keep)
        with self.transaction():
            for key in set(self.sections(cid)) - keep:
                self._exec("DELETE FROM analysis_sections WHERE chat_id=? AND key=?", (cid, key))
            rows = self._rows("SELECT DISTINCT section FROM events WHERE chat_id=? UNION "
                              "SELECT DISTINCT section FROM facts WHERE chat_id=?", (cid, cid))
            for r in rows:
                if r["section"] not in keep:
                    self._exec("DELETE FROM events WHERE chat_id=? AND section=?", (cid, r["section"]))
                    self._exec("DELETE FROM facts WHERE chat_id=? AND section=?", (cid, r["section"]))

    def replace_analysis(self, cid: str, *, summary: str, title: str | None,
                         events: list[dict], facts: list[dict], analyzed_upto: int):
        with self.transaction():
            self._exec("DELETE FROM events WHERE chat_id=?", (cid,))
            self._exec("DELETE FROM facts WHERE chat_id=?", (cid,))
            for pos, e in enumerate(events):
                self._exec("INSERT INTO events(chat_id,pos,title,short,message_id,topic) VALUES(?,?,?,?,?,?)",
                           (cid, pos, e["title"], e.get("short", ""), e["message_id"], e.get("topic", "")))
            for f in facts:
                self._exec("INSERT INTO facts(chat_id,kind,label,norm,topic,message_id,from_note) "
                           "VALUES(?,?,?,?,?,?,?)",
                           (cid, f["kind"], f["label"], f["norm"], f.get("topic", ""),
                            f.get("message_id"), int(bool(f.get("from_note")))))
            fields = dict(summary=summary, analyzed_upto=analyzed_upto, analyzed_at=now(),
                          analysis_state="idle", analysis_error=None)
            chat = self.chat(cid)
            if title and chat and not chat["title_locked"]:
                fields["title"] = title
            self.update_chat(cid, **fields)

    # -------------------------------------------------------------------- links
    def links_for(self, cid: str) -> list[dict]:
        rows = self._rows("SELECT * FROM links WHERE a=? OR b=? ORDER BY score DESC", (cid, cid))
        for r in rows:
            r["other"] = r["b"] if r["a"] == cid else r["a"]
        return rows

    def all_links(self) -> list[dict]:
        return self._rows("SELECT * FROM links")

    def link(self, a: str, b: str) -> dict | None:
        a, b = pair(a, b)
        return self._row("SELECT * FROM links WHERE a=? AND b=?", (a, b))

    def set_link(self, a: str, b: str, status: str, reason: str | None = None,
                 score: float | None = None) -> dict:
        if a == b:
            raise ValueError("A chat cannot be linked to itself")
        a, b = pair(a, b)
        with self.lock:
            cur = self.link(a, b)
            t = now()
            if cur:
                self._exec("UPDATE links SET status=?, reason=?, score=?, updated_at=? WHERE a=? AND b=?",
                           (status, cur["reason"] if reason is None else reason,
                            cur["score"] if score is None else score, t, a, b))
            else:
                self._exec("INSERT INTO links(a,b,status,reason,score,created_at,updated_at) "
                           "VALUES(?,?,?,?,?,?,?)", (a, b, status, reason or "", score or 0, t, t))
            return self.link(a, b)

    def linked_ids(self, cid: str) -> list[str]:
        return [r["other"] for r in self.links_for(cid) if r["status"] == "linked"]


class _Tx:
    def __init__(self, store: Store):
        self.store = store

    def __enter__(self):
        self.store.lock.acquire()
        self.store.db.execute("BEGIN")
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            self.store.db.execute("ROLLBACK" if exc_type else "COMMIT")
        finally:
            self.store.lock.release()
        return False
