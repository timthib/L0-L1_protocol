"""Experiment runner scaffold for M9: 3 arms x 3 folds x R runs.

STATUS: scaffold. Planning, the hash guard, the Singapore check, hand-over and election logic are
here and tested. Production execution is NOT wired: `--execute` raises after the guard passes.
Nothing in this module starts a search, calls the LLM, or reads data.

Guard (every entry point, dry run included):
1. `m8/test_plan.lock.json` exists and `m8.hash_plan.verify_lock` passes (plan and pinned code
   unchanged since the hash);
2. env `TEST_PLAN_HASH` equals the lock's hash;
3. env `DASHSCOPE_BASE_URL`, if set, is the Singapore endpoint.
R, S and the seed list come from the hashed plan, never from the command line.

Data seal: a fold's T_test clusters are listed for bookkeeping only. The search uses T_train;
the election uses T_eval; T_test and D0 belong to the test phase (M11), which is not here.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from harness.selection import Candidate, elect, handover
from m8.hash_plan import LOCK, LockError, verify_lock
from m8.hashing import REPO

PLAN = REPO / "m8" / "test_plan.md"
CLUSTERS = REPO / "clusters_assigment" / "cluster_assignment.json"
SINGAPORE = "https://dashscope-intl.aliyuncs.com/"

ARMS: tuple[str, ...] = ("l0", "no_feedback", "independent")
# B.2 fold table: (T_train, T_eval, T_test) groups.
FOLDS: dict[int, tuple[str, str, str]] = {1: ("A", "B", "C"), 2: ("B", "C", "A"), 3: ("C", "A", "B")}
N_E = 4
I_CAP = 10


class GuardError(RuntimeError):
    pass


@dataclass(frozen=True)
class PlanParams:
    r: int
    s: int
    seeds: tuple[int, ...]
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
    paired_with: str | None = None  # independent sampling spends the paired L0 run's cost
    test_clusters_not_loaded: tuple[str, ...] = field(default=())


# --- guard -----------------------------------------------------------------------------------

def _parse_plan(text: str) -> tuple[int, int, tuple[int, ...]]:
    m_r = re.search(r"^\| R, runs per arm per fold \| \*\*(\d+)\*\*", text, re.MULTILINE)
    m_s = re.search(r"^\| S, seeds per evaluation \| \*\*(\d+)\*\*, seeds ([0-9, ]+) \|", text, re.MULTILINE)
    if not m_r or not m_s:
        raise GuardError("could not read R, S and seeds from the hashed plan")
    seeds = tuple(int(x) for x in m_s.group(2).replace(" ", "").split(",") if x)
    s = int(m_s.group(1))
    if len(seeds) != s:
        raise GuardError(f"plan says S={s} but lists {len(seeds)} seeds")
    return int(m_r.group(1)), s, seeds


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
    r, s, seeds = _parse_plan(plan.read_text(encoding="utf-8"))
    return PlanParams(r=r, s=s, seeds=seeds, test_plan_hash=digest)


# --- plan ------------------------------------------------------------------------------------

def load_groups(path: Path = CLUSTERS) -> dict[str, tuple[str, ...]]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    return {k: tuple(v) for k, v in doc["groups"].items()}


def plan_jobs(params: PlanParams, groups: dict[str, tuple[str, ...]] | None = None) -> list[RunJob]:
    """Every (fold, run, arm). L0 is listed before its paired independent run.

    Seeds: every run reuses the plan's seed list (open question Q-M8-SEEDS).
    """
    groups = groups or load_groups()
    jobs: list[RunJob] = []
    for fold, (g_train, g_eval, g_test) in FOLDS.items():
        for r in range(1, params.r + 1):
            l0_id = f"m9-f{fold}-l0-r{r}"
            for arm in ARMS:
                jobs.append(RunJob(
                    fold=fold, arm=arm, run_index=r, seeds=params.seeds,
                    t_train=groups[g_train], t_eval=groups[g_eval],
                    run_id=f"m9-f{fold}-{arm}-r{r}",
                    paired_with=l0_id if arm == "independent" else None,
                    test_clusters_not_loaded=groups[g_test],
                ))
    return jobs


def l1_run_count(params: PlanParams, n: int = 4) -> int:
    """B.6 planning count at n = 4: per run n*S*(I*5 + 5)."""
    return len(ARMS) * len(FOLDS) * params.r * n * params.s * (I_CAP * 5 + 5)


# --- protocol steps 5-7 (pure) -------------------------------------------------------------

def handover_and_elect(frameworks: list[dict], j_sel_eval: dict[str, float]) -> tuple[list[str], str]:
    """Step 5 hand-over (top n_E by J_sel on T_train, all iterations) and step 7 election.

    `frameworks` rows: id, j_sel_train, iteration, position, eval_cost (0 when unknown).
    `j_sel_eval`: J_sel on T_eval for the handed-over ids (computed by the harness in step 6).
    """
    train = [Candidate(id=f["id"], score=float(f["j_sel_train"]), cost=float(f.get("eval_cost", 0.0)),
                       iteration=int(f["iteration"]), position=int(f["position"])) for f in frameworks]
    top = handover(train, N_E)
    missing = [c.id for c in top if c.id not in j_sel_eval]
    if missing:
        raise ValueError(f"T_eval J_sel missing for handed-over frameworks {missing}")
    evals = [Candidate(id=c.id, score=float(j_sel_eval[c.id]), cost=c.cost,
                       iteration=c.iteration, position=c.position) for c in top]
    return [c.id for c in top], elect(evals).id


# --- execution (not wired) -----------------------------------------------------------------

NOT_WIRED = """\
Production execution is not wired. Missing before M9 can start:
- a T_eval loader for folds 1-3 (pilot/bank.py loads only Fold 1 T_train) that never opens D0;
- the no-feedback arm in the outer loop (pilot/runner.py runs L0 and independent only);
- steps 6-7: full T_1 x S runs of the n_E handed-over frameworks on T_eval, then the election;
- best-so-far checkpoint scoring (pilot/checkpoint_fidelity.py) used by the search scorer;
- the run registry written for monitor/ and the RQ4 points L1*(r, T(c));
- daily off-server copies (hashes, plan, registry index).
"""


def execute(jobs: list[RunJob], params: PlanParams) -> None:
    raise NotImplementedError(NOT_WIRED)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="M9 search runner (scaffold). Dry run by default.")
    p.add_argument("--plan", type=Path, default=PLAN)
    p.add_argument("--lock", type=Path, default=LOCK)
    p.add_argument("--execute", action="store_true", help="not wired; refuses after the guard")
    args = p.parse_args(argv)
    try:
        params = guard(args.plan, args.lock)
    except GuardError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    jobs = plan_jobs(params)
    print(json.dumps({
        "test_plan_hash": params.test_plan_hash,
        "r": params.r, "s": params.s, "seeds": list(params.seeds),
        "runs": len(jobs), "l1_runs_planned": l1_run_count(params),
        "first_jobs": [asdict(j) for j in jobs[:3]],
    }, indent=2))
    if args.execute:
        try:
            execute(jobs, params)
        except NotImplementedError as exc:
            print(str(exc), file=sys.stderr)
            return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
