"""The two descriptive references (test plan, section 8), on D1. D0 is added by the D0 batch.

GBM: the fixed 8-point grid, each point fit on D1_train and scored on D1_eval; the point with the
best s on D1_eval (`harness.gbm.select_grid_point`, ties as fixed there) is then checked and
scored like a submitted model on D1_score.

HW-1 (`harness/hw1.py`, methodology B.1): T_1 = 6. Iterations 1-4 submit the base models; 5 builds
the median ensemble of the top 3 on D1_eval; 6 submits the same ensemble from the same ranking.
Checkpoints at iterations 1, 2, 4, 5, 6; at each, the best so far on D1_sel is selected and scored
on D1_score after the checks. HW-1 makes no seed-dependent choice (LightGBM seed 0 is fixed), so
one evaluation serves its S seeds 9001 ... 9000 + S; the records repeat it under each seed.

Both are per task, independent of the fold: computed once under `<root>/refs/<task>/`.
"""

from __future__ import annotations

from pathlib import Path

from testphase.runner import ScoreStore
from testphase.util import atomic_write_json, now_utc, read_json

SCOPE = "refs"
REF_VERSION = 1


def gbm_spec(point: int) -> dict:
    return {"builtin": "gbm", "point": int(point)}


def hw1_spec(name: str, ranked: dict | None = None) -> dict:
    spec = {"builtin": "hw1", "name": name}
    if ranked is not None:
        spec["ranked"] = {k: float(v) for k, v in sorted(ranked.items())}
    return spec


def gbm_d1(entry: dict, store: ScoreStore) -> dict:
    from harness.gbm import GRID, select_grid_point

    evals = [store.get(entry, "eval", gbm_spec(i), SCOPE)["s"] for i in range(len(GRID))]
    chosen_point = select_grid_point({GRID[i]: float(evals[i]) for i in range(len(GRID))})
    chosen = GRID.index(chosen_point)
    score = store.get(entry, "score", gbm_spec(chosen), SCOPE)
    return {"kind": "gbm", "version": REF_VERSION, "task": entry["name"], "grid_eval": evals, "chosen": chosen,
            "model": gbm_spec(chosen), "score": score, "finished_utc": now_utc()}


def hw1_d1(entry: dict, store: ScoreStore) -> dict:
    from harness.checkpoints import checkpoint_iterations
    from harness.hw1 import T_1, new_model_names
    from harness.selection import Candidate, select_one

    frequency = entry["task"]["frequency"]
    candidates: list[dict] = []  # {"name", "iteration", "position", "model"}
    for it in range(1, 5):
        for pos, name in enumerate(new_model_names(it, frequency)):
            candidates.append({"name": name, "iteration": it, "position": pos, "model": hw1_spec(name)})
    ranked = {c["name"]: store.get(entry, "eval", c["model"], SCOPE)["s"] for c in candidates}
    for it in (5, 6):
        for pos, name in enumerate(new_model_names(it, frequency)):
            candidates.append({"name": name, "iteration": it, "position": pos,
                               "model": hw1_spec("median_ensemble_top3", ranked)})
    for c in candidates:
        c["s_sel"] = store.get(entry, "sel", c["model"], SCOPE)["s"]
    checkpoints = checkpoint_iterations(T_1)
    selected: list[str] = []
    for tc in checkpoints:
        pool = [Candidate(id=c["name"], score=c["s_sel"], cost=0.0, iteration=c["iteration"], position=c["position"])
                for c in candidates if c["iteration"] <= tc]
        selected.append(select_one(pool).id)
    by_name = {c["name"]: c for c in candidates}
    scores = {name: store.get(entry, "score", by_name[name]["model"], SCOPE) for name in sorted(set(selected))}
    return {"kind": "hw1", "version": REF_VERSION, "task": entry["name"], "t_1": T_1, "checkpoints": checkpoints,
            "selected": selected, "candidates": candidates, "eval_ranking": ranked, "scores": scores,
            "finished_utc": now_utc()}


def ref_path(root: Path, task: str, kind: str) -> Path:
    return Path(root) / "refs" / task / f"{kind}.json"


def ensure_references(root: Path, entries: dict[str, dict], tasks, store: ScoreStore,
                      kinds: tuple[str, ...] = ("gbm", "hw1")) -> dict:
    """Compute (or reuse) the D1 part of each reference for these tasks. Returns {(task, kind): doc}."""
    out = {}
    for task in tasks:
        for kind in kinds:
            path = ref_path(root, task, kind)
            if path.exists():
                out[(task, kind)] = read_json(path)
                continue
            doc = gbm_d1(entries[task], store) if kind == "gbm" else hw1_d1(entries[task], store)
            atomic_write_json(path, doc)
            out[(task, kind)] = doc
    return out


def models_for_d0(doc: dict) -> list[dict]:
    """The models a reference needs scored on D0."""
    if doc["kind"] == "gbm":
        return [doc["model"]]
    by_name = {c["name"]: c for c in doc["candidates"]}
    return [by_name[name]["model"] for name in sorted(set(doc["selected"]))]
