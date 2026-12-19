"""Compare benchmark runs: python bench/compare.py baseline+baseline_b final"""
import json
import statistics
import sys
from pathlib import Path

RESULTS = Path(__file__).parent / "results"


def load(spec):
    rows = {}
    for label in spec.split("+"):
        for r in json.loads((RESULTS / f"{label}.json").read_text()):
            # Requests that never reached the model (the model server went down) don't count.
            if r["status"] == "error" and "Can't reach" in (r.get("error") or ""):
                continue
            rows[r["id"]] = r
    return rows


def main():
    runs = {spec: load(spec) for spec in sys.argv[1:]}
    common = set.intersection(*(set(r) for r in runs.values()))
    for spec, rows in runs.items():
        picked = [rows[i] for i in sorted(common)]
        wrong = [r["id"] for r in picked if not r["ok"]]
        secs = [r["seconds"] for r in picked]
        print(f"{spec}: {len(picked) - len(wrong)}/{len(picked)} correct, wrong: {', '.join(wrong) or 'none'}; "
              f"median {statistics.median(secs):.0f}s, mean {statistics.mean(secs):.1f}s, "
              f"slowest {max(secs):.0f}s, total {sum(secs) / 60:.1f} min")
        topics = {}
        for r in picked:
            topics.setdefault(r["topic"], []).append(r["ok"])
        print("   " + "  ".join(f"{t} {sum(v)}/{len(v)}" for t, v in topics.items()))


if __name__ == "__main__":
    main()
