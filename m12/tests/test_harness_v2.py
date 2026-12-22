"""Harness v2 (opt-in): imports, builtins and error labels for submitted code. v1 is unchanged."""

from __future__ import annotations

import pytest

from agents.l1 import error_label, load_submitted
from agents.modelproc import run_job
from agents.l1 import _series_payload, _window_payload
from harness.series import Origin, Series, Window

H = 4
WINDOW = Window("D1_eval", 159, tuple(Origin(i) for i in range(160, 190, 4)))


def _check(code: str, values: list, v2: bool = True) -> dict:
    return run_job({"op": "check", "harness_v2": v2, "code": code, "series": _series_payload(Series(values)),
                    "window": _window_payload(WINDOW), "horizon": H, "m": 7, "frequency": "daily"})


CLEAN = [float(i % 7) + 1 for i in range(200)]

ORDINARY = """
import math
import warnings
from collections import deque
import numpy as np

class Mean:
    def __init__(self):
        self.level = 0.0

MODEL = Mean()

def fit(history):
    warnings.filterwarnings("ignore")
    print("fitting")
    y = np.asarray([v for v in history.values() if v is not None], dtype=float)
    MODEL.level = float(np.mean(y[-28:])) if hasattr(y, "size") and y.size else 0.0

def predict(history, origin):
    return [MODEL.level + 0.0 * math.pi] * history.horizon
"""


def test_ordinary_code_with_stdlib_class_and_print_passes():
    assert _check(ORDINARY, CLEAN) == {"status": "pass", "error": ""}


def test_missing_values_are_none_as_disclosed():
    gappy = list(CLEAN)
    gappy[150] = None
    assert _check(ORDINARY, gappy)["status"] == "pass"


@pytest.mark.parametrize("code,label", [
    # The static scan (harness.codescan) refuses os, subprocess and open before the code runs.
    ("import os\ndef fit(h): pass\ndef predict(h, o): return [1.0]*h.horizon", "Rejected:line 1: refused import os"),
    ("import subprocess\ndef fit(h): pass\ndef predict(h, o): return [1.0]*h.horizon",
     "Rejected:line 1: refused import subprocess"),
    ("from numpy import NaN\ndef fit(h): pass\ndef predict(h, o): return [1.0]*h.horizon", "ImportError:numpy.NaN"),
    ("def fit(h): open('x')\ndef predict(h, o): return [1.0]*h.horizon", "Rejected:line 1: refused name open"),
    ("import json\ndef fit(h): pass\ndef predict(h, o): return [1.0]*h.horizon", "ImportError:json"),
])
def test_blocked_names_fail_closed_and_are_named(code, label):
    result = _check(code, CLEAN)
    assert result["status"] == "fail" and result["error"].startswith(label)


def test_other_errors_keep_the_class_name_only():
    assert error_label(ValueError("value 3.14 is bad")) == "ValueError"
    assert error_label(TypeError("x")) == "TypeError"


def test_relative_import_is_refused():
    from agents.l1 import CodeRejected

    with pytest.raises((ImportError, CodeRejected)):
        load_submitted("from . import x\ndef fit(h): pass\ndef predict(h, o): return []", v2=True)


def test_v1_is_unchanged():
    assert _check(ORDINARY, CLEAN, v2=False) == {"status": "fail", "error": "ImportError"}
    plain = "import numpy as np\ndef fit(h): pass\ndef predict(h, o): return [1.0]*h.horizon"
    assert _check(plain, CLEAN, v2=False) == {"status": "pass", "error": ""}
    assert _check("class A: pass\n" + plain, CLEAN, v2=False)["error"] == "NameError"


def _run_loop(monkeypatch, v2: bool):
    import smoke.agent_entry as ae
    from agents.llm import PINNED_MODEL

    seen_messages, seen_flags = [], []
    long_answer = "```python\nimport math\n" + "# pad\n" * 200 + "def fit(h): pass\ndef predict(h, o): return [1.0]*h.horizon\n```"

    def fake_complete(messages, seed, max_tokens, run_id):
        seen_messages.append([dict(m) for m in messages])
        return long_answer, 100, PINNED_MODEL, 0.0

    def fake_check(code, *a, harness_v2=False, **k):
        seen_flags.append(harness_v2)
        return ("pass", "") if harness_v2 else ("fail", "ImportError")

    monkeypatch.setattr(ae, "_complete", fake_complete)
    monkeypatch.setattr(ae, "_check", fake_check)
    job = {"t_1": 6, "task_spec": {"task": "X", "frequency": "daily", "H": H, "m": 7}, "train_n": 1, "eval_n": 1,
           "prompts": "p", "run_id": "r", "seed": 1, "token_cap": 10**6, "horizon": H,
           "record_iteration_code": True, "record_failed_code": True, "harness_v2": v2}
    res = ae._l1_iterations(job, Series(CLEAN), WINDOW)
    return res, seen_messages, seen_flags


def test_loop_v1_unchanged_and_saves_failed_code(monkeypatch):
    res, msgs, flags = _run_loop(monkeypatch, v2=False)
    assert flags and not any(flags)
    assert "missing values" not in msgs[0][0]["content"]
    assert len(msgs[1][2]["content"]) == 500  # v1 cut on L1's own answer
    assert res["status"] == "fail" and res["iterations"][0]["failed_code"].startswith("import math")


def test_loop_v2_prompt_flag_and_full_answer(monkeypatch):
    res, msgs, flags = _run_loop(monkeypatch, v2=True)
    assert all(flags) and "Missing steps are None" in msgs[0][0]["content"]
    assert res["status"] == "pass"


def test_loop_v2_keeps_only_the_latest_answer_whole(monkeypatch):
    import smoke.agent_entry as ae
    from agents.llm import PINNED_MODEL

    seen = []
    answer = "```python\n" + "# pad\n" * 200 + "def fit(h): pass\ndef predict(h, o): return [1.0]*h.horizon\n```"

    def fake_complete(messages, seed, max_tokens, run_id):
        seen.append([m["content"] for m in messages if m["role"] == "assistant"])
        return answer, 100, PINNED_MODEL, 0.0

    monkeypatch.setattr(ae, "_complete", fake_complete)
    monkeypatch.setattr(ae, "_check", lambda *a, **k: ("fail", "TypeError"))
    job = {"t_1": 6, "task_spec": {"task": "X", "frequency": "daily", "H": H, "m": 7}, "train_n": 1, "eval_n": 1,
           "prompts": "p", "run_id": "r", "seed": 1, "token_cap": 10**6, "horizon": H, "harness_v2": True}
    ae._l1_iterations(job, Series(CLEAN), WINDOW)
    third = seen[2]
    assert [len(c) for c in third] == [500, len(answer)]
