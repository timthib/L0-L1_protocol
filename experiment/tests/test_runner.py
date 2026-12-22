from __future__ import annotations

import json
import subprocess

import pytest

from experiment import runner
from m8 import hash_plan
from m8.tests.test_m8 import _mini_repo, _plan


@pytest.fixture()
def hashed(tmp_path):
    repo = _mini_repo(tmp_path)
    plan = _plan(repo, tmp_path)
    lock = tmp_path / "lock.json"
    digest = hash_plan.write_lock(plan, lock, repo)
    return repo, plan, lock, digest


def test_guard_refuses_without_lock(tmp_path):
    with pytest.raises(runner.GuardError, match="M8 hash"):
        runner.guard(tmp_path / "plan.md", tmp_path / "none.json", tmp_path, env={})


def test_guard_refuses_wrong_or_missing_env_hash(hashed):
    repo, plan, lock, digest = hashed
    with pytest.raises(runner.GuardError, match="TEST_PLAN_HASH"):
        runner.guard(plan, lock, repo, env={})
    with pytest.raises(runner.GuardError, match="TEST_PLAN_HASH"):
        runner.guard(plan, lock, repo, env={"TEST_PLAN_HASH": "0" * 64})


def test_guard_refuses_non_singapore_endpoint(hashed):
    repo, plan, lock, digest = hashed
    env = {"TEST_PLAN_HASH": digest, "DASHSCOPE_BASE_URL": "https://dashscope.aliyuncs.com/compatible-mode/v1"}
    with pytest.raises(runner.GuardError, match="Singapore"):
        runner.guard(plan, lock, repo, env=env)


def test_guard_reads_r_s_from_plan_and_plans_jobs(hashed):
    repo, plan, lock, digest = hashed
    params = runner.guard(plan, lock, repo, env={"TEST_PLAN_HASH": digest})
    assert params.s == 4
    jobs = runner.plan_jobs(params)
    # each run has its own seeds; the three arms of a run share them
    by_run = {}
    for j in jobs:
        by_run.setdefault((j.fold, j.run_index), set()).add(j.seeds)
    assert all(len(v) == 1 for v in by_run.values())
    all_seeds = [s for v in by_run.values() for s in next(iter(v))]
    assert len(all_seeds) == len(set(all_seeds))
    assert runner.run_seeds(2, 3, 4) == (2301, 2302, 2303, 2304)
    assert len(jobs) == 3 * 3 * params.r
    # independent run is paired with the same fold's L0 run, listed before it
    ids = [j.run_id for j in jobs]
    for j in jobs:
        if j.arm == "independent":
            assert j.paired_with in ids and ids.index(j.paired_with) < ids.index(j.run_id)
    # fold rotation: every group is T_test exactly once, never in train/eval of the same fold
    tests = [set(j.test_clusters_not_loaded) for j in jobs if j.arm == "l0" and j.run_index == 1]
    assert len({frozenset(t) for t in tests}) == 3
    for j in jobs:
        assert not set(j.t_train) & set(j.test_clusters_not_loaded)
        assert not set(j.t_eval) & set(j.test_clusters_not_loaded)


def test_guard_breaks_when_code_changes_after_hash(hashed):
    repo, plan, lock, digest = hashed
    f = repo / "harness" / "selection.py"
    f.write_text(f.read_text() + "\n# changed\n")
    with pytest.raises(runner.GuardError, match="harness"):
        runner.guard(plan, lock, repo, env={"TEST_PLAN_HASH": digest})


def test_full_launch_refuses_other_r_or_s(hashed):
    repo, plan, lock, digest = hashed
    params = runner.guard(plan, lock, repo, env={"TEST_PLAN_HASH": digest})
    assert params.s == 4
    with pytest.raises(runner.GuardError, match="R = 8, S = 3"):
        runner.check_fixed_params(params)
    runner.check_fixed_params(runner.PlanParams(r=8, s=3, test_plan_hash=digest))


def test_main_execute_refuses_without_hash(capsys, tmp_path):
    gate = tmp_path / "gate.log"
    gate.write_text("LAUNCH_GATE=PASS\n")
    assert runner.main(["--execute", "--launch-gate", str(gate), "--lock", "/nonexistent/lock.json"]) == 2
    assert "M8 hash" in capsys.readouterr().err


def test_dry_run_prints_plan_without_api(capsys):
    assert runner.main(["--dry-run"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["estimate"]["runs"] == 72 and out["settings"]["R"] == 8 and out["settings"]["S"] == 3
    assert runner.main(["--dry-run", "--tiny-plan"]) == 0
    tiny = json.loads(capsys.readouterr().out)
    assert tiny["estimate"]["runs"] == 3 and tiny["settings"]["I"] == 1


def test_handover_and_election_follow_protocol():
    fws = [
        {"id": "a", "j_sel_train": 0.10, "iteration": 1, "position": 1},
        {"id": "b", "j_sel_train": 0.30, "iteration": 2, "position": 1},
        {"id": "c", "j_sel_train": 0.30, "iteration": 1, "position": 2},  # tie -> earlier wins rank
        {"id": "d", "j_sel_train": 0.20, "iteration": 3, "position": 1},
        {"id": "e", "j_sel_train": 0.05, "iteration": 3, "position": 2},
    ]
    top, winner = runner.handover_and_elect(fws, {"c": 0.1, "b": 0.1 + 5e-7, "d": 0.05, "a": -1})
    assert top == ["c", "b", "d", "a"]
    assert winner == "c"  # b and c tie within 1e-6 on T_eval; equal cost; c is earlier


def test_launch_lock_pins_search_code(hashed, tmp_path):
    repo, plan, lock, digest = hashed
    # agents/ and smoke/ are in the M8 hash itself (F20), so they are already in the mini repo.
    for rel in ("arms", "experiment", "pilot", "data/sources"):
        (repo / rel).mkdir(parents=True, exist_ok=True)
        (repo / rel / "x.py").write_text("x = 1\n")
    for rel in ("setup/gateway/llm_gateway.py", "m12/gate.py"):
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text("y = 1\n")
    # Tree hashes cover git-tracked files only (C1), so track the new files.
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "code"], check=True, capture_output=True)
    params = runner.guard(plan, lock, repo, env={"TEST_PLAN_HASH": digest})
    path = tmp_path / "m9-runs" / "launch.lock.json"  # under the run root, not in experiment/
    first = runner.launch_lock(params, path, repo)
    assert runner.launch_lock(params, path, repo) == first  # restart: same code passes
    (repo / "arms" / "x.py").write_text("x = 2\n")
    with pytest.raises(runner.GuardError, match="arms"):
        runner.launch_lock(params, path, repo)


def test_summary_reports_the_valid_model_rate_per_task_and_arm(tmp_path):
    """F5: the runner summary carries the valid-model rate, by the gate's own definition."""
    from experiment.tests.fakes import FakeBackend
    from experiment.tests.test_search import launch, small_cfg
    from m12.gate import iter_records, valid_rates

    cfg = small_cfg(tmp_path / "root", s=1, outer_i=1, tasks_per_bank=1)
    _, summary = launch(cfg, FakeBackend())
    rates = summary["l1_valid_model"]
    assert rates["total"]["n"] == summary["l1_runs_on_disk"] > 0
    assert set(rates["by_arm"]) <= {"l0", "no_feedback", "independent"}
    assert rates == valid_rates(iter_records(cfg.root))
    for row in rates["by_task"].values():
        assert 0.0 <= row["rate"] <= 1.0


@pytest.mark.parametrize("rel", ["agents/l1.py", "smoke/agent_entry.py"])
def test_an_l1_code_change_after_the_m8_hash_breaks_the_guard(hashed, rel):
    """F20: the L1 loop and model loader are in TEST_PLAN_HASH, not only in the launch lock."""
    repo, plan, lock, digest = hashed
    runner.guard(plan, lock, repo, env={"TEST_PLAN_HASH": digest})
    with (repo / rel).open("a", encoding="utf-8") as handle:
        handle.write("\n# changed after the hash\n")
    with pytest.raises(runner.GuardError, match=rel.split("/")[0]):
        runner.guard(plan, lock, repo, env={"TEST_PLAN_HASH": digest})


def test_gate_only_runs_exactly_run_1_of_each_arm_in_fold_1(tmp_path):
    """Saving S1: G1 is the real launch stopped after run 1 of each arm in fold 1."""
    from experiment import config as C
    from experiment.runner import Launcher, code_info, fold_marker_path, gate_job_ids, plan_jobs
    from experiment.tests.fakes import FakeBackend

    full = C.full_config(root=tmp_path / "plan")
    ids = gate_job_ids(plan_jobs(full))
    assert ids == {full.run_id(1, arm, 1) for arm in ("l0", "no_feedback", "independent")}

    from experiment.tests.test_search import small_cfg

    cfg = small_cfg(tmp_path / "root", folds=(1, 2), r=2, s=1, outer_i=1, tasks_per_bank=1)
    only = gate_job_ids(plan_jobs(cfg))
    assert len(only) == 3
    first = FakeBackend()
    launcher = Launcher(cfg, first, code_info("t" * 64, None, None), sleep=lambda s: None, only=only)
    summary = launcher.run()
    started = {rid for event, rid in launcher.schedule_log if event == "started"}
    assert started == only
    assert summary["runs_done"] == 3 and summary["runs_not_done"] == {} and summary["gate_only"] == sorted(only)
    assert (cfg.root / "g1_summary.json").exists() and not (cfg.root / "m9_summary.json").exists()
    assert not fold_marker_path(cfg.root, 1).exists()  # fold 1 still has run 2 to go
    assert summary["l1_valid_model"]["total"]["n"] > 0

    # a plain launch on the same root resumes: the three gate runs are not redone
    second = FakeBackend()
    second.fw_counter = first.fw_counter
    relaunch = Launcher(cfg, second, code_info("t" * 64, None, None), sleep=lambda s: None)
    s2 = relaunch.run()
    assert s2["runs_done"] == 12, s2["runs_not_done"]
    assert not set(first.l1_calls) & set(second.l1_calls)
    assert fold_marker_path(cfg.root, 1).exists()


def test_gate_report_is_written_from_the_gate_runs(tmp_path):
    from experiment.runner import Launcher, code_info, gate_job_ids, plan_jobs, write_gate_report
    from experiment.tests.fakes import FakeBackend
    from experiment.tests.test_search import small_cfg

    cfg = small_cfg(tmp_path / "root", s=1, outer_i=1, tasks_per_bank=1)
    Launcher(cfg, FakeBackend(), code_info(None, None, None), sleep=lambda s: None,
             only=gate_job_ids(plan_jobs(cfg))).run()
    doc = write_gate_report(cfg.root)
    assert (cfg.root / "g1_report.json").exists()
    assert doc["verdict"] in {"pass", "fail", "incomplete"} and doc["l1_runs"] > 0


def test_gate_only_needs_execute(capsys):
    assert runner.main(["--gate-only"]) == 2
    assert "--gate-only goes with --execute" in capsys.readouterr().err


def test_full_launch_needs_a_fresh_passing_launch_gate_log(tmp_path):
    """F21: the sandbox and firewall gate (setup/launch_gate.sh) must have passed in the last 24 h."""
    import os
    import time

    with pytest.raises(runner.GuardError, match="--launch-gate is required"):
        runner.check_launch_gate(None)
    log = tmp_path / "gate.log"
    with pytest.raises(runner.GuardError, match="missing"):
        runner.check_launch_gate(log)
    log.write_text("CHECK firewall FAIL\nLAUNCH_GATE=FAIL\n")
    with pytest.raises(runner.GuardError, match="LAUNCH_GATE=PASS"):
        runner.check_launch_gate(log)
    log.write_text("CHECK firewall ok\nLAUNCH_GATE=PASS\n")
    assert len(runner.check_launch_gate(log)) == 64
    old = time.time() - 25 * 3600
    os.utime(log, (old, old))
    with pytest.raises(runner.GuardError, match="old"):
        runner.check_launch_gate(log)


def test_execute_refuses_without_the_launch_gate(capsys):
    assert runner.main(["--execute"]) == 2
    assert "--launch-gate is required" in capsys.readouterr().err
