"""L1 diagnostics: agent check errors are not counted as infrastructure or scoring failures."""

from __future__ import annotations

import json

from experiment.l1_diagnostics import arm_of, classify, main, summarize
from harness.scoring import FAILURE_S


def _rec(*, status="pass", llm_calls=10, errors=(), models=(1,), checkpoints=(-0.4,), error=None, tokens=100):
    return {"l1": {"status": status, "llm_calls": llm_calls, "error": error, "stop": None, "tokens": tokens},
            "scores": {"errors": list(errors), "models": list(models), "checkpoints": list(checkpoints)}}


def test_agent_check_errors_are_not_infrastructure():
    c = classify(_rec(errors=["check:ImportError", "check:no_code"]))
    assert c["agent_check_error"] and c["status_pass"] and c["above_failure"]
    assert not (c["scoring_error"] or c["l1_error"] or c["no_llm_call"])


def test_scoring_and_l1_failures_are_flagged():
    c = classify(_rec(errors=["score:ScoreTimeout"]))
    assert c["scoring_error"] and not c["agent_check_error"]
    c = classify(_rec(status="fail", llm_calls=0, errors=["l1:hang_guard"], models=(), checkpoints=(FAILURE_S,)))
    assert c["l1_error"] and c["no_llm_call"] and not c["above_failure"]


def test_summary_counts_by_arm():
    recs = [("l0", _rec(errors=["check:TypeError"])), ("l0", _rec(errors=["sel:ScoreTimeout"])),
            ("independent", _rec(status="fail", llm_calls=0, models=(), checkpoints=(FAILURE_S,)))]
    s = summarize(recs)
    assert s["total"]["n"] == 3 and s["total"]["infra_or_scoring"] == 2
    assert s["by_arm"]["l0"]["agent_check_error"] == 1 and s["l1_tokens"] == 300


def test_arm_of():
    assert arm_of("m9-f1-no_feedback-r3") == "no_feedback"
    assert arm_of("m9-f2-l0-r1") == "l0"


def test_main_reads_a_tree(tmp_path, capsys):
    p = tmp_path / "runs" / "m9-f1-l0-r1" / "l1" / "T_train" / "abc-x" / "GIOS-s1.json"
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps(_rec(errors=["check:NameError"])), encoding="utf-8")
    usage = tmp_path / "usage.jsonl"
    usage.write_text('{"status":200,"ts":"2026-12-19T10:00:00+0800","total_tokens":7}\n{"status":500}\n')
    assert main([str(tmp_path), "--usage", str(usage)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["total"]["n"] == 1 and out["gateway_by_day"]["2026-12-19"]["tokens"] == 7
