"""Measured L1 timings from the M7 pilot summary, for the M8 wall fit.

    python -m m8.pilot_timing --summary $ROOT/m7-runs/pilot_summary.json

B.6 sizes the study with timings from one framework on 3 Dec (193.8 s inner loop, 401.4 s mean
scoring per task). The pilot recorded `wall_s` (inner loop) and `eval_wall_s` (scoring) for every
L1 run. This prints their distribution, overall and by task. Scores served from the cache report
0 s and are excluded from the scoring numbers. Reads only timing and status fields.
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path


def _stats(xs: list[float]) -> dict:
    if not xs:
        return {"n": 0}
    xs = sorted(xs)
    q = lambda p: xs[min(len(xs) - 1, int(p * (len(xs) - 1) + 0.5))]  # noqa: E731
    return {"n": len(xs), "mean": round(statistics.fmean(xs), 1), "median": round(q(0.5), 1),
            "p90": round(q(0.9), 1), "max": round(xs[-1], 1)}


def timings(summary: dict) -> dict:
    rows = [row for key in ("l0_runs", "independent_runs") for run in summary.get(key, [])
            for row in run.get("l1_runs", [])]
    inner = [float(r["wall_s"]) for r in rows if r.get("wall_s")]
    score = [float(r["eval_wall_s"]) for r in rows if float(r.get("eval_wall_s") or 0) > 0]
    by_task: dict[str, dict] = {}
    for task in sorted({r.get("task") for r in rows}):
        t_rows = [r for r in rows if r.get("task") == task]
        by_task[str(task)] = {
            "inner_loop_s": _stats([float(r["wall_s"]) for r in t_rows if r.get("wall_s")]),
            "scoring_s": _stats([float(r["eval_wall_s"]) for r in t_rows if float(r.get("eval_wall_s") or 0) > 0]),
        }
    return {
        "l1_runs": len(rows),
        "scored_not_cached": len(score),
        "inner_loop_s": _stats(inner),
        "scoring_s": _stats(score),
        "by_task": by_task,
        "seed_extend_spend": [e.get("spend") for e in summary.get("seed_extend") or []],
    }


def main() -> int:
    p = argparse.ArgumentParser(description="Pilot L1 timings for the M8 wall fit.")
    p.add_argument("--summary", type=Path, required=True)
    args = p.parse_args()
    print(json.dumps(timings(json.loads(args.summary.read_text(encoding="utf-8"))), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
