"""Connected tools: programs on this PC that speak the Model Context Protocol (MCP) over stdio.

The user adds a program in Settings → Add-ons. Its tool list is read then and kept, so a program
can't add or reword tools later without Refresh. Calls go through the normal tool loop: the same
guardrails, approval, cancellation, tool budget and activity log as built-in tools.
"""
import collections
import json
import os
from pathlib import Path
import queue
import re
import shlex
import shutil
import signal
import subprocess
import threading
import time

from .store import new_id

PROTOCOL = "2025-06-18"
START_TIMEOUT = 60  # npx and uvx may download the program on first use
CALL_TIMEOUT = 120
LINE_LIMIT = 8_000_000
RESULT_LIMIT = 16000
MAX_CONNECTORS, MAX_TOOLS = 12, 40
# Built-in tools that send data out or change files.
RISKY = ("web", "search", "browser", "shell", "create", "edit")
# Tools Learn uses. They answer in JSON, so chats don't offer them. A connector needs the first three.
MATERIALS = ("materials_courses", "materials_files", "materials_download")
LEARN = (*MATERIALS, "materials_folders", "materials_updates", "calendar_sync")
WRAPPERS = ("arguments", "args", "parameters", "params", "input")
# Programs get what they need to start, not Automata's whole environment (it can hold API keys).
ENV = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "TZ", "TMPDIR", "XDG_RUNTIME_DIR",
       "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
       "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "APPDATA", "LOCALAPPDATA",
       "USERPROFILE", "PROGRAMFILES", "PROGRAMDATA", "TEMP", "TMP")


class ConnectorError(ValueError):
    """A connector problem in words the user and the model can act on."""


def argv(command):
    try:
        parts = shlex.split(command, posix=os.name != "nt")
    except ValueError:
        raise ConnectorError("That command has an unclosed quote.") from None
    if os.name == "nt":
        parts = [p.strip('"') for p in parts]
    parts = [os.path.expanduser(p) if p.startswith("~") else p for p in parts]
    if not parts:
        raise ConnectorError("Enter the command that starts the connector.")
    program = shutil.which(parts[0])
    if not program:
        raise ConnectorError(f"Can't find the program {parts[0]!r} on this PC.")
    return [program, *parts[1:]]


class Client:
    """One running MCP server. Not thread-safe: Connectors serializes requests."""

    def __init__(self, command, start_timeout=START_TIMEOUT):
        args = argv(command)
        env = {k: v for k, v in os.environ.items() if k.upper() in ENV}
        try:
            self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         cwd=Path.home(), env=env, start_new_session=os.name == "posix")
        except OSError as exc:
            raise ConnectorError(f"Couldn't start the connector: {exc.strerror or exc}") from None
        self.inbox, self.seq, self.write_lock = queue.Queue(), 0, threading.Lock()
        self.errors = collections.deque(maxlen=8)
        threading.Thread(target=self._read, daemon=True).start()
        self.error_reader = threading.Thread(target=self._read_errors, daemon=True)
        self.error_reader.start()
        try:
            self.request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                        "clientInfo": {"name": "automata", "version": "1.0"}}, start_timeout)
            self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        except ConnectorError as exc:
            raise self.failed(exc) from None

    def failed(self, exc):
        """Close, and add the program's own last words: they usually name the real problem."""
        self.close()
        self.error_reader.join(1)
        return ConnectorError(str(exc) + (f" It said: {self.errors[-1]}" if self.errors else ""))

    def alive(self):
        return self.proc.poll() is None

    def _send(self, message):
        try:
            with self.write_lock:
                self.proc.stdin.write(json.dumps(message, ensure_ascii=False).encode("utf8") + b"\n")
                self.proc.stdin.flush()
        except (OSError, ValueError):
            raise ConnectorError("The connector stopped.") from None

    def _read(self):
        try:
            while line := self.proc.stdout.readline(LINE_LIMIT + 1):
                if len(line) > LINE_LIMIT:
                    break
                try:
                    message = json.loads(line)
                except (ValueError, RecursionError):
                    continue  # stray print from the program
                for item in message if isinstance(message, list) else [message]:
                    if not isinstance(item, dict):
                        continue
                    if "method" not in item:
                        self.inbox.put(item)
                    elif "id" in item:  # a request to us: only ping is supported
                        reply = {"result": {}} if item["method"] == "ping" else \
                            {"error": {"code": -32601, "message": "Not supported by Automata"}}
                        self._send({"jsonrpc": "2.0", "id": item["id"], **reply})
        except (OSError, ValueError):
            pass
        self.inbox.put(None)

    def _read_errors(self):
        try:
            while line := self.proc.stderr.readline(4000):
                if text := line.decode("utf8", "replace").strip():
                    self.errors.append(text[:300])
        except (OSError, ValueError):
            pass

    def request(self, method, params, timeout, cancel=None):
        self.seq += 1
        mid = self.seq
        self._send({"jsonrpc": "2.0", "id": mid, "method": method, "params": params})
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            stopped = cancel is not None and cancel.is_set()
            if stopped or left <= 0:
                if method != "initialize":
                    self._send({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": mid}})
                raise ConnectorError("Stopped." if stopped else f"The connector took longer than {timeout:g} seconds.")
            try:
                reply = self.inbox.get(timeout=min(.25, left))
            except queue.Empty:
                continue
            if reply is None:
                self.inbox.put(None)
                raise ConnectorError("The connector stopped before it answered.")
            if reply.get("id") != mid:
                continue  # the late answer to a request that timed out
            if reply.get("error"):
                error = reply["error"]
                raise ConnectorError(str(error.get("message") if isinstance(error, dict) else error)[:500])
            result = reply.get("result")
            return result if isinstance(result, dict) else {}

    def tools(self):
        found, cursor = [], None
        for _ in range(10):
            page = self.request("tools/list", {"cursor": cursor} if cursor else {}, START_TIMEOUT)
            found += [t for t in page.get("tools") or [] if isinstance(t, dict)]
            cursor = page.get("nextCursor")
            if not cursor:
                break
        return found

    def close(self):
        def stop(sig):
            try:
                os.killpg(self.proc.pid, sig) if os.name == "posix" else self.proc.kill()
            except OSError:
                pass

        try:
            self.proc.stdin.close()  # a well-behaved server exits when its input ends
        except OSError:
            pass
        for sig in (signal.SIGTERM, getattr(signal, "SIGKILL", signal.SIGTERM)):
            try:
                self.proc.wait(1)
                return
            except subprocess.TimeoutExpired:
                stop(sig)
        try:
            self.proc.wait(2)
        except subprocess.TimeoutExpired:
            pass


def _line(value, limit):
    text = " ".join(value.split()) if isinstance(value, str) else ""
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def _keep(tool):
    """What Automata remembers about one tool, or None if its name can't be used."""
    name = tool.get("name")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
        return None
    schema = tool.get("inputSchema") if isinstance(tool.get("inputSchema"), dict) else {}
    props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    kept = {}
    for key, spec in list(props.items())[:30]:
        spec = spec if isinstance(spec, dict) else {}
        kind = spec.get("type")
        kept[str(key)[:64]] = dict(type=kind if isinstance(kind, str) else "", description=_line(spec.get("description"), 160),
                                   enum=[v for v in spec.get("enum") or [] if isinstance(v, (str, int, float))][:20]
                                   if isinstance(spec.get("enum"), list) else [])
    required = schema.get("required") if isinstance(schema.get("required"), list) else []
    notes = tool.get("annotations") if isinstance(tool.get("annotations"), dict) else {}
    return dict(name=name, description=_line(tool.get("description"), 400), args=kept,
                required=[k for k in required if k in kept], read_only=notes.get("readOnlyHint") is True)


def view(store):
    rows = store.settings().get("connectors")
    return rows if isinstance(rows, list) else []


class Connectors:
    """The saved list plus the programs currently running."""

    def __init__(self):
        self.lock, self.clients, self.closed = threading.RLock(), {}, False
        self.busy = collections.defaultdict(threading.Lock)  # one request at a time per connector

    def _drop(self, key):
        with self.lock:
            _, client = self.clients.pop(key, (None, None))
        if client:
            client.close()

    def _inspect(self, key, command):
        """Start the program, read its tools and keep it running."""
        client = Client(command)
        try:
            tools, seen = [], set()
            for tool in map(_keep, client.tools()):
                if tool and tool["name"].lower() not in seen:
                    seen.add(tool["name"].lower())
                    tools.append(tool)
            if not tools:
                raise ConnectorError("That program started but offers no tools.")
            if len(tools) > MAX_TOOLS:
                raise ConnectorError(f"That program offers {len(tools)} tools; the limit is {MAX_TOOLS}.")
        except ConnectorError as exc:
            raise client.failed(exc) from None
        self._drop(key)
        with self.lock:
            if self.closed:
                client.close()
                raise ConnectorError("Automata is closing.")
            self.clients[key] = (command, client)
        return tools

    def change(self, store, data):
        action, key = data.get("action"), data.get("id")
        if action == "list":
            return view(store)
        row = next((r for r in view(store) if r["id"] == key), None)
        if action == "add":
            name, command = data.get("name"), data.get("command")
            if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,23}", name.strip().lower()):
                raise ConnectorError("Name it with up to 24 letters, digits, - or _.")
            if not isinstance(command, str) or not command.strip() or len(command) > 1000 or "\n" in command.strip():
                raise ConnectorError("Enter one command, up to 1,000 characters.")
            row = dict(id=new_id(), name=name.strip().lower(), command=command.strip(), enabled=True, cloud=False)
            self._room(view(store), row)
            row["tools"] = self._inspect(row["id"], row["command"])
        elif not row:
            raise ConnectorError("Reopen Settings to refresh this item.")
        elif action == "refresh":
            row = {**row, "tools": self._inspect(row["id"], row["command"])}
        elif action in ("enabled", "cloud"):
            row = {**row, action: data.get("value") is True}
        elif action != "delete":
            raise ConnectorError("Unknown connector action.")
        # Starting a program can take a while, so apply the change to the list as it is now.
        with self.lock:
            rows = view(store)
            if action == "add":
                try:
                    self._room(rows, row)
                except ConnectorError:
                    self._drop(row["id"])
                    raise
                rows = [*rows, row]
            elif action == "delete":
                rows = [r for r in rows if r["id"] != key]
            else:
                field = "tools" if action == "refresh" else action
                rows = [{**r, field: row[field]} if r["id"] == key else r for r in rows]
            store.set_setting("connectors", rows)
        if action == "delete" or (action == "enabled" and not row["enabled"]):
            self._drop(key)
        return view(store)

    @staticmethod
    def _room(rows, row):
        if any(r["name"] == row["name"] for r in rows):
            raise ConnectorError("That name is already in use.")
        if len(rows) >= MAX_CONNECTORS:
            raise ConnectorError(f"Remove one first. The limit is {MAX_CONNECTORS}.")

    @staticmethod
    def available(store, cfg, private, trusted):
        """({tool name: spec} this chat may use, {connector: why not})."""
        tools, missing = {}, {}
        if cfg["guard"] == "locked":
            return tools, missing
        for row in view(store):
            if not row["enabled"]:
                continue
            if private:
                missing[row["name"]] = "this chat stays local, and connected tools can reach the network"
            elif not trusted and not row["cloud"]:
                missing[row["name"]] = ("it's limited to trusted local models. The user can allow cloud routes in "
                                        "Settings → Add-ons")
            else:
                for tool in row["tools"]:
                    if tool["name"] not in LEARN and (cfg["guard"] != "readonly" or tool["read_only"]):
                        tools[row["name"] + "." + tool["name"]] = {**tool, "connector": row["id"], "command": row["command"]}
        return tools, missing

    def call(self, store, cfg, private, trusted, request, cancel=None):
        spec = self.available(store, cfg, private, trusted)[0].get(request["tool"])  # settings as they are now
        if not spec:
            raise ConnectorError("Access disabled.")
        return result_text(self._ask(spec["connector"], spec["command"], spec["name"], request["arguments"], cancel))

    def sources(self, store, tool=None):
        """Connectors that can hand course files to Learn, and offer `tool` if given."""
        needed = {*MATERIALS, tool} if tool else set(MATERIALS)
        return [r for r in view(store) if r["enabled"] and needed <= {t["name"] for t in r["tools"]}]

    def materials(self, store, name, tool, arguments, cancel=None):
        """The JSON answer to one of the LEARN tools. The user asks for these in Learn, not a model."""
        row = next((r for r in self.sources(store) if r["name"] == name), None)
        if row and tool in LEARN and tool not in {t["name"] for t in row["tools"]}:
            raise ConnectorError(f"{name} needs an update for this. Click Refresh tools in Settings → Add-ons → Connectors.")
        if not row or tool not in LEARN:
            raise ConnectorError("That connector is off or was removed. Check Settings → Add-ons → Connectors.")
        result = self._ask(row["id"], row["command"], tool, arguments, cancel)
        text = "".join(str(c.get("text", "")) for c in result.get("content") or [] if isinstance(c, dict))
        if result.get("isError"):
            raise ConnectorError(text[:1000] or "The connector reported an error.")
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            raise ConnectorError("The connector sent an unexpected answer.")
        return data

    def _ask(self, key, command, tool, arguments, cancel):
        with self.busy[key]:
            with self.lock:
                if self.closed:
                    raise ConnectorError("Automata is closing.")
                saved, client = self.clients.get(key, (None, None))
            if not client or saved != command or not client.alive():
                self._drop(key)
                client = Client(command)
                with self.lock:
                    self.clients[key] = (command, client)
            # Never retried: the action may have happened even if the answer was lost.
            return client.request("tools/call", {"name": tool, "arguments": arguments}, CALL_TIMEOUT, cancel)

    def close(self):
        with self.lock:
            self.closed = True
            keys = list(self.clients)
        for key in keys:
            self._drop(key)


def result_text(result):
    parts = []
    for item in result.get("content") or []:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "text":
            parts.append(str(item.get("text", "")))
        elif item.get("type") == "resource" and isinstance(item.get("resource"), dict) and item["resource"].get("text"):
            parts.append(str(item["resource"]["text"]))
        elif item.get("type") == "resource_link":
            parts.append(f"{item.get('name', 'Link')}: {item.get('uri', '')}")
        else:
            parts.append(f"[{item.get('type', 'unknown')} content isn't shown]")
    text = "\n".join(parts).strip()
    if not text and result.get("structuredContent") is not None:
        text = json.dumps(result["structuredContent"], ensure_ascii=False)
    if len(text) > RESULT_LIMIT:
        text = text[:RESULT_LIMIT] + f"\n[Cut off: the first {RESULT_LIMIT:,} of {len(text):,} characters]"
    if result.get("isError"):
        raise ConnectorError(text[:1000] or "The connector reported an error.")
    return text or "Done. The tool returned nothing."


# Requests from the model ------------------------------------------------------

def _plain(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower())


def resolve(word, tools, builtin):
    """The connected tool a model means: its full name, or a close spelling that fits only one."""
    if not isinstance(word, str) or not word.strip():
        return None
    word = word.strip()
    for name in tools:
        if name.lower() == word.lower():
            return name
    if word.lower() in builtin:
        return None
    fits = [n for n, spec in tools.items() if _plain(word) in (_plain(n), _plain(spec["name"]))]
    return fits[0] if len(fits) == 1 else None


def _convert(value, kind):
    """Models often quote numbers and booleans, and XML-style requests make everything text."""
    if not isinstance(value, str):
        return value
    text = value.strip()
    if kind == "integer" and re.fullmatch(r"-?\d{1,18}", text):
        return int(text)
    if kind == "number" and re.fullmatch(r"-?\d{1,18}(\.\d+)?", text):
        return float(text) if "." in text else int(text)
    if kind == "boolean" and text.lower() in ("true", "false"):
        return text.lower() == "true"
    if kind in ("array", "object") and text[:1] in ("[", "{"):
        try:
            return json.loads(text)
        except (ValueError, RecursionError):
            pass
    return value


def parse(hint, obj, tools, builtin):
    """(request, problem) when the model asked for a connected tool, else None."""
    if isinstance(obj, str):  # "@tool college.moodle_courses {...}"
        word, _, rest = obj.partition(" ")
        obj = {"tool": word, "arguments": rest.strip()} if rest.strip() else {"tool": word}
    if not isinstance(obj, dict):
        return None
    used = next((k for k in ("tool", "name", "function", "action") if resolve(obj.get(k), tools, builtin)), None)
    if not used:
        return None
    name = resolve(obj[used], tools, builtin)
    spec = tools[name]
    args = {k: v for k, v in obj.items() if k != used and not (k == "type" and v == "function")}
    for key in WRAPPERS + ("arg",):
        value = args.get(key)
        if key in spec["args"] or key not in args:
            continue
        if isinstance(value, str) and value.strip().startswith("{"):
            try:
                value = json.loads(value)
            except (ValueError, RecursionError):
                return None, f"the arguments for {name} aren't valid JSON"
        if isinstance(value, dict):
            args = {**{k: v for k, v in args.items() if k != key}, **value}
        else:
            del args[key]
            only = spec["required"] or list(spec["args"])
            if value not in (None, "", []) and len(only) == 1 and only[0] not in args:
                args[only[0]] = value  # one plain value for a tool with one argument
    args = {k: _convert(v, spec["args"][k]["type"]) if k in spec["args"] else v for k, v in args.items()}
    lost = [k for k in spec["required"] if args.get(k) in (None, "")]
    if lost:
        return None, f"{name} needs " + " and ".join(json.dumps(k) for k in lost) + ' in "arguments"'
    text = json.dumps(args, ensure_ascii=False)
    if len(text) > 14000:
        return None, f"the arguments for {name} are too long"
    return dict(tool=name, arg=text, arguments=args), None


def _example(spec):
    if spec["enum"]:
        return spec["enum"][0]
    return {"integer": 1, "number": 1, "boolean": True, "array": [], "object": {}}.get(spec["type"], "text")


def help_line(name, spec):
    args = []
    for key, arg in spec["args"].items():
        about = [arg["type"] or "any", "required" if key in spec["required"] else "optional"]
        if arg["enum"]:
            about.append("one of " + json.dumps(arg["enum"], ensure_ascii=False))
        args.append(f"{key} ({', '.join(about)}{': ' + arg['description'] if arg['description'] else ''})")
    example = {"tool": name, "arguments": {k: _example(spec["args"][k]) for k in spec["required"]}}
    return (f"- {name}: {spec['description'] or 'no description'} " + ("Arguments: " + "; ".join(args) + ". " if args else "")
            + "Example: @tool " + json.dumps(example, ensure_ascii=False))
