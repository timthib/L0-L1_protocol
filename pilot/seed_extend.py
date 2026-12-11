"""Add one L1 seed at a time to a completed M7 pilot summary using the framework archive."""

from __future__ import annotations

import argparse
import json
import statistics
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from agents.costs import ResourceSpend
from harness.selection import j_sel, overfit_gap, selection_gap

from pilot.bank import FOLD_1_TRAIN, load_fold1_train, manifest_file_sha256
from pilot.account import GpuMonitor
from pilot.runner import (
    M7_RUNS_ROOT,
    PARALLEL_GATE,
    GateCoordinator,
    ScoreCache,
    TaskTemplates,
    _run_and_score_l1,
    parse_t1,
)
from pilot.stats import compute_pilot_statistics

UTC = timezone.utc


def _load_summary(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _save_summary(path: Path, summary: dict) -> None:
    path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


def _existing_seeds(summary: dict) -> list[int]:
    seeds: set[int] = set()
    for arm_key in ("l0_runs", "independent_runs"):
        for run in summary.get(arm_key, []):
            for fw in run.get("frameworks", []):
                for task_rows in fw.get("task_seed_checkpoints", {}).values():
                    for sk in task_rows:
                        seeds.add(int(sk))
    return sorted(seeds)


def _match_job(fw: dict, job: dict) -> bool:
    return (
        int(fw.get("iteration") or 0) == int(job["iteration"])
        and int(fw.get("position") or 0) == int(job["position"])
        and str(fw.get("framework_hash")) == str(job["framework_hash"])
    )


def _recompute_framework_scores(fw: dict, seeds: list[int]) -> None:
    grouped_cp: dict[tuple[str, int], list[float]] = {}
    gaps_over: list[float] = []
    gaps_sel: list[float] = []
    for task_name in FOLD_1_TRAIN:
        tsc = fw["task_seed_checkpoints"].get(task_name, {})
        for seed in seeds:
            key = str(seed)
            if key not in tsc:
                raise ValueError(f"missing seed {seed} on task {task_name} for {fw.get('name')}")
            grouped_cp[(task_name, seed)] = list(tsc[key])
    # gaps cannot be rebuilt without per-seed diagnostics in summary; leave prior values.
    fw["j_sel"] = float(j_sel(grouped_cp))
    if gaps_over:
        fw["overfit_gap"] = float(statistics.fmean(gaps_over))
        fw["selection_gap"] = float(statistics.fmean(gaps_sel))


def _find_framework(run: dict, job: dict) -> dict:
    for stored in run.get("frameworks", []):
        if _match_job(stored, job):
            return stored
    raise RuntimeError(f"framework not found in summary for job {job['name']}")


def _merge_seed_into_summary(
    summary: dict,
    arm_key: str,
    run_index: int,
    job: dict,
    task_name: str,
    seed: int,
    checkpoints: list[float],
) -> None:
    for run in summary[arm_key]:
        if int(run["run_index"]) != run_index:
            continue
        stored = _find_framework(run, job)
        tsc = stored.setdefault("task_seed_checkpoints", {})
        per_task = tsc.setdefault(task_name, {})
        per_task[str(seed)] = list(checkpoints)
        return
    raise RuntimeError(f"run {arm_key} r{run_index} not found in summary")


def extend_one_seed(
    *,
    summary_path: Path,
    archive_root: Path,
    seed: int,
    parallel: int = PARALLEL_GATE,
) -> dict:
    summary = _load_summary(summary_path)
    manifest_path = archive_root / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(
            f"missing {manifest_path}; run the pilot with --preserve-runs or restore archive/"
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    jobs = manifest.get("jobs") or []
    if not jobs:
        raise RuntimeError("archive manifest has no jobs")

    existing = _existing_seeds(summary)
    if seed in existing:
        raise ValueError(f"seed {seed} already present in summary {existing}")
    seeds_after = sorted(existing + [seed])

    scratch = M7_RUNS_ROOT / "seed-scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    held_tasks, _ = load_fold1_train(scratch)
    templates = TaskTemplates(held_tasks)
    score_cache = ScoreCache()

    # Map summary frameworks for quick lookup
    fw_by_run: dict[tuple[str, int], list[dict]] = {}
    for arm_key in ("l0_runs", "independent_runs"):
        arm = "l0" if arm_key == "l0_runs" else "independent"
        for run in summary[arm_key]:
            fw_by_run[(arm, int(run["run_index"]))] = run["frameworks"]

    pending: list[tuple[dict, str]] = []
    for job in jobs:
        arm = str(job["arm"])
        run_index = int(job["run_index"])
        fws = fw_by_run.get((arm, run_index), [])
        target = next((fw for fw in fws if _match_job(fw, job)), None)
        if target is None:
            continue
        folder = (M7_RUNS_ROOT / job["archive_path"]).resolve()
        if not folder.is_dir():
            folder = (archive_root / "frameworks" / job["framework_hash"]).resolve()
        if not folder.is_dir():
            raise FileNotFoundError(f"archived framework missing for {job['framework_hash']}")
        for task_name in FOLD_1_TRAIN:
            if str(seed) in target.get("task_seed_checkpoints", {}).get(task_name, {}):
                continue
            pending.append((job, task_name))

    if not pending:
        raise RuntimeError(f"no pending L1 jobs for new seed {seed}")

    spend = ResourceSpend()
    gpu_monitor = GpuMonitor(interval_s=0.5)
    gpu_monitor.start()
    gate = GateCoordinator(parallel, gpu_monitor)

    def _one(item: tuple[dict, str]) -> tuple[dict, str, list[float]]:
        job, task_name = item
        folder = (M7_RUNS_ROOT / job["archive_path"]).resolve()
        if not folder.is_dir():
            folder = (archive_root / "frameworks" / job["framework_hash"]).resolve()
        fw_py = (folder / "framework.py").read_text(encoding="utf-8")
        prompts = (folder / "prompts.md").read_text(encoding="utf-8")
        t_1 = parse_t1(folder)
        arm = str(job["arm"])
        run_index = int(job["run_index"])
        unit_tag = (
            f"se{seed}{arm[:2]}r{run_index}i{job['iteration']}p{job['position']}"
            f"{task_name[:2].lower()}"
        )
        work_dir = M7_RUNS_ROOT / "seed-work" / unit_tag
        l1_res, sc_res = _run_and_score_l1(
            gate=gate,
            templates=templates,
            score_cache=score_cache,
            unit_tag=unit_tag,
            run_id=str(job["run_id"]),
            task_name=task_name,
            framework_py=fw_py,
            prompts=prompts,
            t_1=t_1,
            seed=seed,
            work_dir=work_dir,
        )
        spend.tokens += int(l1_res.get("tokens") or 0)
        spend.cpu_core_seconds += float(l1_res.get("cpu_core_seconds") or 0)
        spend.gpu_seconds += float(l1_res.get("gpu_seconds") or 0)
        return job, task_name, list(sc_res["checkpoints"])

    with ThreadPoolExecutor(max_workers=parallel) as executor:
        futs = [executor.submit(_one, p) for p in pending]
        for fut in futs:
            job, task_name, cps = fut.result()
            arm_key = "l0_runs" if job["arm"] == "l0" else "independent_runs"
            _merge_seed_into_summary(
                summary,
                arm_key,
                int(job["run_index"]),
                job,
                task_name,
                seed,
                cps,
            )

    gpu_monitor.stop()

    for arm_key in ("l0_runs", "independent_runs"):
        for run in summary[arm_key]:
            for fw in run["frameworks"]:
                _recompute_framework_scores(fw, seeds_after)

    stats = compute_pilot_statistics(
        summary["l0_runs"],
        summary["independent_runs"],
        planned_s=len(seeds_after),
    )
    summary["statistics"] = stats
    summary.setdefault("config", {})["s"] = len(seeds_after)
    summary["config"]["seeds"] = seeds_after
    summary["seed_extend"] = summary.get("seed_extend") or []
    summary["seed_extend"].append(
        {
            "seed": seed,
            "finished_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "pending_jobs": len(pending),
            "spend": spend.as_dict(),
        }
    )
    summary["manifest_sha256"] = manifest_file_sha256()

    _save_summary(summary_path, summary)
    return {
        "seed": seed,
        "seeds": seeds_after,
        "pending_jobs": len(pending),
        "spend": spend.as_dict(),
        "gates": stats.get("gates"),
        "sd_seed": stats.get("sd_seed"),
        "sd_seed_over_sqrt_s": stats.get("sd_seed_over_sqrt_s"),
        "mde_half": stats.get("mde_half"),
        "seed_gate_pass": stats.get("gates", {}).get("seed_gate_pass"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Add one seed to the M7 pilot summary.")
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument(
        "--summary",
        type=Path,
        default=M7_RUNS_ROOT / "pilot_summary.json",
    )
    parser.add_argument(
        "--archive",
        type=Path,
        default=M7_RUNS_ROOT / "archive",
    )
    args = parser.parse_args()
    out = extend_one_seed(
        summary_path=args.summary,
        archive_root=args.archive,
        seed=args.seed,
    )
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())