"""PC-managed instructions and declarative composer actions. No plugin code execution."""
import re
from .store import new_id


def view(store):
    return store._rows("SELECT * FROM extensions ORDER BY name COLLATE NOCASE")


def change(store, data):
    action = data.get("action")
    key = data.get("id", "")
    with store.transaction():
        if not isinstance(key, str) or (key and not store._row("SELECT id FROM extensions WHERE id=?", (key,))):
            raise ValueError("Reopen Settings to refresh this item.")
        if action == "delete" and key:
            store._exec("DELETE FROM extensions WHERE id=?", (key,))
        elif action == "toggle" and key:
            store._exec("UPDATE extensions SET enabled=1-enabled WHERE id=?", (key,))
        elif action == "save":
            kind = data.get("kind")
            if kind not in ("skill", "addon"):
                raise ValueError("Choose a skill or add-on.")
            def field(label, limit):
                v = data.get(label, "")
                if not isinstance(v, str) or len(v)>limit:
                    raise ValueError(f"Use at most {limit} characters for {label}.")
                return v.strip()

            name, body, keywords = field("name", 64).lower(), field("body", 8000), field("keywords", 240)
            if not re.fullmatch("[a-z0-9][a-z0-9_-]*", name) or not body:
                raise ValueError("Enter a name with letters, digits, - or _ and a nonempty body.")
            if kind == "addon" and body.count("{{draft}}") != 1:
                raise ValueError("Include {{draft}} exactly once in the template.")
            if store._row("SELECT id FROM extensions WHERE kind=? AND name=? AND id<>?",(kind,name,key)):
                raise ValueError("That name is already in use.")
            if not key and len(view(store)) >= 80:
                raise ValueError("Remove an item first. The limit is 80.")
            store._exec("""INSERT INTO extensions VALUES(?,?,?,?,?,?,?,?)
                           ON CONFLICT(id) DO UPDATE SET name=excluded.name, body=excluded.body,
                           keywords=excluded.keywords, cloud=excluded.cloud, enabled=excluded.enabled,
                           description=excluded.description""",
                        (key or new_id(),kind,name,body,keywords,data.get("cloud") is True,
                         data.get("enabled") is True,field("description",320)))
        else:
            raise ValueError("Unknown manager action.")
        return view(store)


def active(store, query, trusted):
    matches = []
    for row in store._rows("SELECT * FROM extensions WHERE enabled=1 AND kind='skill' ORDER BY name"):
        if not trusted and not row["cloud"]:
            continue
        explicit = re.search(r"(?<!\S)@"+re.escape(row["name"])+r"(?![\w-])", query, re.I)
        terms = [x.strip() for x in row["keywords"].split(",") if x.strip()]
        if explicit or any(re.search(r"(?<!\w)"+re.escape(x)+r"(?!\w)",query,re.I) for x in terms):
            matches.append((not explicit,row["name"],row["body"]))
    return [(name,body) for _,name,body in sorted(matches)[:3]]
