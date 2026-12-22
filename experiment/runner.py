"""M9 search runner: 3 arms x 3 folds x R runs, protocol steps 1-7 per run.

    python -m experiment.runner --dry-run              # job list + token/cost/wall estimate; no API, no data
    python -m experiment.runner --tiny                 # cheap end-to-end check on the server (~$0.3)
    TEST_PLAN_HASH=<hash> python -m experiment.runner --execute   # the full launch

Full launch guard (refuses otherwise):
1. `m8/test_plan.lock.json` exists and verifies (plan and pinned code unchanged since the hash);
2. env `TEST_PLAN_HASH` equals the lock's hash;
3. env `DASHSCOPE_BASE_URL`, if set, is the Singapore endpoint;
4. the hashed plan's R and S are 8 and 3 (D-2) and it states the per-run seed rule;
5. the pinned LLM's cutoff is strictly before 2025-07-01 and the temperature is 0.7;
6. the launch lock: the search code is pinned at the first launch, and a restart refuses
   changed code. It lives under the run root, not in the repository (writing it into
   experiment/ would change the tree it pins).
A restart with the same command resumes: finished L1 runs, L0 iterations and runs are reused.

The search loads each fold's T_train (search) and T_eval (step 6) only. T_test and D0 are
never loaded here; they belong to M11.
"""

from __future__ import annotations

import argparse
import heapq
import itertools
import json
import os
import re
import sys
import threading
import time
import traceback
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass
from pathlib import Path

from agents.costs import ResourceSpend
from experiment import config as C
from experiment.bank import fold_banks, l0_spec, search_tasks
from experiment.search import (
    Aborted,
    InfraError,
    MissingArtifact,
    PinnedModelError,
    RunSpec,
    SearchRun,
    Shared,
    SharedGate,
    atomic_write_json,
    now_utc,
)
from harness.selection import Candidate, elect, handover
from m8.hash_plan import LOCK, LockError, verify_lock
from m8.hashing import EXECUTION_REFERENCES, REPO, canonical_json, file_sha256, git_head, reference_hashes, text_sha256

PLAN = REPO / "m8" / "test_plan.md"
SINGAPORE = "https://dashscope-intl.aliyuncs.com/"

# Kept for the scaffold's callers and tests.
ARMS = C.ARMS
FOLDS = C.FOLDS
N_E = C.N_E_FIXED
I_CAP = C.I_FIXED
run_seeds = C.run_seeds


class GuardError(RuntimeError):
    pass


@dataclass(frozen=True)
class PlanParams:
    r: int
    s: int
    test_plan_hash: str


@dataclass(frozen=True)
class RunJob:
    fold: int
    arm: str
    run_index: int
    seeds: tuple[int, ...]
    t_train: tuple[str, ...]
    t_eval: tuple[str, ...]
    run_id: str
    paired_with: str | None = None
    test_clusters_not_loaded: tuple[str, ...] = ()


# --- guard -----------------------------------------------------------------------------------

def _parse_plan(text: str) -> tuple[int, int]:
    m_r = re.search(r"^\| R, runs per arm per fold \| \*\*(\d+)\*\*", text, re.MULTILINE)
    m_s = re.search(r"^\| S, seeds per evaluation \| \*\*(\d+)\*\*", text, re.MULTILINE)
    if not m_r or not m_s:
        raise GuardError("could not read R and S from the hashed plan")
    if "seed = 1000 · fold + 100 · run + k" not in text:
        raise GuardError("the hashed plan does not state the per-run seed rule this runner uses")
    return int(m_r.group(1)), int(m_s.group(1))


def check_endpoint(env: dict[str, str] | None = None) -> None:
    env = os.environ if env is None else env
    base = env.get("DASHSCOPE_BASE_URL")
    if base and not base.startswith(SINGAPORE):
        raise GuardError(f"DASHSCOPE_BASE_URL={base!r} is not the Singapore endpoint")


def guard(plan: Path = PLAN, lock: Path = LOCK, repo: Path = REPO,
          env: dict[str, str] | None = None) -> PlanParams:
    env = os.environ if env is None else env
    try:
        digest = verify_lock(plan, lock, repo)
    except (LockError, FileNotFoundError) as exc:
        raise GuardError(f"M8 hash check failed: {exc}") from exc
    claimed = env.get("TEST_PLAN_HASH", "")
    if claimed != digest:
        raise GuardError("TEST_PLAN_HASH is unset or does not match m8/test_plan.lock.json")
    check_endpoint(env)
    r, s = _parse_plan(plan.read_text(encoding="utf-8"))
    return PlanParams(r=r, s=s, test_plan_hash=digest)


def check_fixed_params(params: PlanParams) -> None:
    if (params.r, params.s) != (C.R_FIXED, C.S_FIXED):
        raise GuardError(f"hashed plan has R = {params.r}, S = {params.s}; the study fixes R = 8, S = 3 (D-2)")


def environment_from_lock(lock: Path = LOCK) -> dict:
    """The environment lock file the hashed plan names (methodology: saved with each framework)."""
    doc = json.loads(lock.read_text(encoding="utf-8"))
    ext = doc["body"].get("external", {})
    if not ext.get("env_lock_sha256"):
        raise GuardError("the M8 lock names no environment lock hash")
    path = Path(ext["env_lock_path"])
    if not path.is_absolute():
        path = REPO / path
    if path.is_file() and file_sha256(path) != ext["env_lock_sha256"]:
        raise GuardError("the environment lock file on disk differs from the hashed plan")
    return {"lock_path": ext["env_lock_path"], "lock_sha256": ext["env_lock_sha256"],
            "on_disk": path.is_file()}


def launch_lock(params: PlanParams, path: Path, repo: Path = REPO) -> str:
    """Pin the code that runs the search at the first launch; afterwards refuse any change."""
    body = {"test_plan_hash": params.test_plan_hash,
            "execution": reference_hashes(repo, EXECUTION_REFERENCES)}
    digest = text_sha256(canonical_json(body))
    if path.exists():
        stored = json.loads(path.read_text(encoding="utf-8"))
        if stored.get("launch_hash") != digest:
            changed = [k for k, v in body["execution"].items()
                       if stored.get("body", {}).get("execution", {}).get(k, {}).get("sha256") != v["sha256"]]
            raise GuardError(f"search code changed since launch: {changed or 'test plan hash'}")
        return digest
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"launch_hash": digest, "body": body, "git_commit": git_head(repo)},
                               indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return digest


# --- plan ------------------------------------------------------------------------------------

def plan_jobs(params: PlanParams | C.StudyConfig, groups: dict[str, tuple[str, ...]] | None = None) -> list[RunJob]:
    """Every (fold, run, arm). L0 is listed before its paired independent run."""
    cfg = params if isinstance(params, C.StudyConfig) else C.StudyConfig(r=params.r, s=params.s)
    jobs: list[RunJob] = []
    for fold in cfg.folds:
        banks = fold_banks(fold, groups)
        t_train = search_tasks(fold, "T_train", cfg.tasks_per_bank, groups)
        t_eval = search_tasks(fold, "T_eval", cfg.tasks_per_bank, groups)
        for r in cfg.runs:
            for arm in cfg.arms:
                jobs.append(RunJob(
                    fold=fold, arm=arm, run_index=r, seeds=cfg.seeds(fold, r), t_train=t_train, t_eval=t_eval,
                    run_id=cfg.run_id(fold, arm, r),
                    paired_with=cfg.run_id(fold, "l0", r) if arm == "independent" else None,
                    test_clusters_not_loaded=tuple(sorted(banks["T_test"])),
                ))
    return jobs


GATE_FOLD, GATE_RUN_INDEX = 1, 1


def gate_job_ids(jobs: list[RunJob], fold: int = GATE_FOLD, run_index: int = GATE_RUN_INDEX) -> set[str]:
    """Gate G1 on the real root (saving S1): the first run of each arm in fold 1, independent
    sampling's paired L0 run included. A later plain --execute on the same root resumes past them."""
    ids = {j.run_id for j in jobs if j.fold == fold and j.run_index == run_index}
    if not ids:
        raise C.ConfigError(f"no run {run_index} in fold {fold} to gate on")
    for j in jobs:
        if j.run_id in ids and j.paired_with and j.paired_with not in ids:
            raise C.ConfigError(f"{j.run_id} is paired with {j.paired_with}, which the gate leaves out")
    return ids


def l1_run_count(params: PlanParams, n: int = 4) -> int:
    """B.6 planning count: per run n*S*(I*5 + 5)."""
    return len(ARMS) * len(FOLDS) * params.r * n * params.s * (I_CAP * 5 + 5)


def estimate(cfg: C.StudyConfig) -> dict:
    """L1 runs, tokens, API cost and wall-clock, from the B.6 basis. No API, no data."""
    runs = len(cfg.folds) * len(cfg.runs) * len(cfg.arms)
    tasks = cfg.tasks_per_bank or 5
    per_search = cfg.outer_i * cfg.n * cfg.s * tasks  # L0 and no-feedback; independent matches L0's spend
    per_election = cfg.n_e * cfg.s * tasks
    searching = runs * per_search
    election = runs * per_election
    rq4_runs = len(cfg.folds) * len(cfg.runs) * len([a for a in cfg.arms if a in C.RQ4_ARMS])
    points = min(cfg.outer_i, 5)
    # RQ4: frameworks in the earlier points' top n_E that are not in the final hand-over.
    rq4_upper = rq4_runs * min((points - 1) * cfg.n_e, cfg.outer_i * cfg.n - cfg.n_e) * cfg.s * tasks
    rq4_planning = rq4_runs * min(cfg.n_e, cfg.outer_i * cfg.n - cfg.n_e) * cfg.s * tasks  # ~n_E extra
    base = searching + election
    l0_tokens = runs * C.L0_TOKENS_IN_B_RUN

    def tokens(l1: int) -> int:
        return l1 * C.TOK_L1 + l0_tokens

    def money(tok: int, price: float) -> float:
        return round(tok / 1e6 * price, 1)

    def hours(l1: int, per_run_s: float) -> float:
        return round(l1 * per_run_s / cfg.parallel_gate / 3600, 1)

    rows = {}
    for label, l1 in (("protocol (B.6)", base), ("plus RQ4, planning (~n_E extra per L0/NF run)", base + rq4_planning),
                      ("plus RQ4, upper bound", base + rq4_upper)):
        tok = tokens(l1)
        rows[label] = {
            "l1_runs": l1,
            "tokens": tok,
            "usd_at_observed_0.38_per_M": money(tok, C.PRICE_OBSERVED_PER_M),
            "usd_at_planned_0.15_per_M": money(tok, C.PRICE_PLANNED_PER_M),
            "wall_h_scoring_outside_llm_slots": hours(l1, C.INNER_WALL_S),
            "wall_h_b6_basis_595s": hours(l1, C.INNER_WALL_S + C.SCORE_WALL_S),
        }
    return {
        "runs": runs,
        "l1_runs_per_l0_or_nf_search": per_search,
        "l1_runs_per_election": per_election,
        "estimates": rows,
        "assumptions": {
            "tok_l1": C.TOK_L1, "l0_tokens_per_run": C.L0_TOKENS_IN_B_RUN, "parallel_gate": cfg.parallel_gate,
            "inner_wall_s": C.INNER_WALL_S, "score_wall_s_per_model_b6": C.SCORE_WALL_S,
            "note": ("independent sampling is assumed to spend as many L1 runs as its paired L0 run; "
                     "best-so-far scoring adds one D1_sel fit per passing model per L1 run and one full "
                     "score per distinct selected model; its CPU/wall must be read off the tiny run"),
        },
    }


# --- fold-priority run pool (methodology D-7) ----------------------------------------------------

ARM_RANK = {"l0": 0, "no_feedback": 0, "independent": 1}


def run_priority(fold: int, arm: str, run_index: int) -> tuple:
    """Order in which queued runs start (D-7: folds finish in order).

    Fold first; within a fold, L0 and no-feedback before independent sampling; then run index.
    An independent run of fold f therefore starts before any not-yet-started run of fold f + 1,
    even though it is queued later (it waits for its paired L0 run's search spend). The arm name
    is the last key only so that the order is total (l0 before no_feedback, as planned)."""
    return (fold, ARM_RANK[arm], run_index, C.ARMS.index(arm) if arm in C.ARMS else len(C.ARMS))


class PriorityRunPool:
    """A fixed set of worker threads that start the queued run with the smallest priority key,
    instead of the first one queued. `submit` returns a concurrent.futures.Future."""

    def __init__(self, max_workers: int, thread_name_prefix: str = "run") -> None:
        if max_workers < 1:
            raise ValueError("max_workers must be at least 1")
        self._heap: list = []
        self._seq = itertools.count()
        self._cond = threading.Condition()
        self._closed = False
        self._threads = [threading.Thread(target=self._worker, name=f"{thread_name_prefix}_{i}", daemon=False)
                         for i in range(max_workers)]
        for t in self._threads:
            t.start()

    def submit(self, key: tuple, fn, *args, **kwargs) -> Future:
        fut: Future = Future()
        with self._cond:
            if self._closed:
                raise RuntimeError("cannot submit to a closed pool")
            heapq.heappush(self._heap, (key, next(self._seq), fut, fn, args, kwargs))
            self._cond.notify()
        return fut

    def _worker(self) -> None:
        while True:
            with self._cond:
                while not self._heap and not self._closed:
                    self._cond.wait()
                if not self._heap:
                    return
                _, _, fut, fn, args, kwargs = heapq.heappop(self._heap)
            if not fut.set_running_or_notify_cancel():
                continue
            try:
                result = fn(*args, **kwargs)
            except BaseException as exc:  # noqa: BLE001 - handed to the caller through the future
                fut.set_exception(exc)
            else:
                fut.set_result(result)

    def shutdown(self, wait: bool = True) -> None:
        """Run everything already queued, then stop the workers."""
        with self._cond:
            self._closed = True
            self._cond.notify_all()
        if wait:
            for t in self._threads:
                t.join()

    def __enter__(self) -> "PriorityRunPool":
        return self

    def __exit__(self, *exc) -> None:
        self.shutdown(wait=True)


def fold_marker_path(root: Path, fold: int) -> Path:
    """`fold_<f>.done` in the run root: written once every run of fold f has its result.json."""
    return root / f"fold_{fold}.done"


# --- the launcher -------------------------------------------------------------------------------

class Launcher:
    """Runs every planned search. L0 and no-feedback runs are queued at once; each independent run
    is queued when its paired L0 run has finished its search phase (it needs that run's spend).
    Queued runs start in fold-priority order (`run_priority`, D-7), and `fold_<f>.done` is written
    in the run root when every run of fold f has finished."""

    def __init__(self, cfg: C.StudyConfig, backend, code_info: dict, sleep=None,
                 groups: dict[str, tuple[str, ...]] | None = None, only: set[str] | None = None) -> None:
        self.cfg = cfg
        self.backend = backend
        self.code_info = code_info
        self.sleep = sleep
        self.jobs = plan_jobs(cfg, groups)  # every planned run: fold markers count all of them
        # `only` (gate G1, --gate-only): start just these runs; the rest stay planned for a resume.
        self.only = None if only is None else set(only)
        if self.only is not None and not self.only <= {j.run_id for j in self.jobs}:
            raise C.ConfigError(f"unknown runs: {sorted(self.only - {j.run_id for j in self.jobs})}")
        self.status: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._futures: list = []
        self.schedule_log: list[tuple[str, str]] = []  # ("queued" | "started", run_id), in order

    def _spec(self, job: RunJob) -> RunSpec:
        return RunSpec(fold=job.fold, arm=job.arm, run_index=job.run_index, run_id=job.run_id, seeds=job.seeds,
                       train_tasks=job.t_train, eval_tasks=job.t_eval, l0_spec=l0_spec(job.t_train))

    def _set(self, run_id: str, **fields) -> None:
        with self._lock:
            self.status.setdefault(run_id, {}).update(fields, updated_utc=now_utc())
            atomic_write_json(self.cfg.root / "status.json", self.status)

    def _submit(self, run: SearchRun) -> None:
        spec = run.spec
        with self._lock:
            self.schedule_log.append(("queued", spec.run_id))
            self._futures.append(self.run_pool.submit(run_priority(spec.fold, spec.arm, spec.run_index),
                                                      self._execute, run))

    def _execute(self, run: SearchRun) -> dict | None:
        rid = run.spec.run_id
        with self._lock:
            self.schedule_log.append(("started", rid))
        self._set(rid, state="running", arm=run.spec.arm, fold=run.spec.fold, run_index=run.spec.run_index)
        try:
            result = run.execute()
        except Aborted as exc:
            self._set(rid, state="aborted", error=str(exc))
            return None
        except BaseException as exc:  # noqa: BLE001 - every failure is logged (M9 gate)
            kind = {InfraError: "failed_infra", PinnedModelError: "failed_pinned_model",
                    MissingArtifact: "failed_missing_artifact"}.get(type(exc), "failed")
            if isinstance(exc, PinnedModelError):
                self.shared.raise_abort(str(exc))
            self._set(rid, state=kind, error=f"{type(exc).__name__}: {exc}")
            self._log_failure(rid, exc)
            return None
        self._set(rid, state="done", elected=result["elected"],
                  elected_framework_hash=result["elected_framework_hash"],
                  outer_iterations=result["outer_iterations_completed"])
        self._mark_fold_if_done(run.spec.fold)
        return result

    def _mark_fold_if_done(self, fold: int) -> bool:
        """Write `fold_<f>.done` once every planned run of the fold is done. An existing marker is
        kept as it is (a resume over a finished fold re-reads the runs and leaves it in place)."""
        rids = [j.run_id for j in self.jobs if j.fold == fold]
        with self._lock:
            if not rids or any(self.status.get(r, {}).get("state") != "done" for r in rids):
                return False
            path = fold_marker_path(self.cfg.root, fold)
            if path.exists():
                return True
            runs = {}
            for r in rids:
                res = self.cfg.root / "runs" / r / "result.json"
                runs[r] = {"result_sha256": file_sha256(res),
                           "elected_framework_hash": self.status[r].get("elected_framework_hash")}
            atomic_write_json(path, {"fold": fold, "mode": self.cfg.mode, "runs": runs,
                                     "written_utc": now_utc(), "code": self.code_info})
            return True

    def _log_failure(self, rid: str, exc: BaseException) -> None:
        path = self.cfg.root / "failures.jsonl"
        line = json.dumps({"utc": now_utc(), "run_id": rid, "error": f"{type(exc).__name__}: {exc}",
                           "traceback": traceback.format_exception(exc)[-6:]})
        with self._lock, path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    def _scheduled(self, job: RunJob) -> bool:
        return self.only is None or job.run_id in self.only

    def _on_search_done(self, run: SearchRun, search: dict) -> None:
        self._set(run.spec.run_id, search_done=True, search_spend=search["spend"])
        if run.spec.arm != "l0" or "independent" not in self.cfg.arms:
            return
        job = next(j for j in self.jobs if j.arm == "independent" and j.paired_with == run.spec.run_id)
        if not self._scheduled(job):
            return
        with self._lock:
            if job.run_id in self._submitted:
                return
            self._submitted.add(job.run_id)
        paired = ResourceSpend(**search["spend"])
        self._submit(SearchRun(self._spec(job), self.shared, paired_spend=paired))

    def run(self) -> dict:
        cfg = self.cfg
        cfg.root.mkdir(parents=True, exist_ok=True)
        slots = threading.BoundedSemaphore(cfg.parallel_gate)
        gate = SharedGate(slots, cfg.parallel_gate)
        self._submitted: set[str] = set()
        started = now_utc()
        with ThreadPoolExecutor(max_workers=cfg.parallel_gate + 8, thread_name_prefix="l1") as l1_pool, \
                ThreadPoolExecutor(max_workers=cfg.score_parallel, thread_name_prefix="score") as score_pool, \
                PriorityRunPool(cfg.max_concurrent_runs, thread_name_prefix="run") as run_pool:
            self.run_pool = run_pool
            self.shared = Shared(cfg=cfg, backend=self.backend, l1_pool=l1_pool, score_pool=score_pool,
                                 llm_slots=slots, llm_gate=gate, code_info=self.code_info, sleep=self.sleep)
            for job in self.jobs:
                self._set(job.run_id, state="planned", arm=job.arm, fold=job.fold, run_index=job.run_index)
            for job in self.jobs:
                if job.arm == "independent" or not self._scheduled(job):
                    continue
                self._submit(SearchRun(self._spec(job), self.shared,
                                       on_search_done=self._on_search_done if job.arm == "l0" else None))
            while True:
                with self._lock:
                    pending = [f for f in self._futures if not f.done()]
                if not pending:
                    break
                try:
                    wait(pending, return_when=FIRST_COMPLETED)
                except KeyboardInterrupt:
                    # Stop starting work; let in-flight L1 runs finish and be saved. A second
                    # Ctrl-C exits at once (in-flight work is then lost, nothing else).
                    self.shared.raise_abort("interrupted")
                    print("Interrupted: finishing in-flight L1 runs, then exiting. Re-run the same "
                          "command to resume.", file=sys.stderr, flush=True)
        for job in self.jobs:
            if job.arm == "independent" and self._scheduled(job) and job.run_id not in self._submitted:
                self._set(job.run_id, state="blocked", error=f"paired run {job.paired_with} did not finish its search")
        for fold in cfg.folds:
            self._mark_fold_if_done(fold)
        summary = self._summary(started)
        name = "g1_summary.json" if self.only else ("tiny_summary.json" if cfg.mode == "tiny" else "m9_summary.json")
        atomic_write_json(cfg.root / name, summary)
        return summary

    def _summary(self, started: str) -> dict:
        root = self.cfg.root
        done = {rid: s for rid, s in self.status.items() if s.get("state") == "done"}
        scheduled = {j.run_id for j in self.jobs if self._scheduled(j)}
        from m12.gate import record_arm, valid_rates  # G1/G3 definition, shared with the gate and monitor

        l1, l1_docs = [], []
        for path in root.glob("runs/*/l1/*/*/*.json"):
            doc = json.loads(path.read_text(encoding="utf-8"))
            l1.append(doc["l1"])
            l1_docs.append((record_arm(path, root), doc))
        scores = []
        for path in root.glob("scores/*/*/*.json"):
            scores.append(json.loads(path.read_text(encoding="utf-8")))

        def mean(xs):
            xs = [float(x) for x in xs if x is not None]
            return round(sum(xs) / len(xs), 3) if xs else None

        return {
            "mode": self.cfg.mode,
            "started_utc": started,
            "finished_utc": now_utc(),
            "abort_reason": self.shared.abort_reason,
            "runs_planned": len(self.jobs),
            "runs_done": len(done),
            "folds_done": [f for f in self.cfg.folds if fold_marker_path(root, f).exists()],
            "gate_only": sorted(self.only) if self.only is not None else None,
            # Runs this launch was asked to run that did not finish (under --gate-only, the rest of
            # the plan is left for the resume and is not listed).
            "runs_not_done": {rid: s for rid, s in self.status.items()
                              if s.get("state") != "done" and rid in scheduled},
            "elected": {rid: s.get("elected") for rid, s in done.items()},
            "l1_runs_on_disk": len(l1),
            # Share of L1 runs whose last checkpoint scores a real model, per task and arm (F5).
            # No gate looked at this before M9; m12/gate.py turns it into pass or fail.
            "l1_valid_model": valid_rates(l1_docs),
            "l1_tokens_total": sum(int(x.get("tokens") or 0) for x in l1),
            "l1_mean": {"tokens": mean(x.get("tokens") for x in l1), "wall_s": mean(x.get("wall_s") for x in l1),
                        "cpu_core_seconds": mean(x.get("cpu_core_seconds") for x in l1),
                        "gpu_seconds": mean(x.get("gpu_seconds") for x in l1)},
            "scoring_jobs": len(scores),
            "scoring_mean": {"wall_s": mean(x.get("wall_s") for x in scores),
                             "cpu_core_seconds": mean(x.get("cpu_core_seconds") for x in scores)},
            "llm_gate_peak": self.shared.llm_gate.peak,
            "code": self.code_info,
        }


# --- entry points -------------------------------------------------------------------------------

def code_info(test_plan_hash: str | None, launch_hash: str | None, environment: dict | None) -> dict:
    return {"git_commit": git_head(REPO), "test_plan_hash": test_plan_hash, "launch_hash": launch_hash,
            "environment": environment, "pinned_llm": C.check_pinned_llm()}


def dry_run(cfg: C.StudyConfig, guard_status: str) -> dict:
    jobs = plan_jobs(cfg)
    return {
        "mode": cfg.mode,
        "root": str(cfg.root),
        "guard": guard_status,
        "settings": {"R": cfg.r, "S": cfg.s, "I": cfg.outer_i, "n": cfg.n, "n_E": cfg.n_e,
                     "temperature": C.TEMPERATURE_FIXED, "folds": list(cfg.folds), "arms": list(cfg.arms),
                     "parallel_gate": cfg.parallel_gate, "score_parallel": cfg.score_parallel,
                     "max_concurrent_runs": cfg.max_concurrent_runs, "b_run": cfg.b_run},
        "estimate": estimate(cfg),
        "jobs": [asdict(j) for j in jobs],
    }


LAUNCH_GATE_MAX_AGE_S = 24 * 3600


def check_launch_gate(path: Path | None, now: float | None = None) -> str:
    """F21: the output of `sudo setup/launch_gate.sh` (sandbox and firewall, read-only) must end
    in LAUNCH_GATE=PASS and be under 24 h old, or the full launch is refused. The runner does not
    run it itself: it needs root, and the runner runs as the harness user. Returns the file's SHA-256."""
    if path is None:
        raise GuardError("--launch-gate is required: run `sudo setup/launch_gate.sh > gate.log` and pass the log")
    if not path.is_file():
        raise GuardError(f"launch gate log {path} is missing")
    verdicts = re.findall(r"^\s*LAUNCH_GATE=(\w+)", path.read_text(encoding="utf-8", errors="replace"), re.MULTILINE)
    if not verdicts or verdicts[-1] != "PASS":
        raise GuardError(f"launch gate log {path} does not end in LAUNCH_GATE=PASS")
    age = (time.time() if now is None else now) - path.stat().st_mtime
    if age > LAUNCH_GATE_MAX_AGE_S:
        raise GuardError(f"launch gate log {path} is {age / 3600:.1f} h old; run the gate again")
    return file_sha256(path)


def _start_full(args) -> tuple[C.StudyConfig, dict]:
    gate_sha = check_launch_gate(args.launch_gate)
    params = guard(args.plan, args.lock)
    check_fixed_params(params)
    cfg = C.full_config(root=args.root or C.M9_ROOT, score_parallel=args.score_parallel,
                        max_concurrent_runs=args.max_concurrent_runs)
    env = environment_from_lock(args.lock)
    lh = launch_lock(params, cfg.root / "launch.lock.json")
    info = code_info(params.test_plan_hash, lh, env)
    info["launch_gate_sha256"] = gate_sha
    return cfg, info


def _start_tiny(args) -> tuple[C.StudyConfig, dict]:
    check_endpoint()
    cfg = C.tiny_config(root=args.root or C.TINY_ROOT, fold=args.fold)
    env = None
    if args.env_lock:
        env = {"lock_path": str(args.env_lock), "lock_sha256": file_sha256(args.env_lock), "on_disk": True}
    return cfg, code_info(os.environ.get("TEST_PLAN_HASH") or None, None, env)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="M9 search runner.")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="print the job list and the estimate; no API")
    mode.add_argument("--tiny", action="store_true", help="1 run per arm, 1 fold, I = 1, n = 2, S = 1, 2 tasks")
    mode.add_argument("--execute", action="store_true", help="the full launch (needs the M8 lock)")
    p.add_argument("--gate-only", action="store_true",
                   help="with --execute: gate G1 on the real root. Runs only run 1 of each arm in fold 1, "
                        "then writes g1_report.json; a later plain --execute on the same root resumes")
    p.add_argument("--launch-gate", type=Path, default=None,
                   help="with --execute: output of `sudo setup/launch_gate.sh`; must end in LAUNCH_GATE=PASS, < 24 h old")
    p.add_argument("--gate-thresholds", type=Path, default=None,
                   help="with --gate-only: JSON threshold overrides for m12/gate.py")
    p.add_argument("--tiny-plan", action="store_true", help="with --dry-run: show the tiny plan")
    p.add_argument("--fold", type=int, default=1, choices=(1, 2, 3), help="tiny only")
    p.add_argument("--root", type=Path, default=None)
    p.add_argument("--env-lock", type=Path, default=None, help="tiny only: environment lock to record")
    p.add_argument("--plan", type=Path, default=PLAN)
    p.add_argument("--lock", type=Path, default=LOCK)
    p.add_argument("--score-parallel", type=int, default=32)
    p.add_argument("--max-concurrent-runs", type=int, default=24)
    p.add_argument("--jobs", action="store_true", help="with --dry-run: print every job")
    p.add_argument("--use-gpus", action="store_true",
                   help="override methodology D-6 (CPU only); never for the hashed launch")
    p.add_argument("--gpus", default=None,
                   help="comma-separated GPU indices runs may use (default all 8); leave out GPUs "
                        "another tenant is using, since GPU-seconds come from device utilisation")
    args = p.parse_args(argv)

    if args.gate_only and not args.execute:
        print("refused: --gate-only goes with --execute", file=sys.stderr)
        return 2
    if not (args.tiny or args.execute):
        if args.tiny_plan:
            cfg = C.tiny_config(root=args.root or C.TINY_ROOT, fold=args.fold)
            status = "tiny: the M8 lock is not required"
        else:
            cfg = C.full_config(root=args.root or C.M9_ROOT, score_parallel=args.score_parallel,
                                max_concurrent_runs=args.max_concurrent_runs)
            try:
                params = guard(args.plan, args.lock)
                check_fixed_params(params)
                status = f"ok: TEST_PLAN_HASH {params.test_plan_hash}"
            except GuardError as exc:
                status = f"--execute would refuse: {exc}"
        out = dry_run(cfg, status)
        if not args.jobs:
            out["jobs"] = out["jobs"][:3] + [f"... {len(out['jobs'])} jobs in all (--jobs prints every one)"]
        print(json.dumps(out, indent=2, default=str))
        return 0

    try:
        cfg, info = _start_tiny(args) if args.tiny else _start_full(args)
    except (GuardError, C.ConfigError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2

    from experiment.server import ServerBackend, load_templates

    templates, bank_public = load_templates(cfg.folds, cfg.root, cfg.tasks_per_bank)
    atomic_write_json(cfg.root / "banks.json", bank_public)
    gpus = tuple(int(x) for x in args.gpus.split(",")) if args.gpus else None
    backend = ServerBackend(templates, gpus=gpus, cpu_only=not args.use_gpus)
    with (cfg.root / "launch_args.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"utc": now_utc(), "cpu_only": backend.cpu_only,
                                 "gpus": [] if backend.cpu_only else list(backend.gpus),
                                 "score_parallel": cfg.score_parallel,
                                 "max_concurrent_runs": cfg.max_concurrent_runs,
                                 "gate_only": bool(args.gate_only)}) + "\n")
    try:
        only = gate_job_ids(plan_jobs(cfg)) if args.gate_only else None
        summary = Launcher(cfg, backend, info, only=only).run()
    finally:
        backend.close()
    if args.gate_only:
        write_gate_report(cfg.root, args.gate_thresholds)
    print(json.dumps({k: v for k, v in summary.items() if k != "runs_not_done"}, indent=2, default=str))
    if summary["runs_not_done"]:
        print(json.dumps({"runs_not_done": summary["runs_not_done"]}, indent=2), file=sys.stderr)
        print("Not every run finished. Fix the cause and re-run the same command: it resumes.", file=sys.stderr)
        return 1
    return 0


def write_gate_report(root: Path, thresholds: Path | None = None) -> dict:
    """The G1 report (m12/gate.py) over the gate runs, written to <root>/g1_report.json. The canary
    and the sandbox probe are added by `python -m m12.gate <root> --canary ... --probe ...`."""
    from m12.gate import Thresholds, build_report, render

    report = build_report(root, Thresholds.load(thresholds))
    doc = report.to_json()
    atomic_write_json(root / "g1_report.json", doc)
    print(render(report), file=sys.stderr)
    return doc


def handover_and_elect(frameworks: list[dict], j_sel_eval: dict[str, float]) -> tuple[list[str], str]:
    """Step 5 hand-over (top n_E by J_sel on T_train, all iterations) and step 7 election."""
    train = [Candidate(id=f["id"], score=float(f["j_sel_train"]), cost=float(f.get("eval_cost", 0.0)),
                       iteration=int(f["iteration"]), position=int(f["position"])) for f in frameworks]
    top = handover(train, N_E)
    missing = [c.id for c in top if c.id not in j_sel_eval]
    if missing:
        raise ValueError(f"T_eval J_sel missing for handed-over frameworks {missing}")
    evals = [Candidate(id=c.id, score=float(j_sel_eval[c.id]), cost=c.cost,
                       iteration=c.iteration, position=c.position) for c in top]
    return [c.id for c in top], elect(evals).id


if __name__ == "__main__":
    raise SystemExit(main())
