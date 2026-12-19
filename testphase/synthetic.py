"""Synthetic series with a fake D0, a fake L1, and a fake search root. No data file, no API.

The series use the real calendars (`data.lib.windows.TASKS`) with later D1 starts for the hourly
and daily tasks, so they are short, and the real window code (`build_windows`) cuts them: D1
windows, the gap, and D0 with its 12 monthly origins, fit on all of D1 minus the gap.
"""

from __future__ import annotations

import hashlib
import math
import random
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from testphase.data import entries_from_index

UTC = timezone.utc
SHORT_START = {"hourly": datetime(2025, 3, 1, tzinfo=UTC), "daily": datetime(2023, 1, 1, tzinfo=UTC)}


def _u(*parts) -> float:
    h = hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()
    return int(h[:12], 16) / float(1 << 48)


def calendar(task: str):
    from data.lib.windows import TASKS

    spec = TASKS[task]
    start = SHORT_START.get(spec.frequency)
    return replace(spec, d1_start=start) if start else spec


def synthetic_index(spec) -> list[datetime]:
    from data.lib.windows import D0_END_DATE, full_index

    if spec.frequency != "business-daily":
        return full_index(spec)
    days, day = [], spec.d1_start
    while day <= D0_END_DATE:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    return full_index(spec, days)


def synthetic_values(task: str, spec, index: list[datetime]) -> list[float | None]:
    rng = random.Random(f"testphase-synthetic-{task}")
    level = 50.0 + 100.0 * _u("level", task)
    amp = 5.0 + 20.0 * _u("amp", task)
    trend = (_u("trend", task) - 0.5) * 0.002
    out: list[float | None] = []
    for i, _stamp in enumerate(index):
        season = amp * math.sin(2.0 * math.pi * i / spec.m)
        out.append(level * (1.0 + trend * i) + season + rng.gauss(0.0, amp * 0.3))
    if len(out) > 10:
        out[5] = None  # one missing value inside D1_train
    return out


def synthetic_entries(tasks) -> tuple[dict[str, dict], dict[str, dict], dict[str, dict]]:
    """({task: D1 entry}, {task: D0 entry}, {task: counts})."""
    d1, d0, public = {}, {}, {}
    for task in tasks:
        spec = calendar(task)
        index = synthetic_index(spec)
        values = synthetic_values(task, spec, index)
        d1[task], d0[task], public[task] = entries_from_index(task, spec, index, values,
                                                              disruption=task == "FLUNET")
    return d1, d0, public


# --- a fake L1 that submits real, harness-valid model code ----------------------------------------

SEASONAL = """# {tag}
def fit(history):
    return None
def predict(history, origin):
    m = history.m if history.m else 1
    buf = list(history.values())
    out = []
    for h in range(history.horizon):
        x = buf[len(buf) - m] if len(buf) >= m else None
        if x is None:
            x = 0.0
            for y in reversed(buf):
                if y is not None:
                    x = y
                    break
        out.append(float(x))
        buf.append(x)
    return out
"""

LEVEL = """# {tag}
STATE = {{}}
def fit(history):
    vals = [x for x in history.values() if x is not None]
    tail = vals[-{k}:]
    STATE["level"] = sum(tail) / len(tail)
def predict(history, origin):
    return [STATE["level"]] * history.horizon
"""

DRIFT = """# {tag}
def fit(history):
    return None
def predict(history, origin):
    vals = [x for x in history.values() if x is not None]
    tail = vals[-{k}:]
    slope = (tail[-1] - tail[0]) / (len(tail) - 1)
    return [tail[-1] + (h + 1) * slope for h in range(history.horizon)]
"""

BROKEN = """# {tag}
def fit(history):
    return None
def predict(history, origin):
    return [0.0]
"""


def model_code(tag: str, choice: float, k: int) -> str:
    if choice < 0.35:
        return SEASONAL.format(tag=tag)
    if choice < 0.65:
        return LEVEL.format(tag=tag, k=k)
    if choice < 0.92:
        return DRIFT.format(tag=tag, k=max(2, k))
    return BROKEN.format(tag=tag)


class SyntheticL1:
    """Stands in for the uid-999 L1 run: deterministic iterations of real model code."""

    def __init__(self) -> None:
        self.requests: list[dict] = []

    def run_l1(self, req: dict) -> dict:
        self.requests.append({k: req[k] for k in ("fold", "bank", "task", "seed", "framework", "run_id")})
        t_1 = int(req["t_1"])
        iterations = []
        for it in range(1, t_1 + 1):
            u = _u("pass", req["framework_hash"], req["task"], req["seed"], it)
            ok = u < 0.75
            code = ""
            if ok:
                tag = f"{req['framework_hash'][:8]} {req['task']} {req['seed']} it{it}"
                k = 2 + int(_u("k", req["framework_hash"], it) * 60)
                code = model_code(tag, _u("kind", req["framework_hash"], req["task"], it), k)
            iterations.append({"iteration": it, "check": "pass" if ok else "fail",
                               "check_error": "" if ok else "invalid_output", "code": code, "tokens": 900})
        return {"status": "pass", "code": "", "tokens": 900 * t_1, "llm_calls": t_1, "tool_calls": 4 * t_1,
                "t_1": t_1, "iterations_completed": t_1, "iterations": iterations, "returned": True,
                "run_l1_called": True, "cpu_core_seconds": 20.0, "gpu_seconds": 0.0, "wall_s": 0.01,
                "stop": None, "error": None, "sandbox_uid": 999, "model": None}


# --- a fake search root (the real M9 runner on the fake gateway) -----------------------------------

def build_search(root: Path, *, r: int, s: int, outer_i: int, folds=(1, 2, 3), n: int = 2, n_e: int = 2,
                 tasks_per_bank: int | None = None) -> dict:
    """Run `experiment.runner.Launcher` with `experiment/tests/fakes.FakeBackend` into `root`."""
    from experiment import config as C
    from experiment.runner import Launcher, code_info
    from experiment.tests.fakes import FakeBackend

    cfg = C.StudyConfig(mode="tiny", root=Path(root), r=r, s=s, outer_i=outer_i, n=n, n_e=n_e, folds=tuple(folds),
                        tasks_per_bank=tasks_per_bank, parallel_gate=4, score_parallel=4,
                        max_concurrent_runs=6, infra_backoff_s=(0.0,))
    info = code_info("s" * 64, None, None)
    summary = Launcher(cfg, FakeBackend(), info, sleep=lambda _s: None).run()
    if summary["runs_not_done"]:
        raise RuntimeError(f"synthetic search did not finish: {sorted(summary['runs_not_done'])}")
    return summary
