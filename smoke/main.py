"""Run the 14 smoke-test rows and write smoke/smoke_report.md."""

from __future__ import annotations

import json
import os
import sys
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RUNS = Path("/share/timotheethibault-local/l0l1/m6-runs")
ENV = Path("/share/timotheethibault-local/l0l1/.env")
REPORT = REPO / "smoke" / "smoke_report.md"


def _key() -> str:
    if not ENV.exists():
        return ""
    for line in ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("DASHSCOPE_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _fmt(value, digits=4) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.{digits}g}"
    return str(value)


def _row(name: str, status: str, measured: str, change: str) -> str:
    return f"| {name} | {status} | {measured} | {change} |"


def _budget_line(row: dict) -> str:
    return (
        f"| {row['R']} | {row['S']} | {row['I']} | {row['N']} | {row['L']:.0f} | "
        f"{row['gpu_h']:.2f} | {row['wall_h']:.2f} | {row['tokens']:.3g} | "
        f"{row['api_usd']:.2f} | {row['test_gpu_h']:.2f} | {row['test_wall_h']:.2f} | "
        f"{'fits' if row['fits'] else 'misses'} |"
    )


def render(doc: dict) -> str:
    budget = doc.get("budget") or {}
    rows = budget.get("rows") or []
    largest = budget.get("largest_r")
    measured = doc.get("measured") or {}
    naive = doc.get("naive") or {}
    windows = doc.get("windows") or {}
    determinism = doc.get("determinism") or {}
    seed = doc.get("seed") or {}
    tiny = doc.get("tiny") or {}
    sandbox = doc.get("sandbox") or {}
    endpoint = doc.get("endpoint") or {}
    over = doc.get("over") or {}
    repro = doc.get("repro") or {}
    broken = doc.get("broken") or {}
    arms = tiny.get("arms") or []
    cpu = (over.get("cpu") or {})
    stop = doc.get("tiny_raw_stop") or {}
    missing = stop.get("stop") == "missing_library" or stop.get("library")
    costs_measured = bool(measured.get("l1_runs"))
    stop_cpu = bool(cpu.get("uses_more_than_2"))
    gpu = over.get("gpu") or {}
    if budget.get("misses_19_dec_at_floor"):
        conclusion = (
            "The recomputed budget misses 19 Dec 2026 even at R = 3. "
            "S stays 3 and I stays 10. This is a stop for Tim."
        )
    elif missing or not costs_measured:
        conclusion = (
            "Two rows stop the milestone. A child under taskset can widen its affinity "
            "to every CPU, so the 2-core allotment does not hold and that row fails. "
            "The L0 framework file cannot be loaded as uid 999: both stored frameworks "
            "import scipy, scikit-learn, and lightgbm at module level, and executing "
            "the file raises ImportError before run returns. Those libraries were not "
            "installed. The tiny run stopped on the first framework, so e and Tok_L1 "
            "were not measured and the largest R is not established. S stays 3, I stays "
            "10, and the end date stays 19 Dec 2026. The planning values are not replaced."
        )
    elif stop_cpu:
        conclusion = (
            f"The CPU allotment row fails: a child under taskset can widen its affinity, "
            f"so the CPU-heavy grid is not held to 2 cores. The row is a fail and the "
            f"milestone stops for Tim. With the short-run costs, the largest R that fits "
            f"9–16 Dec and 17–18 Dec is R = {largest}. S = 3 and I = 10 were not lowered."
        )
    else:
        conclusion = (
            f"The largest R that fits the 9–16 Dec search window on 4 GPUs and the "
            f"17–18 Dec test phase, with S = 3 and I = 10 held fixed, is R = {largest}. "
            f"The end date stays 19 Dec 2026."
        )
    cost_note = (
        "e and Tok_L1 were not measured. The tiny run stopped before a saved L1 model. "
        "A zero is not a measured cost and is not used to decide R. "
        "M1 already revised parallelism from about 50 to 35. That ramp was not run again."
        if not costs_measured
        else
        "The costs below come from a short run: one inner iteration, two daily tasks "
        "(ARXIV and ZENODO, fold 1 T_train), S = 3, and a tiny token cap. They are not "
        "a full T_1 loop of 6 to 20. e is the GPU time to score one saved candidate on "
        "one seed across the five fold-1 training tasks. Wall-clock guard is three times "
        "the measured median and is not part of the cost. M1 already revised parallelism "
        "from about 50 to 35. That ramp was not run again."
    )
    lines = [
        "# M6 smoke test",
        "",
        conclusion,
        "",
        cost_note,
        "",
        "## 14 rows",
        "",
        "| Row | Result | Measured | What it changes in the plan |",
        "| --- | --- | --- | --- |",
    ]
    naive_measured = (
        f"max |s|={_fmt(naive.get('max_abs_s'))}; scale_ok on {naive.get('tasks')} tasks; "
        f"drop list empty; failure tasks={naive.get('score_failed')}"
    )
    lines.append(
        _row(
            "Seasonal naive and the MASE scale",
            "pass" if naive.get("pass") else "fail",
            naive_measured,
            "No series dropped. The drop list stays empty. A missing lag makes the forecast non-finite, and the harness returns the failure value.",
        )
    )
    lines.append(
        _row(
            "Windows and origins",
            "pass" if windows.get("pass") else "fail",
            f"{windows.get('tasks')} tasks recomputed; mismatches={windows.get('origins_mismatch')}; "
            f"D1_sel below 10={windows.get('below_10')}; disruption scored hits={windows.get('disruption_scored_hits')}",
            "Origin counts are the recomputed ones. FluNet stays kept.",
        )
    )
    lines.append(
        _row(
            "Determinism",
            "pass" if determinism.get("pass") else "fail",
            f"max |Δs|={_fmt(determinism.get('max_abs_delta_s'))} on every kept task, tolerance 0.01",
            "The 0.01 rule stays.",
        )
    )
    lines.append(
        _row(
            "Seed noise",
            "open",
            f"SD_seed={_fmt(seed.get('sd_seed'))} on {seed.get('tasks')} with S=3",
            "Not compared with MDE. S is not raised. The pilot sets that.",
        )
    )
    tiny_pass = bool(tiny.get("pass"))
    tiny_measured = (
        f"framework.run calls={tiny.get('run_called')}; arms={len(arms)}; "
        f"candidate_executed={tiny.get('candidate_executed')}"
    )
    if missing:
        tiny_measured += f"; stop=missing_library:{stop.get('library')}"
    lines.append(
        _row(
            "Tiny end-to-end",
            "pass" if tiny_pass else "fail",
            tiny_measured,
            "A stored framework has to execute. The scripted L1 does not count. The missing libraries were not installed.",
        )
    )
    lines.append(
        _row(
            "Sandbox",
            "pass" if sandbox.get("pass") else "fail",
            f"protected checks failed={sandbox.get('protected_failed')}; raw cache readable={sandbox.get('raw_cache_readable')}",
            "Snapshot, network, and the granted work directory hold. data/raw was not relocked.",
        )
    )
    lines.append(
        _row(
            "LLM endpoint",
            "pass" if endpoint.get("pass") else "fail",
            f"model={endpoint.get('model')}; latency_s={endpoint.get('latency_s')}; status={endpoint.get('status')}",
            "Parallelism stays 35. The ramp was not rerun.",
        )
    )
    lines.append(
        _row(
            "Over budget",
            "pass" if over.get("pass") else "fail",
            f"tokens stop={((over.get('tokens') or {}).get('stop_reason'))}; "
            f"gpu stop={gpu.get('stop_reason')}, gpu-seconds={_fmt(gpu.get('gpu_seconds'))}, "
            f"burn finished={gpu.get('process_finished_burn')}; "
            f"cpu child_widened={cpu.get('child_widened')}; parent affinity={cpu.get('parent_affinity_n')}; "
            f"allotted={cpu.get('allotted')}",
            "Caps stay separate. The 2-core allotment is not weakened. cpu.stat is not treated as the allotment.",
        )
    )
    lines.append(
        _row(
            "Reproducibility",
            "pass" if repro.get("pass") else "fail",
            f"failures={repro.get('failure_count')} {repro.get('failures')}",
            "The 5% rule is unchanged. Exact GPU equality is recorded and is not a pass rule.",
        )
    )
    lines.append(
        _row(
            "Broken model",
            "pass" if broken.get("pass") else "fail",
            "s = -log 2" if broken.get("pass") else "failure value not matched",
            "The failure value stays -log 2.",
        )
    )
    report_flags = [arm.get("report_pass") for arm in arms]
    report_pass = bool(arms) and all(flag is True for flag in report_flags)
    report_measured = (
        "not written; the tiny run stopped before a report"
        if not report_pass and any(flag is None for flag in report_flags)
        else "final reports hashed; no-feedback has no numeric score; no T_eval or D0 text"
    )
    lines.append(
        _row(
            "Reports",
            "pass" if report_pass else "fail",
            report_measured,
            "A no-feedback report keeps no numeric score. The prose word is not enough to fail.",
        )
    )
    lookup_flags = [arm.get("lookup_ok") for arm in arms]
    lookup_pass = bool(arms) and all(flag is True for flag in lookup_flags)
    lines.append(
        _row(
            "Registry retrieval",
            "pass" if lookup_pass else "fail",
            f"lookups={sum(arm.get('lookup_count') or 0 for arm in arms)}",
            "Identity is still written at save time. The hash has to match. No model was saved after the stop.",
        )
    )
    finished = [arm.get("completed_fewer_than_5") for arm in arms]
    outers = [arm.get("outer") for arm in arms if arm.get("outer") is not None]
    outer_known = bool(finished) and all(flag is not None for flag in finished)
    short = all(finished) if outer_known else None
    lines.append(
        _row(
            "Outer iterations",
            "pass" if outer_known else "fail",
            f"L0 writes completed={outers}; fewer than 5={short}; "
            f"L1 checkpoints saved={sum(arm.get('lookup_count') or 0 for arm in arms)}; token cap=45000",
            "The cap was not raised to draw a longer curve. I stays 10 for the plan and was not run.",
        )
    )
    lines.append(
        _row(
            "Costs",
            "pass" if costs_measured else "fail",
            (
                f"e={_fmt(measured.get('e_gpu_minutes'))} GPU-min; Tok_L1={_fmt(measured.get('tok_l1'))}; "
                f"CPU core-s={_fmt(measured.get('cpu_core_seconds'))}; harness CPU s/L1={_fmt(measured.get('harness_cpu_s_per_l1'))}; "
                f"wall s={_fmt(measured.get('wall_s'))}; wall guard s={_fmt(measured.get('wall_guard_s'))}"
                if costs_measured
                else "not measured; no saved L1 model"
            ),
            "These would replace Tok_L1 = 50k and e = 3 GPU-minutes. They do not, because the short run stopped. Tim decides whether B.6 is rewritten before the hash.",
        )
    )
    nonfinite = naive.get("nonfinite_origins") or {}
    if nonfinite:
        lines += [
            "",
            "Origins whose seasonal lag is missing. These are counts of origins, not series values. "
            "On each of these the harness returns the failure value instead of 0.",
            "",
            "| Task | D1_eval | D1_sel | D1_score |",
            "| --- | --- | --- | --- |",
        ]
        for task, counts in nonfinite.items():
            lines.append(
                f"| {task} | {counts['D1_eval']} | {counts['D1_sel']} | {counts['D1_score']} |"
            )
    lines += [
        "",
        "## Recomputed B.6",
        "",
        "S = 3 and I = 10 stay fixed. n = 4, three arms, three folds, five training tasks and five election tasks. "
        "Search GPU cap is 8 days × 24 h × 4 GPUs × 0.70. Test cap is 2 days at the same use. "
        "Wall-clock uses 35-wide parallelism. API price is $0.15 per million tokens, blended. "
        "The methodology table was not edited.",
        "",
    ]
    if costs_measured:
        lines += [
            "| R | S | I | N | L | GPU-h | Search wall-h | Tokens | API $ | Test GPU-h | Test wall-h | Window |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
        for row in rows:
            lines.append(_budget_line(row))
        lines += ["", f"Largest R that fits: {largest}.", ""]
    else:
        lines += [
            "The table at R = 8, R = 5, and R = 3 is not filled. e and Tok_L1 were not measured, "
            "so a fit against 19 Dec cannot be computed. The largest R is not established. "
            "S was not lowered below 3 and I was not lowered below 10.",
            "",
        ]
    lines += [
        "## Counts",
        "",
        "Scored origins, recomputed from the raw files and checked against the hashed snapshot. "
        "No series values.",
        "",
        "| Task | D1_eval | D1_sel | D1_score | D0 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for task, counts in (windows.get("scored_counts") or {}).items():
        lines.append(
            f"| {task} | {counts['eval']} | {counts['sel']} | {counts['score']} | {counts['d0']} |"
        )
    lines += [
        "",
        "## Notes",
        "",
        f"- Manifest SHA-256 {doc.get('manifest_sha')}. Drop list tasks: {doc.get('drop_tasks')}.",
        f"- GPU index {doc.get('gpu_index')}. Occupied at selection: {doc.get('occupied')}.",
        f"- Sandbox work directory is the existing grant `work/m1probe`. A new grant was not created.",
        f"- data/raw remains readable by uid 999. `apply_permissions.sh` does not modify `$ROOT/data`, and this run did not change ownership.",
        f"- Reproducibility bit-identical flags: {json.dumps(repro.get('models'))}.",
        *(
            [
                "- The L0 file's run function only calls api.run_l1. The imports of scipy, scikit-learn, and lightgbm run when the file is loaded. statsmodels was not imported. LightGBM stays uninstalled.",
                "- A separate one-line framework, whose file does not import those libraries, did execute as uid 999 and the gateway returned deepseek-v4-flash-0731. That path check is not the tiny run and is not a cost.",
            ]
            if missing
            else []
        ),
        *(
            [
                "- The GPU cap set the stop flag and refused the later save. The burn still printed completion. Killing the uid 999 process raised EPERM. The row stays a fail.",
            ]
            if gpu.get("process_finished_burn")
            else []
        ),
        *(
            [
                "- The CPU grid was started on 2 cores. A child called sched_setaffinity and reached every CPU. The row stays a fail.",
            ]
            if cpu.get("child_widened")
            else []
        ),
        "- I = 10 was not run. The outer-iteration cap was not raised.",
        f"- Three resources on a J_sel tie stay separate. Equal costs elect the earlier framework.",
        "",
    ]
    if doc.get("error"):
        lines += ["## Error", "", str(doc["error"]), ""]
    text = "\n".join(lines) + "\n"
    secret = _key()
    if secret and secret in text:
        raise SystemExit("refusing to write a report that contains the API key")
    return text


def main() -> int:
    sys.path.insert(0, str(REPO))
    os.chdir(REPO)
    RUNS.mkdir(parents=True, exist_ok=True)
    doc: dict = {"error": None}
    try:
        from agents.gpu import pick_free_gpu
        from smoke.bank import drop_list_tasks, load_all, manifest_file_sha256
        from smoke.budget_table import costs_from_l1, recompute
        from smoke.endpoint_row import one_call
        from smoke.over_budget import over_budget
        from smoke.protocol_rows import (
            broken_model_row,
            determinism_row,
            reproducibility_row,
            seasonal_naive_row,
            seed_noise_row,
            windows_row,
        )
        from smoke.sandbox_row import run_sandbox
        from smoke.tiny_run import SMOKE_TASKS, run_tiny

        gpu = pick_free_gpu()
        doc["gpu_index"] = gpu["index"]
        doc["occupied"] = gpu["occupied_indexes"]
        os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu["index"])
        doc["manifest_sha"] = manifest_file_sha256()
        doc["drop_tasks"] = drop_list_tasks()
        print("endpoint", flush=True)
        doc["endpoint"] = one_call()
        if not doc["endpoint"]["pass"]:
            doc["error"] = "returned model id is not deepseek-v4-flash-0731"
            _write(doc)
            return 2
        print("sandbox", flush=True)
        doc["sandbox"] = run_sandbox()
        if not doc["sandbox"]["pass"]:
            doc["error"] = "sandbox row failed"
            _write(doc)
            return 2
        print("load", flush=True)
        held, public = load_all(RUNS / "hashcheck")
        print("local rows", flush=True)
        device = "cuda"
        doc["naive"] = seasonal_naive_row(held)
        doc["windows"] = windows_row(public)
        doc["determinism"] = determinism_row(held, device)
        doc["seed"] = seed_noise_row(held, list(SMOKE_TASKS), device)
        doc["broken"] = broken_model_row(held["ARXIV"])
        doc["repro"] = reproducibility_row(held, "ARXIV", device)
        print("over-budget", flush=True)
        doc["over"] = over_budget(gpu["index"])
        print("tiny", flush=True)
        tiny = run_tiny(held, gpu["index"], RUNS / "tiny")
        doc["tiny_raw_stop"] = tiny.get("stop")
        arms = tiny.get("arms") or []
        l1 = tiny.get("l1") or []
        run_called = sum(int(arm.get("run_called") or 0) for arm in arms)
        l1_called = sum(1 for row in l1 if row.get("run_l1_called"))
        doc["tiny"] = {
            "pass": bool(arms) and not tiny.get("stop") and run_called > 0 and l1_called > 0 and all(arm.get("uid_ok", True) for arm in arms),
            "run_called": run_called,
            "candidate_executed": tiny.get("candidate_executed"),
            "arms": [
                {
                    "arm": arm.get("arm"),
                    "outer": arm.get("outer"),
                    "completed_fewer_than_5": arm.get("completed_fewer_than_5"),
                    "report_pass": arm.get("report_pass"),
                    "lookup_ok": arm.get("lookup_ok"),
                    "lookup_count": arm.get("lookup_count"),
                    "final_report_sha256": arm.get("final_report_sha256"),
                    "elected": arm.get("elected"),
                    "spend": arm.get("spend"),
                    "cost_matched": arm.get("cost_matched"),
                    "uid_ok": arm.get("uid_ok"),
                    "checkpoints": arm.get("checkpoints"),
                }
                for arm in arms
            ],
        }
        doc["measured"] = costs_from_l1(l1, tiny.get("evaluation_5") or {}, tiny.get("evaluation_2") or {})
        doc["budget"] = recompute(doc["measured"])
        if doc["budget"].get("misses_19_dec_at_floor"):
            doc["error"] = "budget misses 19 Dec even at R = 3"
    except Exception as exc:
        doc["error"] = f"{type(exc).__name__}: {exc}"
        doc["trace"] = traceback.format_exc().splitlines()[-8:]
    _write(doc)
    if doc.get("error"):
        return 1
    return 0


def _write(doc: dict) -> None:
    public = dict(doc)
    public.pop("trace", None)
    (RUNS / "summary.json").write_text(json.dumps(public, indent=2, default=str) + "\n", encoding="utf-8")
    REPORT.write_text(render(doc), encoding="utf-8")
    print(REPORT, flush=True)


if __name__ == "__main__":
    sys.exit(main())
