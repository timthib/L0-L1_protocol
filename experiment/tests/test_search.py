"""M9 runner tests with a fake gateway and sandbox. No API call, no data file, no uid 999."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from agents.frameworks import directory_hash
from experiment import config as C
from experiment.bank import SealError, fold_banks, l0_spec, search_tasks
from experiment.runner import Launcher, code_info, estimate, plan_jobs
from experiment.search import (
    MissingArtifact,
    l1_infra_failure,
    paired_budget_reached,
    score_checkpoints,
    sha256_text,
)
from experiment.tests.fakes import Crash, FakeBackend
from agents.costs import ResourceSpend
from harness.registry import Registry
from harness.scoring import FAILURE_S

B_GROUP = ("BFE", "MUENCHEN_RAD", "STACKEX", "WATERINFO_VL", "XVPCA")
C_GROUP = ("FLUNET", "IRCEL", "LYFT", "RIVM", "TOR")


def small_cfg(root: Path, **kw) -> C.StudyConfig:
    base = dict(mode="tiny", root=root, r=1, s=2, outer_i=2, n=2, n_e=2, folds=(1,), tasks_per_bank=2,
                parallel_gate=3, score_parallel=3, max_concurrent_runs=3, infra_backoff_s=(0.0,))
    base.update(kw)
    return C.StudyConfig(**base)


def launch(cfg, backend):
    info = code_info("t" * 64, None, None)
    launcher = Launcher(cfg, backend, info, sleep=lambda s: None)
    return launcher, launcher.run()


def run_dir(cfg, arm, r=1, fold=1):
    return cfg.root / "runs" / cfg.run_id(fold, arm, r)


# --- planning ---------------------------------------------------------------------------------

def test_full_plan_is_72_runs_with_shared_seeds_and_sealed_test_groups():
    cfg = C.full_config()
    jobs = plan_jobs(cfg)
    assert len(jobs) == 72
    by_run = {}
    for j in jobs:
        by_run.setdefault((j.fold, j.run_index), set()).add(j.seeds)
        assert not set(j.t_train) & set(j.test_clusters_not_loaded)
        assert not set(j.t_eval) & set(j.test_clusters_not_loaded)
        assert len(j.t_train) == len(j.t_eval) == 5
    assert all(len(v) == 1 for v in by_run.values())
    assert C.run_seeds(2, 3, 3) == (2301, 2302, 2303)
    ids = [j.run_id for j in jobs]
    for j in jobs:
        if j.arm == "independent":
            assert j.paired_with in ids and ids.index(j.paired_with) < ids.index(j.run_id)
    assert {frozenset(j.test_clusters_not_loaded) for j in jobs} == {frozenset(g) for g in (C_GROUP, B_GROUP,
                                                                                           fold_banks(2)["T_test"])}


def test_search_refuses_t_test_and_l0_sees_t_train_only():
    with pytest.raises(SealError):
        search_tasks(1, "T_test")
    assert search_tasks(1, "T_eval") == tuple(sorted(B_GROUP))
    spec = l0_spec(search_tasks(1, "T_train"))
    # Fold 1: the exact text the M7 pilot gave L0.
    assert spec["task"] == "T_train (ARXIV, ENERGINET, GIOS, TREASURY, ZENODO)"
    assert spec["frequency"] == "daily (H=7, m=7), hourly (H=24, m=24), business-daily (H=5, m=5)"
    assert spec["H"] == "task-dependent (7, 24, or 5 via history.horizon / task_spec)"
    assert not any(name in json.dumps(spec) for name in B_GROUP + C_GROUP)


def test_load_bank_refuses_t_test(tmp_path):
    from experiment.bank import load_bank

    with pytest.raises(SealError):
        load_bank(1, "T_test", tmp_path / "s")


def test_full_config_is_fixed_and_pinned_llm_gate():
    with pytest.raises(C.ConfigError):
        C.full_config(r=6)
    with pytest.raises(C.ConfigError):
        C.full_config(s=4)
    info = C.check_pinned_llm()
    assert info["temperature"] == 0.7 and info["model_id"] == "deepseek-v4-flash-0731"
    assert C.b_run(4, 4, 3, 10) == {"l1_runs": 660, "tokens": 41_020_000, "gpu_seconds": 47_520.0,
                                     "cpu_core_seconds": 861_960.0}
    # methodology D-4: the launch runs I = 5, so B_run is 360 L1 runs
    assert C.I_FIXED == 5
    assert C.b_run(4, 4, 3, C.I_FIXED) == {"l1_runs": 360, "tokens": 22_420_000, "gpu_seconds": 25_920.0,
                                            "cpu_core_seconds": 470_160.0}


def test_pinned_llm_gate_refuses_late_cutoff(monkeypatch):
    monkeypatch.setitem(C.PINNED_LLM, "cutoff_month", "2025-07")
    with pytest.raises(C.ConfigError):
        C.check_pinned_llm()
    monkeypatch.setitem(C.PINNED_LLM, "cutoff_month", "2025-06")
    C.check_pinned_llm()  # data through 30 June 2025 is still strictly before D0
    monkeypatch.setitem(C.PINNED_LLM, "cutoff_url", "")
    with pytest.raises(C.ConfigError):  # a missing source fails the gate
        C.check_pinned_llm()


def test_estimate_matches_b6():
    est = estimate(C.full_config())
    row = est["estimates"]["protocol (B.6)"]
    assert row["l1_runs"] == 25_920  # I = 5 (methodology D-4); 47,520 at I = 10
    assert row["wall_h_b6_basis_595s"] == 122.4
    assert 300 < row["usd_at_observed_0.38_per_M"] < 315
    tiny = estimate(C.tiny_config())
    assert tiny["runs"] == 3 and tiny["estimates"]["protocol (B.6)"]["l1_runs"] <= 30


# --- step 4 ------------------------------------------------------------------------------------

def _l1(iters):
    return {"iterations_completed": len(iters), "iterations": iters}


def test_best_so_far_selects_on_sel_and_scores_selected_only():
    sel = {"a": 0.1, "b": 0.5, "c": 0.2, "d": 0.9}
    full_called = []

    def score_sel(code):
        return {"s_sel": sel[code.strip()], "error": ""}

    def score_full(code):
        full_called.append(code.strip())
        return {"s_score": {"a": -0.1, "b": 0.3, "c": 9.0, "d": 0.4}[code.strip()], "s_eval": 0.0,
                "s_sel": sel[code.strip()], "bit_identical": True, "error": ""}

    iters = [
        {"iteration": 1, "check": "pass", "code": "a"},
        {"iteration": 2, "check": "fail", "check_error": "invalid_output", "code": ""},
        {"iteration": 3, "check": "pass", "code": "b"},
        {"iteration": 4, "check": "pass", "code": "c"},  # worse on D1_sel: never selected
        {"iteration": 5, "check": "fail", "check_error": "no_code", "code": ""},
        {"iteration": 6, "check": "pass", "code": "d"},
    ]
    out = score_checkpoints(_l1(iters), score_sel, score_full)
    assert out["checkpoint_indices"] == [1, 2, 4, 5, 6]
    assert out["selected_iterations"] == [1, 1, 3, 3, 6]
    assert out["checkpoints"] == [-0.1, -0.1, 0.3, 0.3, 0.4]
    assert sorted(full_called) == ["a", "b", "d"]  # c is scored on D1_sel only
    assert out["s_score"] == 0.4 and "check:invalid_output" in out["errors"]


def test_checkpoints_without_a_model_and_empty_runs_score_failure():
    out = score_checkpoints(_l1([{"iteration": 1, "check": "fail", "code": ""},
                                 {"iteration": 2, "check": "pass", "code": "x"}]),
                            lambda c: {"s_sel": 0.2, "error": ""},
                            lambda c: {"s_score": 0.1, "error": ""})
    assert out["checkpoints"] == [FAILURE_S, 0.1]
    empty = score_checkpoints({"iterations_completed": 0, "iterations": []}, None, None)
    assert empty["checkpoints"] == [FAILURE_S]
    with pytest.raises(MissingArtifact):
        score_checkpoints(_l1([{"iteration": 1, "check": "pass"}]), None, None)


def test_infra_failures_are_recognised():
    assert l1_infra_failure({"iterations": [{"iteration": 3, "check_error": "api:URLError"}]})
    assert l1_infra_failure({"iterations": [{"iteration": 3, "check_error": "x", "api_error": "URLError"}]})
    # F15: an exception class raised by the model code is the model's outcome, not an outage.
    for name in ("URLError", "OSError", "TimeoutError", "ConnectionError"):
        assert l1_infra_failure({"iterations": [{"iteration": 3, "check_error": name}]}) is None
    assert l1_infra_failure({"error": "no_json", "iterations_completed": 0})
    assert l1_infra_failure({"infra_error": "sandbox: sudo"})
    assert l1_infra_failure({"error": "hang_guard", "iterations": [], "iterations_completed": 0}) is None
    assert l1_infra_failure({"iterations": [{"check_error": "invalid_output"}]}) is None


def test_paired_budget_rule_matches_pilot():
    b = C.b_run(4, 4, 3, 10)
    paired = ResourceSpend(tokens=100, gpu_seconds=0.0, cpu_core_seconds=50.0)
    assert not paired_budget_reached(ResourceSpend(50, 0.0, 10.0), paired, b)
    assert paired_budget_reached(ResourceSpend(100, 0.0, 10.0), paired, b)
    assert paired_budget_reached(ResourceSpend(10, 0.0, 50.0), paired, b)


# --- end to end with fakes ----------------------------------------------------------------------

def test_three_arms_end_to_end(tmp_path):
    cfg = small_cfg(tmp_path / "root")
    backend = FakeBackend()
    launcher, summary = launch(cfg, backend)
    assert summary["runs_done"] == 3, summary["runs_not_done"]
    assert backend.peak <= cfg.parallel_gate  # L0 calls and L1 runs share the 35-wide (here 3) gate

    results = {arm: json.loads((run_dir(cfg, arm) / "result.json").read_text()) for arm in C.ARMS}
    for arm, res in results.items():
        assert res["elected"] in res["handed_over"]
        assert len(res["handed_over"]) == min(cfg.n_e, res["n_frameworks_evaluated"])
        # hand-over is the top n_E by J_sel(T_train) over all iterations
        done = json.loads((run_dir(cfg, arm) / "search_done.json").read_text())
        ranked = sorted(done["frameworks"], key=lambda f: (-f["j_sel"], f["iteration"], f["position"]))
        assert res["handed_over"] == [f["name"] for f in ranked[: cfg.n_e]]
        # elected is the best J_sel(T_eval) among the handed-over
        best = max(res["handed_over"], key=lambda n: res["j_sel_eval"][n])
        assert abs(res["j_sel_eval"][res["elected"]] - res["j_sel_eval"][best]) < 1e-6
        # everything the test phase needs is saved and verifies
        for name in res["handed_over"] + [res["elected"]]:
            obj_dir = cfg.root / res["saved_objects"][name]["path"]
            obj = json.loads((obj_dir / "object.json").read_text())
            assert sha256_text(json.dumps(obj, sort_keys=True, separators=(",", ":"))) == \
                res["saved_objects"][name]["object_sha256"]
            assert directory_hash(obj_dir / "framework") == obj["framework_hash"]
            assert obj["pinned_llm"]["cutoff_wording"] and obj["temperature"] == 0.7
            assert obj["budget"]["per_l1_run"]["llm_tokens"] == C.LLM_TOKEN_CAP
        txt = (run_dir(cfg, arm) / "final_report.txt").read_text()
        assert sha256_text(txt) == res["final_report_sha256"]
        assert "T_eval" not in txt
        # the registry is kept, and verifies in a fresh process-like load
        reg = Registry(run_dir(cfg, arm) / "registry")
        assert len(reg._records) > 0 and all(reg.verify(i) for i in reg._records.values())
        banks = {i.bank for i in reg._records.values()}
        assert banks == {"T_train", "T_eval"}

    # RQ4 points: L0 and no-feedback only; harness-side
    assert len(results["l0"]["rq4_points"]) == cfg.outer_i
    assert len(results["no_feedback"]["rq4_points"]) == cfg.outer_i
    assert results["independent"]["rq4_points"] == []
    # independent sampling matched the paired L0 run's spend
    assert results["independent"]["paired_l0_spend"] == results["l0"]["search_spend"]
    assert any(results["independent"]["cost_matched"].values())

    # what each arm's agent saw (B.1)
    msgs = backend.l0_messages
    l0_msgs = msgs[cfg.run_id(1, "l0", 1)]
    nf_msgs = msgs[cfg.run_id(1, "no_feedback", 1)]
    ind_msgs = msgs[cfg.run_id(1, "independent", 1)]
    assert any("J_sel:" in m for m in l0_msgs[1:])
    assert any("Frameworks you wrote earlier" in m for m in nf_msgs[1:])
    assert not any("J_sel" in m or "overfit_gap" in m or "selection_gap" in m for m in nf_msgs)
    assert not any("Frameworks you wrote earlier" in m or "Report, T_train" in m for m in ind_msgs)
    for m in l0_msgs + nf_msgs + ind_msgs:
        assert not any(name in m for name in B_GROUP + C_GROUP)  # no T_eval or T_test task name
        assert "T_eval" not in m and "D0" not in m


def test_rq4_points_follow_the_outer_checkpoint_rule(tmp_path):
    cfg = small_cfg(tmp_path / "root", outer_i=6, n=2, n_e=2, s=1, tasks_per_bank=1, arms=("l0",))
    launcher, summary = launch(cfg, FakeBackend())
    assert summary["runs_done"] == 1
    res = json.loads((run_dir(cfg, "l0") / "result.json").read_text())
    done = json.loads((run_dir(cfg, "l0") / "search_done.json").read_text())
    pts = res["rq4_points"]
    assert [p["outer_iteration"] for p in pts] == [1, 2, 4, 5, 6]
    it_of = {f["name"]: f["iteration"] for f in done["frameworks"]}
    for p in pts:
        assert all(it_of[n] <= p["outer_iteration"] for n in p["top_n_e"])
        assert p["elected"] in p["top_n_e"]
        assert abs(p["feedback_gap"] - (p["j_sel_train"] - p["j_sel_eval"])) < 1e-12
    assert pts[-1]["elected"] == res["elected"]
    # frameworks shared between points are evaluated on T_eval once
    election = json.loads((run_dir(cfg, "l0") / "election.json").read_text())
    assert len(election["evaluated_on_t_eval"]) == len(set(election["evaluated_on_t_eval"]))


def test_all_folds_all_arms(tmp_path):
    cfg = small_cfg(tmp_path / "root", folds=(1, 2, 3), r=2, outer_i=2, s=1, tasks_per_bank=1,
                    max_concurrent_runs=6)
    launcher, summary = launch(cfg, FakeBackend())
    assert summary["runs_done"] == 18, summary["runs_not_done"]
    for fold in (1, 2, 3):
        banks = fold_banks(fold)
        res = json.loads((run_dir(cfg, "l0", 1, fold) / "result.json").read_text())
        assert set(res["t_train"]) <= set(banks["T_train"]) and set(res["t_eval"]) <= set(banks["T_eval"])


def test_resume_after_crash_reruns_nothing_and_keeps_framework_trees(tmp_path):
    clean_cfg = small_cfg(tmp_path / "clean")
    _, clean = launch(clean_cfg, FakeBackend())
    assert clean["runs_done"] == 3

    cfg = small_cfg(tmp_path / "root")
    first = FakeBackend(crash_after=9)
    _, s1 = launch(cfg, first)
    assert s1["runs_done"] < 3
    trees_before = {p for p in (cfg.root / "runs").glob("*/frameworks/*") if p.is_dir()}
    second = FakeBackend()
    second.fw_counter = first.fw_counter  # the real L0 would not repeat names either
    _, s2 = launch(cfg, second)
    assert s2["runs_done"] == 3, s2["runs_not_done"]
    # no finished L1 run was executed again
    assert not set(first.l1_calls) & set(second.l1_calls)
    # no recorded L0 iteration was asked again
    for rid, msgs in second.l0_messages.items():
        recorded = len([m for m in first.l0_messages.get(rid, []) if "Write exactly" in m])
        assert len([m for m in msgs if "Write exactly" in m]) + recorded <= cfg.outer_i * 1 + 60
    for path in trees_before:
        assert path.is_dir() or (path.parent.parent / "orphans").is_dir()
    # results are complete and verified
    for arm in C.ARMS:
        res = json.loads((run_dir(cfg, arm) / "result.json").read_text())
        assert res["completed"] and res["registry_checked"]["framework_records"] > 0


def test_resume_reuses_recorded_l0_iteration(tmp_path):
    cfg = small_cfg(tmp_path / "root", arms=("l0",))
    first = FakeBackend(crash_after=2)  # dies during iteration 1's L1 runs, after L0 wrote it
    launch(cfg, first)
    second = FakeBackend()
    second.fw_counter = 1000
    _, s2 = launch(cfg, second)
    assert s2["runs_done"] == 1
    rid = cfg.run_id(1, "l0", 1)
    writes_first = [m for m in first.l0_messages[rid] if "Write exactly" in m]
    writes_second = [m for m in second.l0_messages[rid] if "Write exactly" in m]
    assert len(writes_first) == 1 and len(writes_second) == cfg.outer_i - 1
    it1 = json.loads((run_dir(cfg, "l0") / "iterations" / "it01.json").read_text())
    assert all(not f["name"].startswith("fw10") for f in it1["frameworks"])


def test_api_outage_is_retried_and_never_cached(tmp_path):
    cfg = small_cfg(tmp_path / "root", arms=("l0",), outer_i=1)
    tasks = search_tasks(1, "T_train", 2)
    seed = cfg.seeds(1, 1)[0]
    backend = FakeBackend(infra_failures={(tasks[0], seed): 2})
    _, summary = launch(cfg, backend)
    assert summary["runs_done"] == 1
    for path in (run_dir(cfg, "l0") / "l1").rglob("*.json"):
        doc = json.loads(path.read_text())
        assert all(not it.get("api_error") for it in doc["l1"]["iterations"])
    retried = [k for k, v in backend.l1_calls.items() if v > 1]
    assert retried and all(k[2] == tasks[0] and k[3] == seed for k in retried)


def test_persistent_outage_fails_the_run_then_resumes(tmp_path):
    cfg = small_cfg(tmp_path / "root", arms=("l0",), outer_i=1, infra_retries=1)
    tasks = search_tasks(1, "T_train", 2)
    seed = cfg.seeds(1, 1)[0]
    _, s1 = launch(cfg, FakeBackend(infra_failures={(tasks[0], seed): 99}))
    state = s1["runs_not_done"][cfg.run_id(1, "l0", 1)]
    assert state["state"] in ("failed_infra", "aborted")
    assert "URLError" in (cfg.root / "failures.jsonl").read_text() or state["state"] == "aborted"
    _, s2 = launch(cfg, FakeBackend())
    assert s2["runs_done"] == 1


def test_wrong_model_aborts(tmp_path):
    cfg = small_cfg(tmp_path / "root", arms=("l0",), outer_i=1)
    _, summary = launch(cfg, FakeBackend(wrong_model=True))
    assert summary["runs_done"] == 0
    assert any("pinned model" in r for r in summary["abort_reason"])


def test_missing_framework_tree_fails_loudly(tmp_path):
    cfg = small_cfg(tmp_path / "root", arms=("l0",), outer_i=1)
    launch(cfg, FakeBackend(crash_after=3))
    # someone deletes a recorded framework tree before the resume
    tree = next(p for p in (run_dir(cfg, "l0") / "frameworks").iterdir() if p.is_dir())
    import shutil

    shutil.rmtree(tree)
    _, summary = launch(cfg, FakeBackend())
    state = summary["runs_not_done"][cfg.run_id(1, "l0", 1)]
    assert state["state"] == "failed_missing_artifact"


def test_tampered_saved_object_is_detected_on_relaunch(tmp_path):
    cfg = small_cfg(tmp_path / "root", arms=("l0",), outer_i=1)
    launch(cfg, FakeBackend())
    res = json.loads((run_dir(cfg, "l0") / "result.json").read_text())
    obj_dir = cfg.root / res["saved_objects"][res["elected"]]["path"]
    (obj_dir / "framework" / "prompts.md").write_text("edited\n")
    _, summary = launch(cfg, FakeBackend())
    assert summary["runs_not_done"][cfg.run_id(1, "l0", 1)]["state"] == "failed_missing_artifact"


def test_full_launch_requires_environment_lock_in_saved_objects(tmp_path):
    cfg = replace(small_cfg(tmp_path / "root", arms=("l0",), outer_i=1), mode="full")
    _, summary = launch(cfg, FakeBackend())
    state = summary["runs_not_done"][cfg.run_id(1, "l0", 1)]
    assert state["state"] == "failed_missing_artifact" and "environment lock" in state["error"]


def test_l0_gateway_outage_is_waited_out(tmp_path):
    cfg = small_cfg(tmp_path / "root", arms=("l0",), outer_i=1)
    slept = []
    backend = FakeBackend(l0_failures=3)
    launcher = Launcher(cfg, backend, code_info(None, None, None), sleep=slept.append)
    summary = launcher.run()
    assert summary["runs_done"] == 1 and len(slept) == 3
    assert not (run_dir(cfg, "l0") / "orphans").exists()


def test_one_run_failing_does_not_stop_the_others(tmp_path):
    cfg = small_cfg(tmp_path / "root", arms=("l0", "no_feedback"), outer_i=1, infra_retries=0)
    backend = FakeBackend()
    # an outage that only one run's tasks/seeds hit is impossible to target by run here, so make
    # every L1 run of seed k=1 fail once with infra_retries=0: both runs fail, nothing aborts
    seed = cfg.seeds(1, 1)[0]
    for task in search_tasks(1, "T_train", 2):
        backend.infra_failures[(task, seed)] = 1
    _, s1 = launch(cfg, backend)
    assert all(v["state"] == "failed_infra" for v in s1["runs_not_done"].values())
    assert s1["abort_reason"] == []
    _, s2 = launch(cfg, FakeBackend())
    assert s2["runs_done"] == 2


def test_interrupt_saves_in_flight_work_and_resumes(tmp_path):
    cfg = small_cfg(tmp_path / "root", arms=("l0",), outer_i=2)
    holder = {}

    class Interrupting(FakeBackend):
        def run_l1(self, req):
            res = super().run_l1(req)
            if self.l1_total == 5:
                holder["launcher"].shared.raise_abort("interrupted")
            return res

    backend = Interrupting()
    launcher = Launcher(cfg, backend, code_info(None, None, None), sleep=lambda s: None)
    holder["launcher"] = launcher
    s1 = launcher.run()
    assert s1["runs_not_done"][cfg.run_id(1, "l0", 1)]["state"] == "aborted"
    saved = list((run_dir(cfg, "l0") / "l1").rglob("*.json"))
    assert len(saved) == backend.l1_total  # every L1 run that executed was saved; none was started after
    second = FakeBackend()
    second.fw_counter = 100
    _, s2 = launch(cfg, second)
    assert s2["runs_done"] == 1
    assert not set(backend.l1_calls) & set(second.l1_calls)
