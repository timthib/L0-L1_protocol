"""Replay tool: picks failed units read-only, refuses to write in the search root, resumes, summarizes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agents.frameworks import directory_hash
from m12 import replay_l1 as rp


def _tree(root: Path) -> None:
    for run in ("m9-f1-l0-r1", "m9-f1-independent-r2", "m9-f3-no_feedback-r1"):
        fw = root / "runs" / run / "frameworks" / "alpha"
        fw.mkdir(parents=True)
        (fw / "framework.py").write_text("def run(api, budget, seed):\n    return api.run_l1(budget, seed)\n")
        (fw / "prompts.md").write_text("Be careful.\n")
        (fw / "config.yaml").write_text("t_1: 6\n")
        h = directory_hash(fw)
        for task in ("GIOS", "ARXIV"):
            for seed, status in ((1, "fail"), (2, "pass")):
                p = root / "runs" / run / "l1" / "T_train" / f"{h[:16]}-alpha" / f"{task}-s{seed}.json"
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(json.dumps({"framework": "alpha", "framework_hash": h, "task": task, "seed": seed,
                                         "l1": {"status": status, "t_1": 6}}))


class FakeBackend:
    def __init__(self, v2, requests):
        self.v2 = v2
        self.requests = requests

    def run_l1(self, req):
        self.requests.append(req)
        ok = self.v2
        return {"status": "pass" if ok else "fail", "tokens": 10, "iterations": [
            {"iteration": 1, "check": "pass" if ok else "fail", "check_error": "" if ok else "ImportError"}]}


def test_picks_only_failed_units_stratified(tmp_path):
    _tree(tmp_path / "s")
    units = rp.failed_units(tmp_path / "s")
    assert len(units) == 6 and all(u["seed"] == 1 for u in units)
    chosen = rp.pick(units, 2, 3, seed=7)
    assert [u["group"] for u in chosen].count("gappy") == 2
    assert [u["group"] for u in chosen].count("clean") == 3
    assert {u["arm"] for u in chosen if u["group"] == "clean"} == {"l0", "independent", "no_feedback"}


def test_out_inside_search_root_is_refused(tmp_path):
    _tree(tmp_path / "s")
    with pytest.raises(SystemExit):
        rp.plan(tmp_path / "s", tmp_path / "s" / "replay", 1, 1, 7)


def test_execute_writes_only_under_out_and_resumes(tmp_path):
    _tree(tmp_path / "s")
    before = sorted(p for p in (tmp_path / "s").rglob("*"))
    out = tmp_path / "out"
    doc = rp.plan(tmp_path / "s", out, 2, 2, 7)
    requests = []
    backends = {"v1": FakeBackend(False, requests), "v2": FakeBackend(True, requests)}
    rp.execute(doc, out, backends, parallel=2)
    assert len(requests) == 8 and all(r["fold"] in (1, 3) for r in requests)
    assert sorted(p for p in (tmp_path / "s").rglob("*")) == before
    rp.execute(doc, out, backends, parallel=2)  # resume: nothing left to run
    assert len(requests) == 8
    rates = rp.summarize(out)["rates"]
    assert rates["v1 gappy"]["valid_rate"] == 0.0 and rates["v2 clean"]["valid_rate"] == 1.0


def test_parse_run_id():
    assert rp.parse_run_id("m9-f2-no_feedback-r8") == (2, "no_feedback")


def test_with_flags_copies_templates():
    class T:
        def __init__(self):
            self.agent_job_base = {"GIOS": {"horizon": 24}}
            self.score_job_base = {"GIOS": {}}

    orig = {1: {"T_train": T()}}
    v2 = rp.with_flags(orig, harness_v2=True)
    assert v2[1]["T_train"].agent_job_base["GIOS"] == {"horizon": 24, "harness_v2": True, "record_failed_code": True}
    assert orig[1]["T_train"].agent_job_base["GIOS"] == {"horizon": 24}
    assert v2[1]["T_train"].score_job_base is orig[1]["T_train"].score_job_base
