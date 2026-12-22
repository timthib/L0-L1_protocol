"""monitor.validity: valid-model rate per task and the G3 alert, on fake records."""

from __future__ import annotations

import json

from m12.tests.test_gate import rec
from monitor import validity


def _write(root, task, flags):
    for i, ok in enumerate(flags):
        p = root / "runs" / "m9b-f1-l0-r1" / "l1" / "T_train" / "fw" / f"{task}-s{i}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        doc = rec(task, valid=ok, stamp=f"2026-12-23T00:{i // 60:02d}:{i % 60:02d}Z")
        p.write_text(json.dumps(doc))


def test_rates_and_no_alert_without_a_baseline(tmp_path, capsys):
    _write(tmp_path, "ARXIV", [True] * 3 + [False])
    assert validity.main([str(tmp_path)]) == 0
    assert "ARXIV" in capsys.readouterr().out
    snap = validity.snapshot(tmp_path, None, validity.Thresholds())
    assert snap["valid_model"]["by_task"]["ARXIV"]["rate"] == 0.75
    assert "g3_alerts" not in snap


def test_g3_alert_when_a_task_drops_15_points(tmp_path):
    _write(tmp_path, "ARXIV", [True] * 50 + [i % 10 < 6 for i in range(100)])
    g1 = tmp_path / "g1.json"
    g1.write_text(json.dumps({"valid": {"by_task": {"ARXIV": {"rate": 0.8}}}}))
    assert validity.main([str(tmp_path), "--g1", str(g1)]) == 1
    g1.write_text(json.dumps({"valid": {"by_task": {"ARXIV": {"rate": 0.7}}}}))
    assert validity.main([str(tmp_path), "--g1", str(g1)]) == 0
