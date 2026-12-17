from __future__ import annotations

import pytest

from harness.scoring import FAILURE_S
from pilot.checkpoint_fidelity import best_so_far_checkpoints, legacy_pilot_checkpoints

# code -> (s_sel, s_score). Selection uses s_sel only; the score is s_score.
TABLE = {
    "m1": (0.10, 0.08),
    "m2": (0.30, 0.05),   # best on D1_sel, mediocre on D1_score
    "m4": (0.20, 0.25),
    "m6": (0.05, 0.40),   # final model: worst on D1_sel, best on D1_score
}


def score(code):
    s_sel, s_score = TABLE[code]
    return {"s_sel": s_sel, "s_score": s_score, "s_eval": s_sel, "error": ""}


def its(spec):
    """spec: list of code or None (failed check) per iteration."""
    return [{"iteration": i, "check": "pass" if c else "fail", "code": c or ""}
            for i, c in enumerate(spec, start=1)]


def test_selects_on_sel_cumulatively_and_scores_on_score():
    # K = 6 -> checkpoints 1, 2, 4, 5, 6
    res = best_so_far_checkpoints(its(["m1", "m2", None, "m4", None, "m6"]), 6, score)
    assert res["checkpoint_indices"] == [1, 2, 4, 5, 6]
    assert res["selected_iterations"] == [1, 2, 2, 2, 2]
    assert res["checkpoints"] == [0.08, 0.05, 0.05, 0.05, 0.05]
    # the pilot shortcut credits the final model from the first pass on
    assert legacy_pilot_checkpoints(its(["m1", "m2", None, "m4", None, "m6"]), 6, 0.40) == [0.40] * 5


def test_no_valid_model_yet_is_failure():
    res = best_so_far_checkpoints(its([None, None, "m4", None, None, None]), 6, score)
    assert res["checkpoints"] == [FAILURE_S, FAILURE_S, 0.25, 0.25, 0.25]


def test_empty_run_is_one_failure():
    res = best_so_far_checkpoints([], 0, score)
    assert res["checkpoints"] == [FAILURE_S] and res["checkpoint_indices"] == []


def test_tie_on_sel_goes_to_earlier_iteration():
    table = {"a": (0.2, 0.1), "b": (0.2 + 5e-7, 0.9)}
    res = best_so_far_checkpoints(its(["a", "b"]), 2, lambda c: {"s_sel": table[c][0], "s_score": table[c][1]})
    assert res["checkpoints"] == [0.1, 0.1]


def test_scoring_failure_loses_to_a_real_model():
    def sf(code):
        if code == "m2":
            return {"s_sel": FAILURE_S, "s_score": FAILURE_S, "error": "Exit_1"}
        return score(code)
    res = best_so_far_checkpoints(its(["m1", "m2"]), 2, sf)
    assert res["checkpoints"] == [0.08, 0.08] and "score:Exit_1" in res["errors"]


def test_refuses_records_without_code():
    with pytest.raises(ValueError, match="record_iteration_code"):
        best_so_far_checkpoints([{"iteration": 1, "check": "pass"}], 1, score)
