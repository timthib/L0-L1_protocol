"""The two end-to-end rehearsals before the first test-phase run (test plan, section 10).

1. `rehearse_teval`: given frameworks (the pilot's fold-1 frameworks), run them fresh on the
   fold's T_eval tasks with the real L1 path and the real scoring path, then run the D0 code with
   D1_score standing in for D0, and write and re-read the analysis records. Never on T_test, and
   no D0 is read. Checks: the stand-in "D0" score of every selected model equals its D1_score
   score, the "D0" fit ends where the D1_score fit ends, and the analysis aggregates the records.
2. `rehearse_synthetic`: synthetic series with a fake D0. A fake search root (the real M9 runner
   on the fake gateway), then the real freeze, the real per-fold runs (fake L1, real scoring), the
   real D0 batch and `analysis/` on the result. Checks: every D0 fit ends H steps before the end of
   D1 (the gap no D1_score run exercises), D0 origins lie after D1, the analysis runs on the
   records, and a second D0 batch refuses.

Each writes `report.json` with the test-phase tree hash; `testphase lock` requires both to have
passed on the code it locks. Neither prints a score.
"""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path
from typing import Callable

from testphase.config import TPConfig
from testphase.lockfile import tree_sha256
from testphase.util import Refused, atomic_write_json, now_utc, read_json

TEVAL = "teval"
SYNTHETIC = "synthetic"


def report_path(root: Path, kind: str) -> Path:
    return Path(root) / "rehearsal" / kind / "report.json"


def find_frameworks(directory: Path, limit: int) -> list[Path]:
    from agents.frameworks import FILES

    found = sorted({p.parent for p in Path(directory).rglob("framework.py")
                    if all((p.parent / name).is_file() for name in FILES)})
    if not found:
        raise Refused(f"no framework directory (framework.py, prompts.md, config.yaml) under {directory}")
    return found[:limit]


def _analysis_task_scores(registry_dir: Path) -> dict:
    """Aggregate the records with analysis/'s own code (J_0 on 'D0' and J on D1_score)."""
    from analysis.diagnostics import ScoreIndex
    from analysis.records import CheckpointRec, Study
    from analysis.registry_io import load_rows

    study = Study(groups={})
    for ident, payload in load_rows(registry_dir):
        if payload.get("kind") != "checkpoint":
            continue
        study.checkpoints.append(CheckpointRec(
            arm=str(payload["arm"]), fold=int(payload["fold"]), run_index=int(payload["run_index"]),
            framework=ident.framework, task=ident.task, bank=ident.bank, seed=ident.seed,
            checkpoint=ident.checkpoint, t_c=ident.t_c, model=ident.model, failed=bool(payload["failed"]),
            s_d0=payload["s_d0"], s_d1_score=payload["s_d1_score"], e_after=payload["e_after"],
            selected=bool(payload["selected"])))
    index = ScoreIndex(study)
    out = {}
    for key in sorted(index.grouped):
        arm, fold, run_index, framework, task = key
        out["|".join(str(k) for k in key)] = (
            index.task_score(arm, fold, run_index, framework, task, "D0", "mean"),
            index.task_score(arm, fold, run_index, framework, task, "D1_score", "mean"))
    return out


def rehearse_teval(cfg: TPConfig, fold: int, frameworks_dir: Path, limit: int, l1_backend, scorer,
                   entries: dict[str, dict], *, with_references: bool = True,
                   sleep: Callable[[float], None] | None = None, log: Callable[[str], None] = print) -> dict:
    from agents.frameworks import FILES, directory_hash
    from experiment.bank import fold_banks
    from experiment.config import run_seeds
    from harness.registry import Registry
    from testphase import records as R
    from testphase.d0batch import write_registry
    from testphase.data import standin_d0
    from testphase.plan import Unit, role_tasks
    from testphase.references import ensure_references, models_for_d0
    from testphase.runner import Executor, ScoreStore, model_key

    work = Path(cfg.root) / "rehearsal" / TEVAL
    sealed = set(fold_banks(fold)["T_test"])
    tasks = role_tasks(fold, "T_eval", cfg.tasks_limit)
    if sealed & set(tasks) or sealed & set(entries):
        raise Refused("the T_eval rehearsal never loads a T_test task")
    rcfg = replace(cfg, root=work, search_root=work)
    seeds = run_seeds(fold, 1, cfg.s)
    units = []
    for k, src in enumerate(find_frameworks(frameworks_dir, limit)):
        digest = directory_hash(src)
        dest = work / "saved" / digest / "framework"
        if not dest.is_dir():
            dest.mkdir(parents=True)
            for name in FILES:
                shutil.copy2(src / name, dest / name)
        from experiment.search import parse_t1

        for task in tasks:
            for seed in seeds:
                units.append(Unit(fold=fold, arm="l0", run_index=1, run_id="rehearsal-teval", name=f"pilot{k}",
                                  framework_hash=digest, iteration=1, position=k, t_1=parse_t1(dest),
                                  saved_path=f"saved/{digest}", role="T_eval", task=task, seed=int(seed),
                                  purposes=("rehearsal",), rq2=True))
    log(f"rehearse-teval: {len(units)} L1 runs on fold {fold} T_eval ({len(tasks)} tasks)")
    store = ScoreStore(work / "scores", scorer, rcfg, sleep)
    result = Executor(rcfg, l1_backend, store, entries, work / "units", scope="teval", run_prefix="m11r",
                      sleep=sleep).run(units)
    problems = [f"unit {f['unit']}: {f['error']}" for f in result["failures"]]
    docs = [read_json(work / "units" / u.rel_path) for u in units if (work / "units" / u.rel_path).is_file()]

    standin = {t: standin_d0(entries[t]) for t in tasks}
    rows, compared = [], 0
    for doc in docs:
        task = doc["unit"]["task"]
        by_sha = {sha: store.get(standin[task], "d0", {"code": code}, "teval-standin")
                  for sha, code in R.d0_codes(doc).items()}
        for sha, d0 in by_sha.items():
            res = doc["score_results"].get(sha)
            if d0.get("fit_length") is not None and d0["fit_length"] != standin[task]["d0_fit_end"] + 1:
                problems.append(f"{task}: the stand-in fit does not end where the D1_score fit ends")
            if res and res.get("checks_passed") and res.get("valid") and res.get("bit_identical"):
                compared += 1
                if abs(float(d0["s_d0"]) - float(res["s_score"])) > 1e-9:
                    problems.append(f"{task}: the D0 path and the D1_score path disagree on one model")
        rows.extend(R.checkpoint_records(doc, by_sha))
    ref_tasks = list(tasks[:1]) if with_references else []
    refs = ensure_references(work, entries, ref_tasks, store) if ref_tasks else {}
    for (task, kind), doc in refs.items():
        by_model = {model_key(m): store.get(standin[task], "d0", m, "teval-standin") for m in models_for_d0(doc)}
        if kind == "gbm":
            rows.append(R.reference_record(task, doc, by_model.get(model_key(doc["model"]))))
        else:
            rows.extend(R.hw1_records(task, fold, doc, by_model, (9001,)))
    registry_dir = work / "registry"
    n_rows = write_registry(registry_dir, rows) if rows else 0
    reg = Registry(registry_dir)
    if len(reg._records) != n_rows or not all(reg.verify(i) for i in reg._records.values()):  # noqa: SLF001
        problems.append("the rehearsal registry does not re-read")
    pairs = _analysis_task_scores(registry_dir) if n_rows else {}
    for key, (j_d0, j_score) in pairs.items():
        if not key.startswith(("hw1", "reference")) and abs(j_d0 - j_score) > 1e-9 and not _any_failed_check(docs, key):
            problems.append(f"{key.split('|')[-1]}: J with the stand-in differs from J on D1_score")
    if result["done"] != len(units):
        problems.append(f"{len(units) - result['done']} L1 runs did not finish")
    report = {"kind": TEVAL, "status": "pass" if not problems else "fail", "fold": fold,
              "tasks": list(tasks), "frameworks": sorted({u.framework_hash for u in units}),
              "l1_runs": len(units), "standin_models_compared": compared, "registry_records": n_rows,
              "references": sorted(f"{t}:{k}" for t, k in refs), "problems": problems[:50],
              "tree_sha256": tree_sha256(), "finished_utc": now_utc()}
    atomic_write_json(report_path(cfg.root, TEVAL), report)
    log(f"rehearse-teval: {report['status']} ({compared} models compared, {n_rows} records)")
    return report


def _any_failed_check(docs: list[dict], key: str) -> bool:
    """J on the stand-in equals J on D1_score when every model of the unit is deterministic
    (bit-identical re-run) and valid. Otherwise the two fits may differ legitimately."""
    parts = key.split("|")
    for doc in docs:
        u = doc["unit"]
        if u["name"] == parts[3] and u["task"] == parts[4]:
            if any(not r.get("checks_passed") or not r.get("valid") or not r.get("bit_identical")
                   for r in doc["score_results"].values()):
                return True
    return False


def rehearse_synthetic(cfg: TPConfig, *, r: int = 2, s: int = 2, outer_i: int = 5, parallel: int = 8,
                       tasks_per_bank: int | None = None, log: Callable[[str], None] = print) -> dict:
    from analysis.study import analyse_study, load_study
    from testphase.backend import InProcessScorer
    from testphase.d0batch import D0_SCOPE, d0_batch
    from testphase.freeze import freeze
    from testphase.phase import run_fold
    from testphase.runner import ScoreStore
    from testphase.synthetic import SyntheticL1, build_search, synthetic_entries

    work = Path(cfg.root) / "rehearsal" / SYNTHETIC
    shutil.rmtree(work, ignore_errors=True)
    problems: list[str] = []
    log("rehearse-synthetic: fake search (M9 runner, fake gateway), 3 folds")
    build_search(work / "search", r=r, s=s, outer_i=outer_i, tasks_per_bank=tasks_per_bank)
    from experiment.bank import load_groups

    all_tasks = tuple(sorted(t for members in load_groups().values() for t in members))
    d1, d0, _public = synthetic_entries(all_tasks)
    scfg = TPConfig(root=work / "m11", search_root=work / "search", r=r, s=s, parallel_gate=parallel,
                    score_parallel=parallel, infra_retries=0, infra_backoff_s=(0.0,),
                    tasks_limit=cfg.tasks_limit, rq2_all_models=True)
    l1 = SyntheticL1()
    scorer = InProcessScorer()
    for fold in (1, 2, 3):
        freeze(scfg, fold)
        out = run_fold(scfg, fold, l1, scorer, d1, sleep=lambda _s: None, log=log)
        if not out["complete"]:
            problems.append(f"fold {fold} did not complete")
    if any(req["bank"] not in ("T_train", "T_eval", "T_test") for req in l1.requests):
        problems.append("an L1 run used an unknown bank")
    summary = None
    if not problems:
        store = ScoreStore(scfg.root / "scores", scorer, scfg, lambda _s: None)
        summary = d0_batch(scfg, (1, 2, 3), store, d0, d1, all_tasks=all_tasks, log=log)
        n_fits = 0
        for path in (scfg.root / "scores" / D0_SCOPE).rglob("*.d0.json"):
            res = read_json(path)
            task = path.parent.name
            if res.get("fit_length") is None:
                continue
            n_fits += 1
            if res["fit_length"] != d0[task]["n_d1"] - d0[task]["horizon"]:
                problems.append(f"{task}: a D0 fit did not end H steps before the end of D1")
        if n_fits == 0:
            problems.append("no D0 fit ran")
        for task, entry in d0.items():
            if min(o["index"] for o in entry["windows"]["d0"]["origins"]) < entry["n_d1"]:
                problems.append(f"{task}: a D0 origin lies inside D1")
        try:
            study = load_study(scfg.root / "analysis_registry")
            # analysis/ needs every T_train and T_eval task in the search records; a search
            # cut to fewer tasks per bank can only check that the records load.
            if tasks_per_bank is None or tasks_per_bank >= 5:
                report = analyse_study(study)
                if report["primary"]["n_clusters"] != 15:
                    problems.append("the analysis did not see 15 clusters")
        except Exception as exc:  # noqa: BLE001
            # Synthetic series and a fake D0 only, so the message holds no sealed value.
            problems.append(f"analysis/ failed on the records: {type(exc).__name__}: {exc}"[:500])
        try:
            d0_batch(scfg, (1, 2, 3), store, d0, d1, all_tasks=all_tasks, log=lambda _m: None)
            problems.append("a second D0 batch did not refuse")
        except Refused:
            pass
    report = {"kind": SYNTHETIC, "status": "pass" if not problems else "fail", "r": r, "s": s, "outer_i": outer_i,
              "tasks_per_bank": tasks_per_bank, "l1_runs": len(l1.requests), "d0_models_scored": (summary or {}).get("d0_models_scored"),
              "registry_records": (summary or {}).get("registry_records"), "problems": problems[:50],
              "tree_sha256": tree_sha256(), "finished_utc": now_utc()}
    atomic_write_json(report_path(cfg.root, SYNTHETIC), report)
    log(f"rehearse-synthetic: {report['status']} ({report['l1_runs']} L1 runs)")
    return report
