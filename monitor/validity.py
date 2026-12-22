"""Read-only valid-model monitor for a running search (gate G3).

Prints, per task and per arm, the share of L1 runs whose last checkpoint scores a real model
(the definition in m12/gate.py, shared with the runner summary). With `--g1 g1.json` (the G1
report written by `python -m m12.gate ... --out g1.json`), it raises an alert when a task falls
15 points or more under its G1 rate over its last 100 L1 runs; the plan's rule is then: Grok
stops the search and tells Timothee.

    python -m monitor.validity $ROOT/m9b-runs --g1 $ROOT/m12/g1.json
    python -m monitor.validity $ROOT/m9b-runs --g1 $ROOT/m12/g1.json --watch 900   # every 15 min

It reads only `runs/*/l1/*/*/*.json` (D1 records), prints rates and counts, never a score, and
never starts, stops or retries anything. Exit 0 when no alert, 1 on an alert.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from m12.gate import Thresholds, iter_records, valid_rates, watch


def snapshot(root: Path, baseline: dict | None, thr: Thresholds) -> dict:
    rows = list(iter_records(root))
    out = {"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "root": str(root), "valid_model": valid_rates(rows)}
    if baseline is not None:
        out["g3_alerts"] = watch(rows, baseline, thr)
    return out


def render(snap: dict) -> str:
    rates = snap["valid_model"]
    lines = [f"{snap['time']}  {snap['root']}  L1 runs: {rates['total']['n']}"]
    for task, row in rates["by_task"].items():
        rate = "n/a" if row["rate"] is None else f"{row['rate']:.1%}"
        lines.append(f"  {task:<14} valid {rate:>6} ({row['valid']}/{row['n']})")
    for alert in snap.get("g3_alerts") or []:
        lines.append(f"  G3 ALERT {alert['task']}: {alert['recent_rate']:.1%} over the last {alert['window']} "
                     f"runs against {alert['g1_rate']:.1%} at G1. Stop the search and tell Timothee.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Valid-model rate per task for a running search (G3).")
    p.add_argument("root", type=Path)
    p.add_argument("--g1", type=Path, help="G1 report JSON; enables the G3 alert")
    p.add_argument("--thresholds", type=Path, help="JSON threshold overrides (watch_drop, watch_window)")
    p.add_argument("--watch", type=int, help="repeat every N seconds")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    thr = Thresholds.load(args.thresholds)
    baseline = json.loads(args.g1.read_text(encoding="utf-8")) if args.g1 else None
    while True:
        snap = snapshot(args.root, baseline, thr)
        print(json.dumps(snap) if args.json else render(snap), flush=True)
        alert = bool(snap.get("g3_alerts"))
        if alert or not args.watch:
            if alert:
                print("G3 ALERT", file=sys.stderr)
            return 1 if alert else 0
        time.sleep(args.watch)


if __name__ == "__main__":
    raise SystemExit(main())
