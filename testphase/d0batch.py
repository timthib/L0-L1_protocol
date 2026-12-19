"""The one D0 batch (test plan, section 10): after the last active fold's test-phase runs end,
score D0 once, for every fold, and write the registry `analysis/` reads.

It refuses unless every active fold (1-3, or 1-2 under the D-7 fallback) is frozen and complete,
and it runs once: a finished batch leaves `d0_batch.done.json`, and a second call refuses. A batch
that crashed part-way resumes from its cached D0 results (it is still the same, single batch).

It never prints a D0 value. What it prints and logs is counts, paths and hashes; error text is
passed through `mask_numbers`. D0 values live only in `<root>/scores/d0/` and in the registry.
"""

from __future__ import annotations

import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

from harness.registry import Registry
from testphase import records as R
from testphase.config import ACTIVE_FOLD_SETS, TPConfig, hw1_seeds
from testphase.freeze import framework_rows, frozen_runs, verify_freeze
from testphase.plan import Unit, role_tasks, unit_from_dict
from testphase.references import ensure_references, models_for_d0, ref_path
from testphase.runner import ScoreStore, model_key
from testphase.util import Refused, atomic_write_json, now_utc, read_json, sha256_file, sha256_obj

D0_SCOPE = "d0"
DONE = "d0_batch.done.json"
REGISTRY = "analysis_registry"
HW1_REGISTRY = "hw1_registry"


def fold_done_path(cfg: TPConfig, fold: int) -> Path:
    return cfg.fold_dir(fold) / "done.json"


def load_fold_units(cfg: TPConfig, fold: int) -> tuple[list[Unit], list[dict]]:
    """The fold's unit list and unit documents, checked against the fold's done record."""
    done_path = fold_done_path(cfg, fold)
    if not done_path.is_file():
        raise Refused(f"fold {fold} is not complete: its test-phase runs have not all finished")
    done = read_json(done_path)
    units_path = cfg.fold_dir(fold) / "units.json"
    if not units_path.is_file() or sha256_file(units_path) != done["units_sha256"]:
        raise Refused(f"fold {fold}: the unit list changed after the fold was marked complete")
    units = [unit_from_dict(u) for u in read_json(units_path)["units"]]
    docs = []
    for unit in units:
        path = cfg.fold_dir(fold) / "units" / unit.rel_path
        if not path.is_file():
            raise Refused(f"fold {fold}: a finished unit record is missing")
        docs.append(read_json(path))
    return units, docs


def write_registry(path: Path, rows: list[tuple[dict, dict]]) -> int:
    """Write a fresh registry in one step (a temporary directory, then a rename)."""
    tmp = path.with_name(path.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    reg = Registry(tmp)
    for fields, payload in rows:
        reg.save_model(fields, payload)
    if path.exists():
        shutil.rmtree(path)
    tmp.rename(path)
    return len(rows)


def score_d0(store: ScoreStore, wanted: list[tuple[dict, dict]], parallel: int) -> dict[tuple[str, str], dict]:
    """(task, model key) -> D0 result for each (D0 entry, model)."""
    unique = {}
    for entry, model in wanted:
        unique[(entry["name"], model_key(model))] = (entry, model)
    keys = list(unique)
    with ThreadPoolExecutor(max_workers=max(1, parallel), thread_name_prefix="tp-d0") as pool:
        results = list(pool.map(lambda k: store.get(unique[k][0], "d0", unique[k][1], D0_SCOPE), keys))
    return dict(zip(keys, results))


def unit_rows(docs: list[dict], d0: dict[tuple[str, str], dict]) -> list[tuple[dict, dict]]:
    rows = []
    for doc in docs:
        task = doc["unit"]["task"]
        by_sha = {sha: d0[(task, sha)] for sha in R.d0_codes(doc)}
        rows.extend(R.checkpoint_records(doc, by_sha))
    return rows


def check_ready(cfg: TPConfig, folds: tuple[int, ...]) -> tuple[int, ...]:
    """Refuse unless the folds are an active set, each is frozen and complete, and the batch has
    not run. Cheap, and reads no D0: the command calls it before loading any D0."""
    folds = tuple(sorted(set(folds)))
    if folds not in ACTIVE_FOLD_SETS:
        raise Refused("the D0 batch runs on folds 1-3, or 1-2 under the D-7 fallback")
    if (cfg.root / DONE).exists():
        raise Refused("the D0 batch already ran; D0 is scored once")
    for fold in folds:
        verify_freeze(cfg, fold)
        if not fold_done_path(cfg, fold).is_file():
            raise Refused(f"fold {fold} is not complete: its test-phase runs have not all finished")
    return folds


def d0_batch(cfg: TPConfig, folds: tuple[int, ...], store: ScoreStore, d0_entries: dict[str, dict],
             d1_entries: dict[str, dict], *, all_tasks: tuple[str, ...],
             preflight: Callable[[], dict] | None = None, log: Callable[[str], None] = print) -> dict:
    folds = check_ready(cfg, folds)
    checks = preflight() if preflight is not None else {}
    fold_docs: dict[int, list[dict]] = {}
    fold_runs = {}
    for fold in folds:
        report = verify_freeze(cfg, fold)
        fold_runs[fold] = frozen_runs(cfg, fold, report)
        _units, docs = load_fold_units(cfg, fold)
        fold_docs[fold] = docs
    log(f"D0 batch: folds {list(folds)}, {sum(len(d) for d in fold_docs.values())} test-phase L1 runs")

    # References: GBM on every task (analysis/ needs all 15); HW-1 on the active folds' T_test tasks.
    hw1_tasks = [t for f in folds for t in role_tasks(f, "T_test", cfg.tasks_limit)]
    refs = ensure_references(cfg.root, d1_entries, all_tasks, store, kinds=("gbm",))
    refs.update(ensure_references(cfg.root, d1_entries, hw1_tasks, store, kinds=("hw1",)))

    wanted: list[tuple[dict, dict]] = []
    for docs in fold_docs.values():
        for doc in docs:
            entry = d0_entries[doc["unit"]["task"]]
            wanted.extend((entry, {"code": code}) for code in R.d0_codes(doc).values())
    for (task, _kind), doc in refs.items():
        wanted.extend((d0_entries[task], model) for model in models_for_d0(doc))
    d0 = score_d0(store, wanted, cfg.score_parallel)
    log(f"D0 batch: {len(d0)} models scored on D0")

    rows: list[tuple[dict, dict]] = []
    for fold in folds:
        for run in fold_runs[fold]:
            n_e = int(run.meta["n_e"])
            completed = int(run.result["outer_iterations_completed"])
            rows.extend(R.framework_record(run, row, n_e, completed) for row in framework_rows(run))
        rows.extend(unit_rows(fold_docs[fold], d0))
    for task in all_tasks:
        gbm = refs[(task, "gbm")]
        rows.append(R.reference_record(task, gbm, d0.get((task, model_key(gbm["model"])))))
    hw1_rows = []
    for fold in folds:
        for task in role_tasks(fold, "T_test", cfg.tasks_limit):
            doc = refs[(task, "hw1")]
            by_model = {key: d0[(task, key)] for key in (model_key(m) for m in models_for_d0(doc))}
            hw1_rows.extend(R.hw1_records(task, fold, doc, by_model, hw1_seeds(cfg.s)))

    n_rows = write_registry(cfg.root / REGISTRY, rows)
    n_hw1 = write_registry(cfg.root / HW1_REGISTRY, hw1_rows)
    from analysis.study import load_study

    study = load_study(cfg.root / REGISTRY)  # the analysis can read every record (no scores shown)
    summary = {
        "version": 1,
        "folds": list(folds),
        "d7_fold3_dropped": folds == (1, 2),
        "l1_runs": {str(f): len(d) for f, d in fold_docs.items()},
        "d0_models_scored": len(d0),
        "registry": str(cfg.root / REGISTRY),
        "registry_records": n_rows,
        "registry_index_sha256": sha256_obj(sorted(p.name for p in (cfg.root / REGISTRY).glob("*.json"))),
        "hw1_registry": str(cfg.root / HW1_REGISTRY),
        "hw1_records": n_hw1,
        "analysis_load": {"frameworks": len(study.frameworks), "checkpoints": len(study.checkpoints),
                          "references": len(study.references)},
        "freeze_index_sha256": {str(f): read_json(cfg.root / "freeze" / f"fold{f}.json")["index_sha256"]
                                for f in folds},
        "preflight": checks,
        "finished_utc": now_utc(),
    }
    atomic_write_json(cfg.root / DONE, summary)
    log(f"D0 batch done: {n_rows} records in {cfg.root / REGISTRY}; HW-1: {n_hw1} records")
    return summary


__all__ = ["check_ready", "d0_batch", "ref_path"]
