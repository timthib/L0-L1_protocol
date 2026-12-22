"""Canary (G0): plain forecasters written as L1 code must pass check, sel and score."""

from __future__ import annotations

import pytest

from m12.canary import CANARIES, judge, run_canaries, synthetic_tasks


def _ops(report, canary):
    return {(r["task"], r["op"]): r for r in report["results"] if r["canary"] == canary}


def test_seasonal_naive_passes_check_sel_and_score_under_v1_and_v2():
    for v2 in (False, True):
        rep = run_canaries(synthetic_tasks(), v2=v2, canaries={"seasonal_naive": CANARIES["seasonal_naive"]})
        assert rep["all_ok"], [r for r in rep["results"] if not r["ok"]]
        assert len(rep["results"]) == 3 * 3


def test_hw1_canary_passes_the_check_under_v2():
    rep = run_canaries(synthetic_tasks(), v2=True, canaries={"hw1_median": CANARIES["hw1_median"]})
    assert all(r["ok"] for r in rep["results"] if r["op"] == "check")


def test_hw1_canary_is_refused_by_v1():
    rep = run_canaries(synthetic_tasks()[:1], v2=False, canaries={"hw1_median": CANARIES["hw1_median"]})
    assert not _ops(rep, "hw1_median")[("SYN_DAILY", "check")]["ok"]


@pytest.mark.xfail(strict=False, reason="F1: sel and score load models under v1 until WS1 lands")
def test_hw1_canary_passes_sel_and_score_under_v2():
    rep = run_canaries(synthetic_tasks(), v2=True, canaries={"hw1_median": CANARIES["hw1_median"]})
    assert rep["all_ok"], [r for r in rep["results"] if not r["ok"]]


def test_both_canaries_pass_everything_once_every_op_loads_under_v2(monkeypatch):
    """What G0 expects after F1: the same code passes check, sel and score."""
    import agents.l1 as l1

    original = l1.load_submitted
    monkeypatch.setattr(l1, "load_submitted", lambda code, v2=False: original(code, v2=True))
    rep = run_canaries(synthetic_tasks(), v2=True)
    assert rep["all_ok"], [r for r in rep["results"] if not r["ok"]]


def test_judge_rejects_the_failure_value_and_non_identical_reruns():
    import math

    fail = -math.log(2.0)
    assert judge("sel", {"s_sel": fail, "error": ""}) == (False, "s_sel is the failure value")
    assert judge("score", {"s_sel": 0.1, "s_eval": 0.1, "s_score": 0.1, "bit_identical": False, "error": ""})[0] is False
    assert judge("score", {"s_sel": 0.1, "s_eval": 0.1, "s_score": 0.1, "bit_identical": True, "error": ""})[0]
    assert judge("check", {"status": "fail", "error": "NameError"}) == (False, "NameError")
