"""Exploratory run X1: the election's rival candidates on the test tasks, scored on D0.

Not part of the hashed plan. The plan (methodology B.5) cut this picture before the hash for cost:
"the percentile of L1* among all handed-over frameworks re-run on T_test". It is run after the
sealed analysis was read, so every number it gives is EXPLORATORY. See PLAN.md beside this file,
which fixes what is run, what is computed and how it is read before the run starts.

What runs. For every frozen search run r (72 = 3 arms x 3 folds x 8), the n_E = 4 frameworks it
handed over to the election are H(r). The elected one, L1*(r), already has T_test units in the
test phase. Each other member of H(r) is run on the fold's 5 T_test tasks with the run's S = 3
seeds, exactly as the test phase ran L1*(r): the same locked `testphase/` code (Executor,
scoring on D1_sel and D1_score, then D0 in one batch), a fresh L1 run per (framework, task, seed).
A unit the test phase already ran (an RQ4 point that is also a rival) is reused, not re-run.

It never changes the frozen search root or the test-phase root (`m11c`): both are only read.
Everything it writes goes under its own root. It never prints a D0 value.

    python rivals.py check  ...            # no API, no D0: plan hash, lock, freezes, list, disk
    python rivals.py run --fold F ...      # L1 runs + D1 scoring of the fold's new rival units
    python rivals.py run --fold F --limit 3 ...   # canary: only the first 3 units of the fold
    python rivals.py status ...            # counts only
    python rivals.py d0 ...                # once, after the three folds are complete; masked output

Run it from the repository checkout the test phase used (PYTHONPATH=.), so that `testphase/`
verifies against the test-phase lock. Exit codes: 0 done, 1 not complete or a failed check, 2 refused.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import statistics
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

VERSION = 1
FOLDS = (1, 2, 3)
PURPOSE = "rival"
BOOT_DRAWS = 10000
BOOT_SEED = 20261229
DONE_D0 = "d0.done.json"


@dataclass(frozen=True)
class Roots:
    root: Path         # this run's root (written)
    m11: Path          # the test-phase root (read only)
    search: Path       # the frozen search root (read only)


def tp_cfg(root: Path, search: Path, **kw):
    from testphase.config import TPConfig

    return TPConfig(root=root, search_root=search, **kw)


# ---------------------------------------------------------------------------------------------
# The unit list
# ---------------------------------------------------------------------------------------------

def handed_over(run) -> list[str]:
    names = list(run.result.get("handed_over") or run.election.get("handed_over") or [])
    if not names:
        raise RuntimeError(f"{run.run_id}: no handed-over list in the frozen records")
    return names


def m11_units(m11: Path, fold: int) -> dict[tuple, dict]:
    """key -> unit dict of the test phase's finished list for the fold (checked against done.json)."""
    from testphase.util import read_json, sha256_file

    done = read_json(m11 / f"fold{fold}" / "done.json")
    path = m11 / f"fold{fold}" / "units.json"
    if sha256_file(path) != done["units_sha256"]:
        raise RuntimeError(f"fold {fold}: the test phase's unit list changed after it was completed")
    out = {}
    for u in read_json(path)["units"]:
        out[(u["run_id"], u["name"], u["task"], int(u["seed"]))] = u
    return out


def fold_lists(roots: Roots, fold: int, runs=None):
    """(new units to run, reused test-phase units, elected test-phase units, candidates per run)."""
    from testphase.freeze import frozen_runs
    from testphase.plan import Unit, _units_for, role_tasks

    m11cfg = tp_cfg(roots.m11, roots.search)
    runs = frozen_runs(m11cfg, fold) if runs is None else runs
    t_test = role_tasks(fold, "T_test")
    done_units = m11_units(roots.m11, fold)
    new, reused, elected_units, candidates = [], [], [], {}
    for run in runs:
        elected = str(run.result["elected"])
        names = handed_over(run)
        if elected not in names:
            raise RuntimeError(f"{run.run_id}: the elected framework is not in its hand-over list")
        candidates[run.run_id] = {"arm": run.arm, "fold": run.fold, "run_index": run.run_index,
                                  "elected": elected, "names": names}
        for unit in _units_for(run, elected, "T_test", t_test, "elected"):
            if unit.key not in done_units:
                raise RuntimeError(f"{run.run_id}: an elected T_test unit is missing from the test phase")
            elected_units.append(unit)
        for name in names:
            if name == elected:
                continue
            for unit in _units_for(run, name, "T_test", t_test, PURPOSE):
                if unit.key in done_units:
                    reused.append(unit)
                else:
                    new.append(Unit(**dict(asdict(unit), purposes=(PURPOSE,), rq2=False)))
    return new, reused, elected_units, candidates


def write_units(roots: Roots, fold: int, new, reused, elected_units, candidates) -> Path:
    from testphase.util import atomic_write_json, read_json

    path = roots.root / f"fold{fold}" / "units.json"
    doc = {"version": VERSION, "fold": fold, "candidates": candidates,
           "new": [u.as_dict() for u in new], "reused": [u.as_dict() for u in reused],
           "elected": [u.as_dict() for u in elected_units]}
    if path.exists():
        if read_json(path) != doc:
            raise RuntimeError(f"fold {fold}: the rival list differs from the one already started")
        return path
    atomic_write_json(path, doc)
    return path


# ---------------------------------------------------------------------------------------------
# Checks (no API, no D0)
# ---------------------------------------------------------------------------------------------

def common_checks(roots: Roots, plan: Path | None, plan_lock: Path | None) -> dict:
    from testphase.freeze import verify_freeze
    from testphase.lockfile import plan_verify, verify_lock

    if roots.root.resolve() in (roots.m11.resolve(), roots.search.resolve()):
        raise RuntimeError("the rival root must be a new directory, not the test-phase or search root")
    plan_hash = plan_verify(plan, plan_lock)
    lock = verify_lock(roots.m11, plan_hash=plan_hash)
    m11cfg = tp_cfg(roots.m11, roots.search)
    freezes = {}
    for fold in FOLDS:
        freezes[str(fold)] = verify_freeze(m11cfg, fold)["index_sha256"]
        if not (roots.m11 / f"fold{fold}" / "done.json").is_file():
            raise RuntimeError(f"test-phase fold {fold} is not complete")
    if not (roots.m11 / "d0_batch.done.json").is_file():
        raise RuntimeError("the test phase's D0 batch has not run; this run comes after it")
    return {"test_plan_hash": plan_hash, "testphase_lock_sha256": lock["lock_sha256"],
            "testphase_tree_sha256": lock["body"]["tree_sha256"], "freeze_index_sha256": freezes}


def cmd_check(args, roots: Roots) -> int:
    from testphase.util import atomic_write_json, now_utc

    checks = common_checks(roots, args.plan, args.plan_lock)
    counts = {}
    for fold in FOLDS:
        new, reused, elected_units, cands = fold_lists(roots, fold)
        counts[str(fold)] = {"runs": len(cands), "rival_frameworks": sum(len(c["names"]) - 1 for c in cands.values()),
                             "new_units": len(new), "reused_units": len(reused), "elected_units": len(elected_units)}
    roots.root.mkdir(parents=True, exist_ok=True)
    free_gb = shutil.disk_usage(roots.root).free / 1e9
    out = {"version": VERSION, "checks": checks, "counts": counts,
           "new_units_total": sum(c["new_units"] for c in counts.values()),
           "disk_free_gb": round(free_gb, 1), "disk_ok": free_gb >= args.min_free_gb, "checked_utc": now_utc()}
    atomic_write_json(roots.root / "check.json", out)
    print(json.dumps(out, indent=2))
    print("CHECK PASS" if out["disk_ok"] else f"CHECK FAIL: less than {args.min_free_gb} GB free")
    return 0 if out["disk_ok"] else 1


# ---------------------------------------------------------------------------------------------
# The L1 runs (D1 only)
# ---------------------------------------------------------------------------------------------

def run_fold(roots: Roots, fold: int, l1_backend, scorer, entries: dict, *, limit: int | None = None,
             parallel_gate: int = 35, score_parallel: int = 32, sleep=None, runs=None, log=print) -> dict:
    from testphase.runner import Executor, ScoreStore

    new, reused, elected_units, cands = fold_lists(roots, fold, runs)
    write_units(roots, fold, new, reused, elected_units, cands)
    todo = new if limit is None else new[:limit]
    cfg = tp_cfg(roots.root, roots.search, parallel_gate=parallel_gate, score_parallel=score_parallel)
    store = ScoreStore(roots.root / "scores", scorer, cfg, sleep)
    ex = Executor(cfg, l1_backend, store, entries, roots.root / f"fold{fold}" / "units", scope=f"x{fold}",
                  run_prefix="x1", sleep=sleep)
    log(f"fold {fold}: {len(new)} new rival units ({len(reused)} reused from the test phase); running {len(todo)}")
    result = ex.run(todo)
    done_all = sum(1 for u in new if ex.doc_path(u).exists())
    complete = done_all == len(new) and not result["failures"] and not result["aborted"]
    if complete:
        from testphase.util import atomic_write_json, now_utc

        atomic_write_json(roots.root / f"fold{fold}" / "done.json",
                          {"fold": fold, "new_units": len(new), "finished_utc": now_utc()})
    return {"fold": fold, "new_units": len(new), "done": done_all, "ran_now": result["new"],
            "failures": result["failures"], "aborted": result["aborted"], "complete": complete}


def cmd_run(args, roots: Roots) -> int:
    from testphase.__main__ import _d1_for
    from testphase.backend import server_backends

    common_checks(roots, args.plan, args.plan_lock)
    templates, entries = _d1_for(args.fold, ("T_test",), tp_cfg(roots.root, roots.search))
    l1, scorer, close = server_backends(templates)
    try:
        out = run_fold(roots, args.fold, l1, scorer, entries, limit=args.limit,
                       parallel_gate=args.parallel_gate, score_parallel=args.score_parallel)
    finally:
        close()
    if args.limit is not None:
        units = json.loads((roots.root / f"fold{args.fold}" / "units.json").read_text())["new"][:args.limit]
        out["canary"] = []
        for u in units:
            p = roots.root / f"fold{args.fold}" / "units" / f"{u['run_id']}/{u['framework_hash'][:16]}-{u['name']}/{u['task']}-s{u['seed']}.json"
            if p.is_file():
                l1doc = json.loads(p.read_text())["l1"]
                out["canary"].append({k: l1doc.get(k) for k in ("status", "stop", "error", "iterations_completed",
                                                                "llm_calls", "tokens", "wall_s", "sandbox_uid")})
    print(json.dumps(out, indent=2))
    return 0 if (out["complete"] or (args.limit is not None and not out["failures"] and not out["aborted"])) else 1


def cmd_status(args, roots: Roots) -> int:
    out = {}
    for fold in FOLDS:
        path = roots.root / f"fold{fold}" / "units.json"
        if not path.is_file():
            out[str(fold)] = {"started": False}
            continue
        doc = json.loads(path.read_text())
        done = sum(1 for _ in (roots.root / f"fold{fold}" / "units").rglob("*.json")) if (roots.root / f"fold{fold}" / "units").is_dir() else 0
        out[str(fold)] = {"started": True, "new_units": len(doc["new"]), "done": done,
                          "complete": (roots.root / f"fold{fold}" / "done.json").is_file()}
    out["d0_done"] = (roots.root / DONE_D0).is_file()
    print(json.dumps(out, indent=2))
    return 0


# ---------------------------------------------------------------------------------------------
# D0 and the exploratory summary (values only in files, never printed)
# ---------------------------------------------------------------------------------------------

def unit_j0(records: list[tuple[dict, dict]]) -> tuple[float, float]:
    """(J_0, P) of one (framework, task) from its checkpoint records over seeds, with the
    analysis code's rules: a failed or missing checkpoint scores -log 2; mean over checkpoints
    (J_0) or the last one (P); median over seeds."""
    from analysis.stats import aggregate_seeds, checkpoint_score

    by_seed: dict[int, list[tuple[int, float]]] = {}
    for fields, payload in records:
        if not payload.get("selected"):
            continue
        by_seed.setdefault(int(fields["seed"]), []).append(
            (int(fields["checkpoint"]), checkpoint_score(bool(payload["failed"]), payload.get("s_d0"))))
    seeds = {k: [v for _c, v in sorted(rows)] for k, rows in by_seed.items()}
    return aggregate_seeds(seeds, "mean"), aggregate_seeds(seeds, "last")


def spearman(xs: list[float], ys: list[float]) -> float | None:
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2.0
            i = j + 1
        return r
    if len(xs) < 3:
        return None
    rx, ry = ranks(xs), ranks(ys)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return None if den == 0 else num / den


def run_summary(cand: dict, j0: dict[str, float], p: dict[str, float], j_eval: dict[str, float]) -> dict:
    """Per run: the elected framework against its rivals, all on the same 5 test tasks (mean of J_0 over them)."""
    el = cand["elected"]
    rivals = [n for n in cand["names"] if n != el]
    below = sum(1 for n in rivals if j0[n] < j0[el])
    ties = sum(1 for n in rivals if j0[n] == j0[el])
    best = max(cand["names"], key=lambda n: j0[n])
    names = list(cand["names"])
    return {
        "arm": cand["arm"], "fold": cand["fold"], "run_index": cand["run_index"], "elected": el,
        "candidates": {n: {"j0_test": j0[n], "p_test": p[n], "j_sel_eval": j_eval.get(n)} for n in names},
        "pi_frame": (below + 0.5 * ties) / len(rivals) if rivals else None,
        "elected_is_best": j0[el] >= j0[best],
        "regret": j0[best] - j0[el],
        "rival_mean_gap": j0[el] - statistics.fmean(j0[n] for n in rivals) if rivals else None,
        "spearman_eval_vs_test": spearman([j_eval.get(n, float("nan")) for n in names], [j0[n] for n in names])
        if all(j_eval.get(n) is not None for n in names) else None,
    }


def boot_ci(values: list[float]) -> tuple[float, float] | None:
    if len(values) < 2:
        return None
    rng = random.Random(BOOT_SEED)
    means = sorted(statistics.fmean(rng.choice(values) for _ in values) for _ in range(BOOT_DRAWS))
    return means[int(0.025 * BOOT_DRAWS)], means[int(0.975 * BOOT_DRAWS) - 1]


def arm_summary(runs: list[dict]) -> dict:
    out = {"runs": len(runs)}
    for key in ("pi_frame", "regret", "rival_mean_gap", "spearman_eval_vs_test"):
        vals = [r[key] for r in runs if r[key] is not None]
        out[key] = {"mean": statistics.fmean(vals) if vals else None, "ci95_runs": boot_ci(vals), "n": len(vals)}
    out["share_elected_best"] = statistics.fmean(1.0 if r["elected_is_best"] else 0.0 for r in runs) if runs else None
    out["fold_means"] = {}
    for fold in sorted({r["fold"] for r in runs}):
        sub = [r for r in runs if r["fold"] == fold]
        out["fold_means"][str(fold)] = {
            key: (statistics.fmean(v) if (v := [r[key] for r in sub if r[key] is not None]) else None)
            for key in ("pi_frame", "regret", "rival_mean_gap")}
    return out


def d0_and_summary(roots: Roots, store, d0_entries: dict, *, score_parallel: int = 32, folds=FOLDS,
                   log=print) -> dict:
    from testphase import records as R
    from testphase.d0batch import score_d0, write_registry
    from testphase.plan import unit_from_dict
    from testphase.util import atomic_write_json, now_utc, read_json

    if (roots.root / DONE_D0).exists():
        raise RuntimeError("the rival D0 step already ran")
    docs: list[dict] = []
    cands: dict[str, dict] = {}
    for fold in folds:
        if not (roots.root / f"fold{fold}" / "done.json").is_file():
            raise RuntimeError(f"rival fold {fold} is not complete")
        ulist = read_json(roots.root / f"fold{fold}" / "units.json")
        cands.update(ulist["candidates"])
        for u in ulist["new"]:
            docs.append(read_json(roots.root / f"fold{fold}" / "units" / unit_from_dict(u).rel_path))
        for u in ulist["reused"] + ulist["elected"]:
            docs.append(read_json(roots.m11 / f"fold{fold}" / "units" / unit_from_dict(u).rel_path))
    wanted = [(d0_entries[d["unit"]["task"]], {"code": code}) for d in docs for code in R.d0_codes(d).values()]
    d0 = score_d0(store, wanted, score_parallel)
    log(f"rival D0: {len(d0)} models scored")
    rows, per_fw_task = [], {}
    for d in docs:
        task = d["unit"]["task"]
        recs = R.checkpoint_records(d, {sha: d0[(task, sha)] for sha in R.d0_codes(d)})
        recs = [(f, p) for f, p in recs if p.get("selected")]  # the RQ2 extra models are not needed here
        rows.extend(recs)
        per_fw_task.setdefault((d["unit"]["run_id"], d["unit"]["name"], task), []).extend(recs)
    n_rows = write_registry(roots.root / "rivals_registry", rows)

    runs_out = {}
    for rid, cand in cands.items():
        j0, p = {}, {}
        for name in cand["names"]:
            tasks = sorted({t for (r, n, t) in per_fw_task if r == rid and n == name})
            vals = [unit_j0(per_fw_task[(rid, name, t)]) for t in tasks]
            if len(tasks) != 5:
                raise RuntimeError(f"{rid} {name}: {len(tasks)} test tasks, expected 5")
            j0[name] = statistics.fmean(v[0] for v in vals)
            p[name] = statistics.fmean(v[1] for v in vals)
        fold = cand["fold"]
        el_path = roots.search / "runs" / rid / "election.json"
        eval_recs = read_json(el_path).get("eval_records", {}) if el_path.is_file() else {}
        j_eval = {n: eval_recs.get(n, {}).get("j_sel") for n in cand["names"]}
        runs_out[rid] = run_summary(cand, j0, p, j_eval)
        runs_out[rid]["fold"] = fold
    arms = {}
    for arm in sorted({r["arm"] for r in runs_out.values()}):
        arms[arm] = arm_summary([r for r in runs_out.values() if r["arm"] == arm])
    summary = {"version": VERSION, "label": "EXPLORATORY (chosen after the sealed analysis was read)",
               "runs": runs_out, "arms": arms, "registry_records": n_rows, "finished_utc": now_utc()}
    atomic_write_json(roots.root / "rivals_summary.json", summary)
    atomic_write_json(roots.root / DONE_D0, {"registry_records": n_rows, "runs": len(runs_out),
                                             "finished_utc": summary["finished_utc"]})
    return summary


def cmd_d0(args, roots: Roots) -> int:
    from testphase.util import mask_numbers

    try:
        from experiment.bank import load_groups
        from testphase.backend import server_backends
        from testphase.data import load_full_task
        from testphase.runner import ScoreStore

        common_checks(roots, args.plan, args.plan_lock)
        tasks = sorted(t for members in load_groups().values() for t in members)
        d0 = {}
        for task in tasks:
            _d1, d0[task], _pub = load_full_task(task)
        _l1, scorer, close = server_backends({})
        try:
            store = ScoreStore(roots.root / "scores", scorer, tp_cfg(roots.root, roots.search, score_parallel=args.score_parallel))
            s = d0_and_summary(roots, store, d0, score_parallel=args.score_parallel, log=lambda m: print(mask_numbers(m)))
        finally:
            close()
        print(mask_numbers(json.dumps({"runs": len(s["runs"]), "registry_records": s["registry_records"],
                                       "summary": str(roots.root / "rivals_summary.json")})))
        print("Values are in rivals_summary.json. Only Tim reads them.")
        return 0
    except BaseException as exc:  # noqa: BLE001 - never let a traceback carry a value out
        print(mask_numbers(f"rival d0 failed: {type(exc).__name__}: {exc}"), file=sys.stderr)
        return 1


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="rivals.py", description="Exploratory run X1: rival candidates on T_test.")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp):
        sp.add_argument("--root", type=Path, required=True, help="this run's root (new directory)")
        sp.add_argument("--m11-root", type=Path, required=True, help="the test-phase root (read only)")
        sp.add_argument("--search-root", type=Path, required=True, help="the frozen search root (read only)")
        sp.add_argument("--plan", type=Path, default=None)
        sp.add_argument("--plan-lock", type=Path, default=None)

    sp = sub.add_parser("check"); common(sp)
    sp.add_argument("--min-free-gb", type=float, default=20.0)
    sp.set_defaults(func=cmd_check)
    sp = sub.add_parser("run"); common(sp)
    sp.add_argument("--fold", type=int, required=True, choices=FOLDS)
    sp.add_argument("--limit", type=int, default=None, help="canary: run only the first N new units")
    sp.add_argument("--parallel-gate", type=int, default=35)
    sp.add_argument("--score-parallel", type=int, default=32)
    sp.set_defaults(func=cmd_run)
    sp = sub.add_parser("status"); common(sp)
    sp.set_defaults(func=cmd_status)
    sp = sub.add_parser("d0"); common(sp)
    sp.add_argument("--score-parallel", type=int, default=32)
    sp.set_defaults(func=cmd_d0)
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    roots = Roots(root=args.root, m11=args.m11_root, search=args.search_root)
    if args.command == "d0":
        return args.func(args, roots)
    try:
        return args.func(args, roots)
    except Exception as exc:  # noqa: BLE001
        print(f"{args.command} refused: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
