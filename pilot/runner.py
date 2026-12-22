"""Fold 1 M7 pilot runner on T_train (ARXIV, ENERGINET, GIOS, TREASURY, ZENODO).

Runs 5 L0 runs and 5 paired independent-sampling runs under the M6 caps and hang guard,
as uid 999 (l0l1agent) through the loopback gateway on the container, 35 calls in parallel.
Scores on T_train only (D1_sel and D1_score), verifies temporary registries under
$ROOT/m7-runs/, discards the registries afterwards, and writes the pilot summary JSON.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from agents.costs import ResourceSpend
from agents.frameworks import directory_hash, history_text
from agents.l0 import final_report_text, write_iteration
from agents.l1 import _series_payload, _window_payload
from agents.llm import GatewayClient
from agents.modelproc import ARF_PYTHON
from agents.report import SCORE_LINE, feedback_report, hash_text
from harness.budget import LLM_PARALLELISM, LlmGate, RunBudget, user_scope_argv
from harness.checkpoints import checkpoint_iterations
from harness.referee import empty_run_checkpoint_scores
from harness.registry import Registry
from harness.scoring import FAILURE_S
from harness.selection import Candidate, best_so_far_score, elect, handover, j_sel, overfit_gap, selection_gap
from pilot.account import GpuMonitor, PilotScopeAccount
from pilot.bank import FOLD_1_TRAIN, TrainTask, load_fold1_train, manifest_file_sha256
from pilot.archive import ARCHIVE_DIR_NAME, archive_completed_runs, archive_m7_runs
from pilot.stats import compute_pilot_statistics
from smoke.account import agent_prefix

UTC = timezone.utc
REPO = Path(__file__).resolve().parents[1]
ROOT = Path("/share/timotheethibault-local/l0l1")
M7_RUNS_ROOT = ROOT / "m7-runs"
GATEWAY_URL = "http://127.0.0.1:8787/v1/chat/completions"

# M6 frozen per-L1-run caps and run budget at n = n_E = 4
LLM_TOKEN_CAP = 62_000
GPU_SECOND_CAP = 72.0
CPU_SECOND_CAP = 1306.0
HANG_GUARD_S = 380.218

B_RUN_TOKENS = 41_020_000
B_RUN_GPU_S = 47_520.0
B_RUN_CPU_S = 861_960.0
TOK_L1 = 30_904
E_GPU_MINUTES = 0.0

PARALLEL_GATE = 35
GPU_COUNT = 8
OUTER_I = 10
FRAMEWORKS_PER_ITER = 4
SEEDS: tuple[int, ...] = (101, 202, 303)
SEEDS_S = len(SEEDS)
N_E = 4
R_PILOT = 5
PLANNED_R = 8
FOLD = 1
L0_CALL_CAP = 500

HELD_OUT_RE = re.compile(r"\b(T_eval|T_test|D0|D1_sel|D1_score)\b")
DECIMAL_RE = re.compile(r"[-+]?(?:\d+\.\d+|\.\d+|\d+[eE][-+]?\d+)")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def parse_t1(folder: Path) -> int:
    """Read t_1 from config.yaml, clamped to the protocol range [6, 20]."""
    cfg = folder / "config.yaml"
    if cfg.exists():
        for line in cfg.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("t_1:"):
                raw = line.split(":", 1)[1].strip()
                try:
                    val = int(float(raw))
                    return max(6, min(20, val))
                except ValueError:
                    break
    return 6


def paired_budget_reached(spend: ResourceSpend, paired: ResourceSpend) -> bool:
    """Independent sampling stops when any positive paired resource target or B_run cap is reached."""
    if spend.tokens >= B_RUN_TOKENS or spend.gpu_seconds >= B_RUN_GPU_S or spend.cpu_core_seconds >= B_RUN_CPU_S:
        return True
    if paired.tokens > 0 and spend.tokens >= paired.tokens:
        return True
    if paired.cpu_core_seconds > 0.0 and spend.cpu_core_seconds >= paired.cpu_core_seconds:
        return True
    if paired.gpu_seconds > 0.0 and spend.gpu_seconds >= paired.gpu_seconds:
        return True
    return False


def can_start_iteration(spend: ResourceSpend, n: int = FRAMEWORKS_PER_ITER) -> bool:
    """Pre-iteration budget check against B_run."""
    est_tokens = n * len(FOLD_1_TRAIN) * SEEDS_S * TOK_L1
    if spend.tokens + est_tokens > B_RUN_TOKENS:
        return False
    if spend.gpu_seconds >= B_RUN_GPU_S or spend.cpu_core_seconds >= B_RUN_CPU_S:
        return False
    return True


# A framework's own identity lines. A hash like 3e4a... or a name like fw1e5 reads as a number to
# DECIMAL_RE, which dropped most framework_hash lines from the no-feedback report (F27).
IDENTITY_LINE_RE = re.compile(r"^(?:framework_hash: [0-9a-f]{64}|framework: [A-Za-z0-9_-]{1,64}(?:-\d+)?)$")


def _filter_report(text: str, *, drop_numbers: bool) -> str:
    kept = []
    for line in text.splitlines():
        if HELD_OUT_RE.search(line):
            continue
        if drop_numbers and not IDENTITY_LINE_RE.match(line) and (DECIMAL_RE.search(line) or SCORE_LINE.search(line)):
            continue
        kept.append(line)
    return "\n".join(kept) + ("\n" if kept else "")


class TaskTemplates:
    """Pre-serialized D1_eval agent job slices and D1 score payloads per T_train task."""

    def __init__(self, held_tasks: dict[str, TrainTask]) -> None:
        self.agent_job_base: dict[str, dict] = {}
        self.score_job_base: dict[str, dict] = {}
        for name, task in held_tasks.items():
            end = task.eval_last + 1
            eval_win = task.windows["D1_eval"]
            if eval_win.origins[0].index <= task.train_end:
                raise RuntimeError(f"{name}: eval origin is inside the training prefix")
            self.agent_job_base[name] = {
                "task_spec": task.spec,
                "train_n": task.train_end + 1,
                "eval_n": end,
                "horizon": task.horizon,
                "series_values": [
                    None if value is None else float(value)
                    for value in task.series.values[:end]
                ],
                "series_timestamps": [
                    stamp.isoformat() for stamp in task.series.timestamps[:end]
                ],
                "eval_window": {
                    "name": "D1_eval",
                    "fit_end": eval_win.fit_end,
                    "origins": [
                        {"index": origin.index, "scored": origin.scored}
                        for origin in eval_win.origins
                    ],
                },
            }
            self.score_job_base[name] = {
                "op": "score",
                "series": _series_payload(task.series),
                "eval_window": _window_payload(task.windows["D1_eval"]),
                "sel_window": _window_payload(task.windows["D1_sel"]),
                "score_window": _window_payload(task.windows["D1_score"]),
                "horizon": task.horizon,
                "train_end": task.train_end,
                "task": {"m": task.m, "frequency": task.frequency},
            }


class ScoreCache:
    """Thread-safe cache of (task, code_sha256) -> score dict."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict[tuple[str, str], dict] = {}
        self._inflight: dict[tuple[str, str], threading.Event] = {}

    def get_or_compute(self, key: tuple[str, str], fn) -> dict:
        with self._lock:
            if key in self._data:
                cached = dict(self._data[key])
                cached["cached"] = True
                return cached
            event = self._inflight.get(key)
            if event is None:
                event = threading.Event()
                self._inflight[key] = event
                owner = True
            else:
                owner = False

        if not owner:
            event.wait()
            with self._lock:
                cached = dict(self._data[key])
                cached["cached"] = True
                return cached

        try:
            result = fn()
            with self._lock:
                self._data[key] = dict(result)
            return result
        finally:
            with self._lock:
                self._inflight.pop(key, None)
                event.set()


class GateCoordinator:
    """Manages the 35-wide concurrency semaphore, LLM gate, and GPU/CPU slot assignment."""

    def __init__(self, parallel_gate: int, gpu_monitor: GpuMonitor) -> None:
        self.semaphore = threading.BoundedSemaphore(parallel_gate)
        self.llm_gate = LlmGate(LLM_PARALLELISM)
        self.gpu_monitor = gpu_monitor
        self._lock = threading.Lock()
        self._counter = 0
        self._cpus = sorted(os.sched_getaffinity(0))

    def next_slot(self) -> tuple[int, int, str]:
        with self._lock:
            self._counter += 1
            seq = self._counter
            gpu_idx = (seq - 1) % GPU_COUNT
            if len(self._cpus) >= 2:
                offset = ((seq - 1) * 2) % (len(self._cpus) - 1)
                pair = self._cpus[offset : offset + 2]
            else:
                pair = self._cpus
            cpu_list = ",".join(str(c) for c in pair)
            return seq, gpu_idx, cpu_list


def _run_l1_scope(
    *,
    gate: GateCoordinator,
    templates: TaskTemplates,
    unit_tag: str,
    run_id: str,
    task_name: str,
    framework_py: str,
    prompts: str,
    t_1: int,
    seed: int,
    work_dir: Path,
) -> dict:
    """Execute one L1 inner loop as uid 999 inside a systemd user scope under M6 caps."""
    seq, gpu_index, cpu_list = gate.next_slot()
    work_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(work_dir, 0o777)
    progress_path = work_dir / "progress.json"

    job = dict(templates.agent_job_base[task_name])
    job.update(
        {
            "framework_py": framework_py,
            "prompts": prompts,
            "seed": seed,
            "t_1": t_1,
            "token_cap": LLM_TOKEN_CAP,
            "run_id": run_id,
            "progress_path": str(progress_path),
        }
    )
    stdin_text = json.dumps(job)

    budget = RunBudget(LLM_TOKEN_CAP, GPU_SECOND_CAP, CPU_SECOND_CAP)
    inner = [
        "taskset",
        "-c",
        cpu_list,
        *agent_prefix(),
        "env",
        f"PYTHONPATH={REPO}",
        "PYTHONUNBUFFERED=1",
        f"CUDA_VISIBLE_DEVICES={gpu_index}",
        "OMP_NUM_THREADS=2",
        "MKL_NUM_THREADS=2",
        "OPENBLAS_NUM_THREADS=2",
        ARF_PYTHON,
        "-m",
        "smoke.agent_entry",
    ]
    argv = user_scope_argv(inner)
    scope_at = argv.index("--scope")
    unique = f"m7-{unit_tag}-{seq}-{time.time_ns() % 100000}"[:64]
    argv = argv[: scope_at + 1] + ["--unit", unique] + argv[scope_at + 1 :]

    t0 = time.perf_counter()
    proc = subprocess.Popen(
        argv,
        cwd=str(REPO),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    account = PilotScopeAccount(budget, proc.pid, gpu_index, unique, gate.gpu_monitor)
    account.start()
    timed_out = False
    try:
        stdout, _stderr = proc.communicate(stdin_text, timeout=HANG_GUARD_S)
    except subprocess.TimeoutExpired:
        timed_out = True
        account.kill_scope()
        try:
            proc.kill()
        except OSError:
            pass
        try:
            stdout, _stderr = proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            stdout = ""
    finally:
        account.finish()
    wall_s = time.perf_counter() - t0

    body: dict | None = None
    line = (stdout or "").strip().splitlines()[-1] if (stdout or "").strip() else ""
    if line:
        try:
            body = json.loads(line)
        except Exception:
            body = None
    if body is None and progress_path.exists():
        try:
            body = json.loads(progress_path.read_text(encoding="utf-8"))
        except Exception:
            body = None
    shutil.rmtree(work_dir, ignore_errors=True)

    if body is None:
        body = {
            "status": "fail",
            "code": "",
            "tokens": 0,
            "llm_calls": 0,
            "tool_calls": 0,
            "t_1": t_1,
            "iterations_completed": 0,
            "iterations": [],
            "returned": False,
            "run_called": False,
            "run_l1_called": False,
            "error": "hang_guard" if timed_out else (budget.stop_reason or "no_json"),
        }

    with account.lock:
        budget.charge_tokens(int(body.get("tokens") or 0))
    cpu_s = float(budget.cpu.core_seconds)
    gpu_s = float(budget.gpu_seconds)
    stop_reason = budget.stop_reason or ("hang_guard" if timed_out else body.get("stop"))

    return {
        "run_id": run_id,
        "task": task_name,
        "seed": seed,
        "t_1": t_1,
        "status": str(body.get("status") or "fail"),
        "code": str(body.get("code") or ""),
        "tokens": int(body.get("tokens") or 0),
        "llm_calls": int(body.get("llm_calls") or 0),
        "tool_calls": int(body.get("tool_calls") or 0),
        "iterations_completed": int(body.get("iterations_completed") or 0),
        "iterations": body.get("iterations") or [],
        "returned": bool(body.get("returned")),
        "run_called": bool(body.get("run_called", True)),
        "run_l1_called": bool(body.get("run_l1_called")),
        "cpu_core_seconds": round(cpu_s, 4),
        "gpu_seconds": round(gpu_s, 4),
        "wall_s": round(wall_s, 4),
        "stop": stop_reason,
        "error": body.get("error"),
        "sandbox_uid": 999 if account.seen_uid_999 else None,
    }


def _score_code_as_agent(
    *,
    gate: GateCoordinator,
    templates: TaskTemplates,
    score_cache: ScoreCache,
    task_name: str,
    code: str,
) -> dict:
    """Score one model code string on D1_eval, D1_sel, and D1_score as uid 999."""
    if not code or not code.strip():
        return {
            "s_score": FAILURE_S,
            "s_eval": FAILURE_S,
            "s_sel": FAILURE_S,
            "bit_identical": False,
            "error": "empty_code",
            "cpu_core_seconds": 0.0,
            "gpu_seconds": 0.0,
            "wall_s": 0.0,
            "cached": True,
        }

    code_hash = _sha256_text(code)
    cache_key = (task_name, code_hash)

    def _compute() -> dict:
        seq, gpu_index, cpu_list = gate.next_slot()
        job = dict(templates.score_job_base[task_name])
        job["code"] = code
        stdin_text = json.dumps(job)

        budget = RunBudget(LLM_TOKEN_CAP, GPU_SECOND_CAP, CPU_SECOND_CAP)
        inner = [
            "taskset",
            "-c",
            cpu_list,
            *agent_prefix(),
            "env",
            f"PYTHONPATH={REPO}",
            "PYTHONUNBUFFERED=1",
            f"CUDA_VISIBLE_DEVICES={gpu_index}",
            "OMP_NUM_THREADS=2",
            "MKL_NUM_THREADS=2",
            "OPENBLAS_NUM_THREADS=2",
            ARF_PYTHON,
            "-m",
            "agents.modelproc",
        ]
        argv = user_scope_argv(inner)
        scope_at = argv.index("--scope")
        unique = f"m7-sc-{task_name[:2].lower()}-{seq}-{time.time_ns() % 100000}"[:64]
        argv = argv[: scope_at + 1] + ["--unit", unique] + argv[scope_at + 1 :]

        t0 = time.perf_counter()
        proc = subprocess.Popen(
            argv,
            cwd=str(REPO),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        account = PilotScopeAccount(budget, proc.pid, gpu_index, unique, gate.gpu_monitor)
        account.start()
        timed_out = False
        try:
            stdout, _stderr = proc.communicate(stdin_text, timeout=HANG_GUARD_S)
        except subprocess.TimeoutExpired:
            timed_out = True
            account.kill_scope()
            try:
                proc.kill()
            except OSError:
                pass
            try:
                stdout, _stderr = proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                stdout = ""
        finally:
            account.finish()
        wall_s = time.perf_counter() - t0
        cpu_s = float(budget.cpu.core_seconds)
        gpu_s = float(budget.gpu_seconds)

        if timed_out or proc.returncode != 0:
            return {
                "s_score": FAILURE_S,
                "s_eval": FAILURE_S,
                "s_sel": FAILURE_S,
                "bit_identical": False,
                "error": "ScoreTimeout" if timed_out else f"Exit_{proc.returncode}",
                "cpu_core_seconds": round(cpu_s, 4),
                "gpu_seconds": round(gpu_s, 4),
                "wall_s": round(wall_s, 4),
                "cached": False,
            }
        line = (stdout or "").strip().splitlines()[-1] if (stdout or "").strip() else ""
        try:
            body = json.loads(line)
        except Exception:
            return {
                "s_score": FAILURE_S,
                "s_eval": FAILURE_S,
                "s_sel": FAILURE_S,
                "bit_identical": False,
                "error": "BadJSON",
                "cpu_core_seconds": round(cpu_s, 4),
                "gpu_seconds": round(gpu_s, 4),
                "wall_s": round(wall_s, 4),
                "cached": False,
            }
        return {
            "s_score": float(body.get("s_score", FAILURE_S)),
            "s_eval": float(body.get("s_eval", FAILURE_S)),
            "s_sel": float(body.get("s_sel", FAILURE_S)),
            "bit_identical": bool(body.get("bit_identical", False)),
            "error": str(body.get("error") or ""),
            "cpu_core_seconds": round(cpu_s, 4),
            "gpu_seconds": round(gpu_s, 4),
            "wall_s": round(wall_s, 4),
            "cached": False,
        }

    return score_cache.get_or_compute(cache_key, _compute)


def score_l1_checkpoints(
    *,
    l1_res: dict,
    gate: GateCoordinator,
    templates: TaskTemplates,
    score_cache: ScoreCache,
) -> dict:
    """Score the L1 run's saved model once and evaluate checkpoints."""
    task_name = str(l1_res["task"])
    completed = int(l1_res.get("iterations_completed") or 0)
    iterations = l1_res.get("iterations") or []

    if completed <= 0 or not iterations:
        cp_scores = empty_run_checkpoint_scores(0)
        return {
            "checkpoints": cp_scores,
            "checkpoint_indices": [],
            "checkpoint_mean": float(statistics.fmean(cp_scores)),
            "s_eval": FAILURE_S,
            "s_sel": FAILURE_S,
            "s_score": FAILURE_S,
            "bit_identical": False,
            "eval_cpu_s": 0.0,
            "eval_gpu_s": 0.0,
            "eval_wall_s": 0.0,
            "errors": [str(l1_res["error"])] if l1_res.get("error") else [],
        }

    errors: list[str] = []
    first_pass_iter: int | None = None
    for idx, item in enumerate(iterations[:completed], start=1):
        if item.get("check") == "pass" and first_pass_iter is None:
            first_pass_iter = idx
        cerr = item.get("check_error")
        if item.get("check") != "pass" and cerr and cerr not in ("", "no_submit"):
            errors.append(f"check:{cerr}")

    final_code = str(l1_res.get("code") or "")
    if final_code.strip():
        sc = _score_code_as_agent(
            gate=gate,
            templates=templates,
            score_cache=score_cache,
            task_name=task_name,
            code=final_code,
        )
        eval_cpu_s = float(sc["cpu_core_seconds"])
        eval_gpu_s = float(sc["gpu_seconds"])
        eval_wall_s = float(sc["wall_s"])
        if sc.get("error"):
            errors.append(f"score:{sc['error']}")
        s_eval = float(sc["s_eval"])
        s_sel = float(sc["s_sel"])
        s_score = float(sc["s_score"])
        bit_id = bool(sc["bit_identical"])
    else:
        eval_cpu_s = 0.0
        eval_gpu_s = 0.0
        eval_wall_s = 0.0
        s_eval = FAILURE_S
        s_sel = FAILURE_S
        s_score = FAILURE_S
        bit_id = False

    cp_indices = checkpoint_iterations(completed)
    cp_scores: list[float] = []
    for tc in cp_indices:
        if first_pass_iter is not None and tc >= first_pass_iter and s_score != FAILURE_S:
            cp_scores.append(s_score)
        else:
            cp_scores.append(FAILURE_S)

    if not cp_scores:
        cp_scores = [FAILURE_S]

    return {
        "checkpoints": cp_scores,
        "checkpoint_indices": cp_indices,
        "checkpoint_mean": float(statistics.fmean(cp_scores)),
        "s_eval": s_eval,
        "s_sel": s_sel,
        "s_score": cp_scores[-1],
        "bit_identical": bit_id,
        "eval_cpu_s": round(eval_cpu_s, 4),
        "eval_gpu_s": round(eval_gpu_s, 4),
        "eval_wall_s": round(eval_wall_s, 4),
        "errors": sorted(set(errors)),
    }


def _run_and_score_l1(
    *,
    gate: GateCoordinator,
    templates: TaskTemplates,
    score_cache: ScoreCache,
    unit_tag: str,
    run_id: str,
    task_name: str,
    framework_py: str,
    prompts: str,
    t_1: int,
    seed: int,
    work_dir: Path,
) -> tuple[dict, dict]:
    with gate.semaphore:
        l1_res = _run_l1_scope(
            gate=gate,
            templates=templates,
            unit_tag=unit_tag,
            run_id=run_id,
            task_name=task_name,
            framework_py=framework_py,
            prompts=prompts,
            t_1=t_1,
            seed=seed,
            work_dir=work_dir,
        )
        sc_res = score_l1_checkpoints(
            l1_res=l1_res,
            gate=gate,
            templates=templates,
            score_cache=score_cache,
        )
        return l1_res, sc_res


def _evaluate_batch(
    *,
    arm: str,
    run_id: str,
    run_index: int,
    outer_step: int,
    rows: list[dict],
    run_root: Path,
    registry: Registry,
    spend: ResourceSpend,
    gate: GateCoordinator,
    templates: TaskTemplates,
    score_cache: ScoreCache,
    executor: ThreadPoolExecutor,
) -> tuple[list[dict], list[dict]]:
    """Run all n * 5 * 3 L1 scopes and scoring jobs for one outer iteration."""
    combined_futures = {}
    fw_meta = {}
    for pos, row in enumerate(rows):
        folder = Path(row["path"])
        if directory_hash(folder) != row["framework_hash"]:
            raise RuntimeError(f"framework hash drifted for {folder}")
        fw_py = (folder / "framework.py").read_text(encoding="utf-8")
        prompts = (folder / "prompts.md").read_text(encoding="utf-8")
        t_1 = parse_t1(folder)
        fw_meta[pos] = (row, folder, fw_py, prompts, t_1)

        for task_name in FOLD_1_TRAIN:
            for seed in SEEDS:
                unit_tag = f"{arm[:2]}r{run_index}i{outer_step}p{pos}{task_name[:2].lower()}s{seed}"
                work_dir = run_root / "work" / f"i{outer_step}-p{pos}-{task_name}-s{seed}"
                fut = executor.submit(
                    _run_and_score_l1,
                    gate=gate,
                    templates=templates,
                    score_cache=score_cache,
                    unit_tag=unit_tag,
                    run_id=run_id,
                    task_name=task_name,
                    framework_py=fw_py,
                    prompts=prompts,
                    t_1=t_1,
                    seed=seed,
                    work_dir=work_dir,
                )
                combined_futures[(pos, task_name, seed)] = fut

    l1_results = {}
    score_results = {}
    for key, fut in combined_futures.items():
        l1_res, sc_res = fut.result()
        l1_results[key] = l1_res
        score_results[key] = sc_res

    fw_records: list[dict] = []
    l1_rows: list[dict] = []

    for pos, (row, folder, _fw_py, _prompts, t_1) in fw_meta.items():
        grouped_cp: dict[tuple[str, int], list[float]] = {}
        task_seed_checkpoints: dict[str, dict[str, list[float]]] = {t: {} for t in FOLD_1_TRAIN}
        gaps_over: list[float] = []
        gaps_sel: list[float] = []
        fw_tokens = 0
        fw_cpu_s = 0.0
        fw_gpu_s = 0.0
        fw_eval_cpu_s = 0.0
        fw_eval_gpu_s = 0.0
        fw_errors: dict[str, list[str]] = {}

        files_sha = {
            fname: hashlib.sha256((folder / fname).read_bytes()).hexdigest()
            for fname in ("framework.py", "prompts.md", "config.yaml")
        }

        for task_name in FOLD_1_TRAIN:
            t_errs: list[str] = []
            for seed in SEEDS:
                l1_res = l1_results[(pos, task_name, seed)]
                sc_res = score_results[(pos, task_name, seed)]

                grouped_cp[(task_name, seed)] = list(sc_res["checkpoints"])
                task_seed_checkpoints[task_name][str(seed)] = list(sc_res["checkpoints"])
                gaps_over.append(overfit_gap(sc_res["s_eval"], sc_res["s_score"]))
                gaps_sel.append(selection_gap(sc_res["s_sel"], sc_res["s_score"]))

                fw_tokens += int(l1_res["tokens"])
                fw_cpu_s += float(l1_res["cpu_core_seconds"])
                fw_gpu_s += float(l1_res["gpu_seconds"])
                fw_eval_cpu_s += float(sc_res["eval_cpu_s"])
                fw_eval_gpu_s += float(sc_res["eval_gpu_s"])
                for err in sc_res["errors"]:
                    if err not in t_errs:
                        t_errs.append(err)

                # Save framework and submitted model in run registry
                registry.save_model(
                    {
                        "run": run_id,
                        "step": outer_step,
                        "framework": row["name"],
                        "framework_hash": row["framework_hash"],
                        "task": task_name,
                        "bank": "T_train",
                        "seed": seed,
                        "checkpoint": 0,
                        "t_c": 0,
                        "model": "framework",
                        "iteration_built": 0,
                        "parent": "",
                    },
                    {
                        "directory_hash": row["framework_hash"],
                        "kind": "framework",
                        "files": files_sha,
                    },
                )
                code_str = str(l1_res.get("code") or "")
                model_payload = (
                    {"code": code_str, "kind": "fit_predict"}
                    if code_str
                    else {"kind": "failure"}
                )
                ident = registry.save_model(
                    {
                        "run": run_id,
                        "step": outer_step,
                        "framework": row["name"],
                        "framework_hash": row["framework_hash"],
                        "task": task_name,
                        "bank": "T_train",
                        "seed": seed,
                        "checkpoint": 1,
                        "t_c": max(1, int(l1_res["iterations_completed"])),
                        "model": "submitted",
                        "iteration_built": max(1, int(l1_res["iterations_completed"])),
                        "parent": row["framework_hash"],
                        "bit_identical": sc_res["bit_identical"],
                    },
                    model_payload,
                )

                l1_rows.append(
                    {
                        "arm": arm,
                        "run_index": run_index,
                        "step": outer_step,
                        "position": pos,
                        "framework": row["name"],
                        "framework_hash": row["framework_hash"],
                        "task": task_name,
                        "seed": seed,
                        "t_1": t_1,
                        "iterations_completed": l1_res["iterations_completed"],
                        "status": l1_res["status"],
                        "run_called": l1_res["run_called"],
                        "run_l1_called": l1_res["run_l1_called"],
                        "sandbox_uid": l1_res["sandbox_uid"],
                        "tokens": l1_res["tokens"],
                        "cpu_core_seconds": l1_res["cpu_core_seconds"],
                        "gpu_seconds": l1_res["gpu_seconds"],
                        "wall_s": l1_res["wall_s"],
                        "eval_cpu_s": sc_res["eval_cpu_s"],
                        "eval_gpu_s": sc_res["eval_gpu_s"],
                        "eval_wall_s": sc_res["eval_wall_s"],
                        "checkpoints": sc_res["checkpoints"],
                        "checkpoint_mean": sc_res["checkpoint_mean"],
                        "s_eval": sc_res["s_eval"],
                        "s_sel": sc_res["s_sel"],
                        "s_score": sc_res["s_score"],
                        "bit_identical": sc_res["bit_identical"],
                        "errors": sc_res["errors"],
                        "content_hash": ident.content_hash,
                    }
                )
            if t_errs:
                fw_errors[task_name] = t_errs

        spend.tokens += fw_tokens
        spend.cpu_core_seconds += fw_cpu_s
        spend.gpu_seconds += fw_gpu_s

        fw_j_sel = float(j_sel(grouped_cp))
        fw_overfit = float(sum(gaps_over) / len(gaps_over))
        fw_sel_gap = float(sum(gaps_sel) / len(gaps_sel))
        cp_count = len(next(iter(grouped_cp.values())))

        fw_records.append(
            {
                "name": row["name"],
                "path": row["path"],
                "framework_hash": row["framework_hash"],
                "iteration": outer_step,
                "position": pos,
                "t_1": t_1,
                "j_sel": fw_j_sel,
                "overfit_gap": fw_overfit,
                "selection_gap": fw_sel_gap,
                "checkpoint_count": cp_count,
                "task_seed_checkpoints": task_seed_checkpoints,
                "tokens": fw_tokens,
                "cpu_core_seconds": round(fw_cpu_s, 4),
                "gpu_seconds": round(fw_gpu_s, 4),
                "eval_cpu_s": round(fw_eval_cpu_s, 4),
                "eval_gpu_s": round(fw_eval_gpu_s, 4),
                "errors": fw_errors,
            }
        )

    return fw_records, l1_rows


def _verify_and_discard_registry(
    run_root: Path,
    registry: Registry,
    l1_rows: list[dict],
    run_id: str,
    *,
    keep_run_tree: bool = False,
) -> dict:
    verified = 0
    for row in l1_rows:
        m_ident = registry.get(
            run=run_id,
            step=row["step"],
            framework=row["framework"],
            task=row["task"],
            seed=row["seed"],
            checkpoint=1,
            model="submitted",
        )
        f_ident = registry.get(
            run=run_id,
            step=row["step"],
            framework=row["framework"],
            task=row["task"],
            seed=row["seed"],
            checkpoint=0,
            model="framework",
        )
        if not (registry.verify(m_ident) and m_ident.content_hash == row["content_hash"] and registry.verify(f_ident)):
            raise RuntimeError(f"Registry verification failed for {run_id} {row['framework']} {row['task']}")
        verified += 2

    if keep_run_tree:
        shutil.rmtree(run_root / "registry", ignore_errors=True)
        shutil.rmtree(run_root / "work", ignore_errors=True)
        return {"entries_verified": verified, "discarded": False}
    shutil.rmtree(run_root, ignore_errors=True)
    _discard_run_scratch(run_root)
    return {
        "entries_verified": verified,
        "discarded": not (run_root / "registry").exists(),
        "frameworks_kept": (run_root / "frameworks").is_dir(),
    }


def _discard_run_scratch(run_root: Path) -> None:
    """Discard a finished run's registry and work dirs, never its framework trees.

    The framework trees are archived after all runs finish (archive_completed_runs);
    removing the whole run_root here is what left the M7 archive empty (0 of 384).
    """
    shutil.rmtree(run_root / "registry", ignore_errors=True)
    shutil.rmtree(run_root / "work", ignore_errors=True)


def run_arm_outer_loop(
    *,
    arm: str,
    run_index: int,
    paired_l0_spend: ResourceSpend | None,
    held_tasks: dict[str, TrainTask],
    state_dir: Path,
    gate: GateCoordinator,
    templates: TaskTemplates,
    score_cache: ScoreCache,
    executor: ThreadPoolExecutor,
    preserve_run_trees: bool = False,
) -> dict:
    """Execute one complete L0 run or paired independent-sampling run on Fold 1 T_train."""
    state_file = state_dir / f"{arm}-r{run_index}.json"
    partial_file = state_dir / f"{arm}-r{run_index}-partial.json"
    run_id = f"m7-{arm}-r{run_index}"
    run_root = M7_RUNS_ROOT / f"{arm}-r{run_index}"
    framework_dir = run_root / "frameworks"

    if state_file.exists():
        saved = json.loads(state_file.read_text(encoding="utf-8"))
        if saved.get("completed"):
            has_fw = framework_dir.is_dir() and any(
                (p / "framework.py").exists() for p in framework_dir.iterdir() if p.is_dir()
            )
            if has_fw:
                print(f"[m7] Reusing completed state for {arm}-r{run_index}", flush=True)
                return saved
            print(
                f"[m7] Completed state for {arm}-r{run_index} has no framework trees; re-running",
                flush=True,
            )
    if partial_file.exists() and run_root.exists():
        partial = json.loads(partial_file.read_text(encoding="utf-8"))
        outer_step = int(partial.get("outer_step", 0))
        spend = ResourceSpend(**partial["spend"])
        frameworks = list(partial.get("frameworks", []))
        l1_rows = list(partial.get("l1_rows", []))
        l0_calls = list(partial.get("l0_calls", []))
        committed_fw_names = {str(fw["name"]) for fw in frameworks}
        if framework_dir.exists():
            for child in list(framework_dir.iterdir()):
                if child.name not in committed_fw_names:
                    shutil.rmtree(child, ignore_errors=True)
        reg_dir = run_root / "registry"
        if reg_dir.exists():
            for reg_file in list(reg_dir.glob("*.json")):
                try:
                    rdata = json.loads(reg_file.read_text(encoding="utf-8"))
                    if int(rdata.get("identity", {}).get("step", 0)) > outer_step:
                        reg_file.unlink(missing_ok=True)
                except Exception:
                    reg_file.unlink(missing_ok=True)
        shutil.rmtree(run_root / "work", ignore_errors=True)
        registry = Registry(reg_dir)
        client = GatewayClient(run_id, call_cap=L0_CALL_CAP, gate=gate.llm_gate)
        client.calls = int(partial.get("client_calls", 0))
        client.tokens = int(partial.get("client_tokens", 0))
        print(f"[m7] Resuming {run_id} from outer_step={outer_step}", flush=True)
    else:
        shutil.rmtree(run_root, ignore_errors=True)
        framework_dir.mkdir(parents=True, exist_ok=True)
        registry = Registry(run_root / "registry")
        client = GatewayClient(run_id, call_cap=L0_CALL_CAP, gate=gate.llm_gate)
        spend = ResourceSpend()
        frameworks = []
        l1_rows = []
        l0_calls = []
        outer_step = 0

    spec = {
        "task": "T_train (ARXIV, ENERGINET, GIOS, TREASURY, ZENODO)",
        "frequency": "daily (H=7, m=7), hourly (H=24, m=24), business-daily (H=5, m=5)",
        "H": "task-dependent (7, 24, or 5 via history.horizon / task_spec)",
        "m": "task-dependent (7, 24, or 5 via history.m / task_spec)",
        "calendar": [
            "time_index",
            "hour (hourly tasks only)",
            "dayofweek",
            "month",
            "sin_m_1",
            "cos_m_1",
            "sin_m_2",
            "cos_m_2",
            "sin_year_1",
            "cos_year_1",
            "sin_year_2",
            "cos_year_2",
        ],
    }
    t_start = time.perf_counter()

    is_independent = arm == "independent"
    if is_independent and paired_l0_spend is None:
        raise ValueError("independent sampling requires paired_l0_spend")

    while True:
        if is_independent:
            if outer_step > 0 and paired_budget_reached(spend, paired_l0_spend):  # type: ignore[arg-type]
                break
        else:
            if outer_step >= OUTER_I:
                break

        if not can_start_iteration(spend, FRAMEWORKS_PER_ITER):
            print(f"[m7] {run_id} stopping before step {outer_step + 1}: B_run check", flush=True)
            break

        outer_step += 1
        if is_independent:
            history = None
            report = None
            seed_base = 10_000 * run_index + 100 * outer_step
        else:
            history = history_text(frameworks) if frameworks else None
            report = (
                _filter_report(feedback_report(frameworks), drop_numbers=False)
                if frameworks
                else None
            )
            seed_base = 1_000 * run_index + 100 * outer_step

        t_l0 = time.perf_counter()
        rows, l0_tokens = write_iteration(
            client,
            spec,
            framework_dir,
            n=FRAMEWORKS_PER_ITER,
            seed=seed_base,
            history=history,
            report=report,
        )
        l0_wall = time.perf_counter() - t_l0
        spend.tokens += l0_tokens
        l0_calls.append(
            {
                "step": outer_step,
                "seed": seed_base,
                "tokens": l0_tokens,
                "wall_s": round(l0_wall, 4),
                "frameworks": [
                    {"name": r["name"], "framework_hash": r["framework_hash"]} for r in rows
                ],
            }
        )

        fw_recs, step_l1 = _evaluate_batch(
            arm=arm,
            run_id=run_id,
            run_index=run_index,
            outer_step=outer_step,
            rows=rows,
            run_root=run_root,
            registry=registry,
            spend=spend,
            gate=gate,
            templates=templates,
            score_cache=score_cache,
            executor=executor,
        )
        frameworks.extend(fw_recs)
        l1_rows.extend(step_l1)

        best_step = max(fw_recs, key=lambda r: r["j_sel"])
        state_dir.mkdir(parents=True, exist_ok=True)
        partial_file.write_text(
            json.dumps(
                {
                    "arm": arm,
                    "run_id": run_id,
                    "run_index": run_index,
                    "outer_step": outer_step,
                    "client_calls": client.calls,
                    "client_tokens": client.tokens,
                    "spend": spend.as_dict(),
                    "l0_calls": l0_calls,
                    "frameworks": frameworks,
                    "l1_rows": l1_rows,
                }
            ),
            encoding="utf-8",
        )
        print(
            f"[m7] {run_id} step {outer_step} done: "
            f"best_j_sel={best_step['j_sel']:.6f} "
            f"tokens={spend.tokens} cpu={spend.cpu_core_seconds:.1f}s gpu={spend.gpu_seconds:.1f}s",
            flush=True,
        )

    visible = _filter_report(
        feedback_report(frameworks) if frameworks else "bank: T_train\n",
        drop_numbers=is_independent,
    )
    prompt_report = (
        "T_train only. No earlier framework and no score.\n"
        if is_independent
        else visible
    )
    final_text, final_tokens = final_report_text(
        client, spec, prompt_report, seed=90_000 + run_index * 100 + client.calls
    )
    spend.tokens += final_tokens
    final_text = _filter_report(final_text, drop_numbers=is_independent)
    final_hash = hash_text(final_text)

    candidates = [
        Candidate(
            id=fw["name"],
            score=fw["j_sel"],
            cost=0.0,
            iteration=fw["iteration"],
            position=fw["position"],
        )
        for fw in frameworks
    ]
    handed = handover(candidates, min(N_E, len(candidates)))
    elected = elect(handed).id

    reg_check = _verify_and_discard_registry(
        run_root, registry, l1_rows, run_id, keep_run_tree=preserve_run_trees
    )

    # Remove filesystem path before persisting state
    clean_fws = []
    for fw in frameworks:
        fcopy = dict(fw)
        fcopy.pop("path", None)
        clean_fws.append(fcopy)

    result = {
        "arm": arm,
        "run_id": run_id,
        "run_index": run_index,
        "completed": True,
        "outer_iterations_completed": outer_step,
        "wall_s": round(time.perf_counter() - t_start, 4),
        "spend": spend.as_dict(),
        "paired_l0_spend": paired_l0_spend.as_dict() if paired_l0_spend is not None else None,
        "cost_matched": spend.matched_against(paired_l0_spend) if paired_l0_spend is not None else None,
        "elected": elected,
        "handed_over": [c.id for c in handed],
        "final_report_sha256": final_hash,
        "registry": reg_check,
        "l0_calls": l0_calls,
        "frameworks": clean_fws,
        "l1_runs": l1_rows,
    }
    state_dir.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
    partial_file.unlink(missing_ok=True)
    return result


def _run_pair(
    *,
    run_index: int,
    held_tasks: dict[str, TrainTask],
    state_dir: Path,
    gate: GateCoordinator,
    templates: TaskTemplates,
    score_cache: ScoreCache,
    executor: ThreadPoolExecutor,
    preserve_run_trees: bool = False,
) -> tuple[dict, dict]:
    l0_res = run_arm_outer_loop(
        arm="l0",
        run_index=run_index,
        paired_l0_spend=None,
        held_tasks=held_tasks,
        state_dir=state_dir,
        gate=gate,
        templates=templates,
        score_cache=score_cache,
        executor=executor,
        preserve_run_trees=preserve_run_trees,
    )
    paired_spend = ResourceSpend(**l0_res["spend"])
    ind_res = run_arm_outer_loop(
        arm="independent",
        run_index=run_index,
        paired_l0_spend=paired_spend,
        held_tasks=held_tasks,
        state_dir=state_dir,
        gate=gate,
        templates=templates,
        score_cache=score_cache,
        executor=executor,
        preserve_run_trees=preserve_run_trees,
    )
    return l0_res, ind_res


def run_pilot(
    output_json: Path,
    r_pilot: int = R_PILOT,
    *,
    preserve_runs: bool = False,
) -> dict:
    started_utc = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    t0 = time.perf_counter()

    M7_RUNS_ROOT.mkdir(parents=True, exist_ok=True)
    scratch = M7_RUNS_ROOT / "scratch"
    state_dir = M7_RUNS_ROOT / "state"
    scratch.mkdir(parents=True, exist_ok=True)
    state_dir.mkdir(parents=True, exist_ok=True)

    held_tasks, bank_public = load_fold1_train(scratch)
    shutil.rmtree(scratch, ignore_errors=True)
    if not all(row["origins_table_match"] for row in bank_public):
        raise RuntimeError("D1 window origin counts did not match data/spec/windows.json")
    if not all(row["agent_hash_match"] for row in bank_public):
        raise RuntimeError("Agent-visible D1 parquet hashes did not match manifest.json")

    templates = TaskTemplates(held_tasks)
    score_cache = ScoreCache()
    gpu_monitor = GpuMonitor(interval_s=0.5)
    gpu_monitor.start()
    gate = GateCoordinator(PARALLEL_GATE, gpu_monitor)

    l0_runs: list[dict] = []
    ind_runs: list[dict] = []
    with ThreadPoolExecutor(max_workers=PARALLEL_GATE) as scope_executor:
        with ThreadPoolExecutor(max_workers=r_pilot) as pair_executor:
            pair_futures = {
                r: pair_executor.submit(
                    _run_pair,
                    run_index=r,
                    held_tasks=held_tasks,
                    state_dir=state_dir,
                    gate=gate,
                    templates=templates,
                    score_cache=score_cache,
                    executor=scope_executor,
                    preserve_run_trees=preserve_runs,
                )
                for r in range(1, r_pilot + 1)
            }
            for r in range(1, r_pilot + 1):
                l0_r, ind_r = pair_futures[r].result()
                l0_runs.append(l0_r)
                ind_runs.append(ind_r)

    gpu_monitor.stop()

    archive_completed_runs(M7_RUNS_ROOT, l0_runs, ind_runs)
    manifest_path = M7_RUNS_ROOT / ARCHIVE_DIR_NAME / "manifest.json"
    if manifest_path.exists():
        import json as _json

        manifest = _json.loads(manifest_path.read_text(encoding="utf-8"))
        if int(manifest.get("n_jobs") or 0) == 0:
            archive_m7_runs(M7_RUNS_ROOT)

    # Discard temporary state and registries under M7_RUNS_ROOT before writing final summary.
    keep_dirs = {ARCHIVE_DIR_NAME, "seed-scratch", "seed-work"}
    if preserve_runs:
        for r in range(1, r_pilot + 1):
            keep_dirs.update({f"l0-r{r}", f"independent-r{r}"})
        keep_dirs.add("state")
    if not preserve_runs:
        shutil.rmtree(state_dir, ignore_errors=True)
    for child in list(M7_RUNS_ROOT.iterdir()):
        if child.is_dir() and child.name not in keep_dirs:
            shutil.rmtree(child, ignore_errors=True)

    stats_summary = compute_pilot_statistics(
        l0_runs, ind_runs, planned_s=SEEDS_S
    )

    all_l1 = [item for r in (l0_runs + ind_runs) for item in r["l1_runs"]]
    errors_by_task: dict[str, dict[str, int]] = {t: {} for t in FOLD_1_TRAIN}
    status_counts: dict[str, int] = {}
    stop_counts: dict[str, int] = {}
    for item in all_l1:
        t = item["task"]
        for err in item.get("errors", []):
            errors_by_task[t][err] = errors_by_task[t].get(err, 0) + 1
        st = item.get("status") or "fail"
        status_counts[st] = status_counts.get(st, 0) + 1
        sp = item.get("stop") or "none"
        stop_counts[sp] = stop_counts.get(sp, 0) + 1

    compact_l0 = []
    for r in l0_runs:
        rcopy = dict(r)
        rcopy["n_l1_runs"] = len(r["l1_runs"])
        rcopy.pop("l1_runs", None)
        compact_l0.append(rcopy)

    compact_ind = []
    for r in ind_runs:
        rcopy = dict(r)
        rcopy["n_l1_runs"] = len(r["l1_runs"])
        rcopy.pop("l1_runs", None)
        compact_ind.append(rcopy)

    summary = {
        "milestone": "M7",
        "fold": FOLD,
        "started_utc": started_utc,
        "finished_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "wall_seconds": round(time.perf_counter() - t0, 3),
        "manifest_sha256": manifest_file_sha256(),
        "d0_loaded": False,
        "t_eval_loaded": False,
        "t_test_loaded": False,
        "registries_discarded": not any(M7_RUNS_ROOT.glob("*/registry/*")),
        "config": {
            "r_pilot": r_pilot,
            "planned_r": PLANNED_R,
            "s": SEEDS_S,
            "seeds": list(SEEDS),
            "outer_i": OUTER_I,
            "n": FRAMEWORKS_PER_ITER,
            "n_e": N_E,
            "parallel_gate": PARALLEL_GATE,
            "llm_token_cap": LLM_TOKEN_CAP,
            "gpu_second_cap": GPU_SECOND_CAP,
            "cpu_second_cap": CPU_SECOND_CAP,
            "hang_guard_s": HANG_GUARD_S,
            "b_run_tokens": B_RUN_TOKENS,
            "b_run_gpu_s": B_RUN_GPU_S,
            "b_run_cpu_s": B_RUN_CPU_S,
            "tok_l1": TOK_L1,
        },
        "bank": bank_public,
        "l1_totals": {
            "total_l1_runs": len(all_l1),
            "sandbox_uid_999_count": sum(1 for x in all_l1 if x.get("sandbox_uid") == 999),
            "run_called_count": sum(1 for x in all_l1 if x.get("run_called")),
            "run_l1_called_count": sum(1 for x in all_l1 if x.get("run_l1_called")),
            "total_l1_tokens": sum(int(x["tokens"]) for x in all_l1),
            "total_l1_cpu_s": round(sum(float(x["cpu_core_seconds"]) for x in all_l1), 3),
            "total_l1_gpu_s": round(sum(float(x["gpu_seconds"]) for x in all_l1), 3),
            "total_eval_cpu_s": round(sum(float(x["eval_cpu_s"]) for x in all_l1), 3),
            "total_eval_gpu_s": round(sum(float(x["eval_gpu_s"]) for x in all_l1), 3),
            "status_counts": status_counts,
            "stop_counts": stop_counts,
            "errors_by_task": errors_by_task,
        },
        "statistics": stats_summary,
        "l0_runs": compact_l0,
        "independent_runs": compact_ind,
    }

    output_json.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(summary, indent=2) + "\n"
    secret = ROOT / ".env"
    if secret.exists():
        for raw in secret.read_text(encoding="utf-8").splitlines():
            if raw.startswith("DASHSCOPE_API_KEY="):
                key = raw.split("=", 1)[1].strip().strip('"').strip("'")
                if key and key in text:
                    raise RuntimeError("DASHSCOPE_API_KEY leaked into pilot summary")
    output_json.write_text(text, encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the M7 Fold 1 pilot on T_train.")
    parser.add_argument(
        "--output",
        type=Path,
        default=M7_RUNS_ROOT / "pilot_summary.json",
        help="Path to write pilot summary JSON.",
    )
    parser.add_argument(
        "--r-pilot",
        type=int,
        default=R_PILOT,
        help="Number of paired L0 and independent runs (default: 5).",
    )
    parser.add_argument(
        "--preserve-runs",
        action="store_true",
        help="Keep run directories and state after archiving (for seed extension).",
    )
    args = parser.parse_args()
    run_pilot(args.output, r_pilot=args.r_pilot, preserve_runs=args.preserve_runs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
