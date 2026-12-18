"""The test-phase scorer gives the harness's numbers, and the D0 window is fit on D1 minus the gap."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from harness.referee import score_after_checks, score_window
from harness.scoring import FAILURE_S
from testphase.config import REPO
from testphase.data import job, standin_d0
from testphase.scorer import build_model, decode_series, decode_window, run_job
from testphase.synthetic import BROKEN, DRIFT, LEVEL, SEASONAL

TASK = "BFE"
CODES = {
    "seasonal": SEASONAL.format(tag="t"),
    "level": LEVEL.format(tag="t", k=7),
    "drift": DRIFT.format(tag="t", k=5),
    "broken": BROKEN.format(tag="t"),
}


def _harness_args(entry: dict):
    return (decode_series(entry["series"]), int(entry["horizon"]), int(entry["task"]["m"]),
            str(entry["task"]["frequency"]), int(entry["train_end"]))


@pytest.mark.parametrize("kind", sorted(CODES))
@pytest.mark.parametrize("op", ["eval", "sel"])
def test_window_ops_equal_harness_score_window(entries, kind, op):
    d1 = entries[0][TASK]
    model = {"code": CODES[kind]}
    series, horizon, m, freq, train_end = _harness_args(d1)
    want = score_window(build_model(model, m, freq), series, decode_window(d1["windows"][op]), horizon, m, freq,
                        train_end)
    got = run_job(job(d1, op, model))
    assert got["s"] == want
    assert got["valid"] == (kind != "broken")


@pytest.mark.parametrize("kind", sorted(CODES))
def test_score_op_equals_harness_score_after_checks(entries, kind):
    d1 = entries[0][TASK]
    model = {"code": CODES[kind]}
    series, horizon, m, freq, train_end = _harness_args(d1)
    want, identical = score_after_checks(build_model(model, m, freq), build_model(model, m, freq), series,
                                         decode_window(d1["windows"]["sel"]), decode_window(d1["windows"]["score"]),
                                         horizon, m, freq, train_end)
    got = run_job(job(d1, "score", model))
    assert got["s_score"] == want
    assert got["bit_identical"] == identical
    assert got["checks_passed"] == (kind != "broken")
    if kind == "broken":
        assert got["s_score"] == FAILURE_S and got["mae_sum"] is None


def test_d0_window_is_fit_on_d1_minus_the_gap(entries):
    _d1, d0, _public = entries
    for task, entry in d0.items():
        n, horizon = entry["n_d1"], entry["horizon"]
        window = entry["windows"]["d0"]
        assert window["fit_end"] == n - horizon - 1, task
        assert min(o["index"] for o in window["origins"]) >= n, task
        got = run_job(job(entry, "d0", {"code": CODES["seasonal"]}))
        assert got["fit_length"] == n - horizon, task
        assert set(got) >= {"s_d0", "valid", "mae_sum", "mae_count", "fit_length", "scale", "error"}


def test_d1_entries_never_reach_d0(entries):
    d1, _d0, _public = entries
    for task, entry in d1.items():
        assert len(entry["series"]["values"]) == entry["n_d1"], task
        for w in entry["windows"].values():
            assert all(o["index"] + entry["horizon"] <= entry["n_d1"] for o in w["origins"]), task


def test_standin_d0_scores_like_d1_score(entries):
    d1 = entries[0][TASK]
    model = {"code": CODES["drift"]}
    score = run_job(job(d1, "score", model))
    standin = run_job(job(standin_d0(d1), "d0", model))
    assert score["checks_passed"] and score["bit_identical"]
    assert standin["s_d0"] == score["s_score"]
    assert standin["fit_length"] == d1["windows"]["score"]["fit_end"] + 1


def test_scorer_entry_point_returns_json_only(entries):
    d1 = entries[0][TASK]
    # Submitted code has no print (agents.l1.load_submitted); the entry point still silences stdout.
    noisy = CODES["seasonal"]
    proc = subprocess.run([sys.executable, "-m", "testphase.scorer"], input=json.dumps(job(d1, "eval", {"code": noisy})),
                          capture_output=True, text=True, cwd=str(REPO), timeout=300)
    assert proc.returncode == 0, proc.stderr[-500:]
    lines = proc.stdout.strip().splitlines()
    assert len(lines) == 1 and "LEAK" not in proc.stdout
    body = json.loads(lines[0])
    assert body["s"] == run_job(job(d1, "eval", {"code": CODES["seasonal"]}))["s"]


def test_bad_code_is_a_failure_not_a_crash(entries):
    d1 = entries[0][TASK]
    for op in ("eval", "score"):
        got = run_job(job(d1, op, {"code": "this is not python"}))
        assert got.get("s", got.get("s_score")) == FAILURE_S
        assert got["error"]
