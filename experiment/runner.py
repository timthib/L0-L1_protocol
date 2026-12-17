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
import json
import os
import re
import sys
import threading
import time
import traceback
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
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


# --- the launcher -------------------------------------------------------------------------------

class Launcher:
    """Runs every planned search. L0 and no-feedback runs start at once; each independent run
    starts when its paired L0 run has finished its search phase (it needs that run's spend)."""

    def __init__(self, cfg: C.StudyConfig, backend, code_info: dict, sleep=None,
                 groups: dict[str, tuple[str, ...]] | None = None) -> None:
        self.cfg = cfg
        self.backend = backend
        self.code_info = code_info
        self.sleep = sleep
        self.jobs = plan_jobs(cfg, groups)
        self.status: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._futures: list = []

    def _spec(self, job: RunJob) -> RunSpec:
        return RunSpec(fold=job.fold, arm=job.arm, run_index=job.run_index, run_id=job.run_id, seeds=job.seeds,
                       train_tasks=job.t_train, eval_tasks=job.t_eval, l0_spec=l0_spec(job.t_train))

    def _set(self, run_id: str, **fields) -> None:
        with self._lock:
            self.status.setdefault(run_id, {}).update(fields, updated_utc=now_utc())
            atomic_write_json(self.cfg.root / "status.json", self.status)

    def _execute(self, run: SearchRun) -> dict | None:
        rid = run.spec.run_id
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
        return result

    def _log_failure(self, rid: str, exc: BaseException) -> None:
        path = self.cfg.root / "failures.jsonl"
        line = json.dumps({"utc": now_utc(), "run_id": rid, "error": f"{type(exc).__name__}: {exc}",
                           "traceback": traceback.format_exception(exc)[-6:]})
        with self._lock, path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    def _on_search_done(self, run: SearchRun, search: dict) -> None:
        self._set(run.spec.run_id, search_done=True, search_spend=search["spend"])
        if run.spec.arm != "l0" or "independent" not in self.cfg.arms:
            return
        job = next(j for j in self.jobs if j.arm == "independent" and j.paired_with == run.spec.run_id)
        with self._lock:
            if job.run_id in self._submitted:
                return
            self._submitted.add(job.run_id)
        paired = ResourceSpend(**search["spend"])
        ind = SearchRun(self._spec(job), self.shared, paired_spend=paired)
        with self._lock:
            self._futures.append(self.run_pool.submit(self._execute, ind))

    def run(self) -> dict:
        cfg = self.cfg
        cfg.root.mkdir(parents=True, exist_ok=True)
        slots = threading.BoundedSemaphore(cfg.parallel_gate)
        gate = SharedGate(slots, cfg.parallel_gate)
        self._submitted: set[str] = set()
        started = now_utc()
        with ThreadPoolExecutor(max_workers=cfg.parallel_gate + 8, thread_name_prefix="l1") as l1_pool, \
                ThreadPoolExecutor(max_workers=cfg.score_parallel, thread_name_prefix="score") as score_pool, \
                ThreadPoolExecutor(max_workers=cfg.max_concurrent_runs, thread_name_prefix="run") as run_pool:
            self.run_pool = run_pool
            self.shared = Shared(cfg=cfg, backend=self.backend, l1_pool=l1_pool, score_pool=score_pool,
                                 llm_slots=slots, llm_gate=gate, code_info=self.code_info, sleep=self.sleep)
            for job in self.jobs:
                self._set(job.run_id, state="planned", arm=job.arm, fold=job.fold, run_index=job.run_index)
            for job in self.jobs:
                if job.arm == "independent":
                    continue
                run = SearchRun(self._spec(job), self.shared,
                                on_search_done=self._on_search_done if job.arm == "l0" else None)
                with self._lock:
                    self._futures.append(run_pool.submit(self._execute, run))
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
            if job.arm == "independent" and job.run_id not in self._submitted:
                self._set(job.run_id, state="blocked", error=f"paired run {job.paired_with} did not finish its search")
        summary = self._summary(started)
        atomic_write_json(cfg.root / ("tiny_summary.json" if cfg.mode == "tiny" else "m9_summary.json"), summary)
        return summary

    def _summary(self, started: str) -> dict:
        root = self.cfg.root
        done = {rid: s for rid, s in self.status.items() if s.get("state") == "done"}
        l1 = []
        for path in root.glob("runs/*/l1/*/*/*.json"):
            doc = json.loads(path.read_text(encoding="utf-8"))
            l1.append(doc["l1"])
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
            "runs_not_done": {rid: s for rid, s in self.status.items() if s.get("state") != "done"},
            "elected": {rid: s.get("elected") for rid, s in done.items()},
            "l1_runs_on_disk": len(l1),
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


def _start_full(args) -> tuple[C.StudyConfig, dict]:
    params = guard(args.plan, args.lock)
    check_fixed_params(params)
    cfg = C.full_config(root=args.root or C.M9_ROOT, score_parallel=args.score_parallel,
                        max_concurrent_runs=args.max_concurrent_runs)
    env = environment_from_lock(args.lock)
    lh = launch_lock(params, cfg.root / "launch.lock.json")
    return cfg, code_info(params.test_plan_hash, lh, env)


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
                                 "max_concurrent_runs": cfg.max_concurrent_runs}) + "\n")
    try:
        summary = Launcher(cfg, backend, info).run()
    finally:
        backend.close()
    print(json.dumps({k: v for k, v in summary.items() if k != "runs_not_done"}, indent=2, default=str))
    if summary["runs_not_done"]:
        print(json.dumps({"runs_not_done": summary["runs_not_done"]}, indent=2), file=sys.stderr)
        print("Not every run finished. Fix the cause and re-run the same command: it resumes.", file=sys.stderr)
        return 1
    return 0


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
