"""The server backend: L1 runs and scoring as uid 999 in systemd user scopes, L0 through the
loopback gateway. Only usable on the nics container (needs sudo to l0l1agent, systemd --user,
the arf environment, the snapshot and the gateway). Tests use fakes instead.

Same machinery and caps as the M7 pilot (`pilot/runner.py`), with three changes:
- L1 jobs set `record_iteration_code`, so step 4 can select best so far per checkpoint;
- scoring is split: op "sel" (s on D1_sel) for every model, op "score" (harness checks,
  D1_score) for the model selected at a checkpoint; scoring runs outside the LLM slots;
- sandbox or launch failures are reported as `infra_error`, never cached as a model outcome.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from agents.llm import GatewayClient
from agents.modelproc import ARF_PYTHON
from harness.budget import LlmGate, RunBudget, user_scope_argv
from harness.scoring import FAILURE_S
from experiment.config import (CPU_SECOND_CAP, GPU_COUNT, GPU_SECOND_CAP, HANG_GUARD_S, HARNESS_V2,
                               LLM_TOKEN_CAP)
from experiment.search import InfraError

REPO = Path(__file__).resolve().parents[1]
INFRA_STDERR = ("Failed to start transient scope", "Failed to connect to bus", "uid drop",
                "UidDropFailed", "sudo:", "a password is required")


class ServerBackend:
    cpu_only: bool = True  # methodology D-6; set per instance in __init__
    def __init__(self, templates_by_fold: dict[int, dict[str, object]], gpus: tuple[int, ...] | None = None,
                 cpu_only: bool = True) -> None:
        """templates_by_fold[fold][bank] is a pilot.runner.TaskTemplates for that fold's bank.

        `gpus`: the physical GPU indices runs may use (default all GPU_COUNT). GPU-seconds are the
        device utilisation integrated on the assigned GPU (per-process accounting is not visible
        in this LXC, M1), so a GPU another tenant uses would bill their time to our runs: leave
        such GPUs out.

        `cpu_only` (methodology D-6, the default): no GPU is visible to any L1 run or scoring job
        (CUDA_VISIBLE_DEVICES is empty) and no GPU time is billed, so the hardware is the same for
        every arm and for the test phase. `gpus` is then ignored.
        """
        from pilot.account import GpuMonitor

        self.gpus = tuple(gpus) if gpus else tuple(range(GPU_COUNT))
        if not self.gpus or any(g < 0 or g >= GPU_COUNT for g in self.gpus):
            raise ValueError(f"--gpus must be indices in 0..{GPU_COUNT - 1}")
        self.cpu_only = bool(cpu_only)
        self.templates = templates_by_fold
        self.gpu_monitor = GpuMonitor(interval_s=0.5)
        self.gpu_monitor.start()
        self._lock = threading.Lock()
        self._counter = 0
        self._cpus = sorted(os.sched_getaffinity(0))

    def close(self) -> None:
        self.gpu_monitor.stop()

    def make_client(self, run_id: str, gate: LlmGate, call_cap: int) -> GatewayClient:
        return GatewayClient(run_id, call_cap=call_cap, gate=gate)

    def _slot(self) -> tuple[int, int, str]:
        with self._lock:
            self._counter += 1
            seq = self._counter
        gpu = -1 if self.cpu_only else self.gpus[(seq - 1) % len(self.gpus)]
        if len(self._cpus) >= 2:
            offset = ((seq - 1) * 2) % (len(self._cpus) - 1)
            pair = self._cpus[offset: offset + 2]
        else:
            pair = self._cpus
        return seq, gpu, ",".join(str(c) for c in pair)

    def _tmpl(self, fold: int, bank: str):
        try:
            return self.templates[fold][bank]
        except KeyError:
            raise InfraError(f"fold {fold} {bank} was not loaded") from None

    def _scope(self, inner_module: str, stdin_text: str, unit_prefix: str, gpu: int, cpus: str, seq: int):
        from pilot.account import PilotScopeAccount
        from smoke.account import agent_prefix

        try:
            prefix = agent_prefix()
        except RuntimeError as exc:
            return None, {"infra_error": f"sandbox: {exc}"}
        inner = ["taskset", "-c", cpus, *prefix, "env", f"PYTHONPATH={REPO}", "PYTHONUNBUFFERED=1",
                 f"CUDA_VISIBLE_DEVICES={'' if gpu < 0 else gpu}", "OMP_NUM_THREADS=2", "MKL_NUM_THREADS=2",
                 "OPENBLAS_NUM_THREADS=2", ARF_PYTHON, "-m", inner_module]
        argv = user_scope_argv(inner)
        at = argv.index("--scope")
        unit = f"{unit_prefix}-{seq}-{time.time_ns() % 100000}"[:64]
        argv = argv[: at + 1] + ["--unit", unit] + argv[at + 1:]
        budget = RunBudget(LLM_TOKEN_CAP, GPU_SECOND_CAP, CPU_SECOND_CAP)
        t0 = time.perf_counter()
        # Own session: a Ctrl-C or SIGINT to the launcher must not truncate an L1 run whose
        # partial progress could then be read back as if it had finished.
        proc = subprocess.Popen(argv, cwd=str(REPO), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, start_new_session=True)
        account = PilotScopeAccount(budget, proc.pid, gpu, unit, self.gpu_monitor)
        account.start()
        timed_out = False
        stdout, stderr = "", ""
        try:
            stdout, stderr = proc.communicate(stdin_text, timeout=HANG_GUARD_S)
        except subprocess.TimeoutExpired:
            timed_out = True
            account.kill_scope()
            try:
                proc.kill()
            except OSError:
                pass
            try:
                stdout, stderr = proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                stdout, stderr = "", ""
        finally:
            account.finish()
        return {
            "proc": proc, "budget": budget, "account": account, "timed_out": timed_out,
            "stdout": stdout or "", "stderr": stderr or "", "wall_s": time.perf_counter() - t0,
        }, None

    def run_l1(self, req: dict) -> dict:
        tmpl = self._tmpl(int(req["fold"]), str(req["bank"]))
        seq, gpu, cpus = self._slot()
        work = Path(req["work_dir"])
        work.mkdir(parents=True, exist_ok=True)
        os.chmod(work, 0o777)
        progress = work / "progress.json"
        job = dict(tmpl.agent_job_base[req["task"]])
        job.update({"framework_py": req["framework_py"], "prompts": req["prompts"], "seed": int(req["seed"]),
                    "t_1": int(req["t_1"]), "token_cap": int(req["token_cap"]), "run_id": req["run_id"],
                    "progress_path": str(progress), "record_iteration_code": True})
        # One harness for the L1 check and for scoring (audit F1). A template may set it (the test
        # phase does); otherwise the search default. Failed code is kept for diagnosis (F16).
        job.setdefault("harness_v2", HARNESS_V2)
        job.setdefault("record_failed_code", bool(job["harness_v2"]))
        out, err = self._scope("smoke.agent_entry", json.dumps(job), f"m9-{req['unit_tag']}", gpu, cpus, seq)
        if err is not None:
            shutil.rmtree(work, ignore_errors=True)
            return err
        body = None
        lines = out["stdout"].strip().splitlines()
        if lines:
            try:
                body = json.loads(lines[-1])
            except ValueError:
                body = None
        if body is None and progress.exists():
            try:
                body = json.loads(progress.read_text(encoding="utf-8"))
            except ValueError:
                body = None
        shutil.rmtree(work, ignore_errors=True)
        budget, timed_out = out["budget"], out["timed_out"]
        if body is None:
            if not timed_out and not budget.stop_reason and any(s in out["stderr"] for s in INFRA_STDERR):
                return {"infra_error": "sandbox: " + out["stderr"].strip().splitlines()[-1][:200]}
            body = {"status": "fail", "code": "", "tokens": 0, "iterations_completed": 0, "iterations": [],
                    "error": "hang_guard" if timed_out else (budget.stop_reason or "no_json")}
        with out["account"].lock:
            budget.charge_tokens(int(body.get("tokens") or 0))
        return {
            "status": str(body.get("status") or "fail"),
            "code": str(body.get("code") or ""),
            "tokens": int(body.get("tokens") or 0),
            "llm_calls": int(body.get("llm_calls") or 0),
            "tool_calls": int(body.get("tool_calls") or 0),
            "t_1": int(req["t_1"]),
            "iterations_completed": int(body.get("iterations_completed") or 0),
            "iterations": body.get("iterations") or [],
            "returned": bool(body.get("returned")),
            "run_l1_called": bool(body.get("run_l1_called")),
            "cpu_core_seconds": round(float(budget.cpu.core_seconds), 4),
            "gpu_seconds": round(float(budget.gpu_seconds), 4),
            "wall_s": round(out["wall_s"], 4),
            "stop": budget.stop_reason or ("hang_guard" if timed_out else body.get("stop")),
            "model": body.get("model"),
            "error": body.get("error"),
            "sandbox_uid": 999 if out["account"].seen_uid_999 else None,
        }

    def score(self, *, fold: int, bank: str, task: str, code: str, op: str) -> dict:
        if not code.strip():
            return _failed(op, "empty_code")
        tmpl = self._tmpl(fold, bank)
        job = dict(tmpl.score_job_base[task])
        job["op"] = op
        job["code"] = code
        job.setdefault("harness_v2", HARNESS_V2)
        seq, gpu, cpus = self._slot()
        out, err = self._scope("agents.modelproc", json.dumps(job), f"m9-sc-{op}", gpu, cpus, seq)
        if err is not None:
            raise InfraError(err["infra_error"])
        meta = {"cpu_core_seconds": round(float(out["budget"].cpu.core_seconds), 4),
                "gpu_seconds": round(float(out["budget"].gpu_seconds), 4), "wall_s": round(out["wall_s"], 4)}
        proc = out["proc"]
        if out["timed_out"]:
            return dict(_failed(op, "ScoreTimeout"), **meta)
        if proc.returncode != 0:
            if any(s in out["stderr"] for s in INFRA_STDERR):
                raise InfraError("scoring sandbox: " + out["stderr"].strip()[-200:])
            return dict(_failed(op, f"Exit_{proc.returncode}"), **meta)
        lines = out["stdout"].strip().splitlines()
        try:
            body = json.loads(lines[-1])
        except (IndexError, ValueError):
            return dict(_failed(op, "BadJSON"), **meta)
        return dict(body, **meta)


def _failed(op: str, error: str) -> dict:
    if op == "sel":
        return {"s_sel": FAILURE_S, "error": error}
    return {"s_score": FAILURE_S, "s_eval": FAILURE_S, "s_sel": FAILURE_S, "bit_identical": False, "error": error}


def load_templates(folds: tuple[int, ...], root: Path, limit: int | None) -> tuple[dict, list[dict]]:
    """Load each fold's T_train and T_eval (never T_test) into pilot TaskTemplates."""
    from experiment.bank import load_bank
    from pilot.runner import TaskTemplates

    out: dict[int, dict[str, object]] = {}
    public: list[dict] = []
    for fold in folds:
        out[fold] = {}
        for bank in ("T_train", "T_eval"):
            held, pub = load_bank(fold, bank, root / "scratch" / f"f{fold}-{bank}", limit)
            out[fold][bank] = TaskTemplates(held)
            public.extend(pub)
    return out, public
