"""WS2 of the full rerun: L0 context, L0 report, framework intake and the election flag.

F8-F11, F15, F17, F19, F23, F27, F28, design choice C2 and saving S3.
"""

from __future__ import annotations

import json
from pathlib import Path

from agents import report as R
from agents.context import starting_context
from agents.frameworks import check_framework_code, parse_frameworks_detailed
from agents.l0 import FINAL_REPORT_MAX_TOKENS, retry_note, write_iteration
from experiment import config as C
from experiment.search import parse_t1_detail
from experiment.tests.fakes import FakeBackend
from experiment.tests.test_search import launch, run_dir, small_cfg
from harness.selection import all_failed
from pilot.runner import _filter_report

CTX = dict(task="ARXIV", frequency="daily", horizon=7, m=7, calendar=["time_index", "day_of_week"])


# --- F8, F9, F10, F23: the starting context states the real interface ---------------------------

def test_context_states_the_real_api_and_limits():
    text = starting_context(**CTX, n=4)
    assert "api.run_l1(budget, seed)" in text
    for gone in ("get_train()", "get_eval()", "task_spec() returns", "submit_model takes", "10 minutes"):
        assert gone not in text
    assert "fixed at 4" in text
    assert "between 2 and 6" not in text
    assert f"{C.LLM_TOKEN_CAP} LLM tokens" in text
    assert f"{int(C.HANG_GUARD_S)} seconds of wall time" in text
    assert "history.frame()" in text and "None for a missing value" in text


def test_context_does_not_name_a_method():
    lowered = starting_context(**CTX, n=4).lower()
    for phrase in ("arima", "prophet", "lstm", "xgboost", "recommend", "you should use"):
        assert phrase not in lowered


def test_t1_is_read_leniently_and_clamped(tmp_path: Path):
    def t1(text):
        (tmp_path / "config.yaml").write_text(text, encoding="utf-8")
        return parse_t1_detail(tmp_path)

    assert t1("t_1: 10\n") == (10, "10")
    assert t1("T_1: 12\n")[0] == 12
    assert t1("t1: 9\n")[0] == 9
    assert t1("t_1: 10  # a note\n")[0] == 10
    assert t1("t_1: '14'\n")[0] == 14
    assert t1("t_1: 30\n") == (20, "30")
    assert t1("t_1: 2\n") == (6, "2")
    assert t1("t_1: many\n") == (6, "many")
    assert t1("n: 3\n") == (6, None)


# --- F19, S3: framework intake ---------------------------------------------------------------------

def test_type_hints_are_accepted_and_idle_frameworks_are_refused():
    assert check_framework_code("def run(api, budget: dict, seed: int) -> dict:\n    return api.run_l1(budget, seed)\n") is None
    assert check_framework_code("def run(a, b, c):\n    return a.run_l1(b, c)\n") is None
    assert "never calls api.run_l1" in check_framework_code("def run(api, budget, seed):\n    return {}\n")
    assert "does not parse" in check_framework_code("def run(api, budget, seed)\n    pass\n")
    assert "three arguments" in check_framework_code("def run(api):\n    return api.run_l1(1, 2)\n")
    assert "no top-level def run" in check_framework_code("x = api.run_l1\n")


def test_rejections_carry_a_reason():
    text = (
        "<<<FRAMEWORK good>>>\n<<<PY>>>\ndef run(api, budget, seed):\n    return api.run_l1(budget, seed)\n"
        "<<<PROMPTS>>>\np\n<<<CONFIG>>>\nt_1: 6\n<<<END>>>\n"
        "<<<FRAMEWORK idle>>>\n<<<PY>>>\ndef run(api, budget, seed):\n    return None\n"
        "<<<PROMPTS>>>\np\n<<<CONFIG>>>\nt_1: 6\n<<<END>>>\n"
        "<<<FRAMEWORK cut>>>\n<<<PY>>>\ndef run(api, budget, seed):\n    return api.run_l1(budget, seed)\n"
    )
    accepted, rejected = parse_frameworks_detailed(text, 3)
    assert [a["name"] for a in accepted] == ["good"]
    assert {r["name"] for r in rejected} == {"idle", "cut"}
    note = retry_note(accepted=["good"], rejected=rejected, cut=True)
    assert "good" in note and "idle" in note and "cut at" in note


class _Client:
    def __init__(self, replies, finishes):
        self.replies, self.finishes = list(replies), list(finishes)
        self.calls, self.call_cap, self.seen = 0, 10, []
        self.last_finish_reason = None

    def complete(self, messages, seed, max_tokens):
        self.calls += 1
        self.seen.append(messages[-1]["content"])
        self.last_finish_reason = self.finishes.pop(0)
        return self.replies.pop(0), 5


def test_retry_tells_l0_what_was_kept_and_why_the_rest_was_not(tmp_path: Path):
    block = ("<<<FRAMEWORK {n}>>>\n<<<PY>>>\ndef run(api, budget, seed):\n    {body}\n"
             "<<<PROMPTS>>>\np\n<<<CONFIG>>>\nt_1: 6\n<<<END>>>\n")
    first = block.format(n="alpha", body="return api.run_l1(budget, seed)") + block.format(n="idle", body="return 1")
    second = block.format(n="beta", body="return api.run_l1(budget, seed)").replace("\np\n", "\nq\n")
    client = _Client([first, second], ["length", "stop"])
    spec = {"task": "ARXIV", "frequency": "daily", "H": 7, "m": 7, "calendar": ["time_index"]}
    rows, _ = write_iteration(client, spec, tmp_path / "fw", n=2, seed=1, history=None, report=None)
    assert [r["name"] for r in rows] == ["alpha", "beta"]
    assert "Write exactly 1 frameworks" in client.seen[1]
    assert "alpha" in client.seen[1] and "idle" in client.seen[1] and "never calls api.run_l1" in client.seen[1]
    assert "was cut at" in client.seen[1]
    meta = json.loads((tmp_path / "l0_completions" / "call-1.meta.json").read_text())
    assert meta["finish_reason"] == "length" and meta["rejected"][0]["name"] == "idle"
    assert FINAL_REPORT_MAX_TOKENS > 400


# --- F11, C2, F27: the report ------------------------------------------------------------------------

ROW = {"name": "fw1", "framework_hash": "3e4" + "a" * 61, "j_sel": -0.69314718, "overfit_gap": 0.0,
       "selection_gap": 0.0, "checkpoint_count": 1, "t_1": 20, "t_1_requested": "30", "runs": 15,
       "valid_runs": 0, "error_counts": {"check:ImportError": 9, "check:NameError": 4, "l1:x": 1, "sel:y": 1},
       "stop_counts": {"completed": 12, "tokens": 3}}


def test_gaps_read_na_without_a_valid_model_and_c2_lines_are_optional():
    plain = R.feedback_report([ROW])
    assert "overfit_gap: n/a" in plain and "selection_gap: n/a" in plain
    assert "t_1: 20 (config.yaml said 30)" in plain
    assert "valid_model_runs" not in plain
    full = R.feedback_report([ROW], failures=True)
    assert "valid_model_runs: 0 of 15" in full
    assert "top_errors: check:ImportError in 9 runs; check:NameError in 4 runs; l1:x in 1 runs" in full
    assert "stop_reasons: completed in 12 runs; tokens in 3 runs" in full
    ok = dict(ROW, valid_runs=5, overfit_gap=0.25)
    assert "overfit_gap: 0.25000000" in R.feedback_report([ok])


def test_no_feedback_keeps_the_hash_line_and_no_score():
    report = _filter_report(R.strip_scores(R.feedback_report([ROW])), drop_numbers=True)
    assert f"framework_hash: {ROW['framework_hash']}" in report
    assert "framework: fw1" in report
    assert not R.contains_score(report)
    assert "J_sel" not in report and "0.69" not in report


def test_all_failed():
    assert all_failed([0, 0])
    assert not all_failed([0, 3])
    assert not all_failed([])


# --- end to end: only the l0 arm sees the C2 lines; the election records the flag ----------------------

def test_c2_lines_reach_l0_only_and_election_is_flagged(tmp_path: Path):
    cfg = small_cfg(tmp_path / "root")
    backend = FakeBackend()
    _, summary = launch(cfg, backend)
    assert summary["runs_done"] == 3, summary["runs_not_done"]
    seen = {arm: "\n".join(backend.l0_messages.get(cfg.run_id(1, arm, 1), [])) for arm in C.ARMS}
    assert "valid_model_runs:" in seen["l0"]
    assert "top_errors:" in seen["l0"]
    assert "valid_model_runs" not in seen["no_feedback"] and "top_errors" not in seen["no_feedback"]
    assert "valid_model_runs" not in seen["independent"]
    for arm in C.ARMS:
        election = json.loads((run_dir(cfg, arm) / "election.json").read_text())
        assert isinstance(election["all_handed_over_failed"], bool)
        assert set(election["t_eval_validity"]) == set(election["evaluated_on_t_eval"])
