"""Gate G1 report and the G3 watch, on fake L1 records."""

from __future__ import annotations

import json
import math
from pathlib import Path

from m12 import gate
from m12.gate import Thresholds, build_report, valid_model, valid_rates, watch

FAIL = -math.log(2.0)


def rec(task: str, *, valid: bool, labels=(), tokens=30_000, sel_errors=(), errors=(), stamp="2026-12-23T00:00:00Z",
        api=()):
    iterations = [{"iteration": i + 1, "check": "fail", "check_error": lab} for i, lab in enumerate(labels)]
    iterations += [{"iteration": 99, "check": "fail", "check_error": "", "api_error": a} for a in api]
    models = []
    if valid or sel_errors:
        iterations.append({"iteration": len(iterations) + 1, "check": "pass", "check_error": ""})
        models = [{"iteration": len(iterations), "sel_error": e} for e in (sel_errors or [""])]
    return {
        "task": task, "finished_utc": stamp,
        "l1": {"tokens": tokens, "iterations": iterations},
        "scores": {"models": models, "checkpoints": [0.1 if valid else FAIL],
                   "selected_iterations": [len(iterations) if models else None], "errors": list(errors)},
    }


def test_valid_model_needs_a_selected_model_with_a_real_score():
    assert valid_model(rec("ARXIV", valid=True))
    assert not valid_model(rec("ARXIV", valid=False))
    timed_out = rec("ARXIV", valid=False, sel_errors=["ScoreTimeout"])
    assert gate.check_passed(timed_out) and not valid_model(timed_out)


def test_label_root():
    assert gate.label_root("check:ImportError:os") == "ImportError"
    assert gate.label_root("NameError:open") == "NameError"
    assert gate.label_root("Rejected:f_back") == "Rejected"
    assert gate.label_root("api:Timeout") == "api:Timeout"


def _rows(spec):
    rows = []
    for task, n_valid, n_fail in spec:
        rows += [("l0", rec(task, valid=True)) for _ in range(n_valid)]
        rows += [("no_feedback", rec(task, valid=False, labels=["ValueError"])) for _ in range(n_fail)]
    return rows


def test_report_passes_on_healthy_numbers_with_canary_and_probe():
    rows = _rows([("ARXIV", 80, 20), ("GIOS", 60, 40)])
    canary = {"results": [{"canary": "seasonal_naive", "task": "X", "op": "check", "ok": True}]}
    rep = build_report(Path("/r"), Thresholds(), canary=canary, probe_text="...\nRESULT sandbox_checks=PASS\n",
                       records=rows)
    assert rep.verdict == "pass", [c for c in rep.checks if c.status != "pass"]
    assert rep.valid["by_task"]["ARXIV"]["rate"] == 0.8


def test_gap_free_task_below_70_percent_fails_and_gappy_floor_is_50():
    rows = _rows([("ARXIV", 69, 31), ("GIOS", 49, 51)])
    rep = build_report(Path("/r"), Thresholds(), records=rows)
    status = {c.name: c.status for c in rep.checks}
    assert status["valid_rate:ARXIV"] == "fail" and status["valid_rate:GIOS"] == "fail"
    assert rep.verdict == "fail"
    rows = _rows([("ARXIV", 70, 30), ("GIOS", 50, 50)])
    status = {c.name: c.status for c in build_report(Path("/r"), Thresholds(), records=rows).checks}
    assert status["valid_rate:ARXIV"] == "pass" and status["valid_rate:GIOS"] == "pass"


def test_missing_canary_or_probe_makes_the_report_incomplete():
    rep = build_report(Path("/r"), Thresholds(), records=_rows([("ARXIV", 90, 10)]))
    assert rep.verdict == "incomplete"


def test_harness_label_share_counts_model_errors_only():
    rows = [("l0", rec("ARXIV", valid=True, labels=["ImportError:os"])) for _ in range(5)]
    rows += [("l0", rec("ARXIV", valid=True, labels=["ValueError"] * 9, api=["Timeout"] * 50)) for _ in range(5)]
    rep = build_report(Path("/r"), Thresholds(min_runs_per_task=1), records=rows)
    check = next(c for c in rep.checks if c.name == "harness_label_share")
    assert check.value == round(5 / 50, 4) and check.status == "pass"
    assert rep.errors["api_failed_iterations"] == 250
    rows.append(("l0", rec("ARXIV", valid=True, labels=["NameError:getattr"])))
    rows.append(("l0", rec("ARXIV", valid=True, labels=["ImportError:math"])))
    check = next(c for c in build_report(Path("/r"), Thresholds(min_runs_per_task=1), records=rows).checks
                 if c.name == "harness_label_share")
    assert check.status == "fail"


def test_score_timeout_share_and_median_tokens():
    rows = [("l0", rec("ARXIV", valid=True, tokens=50_000)) for _ in range(30)]
    rows.append(("l0", rec("ARXIV", valid=False, sel_errors=["ScoreTimeout"], tokens=50_000)))
    rep = build_report(Path("/r"), Thresholds(), records=rows)
    status = {c.name: c.status for c in rep.checks}
    assert status["score_timeout_share"] == "fail"  # 1 of 31 > 2 %
    assert status["median_tokens"] == "fail"
    assert rep.score_timeouts == {"scored_models": 31, "ScoreTimeout": 1, "share": round(1 / 31, 4)}


def test_thresholds_from_file_and_flags(tmp_path):
    path = tmp_path / "t.json"
    path.write_text(json.dumps({"valid_rate_gap_free": 0.6, "gappy_tasks": ["GIOS"]}))
    thr = Thresholds.load(path, median_tokens_max=50_000, valid_rate_gappy=None)
    assert thr.valid_rate_gap_free == 0.6 and thr.gappy_tasks == ("GIOS",) and thr.median_tokens_max == 50_000
    assert "file" in thr.source and "median_tokens_max" in thr.source
    path.write_text(json.dumps({"bogus": 1}))
    try:
        Thresholds.load(path)
    except ValueError:
        pass
    else:
        raise AssertionError("unknown keys must be refused")


def test_watch_flags_a_task_that_drops_15_points():
    base = {"valid": valid_rates(_rows([("ARXIV", 80, 20), ("BFE", 80, 20)]))}
    recent = [("l0", rec("ARXIV", valid=i % 100 < 64)) for i in range(100)]
    recent += [("l0", rec("BFE", valid=i % 100 < 70)) for i in range(100)]
    alerts = watch(recent, base, Thresholds())
    assert [a["task"] for a in alerts] == ["ARXIV"]


def test_cli_on_a_run_root(tmp_path, capsys):
    for i in range(25):
        p = tmp_path / "runs" / "m9b-f1-l0-r1" / "l1" / "T_train" / "fw" / f"ARXIV-s{i}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(rec("ARXIV", valid=i < 20)))
    out = tmp_path / "g1.json"
    code = gate.main([str(tmp_path), "--out", str(out)])
    text = capsys.readouterr().out
    assert code == 2 and "G1 VERDICT: INCOMPLETE" in text and "ARXIV" in text
    doc = json.loads(out.read_text())
    assert doc["valid"]["by_task"]["ARXIV"]["rate"] == 0.8 and doc["valid"]["by_arm"]["l0"]["n"] == 25
    assert gate.main([str(tmp_path), "--watch", str(out)]) == 0


def test_probe_accepts_launch_gate_and_sandbox_checks_lines():
    rows = _rows([("ARXIV", 90, 10)])
    canary = {"results": [{"canary": "c", "task": "X", "op": "check", "ok": True}]}

    def status(text):
        rep = build_report(Path("/r"), Thresholds(), canary=canary, probe_text=text, records=rows)
        return next(c for c in rep.checks if c.name == "sandbox_probe").status

    assert status("CHECK firewall ok\nLAUNCH_GATE=PASS\n") == "pass"
    assert status("CHECK firewall missing\nLAUNCH_GATE=FAIL\n") == "fail"
    assert status("LAUNCH_GATE=PASS\nRESULT sandbox_checks=FAIL\n") == "fail"
    assert status("LAUNCH_GATE=PASS\nRESULT sandbox_checks=PASS\n") == "pass"
    assert status("nothing here\n") == "fail"
