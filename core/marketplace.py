"""Search the official MCP Registry for programs Automata can add as connectors.

This only reads listings. Nothing is downloaded or run until the user clicks Connect, which goes
through connectors.py like a command typed by hand. Listings are written by strangers: every part
of a command is checked against a narrow pattern, and a listing that needs more is left out.
"""
import json
import os
import re
import shutil
import urllib.error
import urllib.parse
import urllib.request

API = "https://registry.modelcontextprotocol.io/v0.1/servers"
OFFICIAL = "io.modelcontextprotocol.registry/official"
PAGE, PAGES, SHOWN = 100, 4, 30
PAGE_BYTES = 8_000_000
# registry type: (runner, arguments before the package, what to install if it's missing, download site, package name)
RUNNERS = {
    "npm": ("npx", ["-y"], "Node.js", "npmjs.org", r"(@[a-z0-9~][a-z0-9._~-]*/)?[a-z0-9~][a-z0-9._~-]*"),
    "pypi": ("uvx", [], "uv", "pypi.org", r"[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?"),
}
VERSION = r"[0-9A-Za-z][0-9A-Za-z.+!_-]{0,60}"
LITERAL = r"[\w@+=:,./~ -]{1,200}"  # no shell or cmd.exe metacharacters


def _line(value, limit):
    text = " ".join(value.split()) if isinstance(value, str) else ""
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def _dicts(value):
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def _fetch(query, cursor):
    params = dict(search=query, version="latest", limit=PAGE, **({"cursor": cursor} if cursor else {}))
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(params),
                                 headers={"User-Agent": "Automata/1.0", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            data = json.loads(response.read(PAGE_BYTES))
    except urllib.error.HTTPError as exc:
        raise ValueError(f"The MCP Registry answered with an error ({exc.code}). Try again later.") from None
    except (OSError, ValueError, RecursionError):
        raise ValueError("Couldn't reach the MCP Registry. Check your connection and try again.") from None
    if not isinstance(data, dict):
        raise ValueError("The MCP Registry sent an unexpected answer.")
    meta = data.get("metadata")
    after = meta.get("nextCursor") if isinstance(meta, dict) else None
    return _dicts(data.get("servers")), after if isinstance(after, str) else None


def publisher(name):
    """The account or domain the registry checked: io.github.ann/x is github.com/ann, com.acme/x is acme.com."""
    space = name.split("/")[0]
    if space.lower().startswith("io.github."):
        return "github.com/" + space[len("io.github."):]
    return ".".join(reversed(space.split(".")))


def short_name(name):
    """A connector name to start from: com.acme/mcp-notes is notes, com.acme/mcp is acme."""
    space, _, tail = name.lower().rpartition("/")
    for part in (tail, re.split(r"[.]", space)[-1]):
        words = [w for w in re.split(r"[^a-z0-9]+", part) if w and w not in ("mcp", "server")]
        while len(words) > 1 and len("-".join(words)) > 24:
            words.pop()
        if words:
            return "-".join(words)[:24]
    return "connector"


def _package(pkg):
    """(parts, inputs) that start this package, or None if Automata can't."""
    kind = RUNNERS.get(pkg.get("registryType"))
    transport = pkg.get("transport")
    if not kind or not isinstance(transport, dict) or transport.get("type") != "stdio":
        return None
    runner, before, _, site, pattern = kind
    name, version, base = pkg.get("identifier"), pkg.get("version"), pkg.get("registryBaseUrl")
    if base and urllib.parse.urlsplit(str(base)).hostname not in (site, "registry." + site, "www." + site):
        return None
    if not (isinstance(name, str) and re.fullmatch(pattern, name) and len(name) <= 214
            and isinstance(version, str) and re.fullmatch(VERSION, version)):
        return None
    if any(a.get("value") not in ("-y", "--yes") and a.get("name") not in ("-y", "--yes")
           for a in _dicts(pkg.get("runtimeArguments"))):
        return None  # it wants the runner itself set up differently
    parts, inputs = [runner, *before, f"{name}@{version}"], []

    def ask(spec, label, kind):
        inputs.append(dict(kind=kind, label=label, description=_line(spec.get("description"), 240),
                           required=spec.get("isRequired") is True, secret=spec.get("isSecret") is True,
                           hint=_line(spec.get("default") or spec.get("placeholder"), 80)))
        return len(inputs) - 1

    for arg in _dicts(pkg.get("packageArguments")):
        value, flag = arg.get("value"), arg.get("name") if arg.get("type") == "named" else None
        if arg.get("type") == "named" and not (isinstance(flag, str) and re.fullmatch(r"--?[A-Za-z0-9][\w.-]{0,60}", flag)):
            return None  # without dashes it's unclear what the program expects
        if isinstance(value, str) and value:
            if not re.fullmatch(LITERAL, value):
                return None  # includes {variables}
            parts += [flag, value] if flag else [value]
        elif arg.get("isRequired") is True:
            label = flag or _line(arg.get("valueHint"), 60) or "Argument"
            parts += [flag] if flag else []
            parts.append(ask(arg, label, "arg"))
    for var in _dicts(pkg.get("environmentVariables")):
        name = var.get("name")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,80}", name):
            return None
        if os.name == "nt":  # there's no `env` command to pass it with
            if var.get("isRequired") is True:
                return None
        elif len(inputs) < 20 or var.get("isRequired") is True:
            ask({"default": var.get("value"), **var}, name, "env")
    return parts, inputs


def listing(row):
    """What Settings shows for one registry entry, or None if Automata can't run it."""
    server = row.get("server")
    if not isinstance(server, dict) or not isinstance(server.get("name"), str):
        return None
    for pkg in _dicts(server.get("packages")):
        if found := _package(pkg):
            break
    else:
        return None
    parts, inputs = found
    repo = server.get("repository")
    url = repo.get("url") if isinstance(repo, dict) else None
    url = url if isinstance(url, str) and re.fullmatch(r"https://[^\s\"'<>]{1,300}", url) else ""
    runner = RUNNERS[pkg["registryType"]]
    return dict(name=server["name"][:200], title=_line(server.get("title"), 80) or server["name"].split("/")[-1][:80],
                description=_line(server.get("description"), 300), publisher=publisher(server["name"])[:120],
                source=url, site=runner[3], package=pkg["identifier"], version=pkg["version"],
                short=short_name(server["name"]), parts=parts, inputs=inputs,
                missing="" if shutil.which(runner[0]) else runner[2])


def _matches(row, words):
    server = row.get("server") if isinstance(row.get("server"), dict) else {}
    # Every GitHub publisher's name starts with io.github., so that part would match "github".
    text = " ".join(str(server.get(k) or "") for k in ("name", "title", "description")).lower()
    text = re.sub(r"^io\.github\.", "", text)
    return all(w in text for w in words)


def search(query):
    if not isinstance(query, str) or not 2 <= len(query.strip()) <= 60:
        raise ValueError("Search with 2 to 60 characters.")
    words = [w for w in re.split(r"[^\w.]+", query.lower()) if w]
    if not words:
        raise ValueError("Search with letters or digits.")
    items, seen, other, more = [], set(), 0, False
    # The registry only matches part of a name: try the words joined as names usually are, then the longest one.
    for term in dict.fromkeys(["-".join(words), max(words, key=len)]):
        cursor = None
        for _ in range(PAGES):
            rows, cursor = _fetch(term, cursor)
            for row in rows:
                meta = row.get("_meta")
                meta = meta.get(OFFICIAL) if isinstance(meta, dict) else None
                name = row["server"].get("name") if isinstance(row.get("server"), dict) else None
                if (not isinstance(name, str) or name in seen or not isinstance(meta, dict)
                        or meta.get("status") != "active" or not _matches(row, words)):
                    continue
                seen.add(name)
                if item := listing(row):
                    items.append(item)
                else:
                    other += 1
            if not cursor or len(items) >= SHOWN:
                break
        more = more or bool(cursor)
        if items:
            break
    items.sort(key=lambda i: i["short"] != "-".join(words))  # exact names first, else the registry's order
    return dict(items=items[:SHOWN], other=other, more=more or len(items) > SHOWN)
