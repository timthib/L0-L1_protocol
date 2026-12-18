"""`testphase run --fold F`: the section 10 list of one frozen fold, scored on D1_sel and D1_score.

Contract (test plan, section 10): inputs are the frozen registry and the plan's lock file; it
refuses unless the fold's M10 retrieval check passed and `python -m m8.hash_plan verify` passes
(and, section 5, unless the test-phase lock verifies). It never loads D0. When every unit and the
fold's references are done it writes `<root>/fold<F>/done.json`, which the D0 batch requires.
"""

from __future__ import annotations

from typing import Callable

from testphase.config import TPConfig
from testphase.freeze import frozen_runs, verify_freeze
from testphase.plan import fold_units, role_tasks, summary
from testphase.references import ensure_references
from testphase.runner import Executor, ScoreStore
from testphase.util import Refused, atomic_write_json, now_utc, read_json, sha256_file


def write_units(cfg: TPConfig, fold: int, units, freeze_index: str) -> None:
    path = cfg.fold_dir(fold) / "units.json"
    doc = {"fold": fold, "freeze_index_sha256": freeze_index, "units": [u.as_dict() for u in units]}
    if path.exists():
        old = read_json(path)
        if old != doc:
            raise Refused(f"fold {fold}: the section 10 list differs from the one already started")
        return
    atomic_write_json(path, doc)


def run_fold(cfg: TPConfig, fold: int, l1_backend, scorer, entries: dict[str, dict], *,
             preflight: Callable[[], dict] | None = None, sleep: Callable[[float], None] | None = None,
             log: Callable[[str], None] = print) -> dict:
    checks = preflight() if preflight is not None else {}
    report = verify_freeze(cfg, fold)
    runs = frozen_runs(cfg, fold, report)
    units = fold_units(cfg, fold, runs)
    write_units(cfg, fold, units, report["index_sha256"])
    plan = summary(units)
    log(f"fold {fold}: {plan['l1_runs']} test-phase L1 runs ({plan['by_purpose']}), "
        f"{plan['frameworks']} frameworks")
    store = ScoreStore(cfg.root / "scores", scorer, cfg, sleep)
    executor = Executor(cfg, l1_backend, store, entries, cfg.fold_dir(fold) / "units", scope=f"f{fold}", sleep=sleep)
    result = executor.run(units)
    ref_errors = []
    if not result["aborted"]:
        try:
            ensure_references(cfg.root, entries, role_tasks(fold, "T_test", cfg.tasks_limit), store)
        except Exception as exc:  # noqa: BLE001 - reported; the fold is then not complete
            ref_errors.append(type(exc).__name__)
    complete = not result["failures"] and not ref_errors and result["done"] == len(units)
    out = {"fold": fold, "plan": plan, "result": result, "reference_errors": ref_errors, "complete": complete}
    if complete:
        done = {"fold": fold, "units_sha256": sha256_file(cfg.fold_dir(fold) / "units.json"), "n_units": len(units),
                "plan": plan, "freeze_index_sha256": report["index_sha256"], "preflight": checks,
                "finished_utc": now_utc()}
        atomic_write_json(cfg.fold_dir(fold) / "done.json", done)
        log(f"fold {fold}: complete ({len(units)} L1 runs)")
    else:
        log(f"fold {fold}: not complete ({result['done']} of {len(units)} done, "
            f"{len(result['failures'])} failed). Fix the cause and run the same command: it resumes.")
    return out
