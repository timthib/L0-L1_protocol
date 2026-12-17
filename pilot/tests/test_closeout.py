from __future__ import annotations

from datetime import datetime

import pytest

from m8.feasibility import CST
from m8.tests.fixtures import INITIAL_S3, passing
from pilot import closeout

MILESTONES_STUB = "# M\n\n## M7 · Pilot\n\nold record\n\n---\n\n## M8 · Hash the test plan (9 Dec)\n\nbody\n"


def test_states():
    assert closeout.state_of(INITIAL_S3) == "in_progress"
    assert closeout.state_of(passing(s=4)) == "pass"
    fail6 = passing(s=6, sd_seed=0.5)
    fail6["statistics"]["gates"]["seed_gate_pass"] = False
    assert closeout.state_of(fail6) == "fail_s6"


def test_in_progress_writes_nothing(tmp_path):
    rep, ms = tmp_path / "r.md", tmp_path / "m.md"
    rep.write_text("report\n")
    ms.write_text(MILESTONES_STUB)
    with pytest.raises(closeout.CloseoutError):
        closeout.write(INITIAL_S3, search_start=None, today="5 Dec 2026", s_confirmed_by=None,
                       report=rep, milestones=ms)
    assert rep.read_text() == "report\n"


def test_pass_writes_once_and_is_idempotent(tmp_path):
    rep, ms = tmp_path / "r.md", tmp_path / "m.md"
    rep.write_text("report\n")
    ms.write_text(MILESTONES_STUB)
    doc = passing(s=4, sd_run=0.2)
    start = datetime(2026, 12, 5, 12, tzinfo=CST)
    for _ in range(2):
        closeout.write(doc, search_start=start, today="5 Dec 2026", s_confirmed_by=None,
                       report=rep, milestones=ms)
    r, m = rep.read_text(), ms.read_text()
    assert r.count(closeout.START) == 1 and m.count(closeout.START) == 1
    assert "awaiting Tim" not in r and "M7 closes when Tim confirms S" in r
    assert "SD_run/√6" in r and "run gate needs R ≥ 8" in m
    # the record sits before the M8 section
    assert m.index(closeout.START) < m.index("## M8 · Hash the test plan")
    closeout.write(doc, search_start=start, today="5 Dec 2026", s_confirmed_by="Tim, 5 Dec",
                   report=rep, milestones=ms)
    assert "M7 closed" in ms.read_text() and ms.read_text().count(closeout.START) == 1


def test_fail_at_s6_says_stop():
    fail6 = passing(s=6, sd_seed=0.5)
    fail6["statistics"]["gates"]["seed_gate_pass"] = False
    text = closeout.report_section(fail6, search_start=None)
    assert "Stop for Tim" in text
