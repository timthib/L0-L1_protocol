"""The test plan's section 10 list for one frozen fold, and nothing else.

For each run r of the fold (3 arms x R), fresh, with the run's S seeds and the full budget:
- L1*(r) of every arm on the fold's T_test tasks              purpose "elected"  (RQ1, B.7, RQ2)
- L1*(r, t), t = 1 ... 5, of L0 and no-feedback, on T_test     purpose "rq4"
- L1*(r) of every arm on the fold's T_train and T_eval tasks   purpose "rq3"
A framework that appears for several purposes on the same (task, seed) is run once. Plus, per
T_test task: HW-1 (seeds 9001 ... 9000 + S) and GBM, which `references.py` runs.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from experiment.bank import fold_banks
from testphase.config import RQ4_ARMS, TPConfig
from testphase.freeze import RunView, frozen_runs


@dataclass(frozen=True)
class Unit:
    fold: int
    arm: str
    run_index: int
    run_id: str
    name: str
    framework_hash: str
    iteration: int
    position: int
    t_1: int
    saved_path: str  # relative to the search root: saved/<hash> of the run
    role: str
    task: str
    seed: int
    purposes: tuple[str, ...]
    rq2: bool  # all models of M(last) get D1_score and D0 (RQ2 (a), (b)): L1*(r) on T_test

    @property
    def key(self) -> tuple[str, str, str, int]:
        return (self.run_id, self.name, self.task, self.seed)

    @property
    def rel_path(self) -> str:
        return f"{self.run_id}/{self.framework_hash[:16]}-{self.name}/{self.task}-s{self.seed}.json"

    def as_dict(self) -> dict:
        out = asdict(self)
        out["purposes"] = list(self.purposes)
        return out


def unit_from_dict(doc: dict) -> Unit:
    return Unit(**dict(doc, purposes=tuple(doc["purposes"])))


def role_tasks(fold: int, role: str, limit: int | None = None) -> tuple[str, ...]:
    tasks = tuple(sorted(fold_banks(fold)[role]))
    return tasks if limit is None else tasks[:limit]


def _units_for(run: RunView, name: str, role: str, tasks: tuple[str, ...], purpose: str) -> list[Unit]:
    obj = run.saved_object(name)
    # Iteration and position come from the search record for this name: a saved object shared by
    # two frameworks with identical files records the first name's place (see freeze.object_owner).
    rec = run.by_name.get(name, obj)
    out = []
    for task in tasks:
        for seed in run.seeds:
            out.append(Unit(fold=run.fold, arm=run.arm, run_index=run.run_index, run_id=run.run_id, name=name,
                            framework_hash=str(obj["framework_hash"]), iteration=int(rec["iteration"]),
                            position=int(rec["position"]), t_1=int(obj["t_1"]),
                            saved_path=str(run.result["saved_objects"][name]["path"]), role=role, task=task,
                            seed=int(seed), purposes=(purpose,), rq2=False))
    return out


def fold_units(cfg: TPConfig, fold: int, runs: list[RunView] | None = None) -> list[Unit]:
    runs = frozen_runs(cfg, fold) if runs is None else runs
    t_test = role_tasks(fold, "T_test", cfg.tasks_limit)
    t_train = role_tasks(fold, "T_train", cfg.tasks_limit)
    t_eval = role_tasks(fold, "T_eval", cfg.tasks_limit)
    merged: dict[tuple, Unit] = {}
    order: list[tuple] = []
    for run in runs:
        elected = run.result["elected"]
        batch = _units_for(run, elected, "T_test", t_test, "elected")
        if run.arm in RQ4_ARMS:
            for pt in run.result.get("rq4_points", []):
                batch += _units_for(run, pt["elected"], "T_test", t_test, "rq4")
        batch += _units_for(run, elected, "T_train", t_train, "rq3")
        batch += _units_for(run, elected, "T_eval", t_eval, "rq3")
        for unit in batch:
            old = merged.get(unit.key)
            if old is None:
                merged[unit.key] = unit
                order.append(unit.key)
            else:
                purposes = tuple(sorted(set(old.purposes) | set(unit.purposes)))
                merged[unit.key] = Unit(**dict(asdict(old), purposes=purposes))
    out = []
    for key in order:
        unit = merged[key]
        rq2 = cfg.rq2_all_models and unit.role == "T_test" and "elected" in unit.purposes
        out.append(Unit(**dict(asdict(unit), purposes=tuple(sorted(unit.purposes)), rq2=rq2)))
    return out


def summary(units: list[Unit]) -> dict:
    by_purpose: dict[str, int] = {}
    for u in units:
        for p in u.purposes:
            by_purpose[p] = by_purpose.get(p, 0) + 1
    return {"l1_runs": len(units), "by_purpose": by_purpose,
            "frameworks": len({(u.run_id, u.name) for u in units}),
            "rq2_units": sum(1 for u in units if u.rq2)}
