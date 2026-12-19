"""Execute test-phase L1 runs and score them on D1_sel and D1_score (never D0).

Each unit (framework, task, seed) is one fresh L1 run with the full per-run budget, on D1_train
and D1_eval only (the search's L1 entry point and caps). Then, as in protocol step 4 and with the
search's own code (`experiment.search.score_checkpoints`): every model that passed the submit
check gets s on D1_sel; at each checkpoint the best so far on D1_sel is selected; the selected
model is checked and scored on D1_score. For RQ2 units every model is checked and scored on
D1_score. Each unit is one JSON file, written once; a restart reuses finished units, and an
API or sandbox failure is retried, never cached.
"""

from __future__ import annotations

import threading
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable

from testphase.config import TPConfig
from testphase.data import job
from testphase.plan import Unit
from testphase.util import atomic_write_json, now_utc, read_json, sha256_obj, sha256_text

UNIT_VERSION = 1
L1_KEYS = ("status", "tokens", "llm_calls", "tool_calls", "t_1", "iterations_completed", "iterations",
           "returned", "run_l1_called", "cpu_core_seconds", "gpu_seconds", "wall_s", "stop", "error",
           "sandbox_uid", "model")


def model_key(model: dict) -> str:
    if "code" in model:
        return sha256_text(str(model["code"]))
    return "builtin-" + sha256_obj(model)


class ScoreStore:
    """(scope, task, model, op) -> scoring result, on disk and in memory; one job per key in flight.

    An API or sandbox failure (`experiment.search.InfraError` and the like) is retried and never
    stored. Everything else, including a model that fails, is a result and is stored.
    """

    def __init__(self, root: Path, scorer, cfg: TPConfig, sleep: Callable[[float], None] | None = None) -> None:
        self.root = Path(root)
        self.scorer = scorer
        self.cfg = cfg
        self.sleep = sleep or (lambda s: threading.Event().wait(s))
        self._lock = threading.Lock()
        self._mem: dict[tuple, dict] = {}
        self._inflight: dict[tuple, threading.Event] = {}
        self.jobs_run = 0

    def path(self, scope: str, task: str, model: dict, op: str) -> Path:
        return self.root / scope / task / f"{model_key(model)}.{op}.json"

    def get(self, entry: dict, op: str, model: dict, scope: str) -> dict:
        key = (scope, entry["name"], model_key(model), op)
        path = self.path(scope, entry["name"], model, op)
        with self._lock:
            if key in self._mem:
                return dict(self._mem[key])
            event = self._inflight.get(key)
            owner = event is None
            if owner:
                event = threading.Event()
                self._inflight[key] = event
        if not owner:
            event.wait()
            return self.get(entry, op, model, scope)
        try:
            if path.exists():
                result = read_json(path)
            else:
                result = self._with_retry(lambda: self.scorer.score(job(entry, op, model)))
                atomic_write_json(path, result)
                with self._lock:
                    self.jobs_run += 1
            with self._lock:
                self._mem[key] = dict(result)
            return dict(result)
        finally:
            with self._lock:
                self._inflight.pop(key, None)
            event.set()

    def _with_retry(self, fn):
        from experiment.search import InfraError, is_infra_exception

        backoff = list(self.cfg.infra_backoff_s) or [0.0]
        attempt = 0
        while True:
            try:
                return fn()
            except Exception as exc:  # noqa: BLE001
                if not is_infra_exception(exc):
                    raise
                if attempt >= self.cfg.infra_retries:
                    raise InfraError(f"scoring: {type(exc).__name__}") from exc
                self.sleep(backoff[min(attempt, len(backoff) - 1)])
                attempt += 1


def passing_codes(l1_res: dict) -> dict[int, str]:
    completed = int(l1_res.get("iterations_completed") or 0)
    out = {}
    for idx, item in enumerate(list(l1_res.get("iterations") or [])[:completed], start=1):
        if item.get("check") == "pass" and str(item.get("code") or "").strip():
            out[int(item.get("iteration") or idx)] = str(item["code"])
    return out


def score_unit_d1(l1_res: dict, entry: dict, store: ScoreStore, scope: str, all_models: bool) -> dict:
    """Step 4 on one (framework, task, seed): D1_sel for every model, D1_score for the selected
    model at each checkpoint (all models when `all_models`)."""
    from experiment.search import score_checkpoints

    sel_results: dict[str, dict] = {}
    score_results: dict[str, dict] = {}

    def score_sel(code: str) -> dict:
        res = store.get(entry, "sel", {"code": code}, scope)
        sel_results[sha256_text(code)] = res
        return {"s_sel": res["s"], "error": res.get("error", "")}

    def score_full(code: str) -> dict:
        sha = sha256_text(code)
        res = store.get(entry, "score", {"code": code}, scope)
        score_results[sha] = res
        out = dict(res)
        out["s_sel"] = sel_results[sha]["s"] if sha in sel_results else score_sel(code)["s_sel"]
        return out

    scores = score_checkpoints(l1_res, score_sel, score_full)
    if all_models:
        for code in passing_codes(l1_res).values():
            score_full(code)
    return {"scores": scores, "sel_results": sel_results, "score_results": score_results}


class Executor:
    """Runs units: L1 in a pool as wide as the LLM gate, scoring in its own pool."""

    def __init__(self, cfg: TPConfig, l1_backend, store: ScoreStore, entries: dict[str, dict], out_dir: Path,
                 scope: str, run_prefix: str = "m11", sleep: Callable[[float], None] | None = None) -> None:
        self.cfg = cfg
        self.l1 = l1_backend
        self.store = store
        self.entries = entries
        self.out_dir = Path(out_dir)
        self.scope = scope
        self.run_prefix = run_prefix
        self.sleep = sleep or (lambda s: threading.Event().wait(s))
        self.abort = threading.Event()
        self.abort_reason: list[str] = []
        self.slots = threading.BoundedSemaphore(cfg.parallel_gate)

    def doc_path(self, unit: Unit) -> Path:
        return self.out_dir / unit.rel_path

    def framework_files(self, unit: Unit) -> tuple[str, str]:
        from agents.frameworks import directory_hash
        from experiment.search import MissingArtifact

        folder = self.cfg.search_root / unit.saved_path / "framework"
        if not folder.is_dir() or directory_hash(folder) != unit.framework_hash:
            raise MissingArtifact(f"saved framework {unit.name} of {unit.run_id} missing or changed")
        return ((folder / "framework.py").read_text(encoding="utf-8"),
                (folder / "prompts.md").read_text(encoding="utf-8"))

    def request(self, unit: Unit) -> dict:
        from experiment.config import LLM_TOKEN_CAP

        framework_py, prompts = self.framework_files(unit)
        return {
            "fold": unit.fold,
            "bank": unit.role,
            "run_id": f"{self.run_prefix}-{unit.run_id}",
            "arm": unit.arm,
            "task": unit.task,
            "seed": int(unit.seed),
            "framework": unit.name,
            "framework_hash": unit.framework_hash,
            "framework_py": framework_py,
            "prompts": prompts,
            "t_1": int(unit.t_1),
            "token_cap": LLM_TOKEN_CAP,
            "record_iteration_code": True,
            "work_dir": str(self.cfg.root / "work" / f"{unit.run_id}-{unit.name}-{unit.task}-s{unit.seed}"),
            "unit_tag": f"t{unit.fold}{unit.arm[:2]}r{unit.run_index}",
        }

    def run_l1(self, unit: Unit) -> dict:
        from experiment.search import Aborted, InfraError, l1_infra_failure

        request = self.request(unit)
        backoff = list(self.cfg.infra_backoff_s) or [0.0]
        attempt = 0
        while True:
            if self.abort.is_set():
                raise Aborted("; ".join(self.abort_reason) or "aborted")
            with self.slots:
                res = self.l1.run_l1(request)
            reason = l1_infra_failure(res)  # raises PinnedModelError on another model id
            if reason is None:
                return res
            if attempt >= self.cfg.infra_retries:
                raise InfraError(f"{unit.run_id} {unit.name} {unit.task} s{unit.seed}: L1 infrastructure failure")
            self.sleep(backoff[min(attempt, len(backoff) - 1)])
            attempt += 1

    def score(self, unit: Unit, l1_res: dict) -> dict:
        entry = self.entries[unit.task]
        d1 = score_unit_d1(l1_res, entry, self.store, self.scope, unit.rq2)
        doc = {
            "version": UNIT_VERSION,
            "unit": unit.as_dict(),
            "l1": {k: l1_res.get(k) for k in L1_KEYS},
            "scores": d1["scores"],
            "sel_results": d1["sel_results"],
            "score_results": d1["score_results"],
            "finished_utc": now_utc(),
        }
        atomic_write_json(self.doc_path(unit), doc)
        return doc

    def run(self, units: list[Unit]) -> dict:
        from experiment.search import PinnedModelError

        pending = [u for u in units if not self.doc_path(u).exists()]
        failures: list[dict] = []
        if pending:
            with ThreadPoolExecutor(max_workers=self.cfg.parallel_gate, thread_name_prefix="tp-l1") as l1_pool, \
                    ThreadPoolExecutor(max_workers=self.cfg.score_parallel, thread_name_prefix="tp-score") as sc_pool:
                l1_futs: dict[Future, Unit] = {l1_pool.submit(self.run_l1, u): u for u in pending}
                sc_futs: dict[Future, Unit] = {}
                for fut in as_completed(l1_futs):
                    unit = l1_futs[fut]
                    try:
                        l1_res = fut.result()
                    except BaseException as exc:  # noqa: BLE001 - keep scoring the others
                        if isinstance(exc, PinnedModelError):
                            self.abort_reason.append("the endpoint served another model")
                            self.abort.set()
                        failures.append({"unit": list(unit.key), "error": type(exc).__name__})
                        continue
                    sc_futs[sc_pool.submit(self.score, unit, l1_res)] = unit
                for fut in as_completed(sc_futs):
                    try:
                        fut.result()
                    except BaseException as exc:  # noqa: BLE001
                        failures.append({"unit": list(sc_futs[fut].key), "error": type(exc).__name__})
        done = sum(1 for u in units if self.doc_path(u).exists())
        return {"units": len(units), "done": done, "new": len(pending) - len(failures),
                "failures": failures, "aborted": self.abort.is_set(), "scoring_jobs_run": self.store.jobs_run}


def load_unit_docs(out_dir: Path, units: list[Unit]) -> list[dict]:
    return [read_json(Path(out_dir) / u.rel_path) for u in units]
