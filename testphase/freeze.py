"""M10: freeze one fold and run the retrieval check.

Methodology, "Model registry": before the test phase, freeze the registry and fetch every saved
model of framework i at step t of run r, and the saved L1*(r) of every run. If a lookup fails,
the test phase does not start.

`retrieval_check` reads the M9 search root (never writes it) and checks, for every run of the
fold (3 arms x R runs):
- the run finished (result.json), its settings and seeds, and L0's final report hash;
- every framework tree against its recorded hash, and every saved re-runnable object (elected,
  handed over, RQ4 points) against object.sha256 and its framework hash;
- the registry, loaded fresh: every record's content hash; then, by run, step, framework, task,
  seed and checkpoint, the framework record, every saved model (`itNN`, its code equal to the L1
  record) and the model selected at every checkpoint (its code hash and D1_score score);
- the search's J_sel, hand-over, election and RQ4 points, recomputed from the stored checkpoint
  scores both with the harness and with `analysis/` (which re-derives the election from the
  records the test phase writes). Any disagreement is a miss.

Any miss fails the freeze. A passed freeze writes `<root>/freeze/fold<F>.json`: the per-run index
of hashes and its own SHA-256. Running the freeze again re-checks and must give the same index.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from testphase.config import ARMS, RQ4_ARMS, TPConfig
from testphase.util import Refused, atomic_write_json, canonical, now_utc, read_json, sha256_file, sha256_obj, sha256_text

FREEZE_VERSION = 1


class FreezeError(Refused):
    pass


@dataclass
class RunView:
    """One finished search run, read only."""

    dir: Path
    search_root: Path
    result: dict
    meta: dict
    search: dict
    election: dict
    by_name: dict = field(default_factory=dict)

    @property
    def run_id(self) -> str:
        return str(self.result["run_id"])

    @property
    def arm(self) -> str:
        return str(self.result["arm"])

    @property
    def fold(self) -> int:
        return int(self.result["fold"])

    @property
    def run_index(self) -> int:
        return int(self.result["run_index"])

    @property
    def seeds(self) -> list[int]:
        return [int(s) for s in self.result["seeds"]]

    def saved_dir(self, name: str) -> Path:
        return self.search_root / self.result["saved_objects"][name]["path"]

    def saved_object(self, name: str) -> dict:
        return read_json(self.saved_dir(name) / "object.json")


def object_owner(obj: dict, run_id: str, name: str, by_name: dict) -> str | None:
    """The framework name `obj` (a saved object.json) was written for, if it may stand for `name`.

    The search keys saved objects by framework hash, so two frameworks of the same run with
    identical files share one saved object, written under the first name. That object stands for
    `name` when it is of the same run and its framework hash equals both the search record's hash
    for `name` and for the name it records. Anything else returns None.
    """
    if obj.get("run_id") != run_id:
        return None
    owner = obj.get("name")
    if owner == name:
        return name
    mine, theirs = by_name.get(name), by_name.get(owner)
    if mine is None or theirs is None:
        return None
    digest = obj.get("framework_hash")
    if digest and digest == mine.get("framework_hash") == theirs.get("framework_hash"):
        return str(owner)
    return None


def load_run(run_dir: Path, search_root: Path) -> RunView:
    result = read_json(run_dir / "result.json")
    view = RunView(dir=run_dir, search_root=search_root, result=result,
                   meta=read_json(run_dir / "run_meta.json"),
                   search=read_json(run_dir / "search_done.json"),
                   election=read_json(run_dir / "election.json"))
    view.by_name = {f["name"]: f for f in view.search["frameworks"]}
    return view


def fold_run_dirs(search_root: Path, fold: int) -> dict[tuple[str, int], list[Path]]:
    """(arm, run index) -> run directories of this fold, read from each run_meta.json."""
    out: dict[tuple[str, int], list[Path]] = {}
    for meta_path in sorted((search_root / "runs").glob("*/run_meta.json")):
        meta = read_json(meta_path)
        if int(meta.get("fold", -1)) != fold:
            continue
        out.setdefault((str(meta["arm"]), int(meta["run_index"])), []).append(meta_path.parent)
    return out


# --- rows the analysis reads ------------------------------------------------------------------

def tsc_rows(tsc: dict) -> list[dict]:
    """{task: {seed: [checkpoint scores]}} -> [{task, seed, checkpoints}] (analysis rows)."""
    rows = []
    for task in sorted(tsc):
        for seed in sorted(tsc[task], key=int):
            rows.append({"task": task, "seed": int(seed), "checkpoints": [float(x) for x in tsc[task][seed]]})
    return rows


def framework_rows(run: RunView) -> list[dict]:
    """One dict per framework of the run: what `analysis.records.FrameworkRec` is built from."""
    evals = run.election.get("eval_records", {})
    out = []
    for fw in run.search["frameworks"]:
        name = fw["name"]
        folder = run.dir / "frameworks" / name
        out.append({
            "name": name,
            "framework_hash": fw["framework_hash"],
            "outer_iteration": int(fw["iteration"]),
            "position": int(fw["position"]),
            "train_scores": tsc_rows(fw["task_seed_checkpoints"]),
            "eval_scores": tsc_rows(evals[name]["task_seed_checkpoints"]) if name in evals else [],
            "framework_py": (folder / "framework.py").read_text(encoding="utf-8"),
            "prompts": (folder / "prompts.md").read_text(encoding="utf-8"),
        })
    return out


def analysis_elections(run: RunView, rows: list[dict]) -> tuple[str, list[str]]:
    """The election and the RQ4 elections exactly as `analysis/` will re-derive them."""
    from analysis.diagnostics import elect_framework
    from analysis.records import FrameworkRec
    from harness.checkpoints import checkpoint_iterations

    n_e = int(run.meta["n_e"])
    completed = int(run.result["outer_iterations_completed"])
    recs = [FrameworkRec(arm=run.arm, fold=run.fold, run_index=run.run_index, name=r["name"],
                         outer_iteration=r["outer_iteration"], position=r["position"], cost=0.0,
                         source=r["framework_py"], prompts=r["prompts"], train_rows=r["train_scores"],
                         eval_rows=r["eval_scores"], n_e=n_e, outer_completed=completed) for r in rows]
    elected = elect_framework(recs, completed, n_e).name
    points = []
    if run.arm in RQ4_ARMS:
        points = [elect_framework(recs, t, n_e).name for t in checkpoint_iterations(completed)]
    return elected, points


# --- the check ----------------------------------------------------------------------------------

def _registry_digest(reg) -> str:
    rows = sorted([list(key) + [ident.content_hash] for key, ident in reg._records.items()],  # noqa: SLF001
                  key=lambda row: canonical(row))
    return sha256_obj(rows)


def check_run(run: RunView, s_expected: int | None) -> tuple[dict, list[str], dict]:
    """All lookups of one run. Returns (index entry, problems, counts)."""
    from agents.frameworks import directory_hash
    from harness.registry import Registry
    from harness.selection import Candidate, elect, handover, j_sel

    problems: list[str] = []
    counts = {"frameworks": 0, "saved_objects": 0, "registry_records": 0, "lookups": 0, "l1_records": 0}
    rid = run.run_id
    res = run.result

    def miss(text: str) -> None:
        problems.append(f"{rid}: {text}")

    if not res.get("completed"):
        miss("result.json does not say completed")
    if [int(x) for x in run.meta.get("seeds", [])] != run.seeds:
        miss("run_meta.json seeds differ from result.json")
    if s_expected is not None and len(run.seeds) != s_expected:
        miss(f"has {len(run.seeds)} seeds, the plan fixes S = {s_expected}")
    report = run.dir / "final_report.txt"
    if not report.is_file() or sha256_text(report.read_text(encoding="utf-8")) != res.get("final_report_sha256"):
        miss("final report missing or hash mismatch")

    # framework trees
    for fw in run.search["frameworks"]:
        counts["frameworks"] += 1
        folder = run.dir / "frameworks" / fw["name"]
        if not folder.is_dir() or directory_hash(folder) != fw["framework_hash"]:
            miss(f"framework tree {fw['name']} missing or changed")

    # saved re-runnable objects: everything the test phase runs
    need = {res["elected"], *res["handed_over"]}
    for pt in res.get("rq4_points", []):
        need.add(pt["elected"])
        need.update(pt["top_n_e"])
    saved_index = {}
    aliases: dict[str, str] = {}
    for name in sorted(need):
        entry = res.get("saved_objects", {}).get(name)
        if entry is None:
            miss(f"no saved object for {name}")
            continue
        counts["saved_objects"] += 1
        dest = run.search_root / entry["path"]
        try:
            obj = read_json(dest / "object.json")
        except (OSError, ValueError):
            miss(f"saved object {name} unreadable")
            continue
        digest = sha256_text(canonical(obj))
        stored = (dest / "object.sha256").read_text(encoding="utf-8").strip() if (dest / "object.sha256").is_file() else ""
        if digest != entry["object_sha256"] or digest != stored:
            miss(f"saved object {name}: object hash mismatch")
        files_dir = dest / "framework"
        if not files_dir.is_dir() or directory_hash(files_dir) != obj.get("framework_hash"):
            miss(f"saved object {name}: framework files missing or changed")
        if name in run.by_name and obj.get("framework_hash") != run.by_name[name]["framework_hash"]:
            miss(f"saved object {name}: hash differs from the search record")
        owner = object_owner(obj, rid, name, run.by_name)
        if owner is None:
            miss(f"saved object {name}: belongs to another run or framework")
        elif owner != name:
            aliases[name] = owner
        saved_index[name] = digest

    # the registry, loaded fresh, looked up by run / step / framework / task / seed / checkpoint
    try:
        reg = Registry(run.dir / "registry")
    except (OSError, ValueError) as exc:
        miss(f"registry does not load: {type(exc).__name__}")
        return {}, problems, counts
    records = reg._records  # noqa: SLF001 - read-only lookups by the registry's own key
    counts["registry_records"] = len(records)
    for ident in records.values():
        if not reg.verify(ident):
            miss(f"registry content hash mismatch at {ident.framework} {ident.task} s{ident.seed} "
                 f"c{ident.checkpoint} {ident.model}")
    evals = run.election.get("eval_records", {})
    for bank, names, tasks in (("T_train", [f["name"] for f in run.search["frameworks"]], res["t_train"]),
                               ("T_eval", run.election["evaluated_on_t_eval"], res["t_eval"])):
        for name in names:
            fw = run.by_name.get(name)
            if fw is None:
                miss(f"{bank} framework {name} is not in the search record")
                continue
            step = int(fw["iteration"])
            tsc = fw["task_seed_checkpoints"] if bank == "T_train" else evals.get(name, {}).get("task_seed_checkpoints", {})
            for task in tasks:
                for seed in run.seeds:
                    base = (rid, step, name)

                    def get(checkpoint: int, model: str):
                        counts["lookups"] += 1
                        ident = records.get(base + (task, seed, checkpoint, model))
                        if ident is None:
                            miss(f"lookup failed: step {step} {name} {task} s{seed} c{checkpoint} {model}")
                        return ident

                    ident = get(0, "framework")
                    if ident is not None and (ident.bank != bank or ident.framework_hash != fw["framework_hash"]):
                        miss(f"framework record {name} {task} s{seed}: bank or hash differs")
                    l1_path = run.dir / "l1" / bank / f"{fw['framework_hash'][:16]}-{name}" / f"{task}-s{seed}.json"
                    if not l1_path.is_file():
                        miss(f"L1 record {bank} {name} {task} s{seed} missing")
                        continue
                    counts["l1_records"] += 1
                    doc = read_json(l1_path)
                    codes = {int(it["iteration"]): str(it["code"]) for it in doc["l1"].get("iterations") or []
                             if it.get("check") == "pass" and str(it.get("code") or "").strip()}
                    for it, code in sorted(codes.items()):
                        ident = get(0, f"it{it:02d}")
                        if ident is not None and reg._payloads[reg._key(ident)].get("code") != code:  # noqa: SLF001
                            miss(f"saved model it{it:02d} of {name} {task} s{seed} differs from its L1 record")
                    sc = doc["scores"]
                    indices = sc["checkpoint_indices"] or [0]
                    for c, (tc, chosen, s_score) in enumerate(zip(indices, sc["selected_iterations"], sc["checkpoints"]),
                                                              start=1):
                        ident = get(c, "selected")
                        if ident is None:
                            continue
                        payload = reg._payloads[reg._key(ident)]  # noqa: SLF001
                        want = None if chosen is None else sha256_text(codes.get(int(chosen), ""))
                        if payload.get("code_sha256") != want or payload.get("s_score") != s_score:
                            miss(f"checkpoint {c} of {name} {task} s{seed}: selected model or score differs")
                    if [float(x) for x in tsc.get(task, {}).get(str(seed), [])] != [float(x) for x in sc["checkpoints"]]:
                        miss(f"{bank} checkpoint scores of {name} {task} s{seed} differ from the L1 record")

    # J_sel, hand-over, election and RQ4 points, recomputed two ways
    try:
        rows = framework_rows(run)
    except (OSError, KeyError) as exc:
        miss(f"framework rows for the analysis: {type(exc).__name__}")
        rows = []
    if rows:
        by_row = {r["name"]: r for r in rows}
        for fw in run.search["frameworks"]:
            grouped = {(r["task"], r["seed"]): r["checkpoints"] for r in by_row[fw["name"]]["train_scores"]}
            if not grouped or abs(j_sel(grouped) - float(fw["j_sel"])) > 1e-12:
                miss(f"J_sel(T_train) of {fw['name']} does not recompute")
        for name, value in run.election["j_sel_eval"].items():
            grouped = {(r["task"], r["seed"]): r["checkpoints"] for r in by_row[name]["eval_scores"]}
            if not grouped or abs(j_sel(grouped) - float(value)) > 1e-12:
                miss(f"J_sel(T_eval) of {name} does not recompute")
        n_e = int(run.meta["n_e"])
        cands = [Candidate(id=f["name"], score=float(f["j_sel"]), cost=0.0, iteration=int(f["iteration"]),
                           position=int(f["position"])) for f in run.search["frameworks"]]
        handed = handover(cands, min(n_e, len(cands)))
        if [c.id for c in handed] != list(res["handed_over"]):
            miss("hand-over does not recompute")
        try:
            winner = elect([Candidate(id=c.id, score=float(run.election["j_sel_eval"][c.id]), cost=0.0,
                                      iteration=c.iteration, position=c.position) for c in handed])
            if winner.id != res["elected"]:
                miss("election does not recompute")
            a_elected, a_points = analysis_elections(run, rows)
            if a_elected != res["elected"]:
                miss("analysis/ would elect another framework")
            if run.arm in RQ4_ARMS and a_points != [p["elected"] for p in res.get("rq4_points", [])]:
                miss("analysis/ would elect other frameworks at the RQ4 points")
        except (KeyError, ValueError) as exc:
            miss(f"election inputs incomplete: {type(exc).__name__}")

    def file_sha(name: str) -> str | None:
        path = run.dir / name
        return sha256_file(path) if path.is_file() else None

    index = {
        "run_id": rid, "arm": run.arm, "fold": run.fold, "run_index": run.run_index, "seeds": run.seeds,
        "dir": str(run.dir.relative_to(run.search_root)),
        "result_sha256": file_sha("result.json"), "election_sha256": file_sha("election.json"),
        "search_done_sha256": file_sha("search_done.json"), "run_meta_sha256": file_sha("run_meta.json"),
        "final_report_sha256": res.get("final_report_sha256"),
        "elected": res["elected"], "saved_objects": saved_index, "saved_object_aliases": aliases,
        "frameworks": {f["name"]: f["framework_hash"] for f in run.search["frameworks"]},
        "registry_sha256": _registry_digest(reg),
    }
    return index, problems, counts


def retrieval_check(cfg: TPConfig, fold: int, arms: tuple[str, ...] = ARMS) -> dict:
    """Check every run of the fold. Returns the freeze report (status pass or fail)."""
    problems: list[str] = []
    totals: dict[str, int] = {}
    runs_index: dict[str, dict] = {}
    found = fold_run_dirs(cfg.search_root, fold)
    for arm in arms:
        for r in range(1, cfg.r + 1):
            dirs = found.get((arm, r), [])
            if len(dirs) != 1:
                problems.append(f"fold {fold} {arm} run {r}: {len(dirs)} run directories (want 1)")
                continue
            if not (dirs[0] / "result.json").is_file():
                problems.append(f"fold {fold} {arm} run {r}: not finished (no result.json)")
                continue
            try:
                run = load_run(dirs[0], cfg.search_root)
            except (OSError, ValueError, KeyError) as exc:
                problems.append(f"fold {fold} {arm} run {r}: run files unreadable ({type(exc).__name__})")
                continue
            if (run.arm, run.fold, run.run_index) != (arm, fold, r):
                problems.append(f"{run.run_id}: result.json names another arm, fold or run")
                continue
            index, run_problems, counts = check_run(run, cfg.s)
            problems.extend(run_problems)
            for key, value in counts.items():
                totals[key] = totals.get(key, 0) + value
            if index:
                runs_index[run.run_id] = index
    extra = sorted({k for k in found if k[0] not in arms or not 1 <= k[1] <= cfg.r})
    if extra:
        problems.append(f"fold {fold}: unplanned runs on disk {extra}")
    return {
        "version": FREEZE_VERSION,
        "fold": fold,
        "status": "pass" if not problems else "fail",
        "search_root": str(cfg.search_root),
        "r": cfg.r,
        "s": cfg.s,
        "arms": list(arms),
        "counts": totals,
        "problems": problems[:200],
        "n_problems": len(problems),
        "runs": runs_index,
        "index_sha256": sha256_obj(runs_index),
        "checked_utc": now_utc(),
    }


def freeze_path(cfg: TPConfig, fold: int) -> Path:
    return cfg.root / "freeze" / f"fold{fold}.json"


def freeze(cfg: TPConfig, fold: int) -> dict:
    """The `freeze` command. Raises FreezeError on any miss (the report is kept beside it)."""
    report = retrieval_check(cfg, fold)
    path = freeze_path(cfg, fold)
    if report["status"] != "pass":
        atomic_write_json(path.with_name(f"fold{fold}.failed.json"), report)
        raise FreezeError(f"fold {fold}: retrieval check failed with {report['n_problems']} miss(es); "
                          f"first: {report['problems'][:3]}")
    if path.exists():
        old = read_json(path)
        if old.get("index_sha256") != report["index_sha256"]:
            atomic_write_json(path.with_name(f"fold{fold}.changed.json"), report)
            raise FreezeError(f"fold {fold}: the search root changed since it was frozen")
        return old
    atomic_write_json(path, report)
    return report


def verify_freeze(cfg: TPConfig, fold: int) -> dict:
    """The light re-check `run` and `d0-batch` do: the freeze passed, its index hash holds, and
    the files the test phase reads still hash as frozen."""
    from agents.frameworks import directory_hash

    path = freeze_path(cfg, fold)
    if not path.is_file():
        raise FreezeError(f"fold {fold} is not frozen: run `python -m testphase freeze --fold {fold}` first")
    report = read_json(path)
    if report.get("status") != "pass" or sha256_obj(report.get("runs", {})) != report.get("index_sha256"):
        raise FreezeError(f"fold {fold}: the freeze record did not pass or was edited")
    if Path(report["search_root"]).resolve() != Path(cfg.search_root).resolve():
        raise FreezeError(f"fold {fold} was frozen from another search root")
    for rid, idx in report["runs"].items():
        run_dir = cfg.search_root / idx["dir"]
        for key, name in (("result_sha256", "result.json"), ("election_sha256", "election.json"),
                          ("search_done_sha256", "search_done.json"), ("run_meta_sha256", "run_meta.json")):
            if not (run_dir / name).is_file() or sha256_file(run_dir / name) != idx[key]:
                raise FreezeError(f"{rid}: {name} changed since the freeze")
        result = read_json(run_dir / "result.json")
        for name, digest in idx["saved_objects"].items():
            dest = cfg.search_root / result["saved_objects"][name]["path"]
            obj = read_json(dest / "object.json")
            if sha256_text(canonical(obj)) != digest or directory_hash(dest / "framework") != obj["framework_hash"]:
                raise FreezeError(f"{rid}: saved object {name} changed since the freeze")
    return report


def frozen_runs(cfg: TPConfig, fold: int, report: dict | None = None) -> list[RunView]:
    report = report or verify_freeze(cfg, fold)
    runs = [load_run(cfg.search_root / idx["dir"], cfg.search_root) for idx in report["runs"].values()]
    return sorted(runs, key=lambda r: (r.run_index, ARMS.index(r.arm)))


def json_dumps(obj) -> str:  # re-exported for the CLI
    return json.dumps(obj, indent=2, sort_keys=True)
