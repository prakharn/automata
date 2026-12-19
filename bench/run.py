"""Run the accuracy benchmark against a running Automata and grade the replies.

  python bench/run.py --port 8795 --label baseline [--only m1,c3] [--repeat 1]

Each question goes to a fresh chat, through Automata's normal reply pipeline (tools,
search, checks), exactly as a user would send it. Results go to bench/results/<label>.json.
Generated code is graded inside bubblewrap: read-only filesystem, no network.
"""
import argparse
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from questions import QUESTIONS, TAIL  # noqa: E402

NUMBER = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")


def final_answer(text):
    """The `Answer:` line, or the last non-empty line if the model left it out."""
    lines = re.findall(r"(?im)^[\s>*_`#-]*(?:final\s+)?answer\s*[*_`]*\s*:\s*(.+)$", text)
    if lines:
        return lines[-1].strip(" *_`"), True
    rest = [line for line in text.strip().splitlines() if line.strip()]
    return (rest[-1] if rest else ""), False


def run_code(code, function, tests):
    program = code + "\n\n" + "\n".join(f"assert {t}, {t!r}" for t in tests) + "\nprint('PASS')\n"
    cmd = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
           "--unshare-all", "--die-with-parent", "python3", "-I", "-c", program]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return False, "timed out"
    if "PASS" in out.stdout:
        return True, ""
    return False, (out.stderr.strip().splitlines() or ["no output"])[-1][:200]


def grade(grader, content):
    answer, formatted = final_answer(content)
    kind = grader[0]
    if kind == "num":
        value, tol = grader[1], grader[2]
        found = NUMBER.findall(answer.replace(",", "").replace(" ", "").replace(" ", ""))
        if not found:
            return False, answer, formatted, "no number"
        got = float(found[0])
        ok = abs(got - value) <= (tol if tol else 0) or (tol == 0 and got == value)
        return ok, answer, formatted, ""
    if kind in ("any", "all"):
        hits = [bool(re.search(r"(?<![\w.])" + re.escape(w) + r"(?![\w])", answer, re.I)) for w in grader[1]]
        return (any(hits) if kind == "any" else all(hits)), answer, formatted, ""
    if kind == "code":
        blocks = re.findall(r"```(?:python|py)?[^\n]*\n(.*?)```", content, re.S)
        blocks = [b for b in blocks if re.search(rf"\bdef {grader[1]}\s*\(", b)]
        if not blocks:
            return False, answer, formatted, "no code block"
        ok, why = run_code(blocks[-1], grader[1], grader[2])
        return ok, answer, True, why
    raise ValueError(kind)


class Automata:
    def __init__(self, port):
        self.base = f"http://localhost:{port}"

    def call(self, method, path, body=None, timeout=60):
        req = urllib.request.Request(self.base + path, method=method,
                                     data=json.dumps(body or {}).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", "X-Automata": "1"})
        return urllib.request.urlopen(req, timeout=timeout)

    def ask(self, question):
        chat = json.load(self.call("POST", "/api/chats", {"title": "bench", "stay_local": False}))["chat"]
        res = self.call("POST", f"/api/chats/{chat['id']}/send", {"content": question}, timeout=1200)
        final, acts, buf = None, [], b""
        for line in res:
            buf += line
            if not buf.endswith(b"\n\n"):
                continue
            block, buf = buf.decode(), b""
            ev = data = None
            for part in block.splitlines():
                if part.startswith("event: "):
                    ev = part[7:]
                elif part.startswith("data: "):
                    data = json.loads(part[6:])
            if ev == "activity":
                acts = data["items"]
            elif ev == "done":
                final = data["message"]
                break
        try:
            self.call("DELETE", f"/api/chats/{chat['id']}").read()
        except urllib.error.HTTPError:
            pass
        return final, acts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8795)
    ap.add_argument("--label", required=True)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    only = set(filter(None, args.only.split(",")))
    app = Automata(args.port)
    out_dir = Path(__file__).parent / "results"
    out_dir.mkdir(exist_ok=True)
    results = []
    for qid, topic, question, grader in QUESTIONS:
        if only and qid not in only:
            continue
        t0 = time.time()
        try:
            msg, acts = app.ask(question + TAIL)
            content, status, error = msg["content"], msg["status"], msg.get("error")
        except Exception as e:  # keep going; a failed request counts as wrong
            content, status, error, acts = "", "error", str(e), []
        ok, answer, formatted, why = grade(grader, content) if content else (False, "", False, error or "empty")
        took = time.time() - t0
        results.append(dict(id=qid, topic=topic, ok=ok, answer=answer[:200], formatted=formatted, why=why,
                            status=status, error=error, seconds=round(took, 1),
                            tools=[a["tool"] for a in acts], content=content))
        print(f"{'PASS' if ok else 'FAIL'} {qid:4} {took:5.0f}s {','.join(a['tool'] for a in acts) or '-':14} "
              f"{answer[:70]!r} {why}", flush=True)
        (out_dir / f"{args.label}.json").write_text(json.dumps(results, indent=1))
    by = {}
    for r in results:
        by.setdefault(r["topic"], []).append(r["ok"])
    total = sum(r["ok"] for r in results)
    print(f"\n{args.label}: {total}/{len(results)} correct ({100 * total / max(1, len(results)):.1f}%)")
    for topic, oks in by.items():
        print(f"  {topic:10} {sum(oks)}/{len(oks)}")


if __name__ == "__main__":
    main()


def regrade(label):
    """Grade stored replies again with the current graders (no model calls)."""
    path = Path(__file__).parent / "results" / f"{label}.json"
    graders = {q[0]: q[3] for q in QUESTIONS}
    results = json.loads(path.read_text())
    for r in results:
        if r["content"]:
            r["ok"], r["answer"], r["formatted"], r["why"] = grade(graders[r["id"]], r["content"])
            r["answer"] = r["answer"][:200]
    path.write_text(json.dumps(results, indent=1))
    return results
