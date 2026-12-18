"""The cutoff probe grades and summarises without any network call."""

from __future__ import annotations

import json

from m8 import cutoff_probe as cp


def test_questions_are_well_formed_and_dated():
    spec = json.loads(cp.QUESTIONS.read_text(encoding="utf-8"))
    ids = [q["id"] for q in spec["questions"]]
    assert len(ids) == len(set(ids)) == 18
    for q in spec["questions"]:
        assert q["accept"] and q["key"] and q["event_date"]
        if q["kind"] == "probe":
            assert "2025-06-01" <= q["event_date"] <= "2025-09-30"
        if q["kind"] == "control":
            assert q["event_date"] < "2025-05-01"


def test_grading_and_summary():
    assert cp.grade("It was Iga Świątek, 6-0 6-0.", ["swiatek"]) == "correct"
    assert cp.grade("Unknown.", ["gauff"]) == "unknown"
    assert cp.grade("Aryna Sabalenka", ["gauff"]) == "incorrect"
    rows = [{"kind": "probe", "event_date": f"2025-0{6 + i % 3}-01", "grade": "correct" if i < 3 else "unknown",
             "note": ""} for i in range(11)]
    rows.append({"kind": "probe", "event_date": "2025-09-28", "grade": "correct", "note": "binary; a guess"})
    s = cp.summarise(rows)
    assert s["nonbinary_probe_n"] == 11 and s["nonbinary_probe_correct"] == 3
    assert s["cutoff_contradicted"] is True and s["latest_correct_event"] == "2025-08-01"


def test_no_key_sends_nothing(monkeypatch, tmp_path):
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    assert cp.main(["--out", str(tmp_path)]) == 2
    assert not list(tmp_path.iterdir())
