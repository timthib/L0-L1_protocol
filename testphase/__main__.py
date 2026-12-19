"""M11 command line. See testphase/README.md for the order.

    python -m testphase freeze --fold F          # M10: retrieval check of a finished fold
    python -m testphase rehearse-synthetic       # rehearsal 2: synthetic series, fake D0, no API
    python -m testphase rehearse-teval --frameworks DIR   # rehearsal 1: T_eval, D1_score as D0
    python -m testphase lock                     # the test-phase lock (after both rehearsals)
    python -m testphase run --fold F             # the section 10 list of a frozen fold, CPU only
    python -m testphase d0-batch [--folds 1,2]   # D0, once, after every active fold is complete
    python -m testphase status                   # what is frozen, complete, locked (no scores)

Exit codes: 0 done, 1 not complete or failed check, 2 refused.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from testphase.config import M11_ROOT, SEARCH_ROOT, TPConfig
from testphase.util import Refused, mask_numbers


def _cfg(args) -> TPConfig:
    kw = {"root": args.root, "search_root": args.search_root}
    if getattr(args, "score_parallel", None):
        kw["score_parallel"] = args.score_parallel
    if getattr(args, "parallel_gate", None):
        kw["parallel_gate"] = args.parallel_gate
    return TPConfig(**kw)


def _plan_hash(args) -> str:
    from testphase.lockfile import plan_verify

    return plan_verify(args.plan, args.plan_lock, tuple(args.hash_plan_arg or ()))


def _d1_for(fold: int, roles: tuple[str, ...], cfg: TPConfig):
    from experiment.bank import fold_banks
    from pilot.runner import TaskTemplates
    from testphase.data import load_d1_books

    banks = fold_banks(fold)
    held, entries, _public = load_d1_books({role: tuple(sorted(banks[role])) for role in roles},
                                           cfg.root / "scratch" / f"f{fold}")
    return {fold: {role: TaskTemplates(held[role]) for role in roles}}, entries


def cmd_freeze(args) -> int:
    from testphase.freeze import FreezeError, freeze

    cfg = _cfg(args)
    try:
        report = freeze(cfg, args.fold)
    except FreezeError as exc:
        print(f"freeze refused: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"fold": args.fold, "status": report["status"], "counts": report["counts"],
                      "runs": len(report["runs"]), "index_sha256": report["index_sha256"],
                      "record": str(cfg.root / "freeze" / f"fold{args.fold}.json")}, indent=2))
    return 0


def cmd_run(args) -> int:
    from testphase.backend import server_backends
    from testphase.lockfile import verify_lock
    from testphase.phase import run_fold

    cfg = _cfg(args)
    plan_hash = _plan_hash(args)
    lock = verify_lock(cfg.root, plan_hash=plan_hash)
    from testphase.freeze import verify_freeze

    verify_freeze(cfg, args.fold)  # refuse before loading any data
    templates, entries = _d1_for(args.fold, ("T_test", "T_train", "T_eval"), cfg)
    l1, scorer, close = server_backends(templates)
    try:
        out = run_fold(cfg, args.fold, l1, scorer, entries,
                       preflight=lambda: {"test_plan_hash": plan_hash, "testphase_lock_sha256": lock["lock_sha256"]})
    finally:
        close()
    print(json.dumps({"fold": args.fold, "complete": out["complete"], "plan": out["plan"],
                      "done": out["result"]["done"], "failures": out["result"]["failures"][:20],
                      "reference_errors": out["reference_errors"]}, indent=2))
    return 0 if out["complete"] else 1


def cmd_d0_batch(args) -> int:
    """Everything this prints goes through mask_numbers: no D0 value can reach the terminal."""
    try:
        return _d0_batch(args)
    except Refused as exc:
        print(mask_numbers(f"d0-batch refused: {exc}"), file=sys.stderr)
        return 2
    except BaseException as exc:  # noqa: BLE001 - never let a traceback carry a value out
        print(mask_numbers(f"d0-batch failed: {type(exc).__name__}: {exc}"), file=sys.stderr)
        return 1


def _d0_batch(args) -> int:
    from experiment.bank import load_groups
    from testphase.backend import server_backends
    from testphase.d0batch import check_ready, d0_batch
    from testphase.data import load_full_task
    from testphase.lockfile import verify_lock
    from testphase.runner import ScoreStore

    cfg = _cfg(args)
    folds = tuple(int(x) for x in args.folds.split(","))
    plan_hash = _plan_hash(args)
    lock = verify_lock(cfg.root, plan_hash=plan_hash)
    check_ready(cfg, folds)  # every active fold frozen and complete, batch not yet run: before any D0 is read
    all_tasks = tuple(sorted(t for members in load_groups().values() for t in members))
    d1, d0 = {}, {}
    for task in all_tasks:
        d1[task], d0[task], _public = load_full_task(task)
    _l1, scorer, close = server_backends({})
    try:
        store = ScoreStore(cfg.root / "scores", scorer, cfg)
        summary = d0_batch(cfg, folds, store, d0, d1, all_tasks=all_tasks,
                           preflight=lambda: {"test_plan_hash": plan_hash, "testphase_lock_sha256": lock["lock_sha256"]},
                           log=lambda m: print(mask_numbers(m)))
    finally:
        close()
    print(mask_numbers(json.dumps({k: summary[k] for k in ("folds", "d7_fold3_dropped", "l1_runs", "registry",
                                                           "registry_records", "hw1_records")}, indent=2)))
    print(f"Next: python -m analysis --registry {cfg.root / 'analysis_registry'} --out <file>. Only Tim reads D0.")
    return 0


def cmd_rehearse_teval(args) -> int:
    from testphase.backend import server_backends
    from testphase.rehearse import rehearse_teval

    cfg = _cfg(args)
    templates, entries = _d1_for(args.fold, ("T_eval",), cfg)
    l1, scorer, close = server_backends(templates)
    try:
        report = rehearse_teval(cfg, args.fold, args.frameworks, args.limit, l1, scorer, entries,
                                with_references=not args.no_references)
    finally:
        close()
    print(json.dumps({k: report[k] for k in ("status", "l1_runs", "standin_models_compared", "registry_records",
                                             "problems", "tree_sha256")}, indent=2))
    return 0 if report["status"] == "pass" else 1


def cmd_rehearse_synthetic(args) -> int:
    from testphase.rehearse import rehearse_synthetic

    report = rehearse_synthetic(_cfg(args), r=args.r, s=args.s, outer_i=args.outer_i, parallel=args.parallel,
                                tasks_per_bank=args.tasks_per_bank)
    print(json.dumps({k: report[k] for k in ("status", "l1_runs", "d0_models_scored", "registry_records",
                                             "problems", "tree_sha256")}, indent=2))
    return 0 if report["status"] == "pass" else 1


def cmd_lock(args) -> int:
    from testphase.lockfile import write_lock
    from testphase.rehearse import SYNTHETIC, TEVAL, report_path

    cfg = _cfg(args)
    doc = write_lock(cfg.root, plan_hash=_plan_hash(args),
                     reports={TEVAL: report_path(cfg.root, TEVAL), SYNTHETIC: report_path(cfg.root, SYNTHETIC)})
    print(json.dumps({"lock": str(cfg.root / "testphase.lock.json"), "lock_sha256": doc["lock_sha256"],
                      "tree_sha256": doc["body"]["tree_sha256"], "test_plan_hash": doc["body"]["test_plan_hash"]},
                     indent=2))
    print("Copy lock_sha256 off the server now, before any D0 score exists.")
    return 0


def cmd_status(args) -> int:
    from testphase.lockfile import LOCK_NAME
    from testphase.util import read_json

    cfg = _cfg(args)
    out = {"root": str(cfg.root), "lock": (cfg.root / LOCK_NAME).is_file(),
           "d0_batch_done": (cfg.root / "d0_batch.done.json").is_file(), "folds": {}}
    for fold in (1, 2, 3):
        fr = cfg.root / "freeze" / f"fold{fold}.json"
        units = cfg.fold_dir(fold) / "units.json"
        n_units = len(read_json(units)["units"]) if units.is_file() else None
        n_done = sum(1 for _ in (cfg.fold_dir(fold) / "units").rglob("*.json")) if units.is_file() else 0
        out["folds"][str(fold)] = {"frozen": fr.is_file() and read_json(fr).get("status") == "pass",
                                   "units": n_units, "units_done": n_done,
                                   "complete": (cfg.fold_dir(fold) / "done.json").is_file()}
    print(json.dumps(out, indent=2))
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m testphase", description="M10 freeze and M11 test phase.")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp, plan: bool = False, pools: bool = False):
        sp.add_argument("--root", type=Path, default=M11_ROOT, help=f"test-phase root (default {M11_ROOT})")
        sp.add_argument("--search-root", type=Path, default=SEARCH_ROOT, help=f"frozen M9 root (default {SEARCH_ROOT})")
        if plan:
            sp.add_argument("--plan", type=Path, default=None, help="passed to m8.hash_plan verify")
            sp.add_argument("--plan-lock", type=Path, default=None, help="passed to m8.hash_plan verify as --lock")
            sp.add_argument("--hash-plan-arg", action="append", help="extra argument for m8.hash_plan verify")
        if pools:
            sp.add_argument("--score-parallel", type=int, default=None, help="scoring jobs at once (default 32)")
            sp.add_argument("--parallel-gate", type=int, default=None, help="L1 runs at once (default 35)")

    sp = sub.add_parser("freeze", help="M10 retrieval check of one fold")
    sp.add_argument("--fold", type=int, required=True, choices=(1, 2, 3))
    common(sp)
    sp.set_defaults(func=cmd_freeze)

    sp = sub.add_parser("run", help="the section 10 list of one frozen fold (D1 only, CPU only)")
    sp.add_argument("--fold", type=int, required=True, choices=(1, 2, 3))
    common(sp, plan=True, pools=True)
    sp.set_defaults(func=cmd_run)

    sp = sub.add_parser("d0-batch", help="score D0 once for every active fold; never prints a D0 value")
    sp.add_argument("--folds", default="1,2,3", help="1,2,3 or, under the D-7 fallback, 1,2")
    common(sp, plan=True, pools=True)
    sp.set_defaults(func=cmd_d0_batch)

    sp = sub.add_parser("rehearse-teval", help="rehearsal 1: T_eval tasks, D1_score standing in for D0")
    sp.add_argument("--frameworks", type=Path, required=True, help="directory holding the pilot's fold-1 frameworks")
    sp.add_argument("--fold", type=int, default=1, choices=(1, 2, 3))
    sp.add_argument("--limit", type=int, default=2, help="number of frameworks (default 2)")
    sp.add_argument("--no-references", action="store_true", help="skip GBM and HW-1 on one T_eval task")
    common(sp, pools=True)
    sp.set_defaults(func=cmd_rehearse_teval)

    sp = sub.add_parser("rehearse-synthetic", help="rehearsal 2: synthetic series, fake D0, no API, no data")
    sp.add_argument("--r", type=int, default=2)
    sp.add_argument("--s", type=int, default=2)
    sp.add_argument("--outer-i", type=int, default=5)
    sp.add_argument("--parallel", type=int, default=8)
    sp.add_argument("--tasks-per-bank", type=int, default=None, help="cut the fake search (quick checks; the lock refuses it)")
    common(sp)
    sp.set_defaults(func=cmd_rehearse_synthetic)

    sp = sub.add_parser("lock", help="write testphase.lock.json (after both rehearsals pass)")
    common(sp, plan=True)
    sp.set_defaults(func=cmd_lock)

    sp = sub.add_parser("status", help="frozen / complete / locked, per fold (no scores)")
    common(sp)
    sp.set_defaults(func=cmd_status)
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "d0-batch":
        return args.func(args)
    try:
        return args.func(args)
    except Refused as exc:
        print(f"{args.command} refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
