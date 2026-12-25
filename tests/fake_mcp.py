"""A small MCP server for tests. `python fake_mcp.py [mode]`"""
import json
import os
from pathlib import Path
import sys
import time

MODE = sys.argv[1] if len(sys.argv) > 1 else ""
TOOLS = [
    dict(name="due", description="List what is due.\nSecond line.", annotations={"readOnlyHint": True},
         inputSchema=dict(type="object", properties=dict(days=dict(type="integer", description="How far ahead")))),
    dict(name="note", description="Save a note", inputSchema=dict(
        type="object", properties=dict(text=dict(type="string")), required=["text"])),
    dict(name="env", description="Show environment names", inputSchema=dict(type="object")),
    dict(name="search", description="Same name as a built-in tool", inputSchema=dict(type="object")),
    dict(name="slow", description="Waits", inputSchema=dict(type="object")),
    dict(name="crash", description="Exits", inputSchema=dict(type="object")),
]
if MODE == "lms":  # course files come from the folder in argv[2]: <course>/<section>/<file>
    TOOLS = [dict(name=n, description="", annotations={"readOnlyHint": True}, inputSchema=dict(type="object"))
             for n in ("due", "note", "materials_courses", "materials_files", "materials_download", "materials_folders",
                       "materials_updates", "calendar_sync", "gmail_search")]


def materials(name, args):
    root = Path(sys.argv[2])
    if (root / "signed-out").exists():
        raise ValueError("Sign in again")
    side = json.loads((root / "side.json").read_text()) if (root / "side.json").exists() else {}
    if name == "materials_updates":
        return dict(note=side.get("note", ""), items=[i for i in side.get("news", {}).get(str(args["courseid"]), []) if i["at"] >= args["since"] or i.get("due")
                           if args["courseid"] != "mail" or any(w.lower() in (i["title"] + i["text"]).lower() for w in args["words"])])
    if name == "materials_folders":
        return dict(id="top", name="Acad", folders=[dict(id=p.name[1:], path=p.read_text()) for p in sorted(root.glob("@*"))])
    if name == "calendar_sync":
        (root / "calendar.json").write_text(json.dumps(args))
        return dict(events=len(args["events"]))
    if name == "materials_courses":
        return dict(courses=[dict(id="mail", name="Mail", kind="mail")] * ("mail" in side.get("news", {})) + [dict(id=int(p.name), name=side.get("names", {}).get(p.name, f"Course {p.name}"))
                             for p in sorted(root.iterdir()) if p.is_dir() and p.name.isdigit()])
    found = sorted(p for p in (root / str(args["courseid"])).rglob("*") if p.is_file())
    if name == "materials_files":
        return dict(files=[dict(id=f"id-{p.name}", name=p.name, section=p.parent.name, item=p.stem, folder="",
                                size=p.stat().st_size, modified=int(p.stat().st_mtime)) for p in found])
    path = next(p for p in found if f"id-{p.name}" == args["fileid"])
    time.sleep(.3 if path.name.startswith("slow") else 0)
    return dict(name=path.name, path=str(path))


def send(message):
    print(json.dumps(dict(jsonrpc="2.0", **message)), flush=True)


if MODE == "dies":
    sys.exit("missing API key")
print("a stray line that is not JSON", flush=True)
for line in sys.stdin:
    msg = json.loads(line)
    method, mid, params = msg.get("method"), msg.get("id"), msg.get("params") or {}
    if method == "initialize":
        send(dict(id="srv-1", method="ping"))
        send(dict(id=mid, result=dict(protocolVersion=params["protocolVersion"], capabilities={}, serverInfo={})))
    elif method == "tools/list":
        if MODE == "none":
            send(dict(id=mid, result=dict(tools=[])))
        elif params.get("cursor"):
            send(dict(id=mid, result=dict(tools=TOOLS[2:])))
        else:
            send(dict(id=mid, result=dict(tools=TOOLS[:2], nextCursor="2")))
    elif method == "tools/call":
        name, args, error = params["name"], params["arguments"], False
        if name == "crash":
            sys.exit(1)
        if name == "slow":
            time.sleep(30)
        if name.startswith(("materials_", "calendar_")):
            try:
                text = json.dumps(materials(name, args))
            except ValueError as exc:
                text, error = str(exc), True
        elif name == "env":
            text = " ".join(sorted(os.environ))
        elif name == "note":
            text, error = "disk full", True
        else:
            text = f"{name} pid={os.getpid()} args={json.dumps(args)}"
        send(dict(id=mid, result=dict(content=[dict(type="text", text=text)], isError=error)))
