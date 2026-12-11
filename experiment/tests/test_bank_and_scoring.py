"""The fold-general D1 loader rules and the D1_sel-only scoring op. No data file, no uid 999."""

from __future__ import annotations

import math
from datetime import datetime, timezone

import pytest

from agents.l1 import _series_payload, _window_payload
from agents.modelproc import run_job
from data.lib.windows import D0_START, D1_END_DATE, TASKS, build_windows, weekly_index, D0_END_DATE
from harness.series import Origin, Series, Window
from pilot.bank import build_d1_windows

UTC = timezone.utc


def test_flunet_disruption_origins_are_not_scored_like_the_snapshot():
    spec = TASKS["FLUNET"]
    d1 = weekly_index(spec.d1_start, D1_END_DATE)
    built = build_d1_windows(d1, spec)
    reference = build_windows(weekly_index(spec.d1_start, D0_END_DATE), spec, disruption=True)
    for name in ("D1_eval", "D1_sel", "D1_score"):
        mine = [(o["timestamp"], o["scored"]) for o in built["windows"][name]["origins"]]
        ref = [(o["timestamp"], o["scored"]) for o in reference["windows"][name]["origins"]]
        assert mine == ref, name
    # the declared period really is in FLUNET's D1 (2020-W10 .. 2021-W26)
    assert any(not o["scored"] for w in ("D1_eval", "D1_sel") for o in built["windows"][w]["origins"])


def test_d1_windows_refuse_d0_timestamps():
    spec = TASKS["ARXIV"]
    stamps = [datetime(2025, 6, 1, tzinfo=UTC)] * 10 + [D0_START]
    with pytest.raises(ValueError):
        build_d1_windows(stamps, spec)


SEASONAL = """
def fit(history):
    return None

def predict(history, origin):
    v = list(history.values())
    return [float(v[len(v) - 7 + (h % 7)]) for h in range(history.horizon)]
"""

BROKEN = """
def fit(history):
    raise ValueError("no")

def predict(history, origin):
    return []
"""


def _job(code: str, op: str) -> dict:
    n = 400
    values = [10.0 + 3.0 * math.sin(2 * math.pi * i / 7) + (i % 5) * 0.1 for i in range(n)]
    series = Series(values, list(range(n)))
    sel = Window("D1_sel", 279, tuple(Origin(i) for i in range(287, 330, 7)))
    score = Window("D1_score", 336, tuple(Origin(i) for i in range(344, 390, 7)))
    ev = Window("D1_eval", 199, tuple(Origin(i) for i in range(207, 270, 7)))
    return {"op": op, "code": code, "series": _series_payload(series), "sel_window": _window_payload(sel),
            "score_window": _window_payload(score), "eval_window": _window_payload(ev), "horizon": 7,
            "train_end": 199, "task": {"m": 7, "frequency": "daily"}}


def test_sel_op_scores_d1_sel_only_and_matches_the_full_score():
    sel = run_job(_job(SEASONAL, "sel"))
    assert set(sel) == {"s_sel", "error"} and sel["error"] == ""
    full = run_job(_job(SEASONAL, "score"))
    assert abs(sel["s_sel"] - full["s_sel"]) < 1e-12
    broken = run_job(_job(BROKEN, "sel"))
    assert broken["s_sel"] == pytest.approx(-math.log(2))
