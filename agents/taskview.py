"""One task's agent view, plus the synthetic series the harness scores.

The agent receives D1_train and D1_eval only. The harness keeps the later
windows. Nothing here prints series values.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta
from pathlib import Path

from harness.features import calendar_names
from harness.series import Origin, Series, Window


def load_task_spec(path: Path, task: str) -> dict:
    """Frequency, H, m, and the calendar. No scale and no series."""
    document = json.loads(path.read_text(encoding="utf-8"))
    body = document["tasks"][task]
    frequency = str(body["frequency"])
    return {
        "task": task,
        "frequency": frequency,
        "H": int(body["H"]),
        "m": int(body["m"]),
        "calendar": list(calendar_names(frequency)),
    }


def build_synthetic(spec: dict) -> dict:
    """A periodic series with train, eval, sel, and score windows.

    The agent payload stops at the end of D1_eval.
    """
    horizon = int(spec["H"])
    period = int(spec["m"])
    train_end = 120
    eval_origins = _origins(train_end + 1 + horizon, horizon)
    eval_last = eval_origins[-1].index + horizon - 1
    sel_fit_end = eval_last
    sel_origins = _origins(sel_fit_end + 1 + horizon, horizon)
    sel_last = sel_origins[-1].index + horizon - 1
    score_fit_end = sel_last
    score_origins = _origins(score_fit_end + 1 + horizon, horizon)
    last = score_origins[-1].index + horizon
    start = datetime(2022, 1, 1)
    # The second term keeps the seasonal-naive scale above 1e-8, same construction
    # the harness tests use. Values are not printed.
    values = [
        math.sin(2 * math.pi * t / period) + 0.05 * math.sin(2 * math.pi * t / (5 * period)) + 2.0
        for t in range(last)
    ]
    timestamps = [start + timedelta(days=t) for t in range(last)]
    series = Series(values, timestamps)
    if eval_last >= sel_origins[0].index:
        raise RuntimeError("the agent view reaches the selection window")
    return {
        "series": series,
        "train_end": train_end,
        "eval_last": eval_last,
        "eval_window": Window("D1_eval", train_end, eval_origins),
        "sel_window": Window("D1_sel", sel_fit_end, sel_origins),
        "score_window": Window("D1_score", score_fit_end, score_origins),
    }


def agent_payload(spec: dict, built: dict) -> dict:
    """The only document a tool call may return to L1."""
    series: Series = built["series"]
    train_end = built["train_end"]
    eval_last = built["eval_last"]
    return {
        "task_spec": {
            "task": spec["task"],
            "frequency": spec["frequency"],
            "H": spec["H"],
            "m": spec["m"],
            "calendar": list(spec["calendar"]),
        },
        "train": _slice(series, train_end),
        "eval": _slice(series, eval_last),
    }


def _slice(series: Series, end_inclusive: int) -> dict:
    return {
        "values": [None if value is None else float(value) for value in series.values[: end_inclusive + 1]],
        "timestamps": [stamp.isoformat() for stamp in series.timestamps[: end_inclusive + 1]],
        "n": end_inclusive + 1,
    }


def _origins(first: int, horizon: int, count: int = 2) -> tuple[Origin, ...]:
    return tuple(Origin(first + i * horizon, True) for i in range(count))
