"""WS1 (rerun audit, 22 Dec): one harness for check, sel and score; seeding; scan hook; feedback."""

from __future__ import annotations

import agents.l1 as l1
from agents.l1 import _series_payload, _window_payload
from agents.modelproc import run_job
from harness.scoring import FAILURE_S
from harness.series import Origin, Series, Window
import smoke.agent_entry as entry

H = 4
VALUES = [10.0 + float(i % 7) + 0.01 * i for i in range(300)]
EVAL = Window("D1_eval", 159, tuple(Origin(i) for i in range(160, 190, 4)))
SEL = Window("D1_sel", 199, tuple(Origin(i) for i in range(200, 230, 4)))
SCORE = Window("D1_score", 239, tuple(Origin(i) for i in range(240, 280, 4)))
TASK = {"m": 7, "frequency": "daily"}

# Uses a class and a stdlib import: v1 refuses both, so only v2 can score it.
SEASONAL = """
import math

class Naive:
    def __init__(self):
        self.m = 7

MODEL = Naive()

def fit(history):
    MODEL.m = history.m or 7

def predict(history, origin):
    v = [x for x in history.values() if x is not None]
    return [float(v[-MODEL.m + (h % MODEL.m)]) + 0.0 * math.pi for h in range(history.horizon)]
"""

# Large unseeded noise: the two fits of the reproducibility check disagree unless seeded.
NOISY = """
import random

STATE = {}

def fit(history):
    STATE['level'] = random.random() * 1000.0

def predict(history, origin):
    return [STATE['level']] * history.horizon
"""


def _job(op: str, code: str, v2: bool) -> dict:
    job = {"op": op, "harness_v2": v2, "code": code, "series": _series_payload(Series(VALUES)),
           "horizon": H, "task": TASK, "train_end": 159}
    if op == "check":
        job.update({"window": _window_payload(EVAL), "m": 7, "frequency": "daily"})
    else:
        job.update({"sel_window": _window_payload(SEL), "score_window": _window_payload(SCORE),
                    "eval_window": _window_payload(EVAL)})
    return job


def test_v2_model_passes_check_sel_and_score_alike():
    assert run_job(_job("check", SEASONAL, True))["status"] == "pass"
    sel = run_job(_job("sel", SEASONAL, True))
    assert sel["error"] == "" and sel["s_sel"] > FAILURE_S
    score = run_job(_job("score", SEASONAL, True))
    assert score["error"] == "" and score["s_score"] > FAILURE_S


def test_v1_scoring_is_unchanged():
    assert run_job(_job("sel", SEASONAL, False)) == {"s_sel": FAILURE_S, "error": "ImportError"}


def test_v2_seeds_so_the_rerun_check_agrees():
    assert run_job(_job("score", NOISY, True))["bit_identical"] is True


def test_scan_hook_refuses_code_and_names_the_reason(monkeypatch):
    monkeypatch.setattr(l1, "_scan", lambda code: ["f_back"] if "f_back" in code else [])
    result = run_job(_job("check", SEASONAL + "\n# f_back\n", True))
    assert (result["status"], result["error"]) == ("fail", "Rejected:f_back")
    assert run_job(_job("check", SEASONAL, True))["status"] == "pass"
    # v1 does not scan.
    assert run_job(_job("check", "import numpy\n# f_back\ndef fit(h): pass\n"
                         "def predict(h, o): return [1.0]*h.horizon", False))["status"] == "pass"


def test_v2_check_detail_is_returned_for_the_record_only():
    result = run_job(_job("check", "def fit(h): raise ValueError('bad 3.5')\n"
                                   "def predict(h, o): return [1.0]*h.horizon", True))
    assert result["error"] == "ValueError" and "3.5" in result["detail"]


def test_data_summary_has_counts_and_three_statistics_only():
    values = [1.0, None, 3.0, 5.0] + [99.0] * 10
    text = entry._data_summary(Series(values), Window("D1_eval", 3, (Origin(4),)))
    assert text == "Fit data: n=4, missing=25.0%, min=1, mean=3, max=5."


def test_v2_feedback_explains_the_labels():
    assert "finite" in entry._v2_feedback("invalid_output")
    assert entry._v2_feedback("ImportError:os") == "ImportError:os"
    assert entry._v2_feedback("Rejected:f_back").startswith("Rejected:f_back:")


def test_prompt_states_the_real_interface():
    for phrase in ("one more entry", "None", "history.m", "within 60 s", "agree within 5 %"):
        assert phrase in entry.SYSTEM_V2


def _framework_job(v2: bool) -> dict:
    return {"harness_v2": v2, "seed": 7, "token_cap": 62000, "prompts": "p", "series_values": VALUES[:200],
            "series_timestamps": [f"2020-01-01T00:00:00" for _ in range(200)],
            "eval_window": _window_payload(EVAL),
            "framework_py": "def run(api, budget, seed):\n    api.run_l1(budget, 1)\n    return api.run_l1(budget, 2)\n"}


def test_v2_allows_one_l1_run_per_job_on_the_job_seed(monkeypatch):
    seen = []

    def fake(job, series, window):
        seen.append(job["seed"])
        return {"status": "fail", "code": "", "tokens": 100, "run_l1_called": True}

    monkeypatch.setattr(entry, "_l1", fake)
    out = entry._run(_framework_job(True))
    assert seen == [7] and out["tokens"] == 100
    seen.clear()
    entry._run(_framework_job(False))
    assert seen == [1, 2]


def test_v2_labels_failures_the_referee_swallows():
    code = ("def fit(h): pass\n"
            "def predict(h, o):\n    raise KeyError('x')\n")
    sel = run_job(_job("sel", code, True))
    assert sel == {"s_sel": FAILURE_S, "error": "KeyError"}
    nan = "def fit(h): pass\ndef predict(h, o): return [float('nan')]*h.horizon\n"
    assert run_job(_job("sel", nan, True))["error"] == "invalid_output"
    assert run_job(_job("score", code, True))["error"] == "KeyError"


def test_real_scan_refuses_a_stack_walk_and_keeps_ordinary_code():
    walk = ("def fit(h):\n    try:\n        raise ValueError\n    except ValueError as e:\n"
            "        e.__traceback__.tb_frame.f_back\n"
            "def predict(h, o): return [1.0]*h.horizon\n")
    result = run_job(_job("check", walk, True))
    assert result["status"] == "fail" and result["error"].startswith("Rejected:")
    assert run_job(_job("check", SEASONAL, True))["status"] == "pass"
    assert "Reply with one python code block" in entry.SYSTEM_V2


def test_missing_fit_predict_has_its_own_label_and_hint():
    from agents.l1 import MissingFitPredict, error_label, load_submitted
    from smoke.agent_entry import _v2_feedback

    try:
        load_submitted("class Model:\n    def fit(self, h):\n        pass\n", v2=True)
    except MissingFitPredict as exc:
        assert isinstance(exc, ValueError)  # v1 callers still see a ValueError
        label = error_label(exc)
    else:
        raise AssertionError("code without top-level fit and predict was accepted")
    assert label == "no_fit_predict"
    assert "top-level functions fit(history)" in _v2_feedback(label)


def test_gate_fails_on_empty_prompts_and_duplicates(tmp_path):
    import json as _json
    from m12.gate import framework_health

    run = tmp_path / "runs" / "m9-f1-no_feedback-r1"
    (run / "iterations").mkdir(parents=True)
    for name, text in (("alpha", "p\n"), ("alpha-2", ""), ("beta-2", "")):
        (run / "frameworks" / name).mkdir(parents=True)
        (run / "frameworks" / name / "prompts.md").write_text(text)
    (run / "iterations" / "it01.json").write_text(_json.dumps({"frameworks": [{"name": "alpha", "framework_hash": "h1"}]}))
    (run / "iterations" / "it02.json").write_text(_json.dumps({"frameworks": [
        {"name": "alpha-2", "framework_hash": "h0"}, {"name": "beta-2", "framework_hash": "h0"}]}))
    fw = framework_health(tmp_path)
    assert fw["frameworks"] == 3
    assert len(fw["empty_prompts"]) == 2 and len(fw["duplicates_in_iteration"]) == 1


def test_no_fit_predict_is_reported_not_gated():
    from m12.gate import HARNESS_LABELS
    from smoke.agent_entry import SYSTEM_V2

    assert "no_fit_predict" not in HARNESS_LABELS
    assert HARNESS_LABELS == ("ImportError", "NameError", "invalid_output", "Rejected")  # D-9
    assert "a class alone is not enough" in SYSTEM_V2
