"""Canary for gates G0 and G1: two plain forecasters, written as L1 code, must pass check, sel and
score.

If the harness cannot score seasonal naive, it cannot score anything an L1 agent writes. The M9
search ran for days on a harness where ordinary code (a class, `import math`) failed, and nothing
tested that. Two canaries:

* `seasonal_naive`: plain functions, no imports. Repeats the last finite value one season back.
  It must pass under v1 and v2 alike.
* `hw1_median`: HW-1's first-iteration trio (naive, seasonal naive, drift) and its median
  ensemble, written the way an L1 agent writes code: a class, `import math`, `import statistics`
  and numpy, missing values as None. v1 refuses it (no `__name__`, stdlib banned); v2 must pass
  check, sel and score. Until F1 lands (sel and score loading under v2) it passes check and
  fails sel and score: that is the F1 bug, and this canary is how G0 sees it.

A canary op passes when it returns no error and, for sel and score, every score is a real value
(not the -log 2 failure value) and the re-run is bit-identical.

Synthetic (no data, runs anywhere, the G0 check):
    python -m m12.canary [--v1] [--out canary.json]
On the D1 data of every task (server only, G1; reads D1 through experiment.bank, never T_test of
a fold and never D0; the three folds together cover all 15 tasks):
    python -m m12.canary --d1 --folds 1 2 3 --scratch $ROOT/canary-scratch --out canary.json [--sandbox]
`--sandbox` runs each op as uid 999 through agents.modelproc.run_as_agent, as the search does.
Exit 0 when every op passes, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from agents.l1 import _series_payload, _window_payload
from harness.series import Origin, Series, Window

FAILURE_S = -math.log(2.0)

SEASONAL_NAIVE = '''
def _last_finite(values, start, step):
    i = start
    while i >= 0:
        v = values[i]
        if v is not None and v == v and abs(v) != float("inf"):
            return float(v)
        i -= step
    return None


def fit(history):
    pass


def predict(history, origin):
    m = history.m or 1
    buf = list(history.values())
    out = []
    for _ in range(history.horizon):
        src = len(buf) - m
        v = _last_finite(buf, src, m) if src >= 0 else None
        if v is None:
            v = _last_finite(buf, len(buf) - 1, 1)
        if v is None:
            v = 0.0
        out.append(v)
        buf.append(v)
    return out
'''

HW1_MEDIAN = '''
import math
import statistics

import numpy as np


class MedianTrio:
    """HW-1 iteration 1 (naive, seasonal naive, drift) and its median ensemble."""

    def __init__(self):
        self.m = 1

    def fit(self, history):
        self.m = int(history.m) if getattr(history, "m", None) else 1

    @staticmethod
    def _clean(values):
        arr = np.array([np.nan if v is None else float(v) for v in values], dtype=float)
        ok = np.isfinite(arr)
        if not ok.any():
            return np.zeros(len(arr))
        idx = np.arange(len(arr))
        arr[~ok] = np.interp(idx[~ok], idx[ok], arr[ok])
        return arr

    def predict(self, history, horizon):
        y = self._clean(history.values())
        last = float(y[-1])
        m = self.m if len(y) > self.m else 1
        seasonal = [float(y[len(y) - m + (h % m)]) for h in range(horizon)]
        slope = (float(y[-1]) - float(y[0])) / max(len(y) - 1, 1)
        drift = [last + (h + 1) * slope for h in range(horizon)]
        out = [statistics.median((last, s, d)) for s, d in zip(seasonal, drift)]
        return [v if math.isfinite(v) else last for v in out]


MODEL = MedianTrio()


def fit(history):
    MODEL.fit(history)


def predict(history, origin):
    return MODEL.predict(history, history.horizon)
'''

CANARIES = {"seasonal_naive": SEASONAL_NAIVE, "hw1_median": HW1_MEDIAN}
OPS = ("check", "sel", "score")


# --- a synthetic task -----------------------------------------------------------------------------

def synthetic_task(name: str = "SYN_DAILY", n: int = 700, m: int = 7, horizon: int = 7,
                   gaps: bool = False) -> dict:
    """A seasonal daily series with the D1 cuts of the real tasks (50/70/85 %), a gap of H before
    each window, and the stride H. `gaps` puts None in about 5 % of the values, as in IRCEL."""
    start = datetime(2022, 1, 1, tzinfo=timezone.utc)
    values: list[float | None] = []
    for i in range(n):
        v = 50.0 + 10.0 * math.sin(2 * math.pi * i / m) + 0.02 * i + 3.0 * math.sin(i * 1.7)
        values.append(None if gaps and (i * 37) % 19 == 0 else round(v, 3))
    stamps = [start + timedelta(days=i) for i in range(n)]
    train_end, eval_end, sel_end = int(n * 0.5), int(n * 0.7), int(n * 0.85)

    def window(wname: str, fit_end: int, last: int) -> Window:
        origins = tuple(Origin(i, values[i] is not None) for i in range(fit_end + 1 + horizon, last - horizon + 1, horizon))
        return Window(wname, fit_end, origins)

    series = Series(values, stamps)
    eval_w = window("D1_eval", train_end, eval_end)
    sel_w = window("D1_sel", eval_end, sel_end)
    score_w = window("D1_score", sel_end, n - 1)
    eval_series = Series(values[: eval_end + 1], stamps[: eval_end + 1])
    return {
        "task": name,
        "check": {"op": "check", "series": _series_payload(eval_series), "window": _window_payload(eval_w),
                  "horizon": horizon, "m": m, "frequency": "daily"},
        "score_base": {"series": _series_payload(series), "eval_window": _window_payload(eval_w),
                       "sel_window": _window_payload(sel_w), "score_window": _window_payload(score_w),
                       "horizon": horizon, "train_end": train_end, "task": {"m": m, "frequency": "daily"}},
    }


def synthetic_tasks() -> list[dict]:
    return [synthetic_task("SYN_DAILY"), synthetic_task("SYN_DAILY_GAPS", gaps=True),
            synthetic_task("SYN_HOURLY", n=2400, m=24, horizon=24)]


# --- D1 tasks (server) --------------------------------------------------------------------------

def d1_tasks(folds: tuple[int, ...], scratch: Path) -> list[dict]:
    """Every T_train and T_eval task of the given folds, once each. Uses the search's own loaders
    (experiment.server.load_templates, which refuses T_test and checks the window hashes)."""
    from experiment.server import load_templates
    from smoke.agent_entry import _stamp

    templates, _public = load_templates(tuple(folds), scratch, None)
    out, seen = [], set()
    for fold in folds:
        for bank in ("T_train", "T_eval"):
            tmpl = templates[fold][bank]
            for task, agent in tmpl.agent_job_base.items():
                if task in seen:
                    continue
                seen.add(task)
                series = Series(list(agent["series_values"]), [_stamp(s) for s in agent["series_timestamps"]])
                w = agent["eval_window"]
                window = Window(str(w["name"]), int(w["fit_end"]),
                                tuple(Origin(int(o["index"]), bool(o["scored"])) for o in w["origins"]))
                spec = agent["task_spec"]
                base = dict(tmpl.score_job_base[task])
                base.pop("op", None)
                out.append({
                    "task": task, "fold": fold, "bank": bank,
                    "check": {"op": "check", "series": _series_payload(series), "window": _window_payload(window),
                              "horizon": int(agent["horizon"]), "m": spec.get("m"), "frequency": spec.get("frequency")},
                    "score_base": base,
                })
    return out


# --- running ----------------------------------------------------------------------------------------

def _runner(sandbox: bool, timeout_s: float):
    if not sandbox:
        from agents.modelproc import run_job
        return run_job
    from agents.modelproc import run_as_agent
    return lambda job: run_as_agent(job, timeout=timeout_s)


def judge(op: str, res: dict) -> tuple[bool, str]:
    """(ok, why). Scores are judged on being real values, never printed."""
    if res.get("error"):
        return False, str(res["error"])
    if op == "check":
        return res.get("status") == "pass", "" if res.get("status") == "pass" else "check did not pass"
    keys = ("s_sel",) if op == "sel" else ("s_sel", "s_eval", "s_score")
    for key in keys:
        val = res.get(key)
        if val is None or not math.isfinite(float(val)) or abs(float(val) - FAILURE_S) < 1e-9:
            return False, f"{key} is the failure value"
    if op == "score" and not res.get("bit_identical"):
        return False, "re-run not bit-identical"
    return True, ""


def run_canaries(tasks: list[dict], *, v2: bool = True, sandbox: bool = False, timeout_s: float = 600.0,
                 canaries: dict[str, str] | None = None) -> dict:
    run = _runner(sandbox, timeout_s)
    results = []
    for task in tasks:
        for name, code in (canaries or CANARIES).items():
            for op in OPS:
                job = dict(task["check"]) if op == "check" else dict(task["score_base"], op=op)
                job["code"] = code
                job["harness_v2"] = v2
                t0 = time.monotonic()
                try:
                    res = run(job)
                except Exception as exc:  # noqa: BLE001 - a canary crash is a failed canary
                    res = {"error": f"crash:{type(exc).__name__}"}
                ok, why = judge(op, res)
                results.append({"canary": name, "task": task["task"], "op": op, "ok": ok, "why": why,
                                "wall_s": round(time.monotonic() - t0, 2)})
    return {"harness_v2": v2, "sandbox": sandbox, "tasks": [t["task"] for t in tasks],
            "all_ok": all(r["ok"] for r in results) and bool(results), "results": results}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Canary: seasonal naive and HW-1 as L1 code through check, sel, score.")
    ap.add_argument("--v1", action="store_true", help="run under harness v1 (expected to fail hw1_median)")
    ap.add_argument("--d1", action="store_true", help="real D1 tasks (server only)")
    ap.add_argument("--folds", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--scratch", type=Path, help="scratch dir for --d1 (removed after loading)")
    ap.add_argument("--sandbox", action="store_true", help="run each op as uid 999 (server only)")
    ap.add_argument("--timeout", type=float, default=600.0)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    if args.d1:
        if args.scratch is None:
            ap.error("--d1 needs --scratch")
        tasks = d1_tasks(tuple(args.folds), args.scratch)
    else:
        tasks = synthetic_tasks()
    report = run_canaries(tasks, v2=not args.v1, sandbox=args.sandbox, timeout_s=args.timeout)
    text = json.dumps(report, indent=1)
    if args.out is not None:
        args.out.write_text(text + "\n", encoding="utf-8")
    for r in report["results"]:
        print(f"{'ok  ' if r['ok'] else 'FAIL'} {r['canary']:<15} {r['task']:<16} {r['op']:<6} {r['why']}",
              file=sys.stderr)
    print(f"CANARY {'PASS' if report['all_ok'] else 'FAIL'}", file=sys.stderr)
    return 0 if report["all_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
