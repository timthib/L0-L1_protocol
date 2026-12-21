"""Read-only diagnostics of a finished search's L1 records.

`scores.errors` in an L1 record is the union of every failed submit check across the run's
iterations (`check:<ExceptionName>`), plus scoring failures (`score:`, `sel:`) and an L1 failure
(`l1:`). A run whose agent wrote broken code at iteration 2 and a working model at iteration 3
therefore carries `check:...` in `errors` while scoring normally. Counting "errors non-empty" as a
failed run overstates failures (the 21 Dec diagnostics read 96 %).

This module splits the record into the questions that matter before the test phase:

* infrastructure: L1 runs with no LLM call, or an `l1:` error;
* scoring: `score:` or `sel:` errors (the scoring job itself failed);
* agent: `check:` errors, which are the framework's own mistakes and part of what is measured;
* outcome: runs with at least one model that passed the check, and runs that score above the
  failure value at some checkpoint.

It also totals L1 tokens so they can be compared with the gateway's usage.jsonl.

Usage (writes nothing):
    python -m experiment.l1_diagnostics $ROOT/m9-runs [--usage $ROOT/m4-runs/gateway/usage.jsonl]
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from harness.scoring import FAILURE_S

AGENT, SCORING, L1 = "check", ("score", "sel"), "l1"


def classify(record: dict) -> dict:
    """One L1 record -> its flags. Pure; see the module docstring for the categories."""
    l1 = record.get("l1") or {}
    scores = record.get("scores") or {}
    errors = list(scores.get("errors") or [])
    kinds = {str(e).split(":", 1)[0] for e in errors}
    checkpoints = [float(c) for c in scores.get("checkpoints") or []]
    return {
        "status_pass": l1.get("status") == "pass",
        "no_llm_call": int(l1.get("llm_calls") or 0) == 0,
        "l1_error": bool(l1.get("error")) or L1 in kinds,
        "scoring_error": bool(kinds & set(SCORING)),
        "agent_check_error": AGENT in kinds,
        "has_model": bool(scores.get("models")),
        "above_failure": any(c > FAILURE_S + 1e-9 for c in checkpoints),
        "stop": str(l1.get("stop")),
        "tokens": int(l1.get("tokens") or 0),
        "errors": errors,
    }


def summarize(records) -> dict:
    """records: iterable of (arm, record). Returns counts overall and by arm."""
    flags = ("status_pass", "no_llm_call", "l1_error", "scoring_error", "agent_check_error",
             "has_model", "above_failure")
    total: Counter = Counter()
    by_arm: dict[str, Counter] = defaultdict(Counter)
    stops: Counter = Counter()
    messages: Counter = Counter()
    tokens = 0
    for arm, rec in records:
        c = classify(rec)
        for bucket in (total, by_arm[arm]):
            bucket["n"] += 1
            for f in flags:
                bucket[f] += int(c[f])
            bucket["infra_or_scoring"] += int(c["no_llm_call"] or c["l1_error"] or c["scoring_error"])
        stops[c["stop"]] += 1
        messages.update(c["errors"])
        tokens += c["tokens"]
    return {
        "total": dict(total),
        "by_arm": {k: dict(v) for k, v in sorted(by_arm.items())},
        "stops": dict(stops.most_common()),
        "top_errors": messages.most_common(15),
        "l1_tokens": tokens,
    }


def arm_of(run_id: str) -> str:
    """m9-f1-no_feedback-r3 -> no_feedback."""
    parts = run_id.split("-")
    return "-".join(parts[2:-1]) if len(parts) >= 4 else run_id


def iter_records(root: Path):
    for path in sorted(root.glob("runs/*/l1/*/*/*.json")):
        run_id = path.relative_to(root / "runs").parts[0]
        with path.open(encoding="utf-8") as f:
            yield arm_of(run_id), json.load(f)


def gateway_tokens(path: Path, days: tuple[str, ...] | None = None) -> dict:
    """Status-200 tokens per day from the gateway's usage.jsonl (ts is local ISO time)."""
    out: dict[str, dict[str, int]] = defaultdict(lambda: {"calls": 0, "tokens": 0})
    with path.open(encoding="utf-8") as f:
        for line in f:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("status") != 200:
                continue
            day = str(row.get("ts", ""))[:10]
            if days and day not in days:
                continue
            out[day]["calls"] += 1
            out[day]["tokens"] += int(row.get("total_tokens") or 0)
    return dict(sorted(out.items()))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root", type=Path, help="the search root, e.g. $ROOT/m9-runs")
    ap.add_argument("--usage", type=Path, default=None, help="gateway usage.jsonl to cross-check tokens")
    args = ap.parse_args(argv)
    report = summarize(iter_records(args.root))
    if args.usage is not None:
        report["gateway_by_day"] = gateway_tokens(args.usage)
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
