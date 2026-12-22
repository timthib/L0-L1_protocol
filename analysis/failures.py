"""Failure-rate tables reported beside J_0 (test plan: "failure rates are reported beside J_0").

A checkpoint fails when it is stored as failed or its score for the window is missing: the same
rule `checkpoint_score` applies, so these tables count exactly the checkpoints that enter J_0 at
the failure value. They are measurements, not tests.

Two views:

* `j0`: the selected model at each checkpoint of the elected framework of every run, on the
  clusters tested in that run's fold. These are the checkpoints J_0 averages. Tables per arm,
  per arm and cluster, and per arm and fold, for each window (D0 and D1_score).
* `all_checkpoints`: every selected checkpoint row in the registry, per arm and bank (T_train,
  T_eval, T_test). It shows how often the search itself produced no valid model.
"""

from __future__ import annotations

from analysis.clusters import clusters_in_role
from analysis.records import CheckpointRec, Study

WINDOWS = ("D0", "D1_score")
ARMS = ("l0", "no_feedback", "independent")


def checkpoint_failed(row: CheckpointRec, window: str) -> bool:
    stored = row.s_d0 if window == "D0" else row.s_d1_score
    return bool(row.failed) or stored is None


def _cell(n: int, failed: int) -> dict:
    return {"n": n, "failed": failed, "rate": round(failed / n, 4) if n else None}


class _Tally:
    def __init__(self) -> None:
        self.counts: dict[tuple, list[int]] = {}

    def add(self, key: tuple, failed: bool) -> None:
        cell = self.counts.setdefault(key, [0, 0])
        cell[0] += 1
        cell[1] += int(failed)

    def nested(self) -> dict:
        out: dict = {}
        for key, (n, failed) in sorted(self.counts.items(), key=lambda kv: tuple(str(k) for k in kv[0])):
            node = out
            for part in key[:-1]:
                node = node.setdefault(str(part), {})
            node[str(key[-1])] = _cell(n, failed)
        return out


def failure_tables(study: Study, index) -> dict:
    from analysis.diagnostics import _elected, active_folds

    by_arm, by_cluster, by_fold = _Tally(), _Tally(), _Tally()
    for arm in ARMS:
        for fold in active_folds(study):
            tasks = clusters_in_role(study.groups, fold, "T_test")
            for run_index in study.runs(arm, fold):
                winner = _elected(study, arm, fold, run_index)
                for task in tasks:
                    for row in index.rows(arm, fold, run_index, winner.name, task):
                        if not row.selected:
                            continue
                        for window in WINDOWS:
                            failed = checkpoint_failed(row, window)
                            by_arm.add((arm, window), failed)
                            by_cluster.add((arm, task, window), failed)
                            by_fold.add((arm, fold, window), failed)

    every = _Tally()
    for row in study.checkpoints:
        if row.selected:
            every.add((row.arm, row.bank, "D1_score"), checkpoint_failed(row, "D1_score"))
            if row.bank == "T_test":
                every.add((row.arm, row.bank, "D0"), checkpoint_failed(row, "D0"))
    return {
        "definition": "share of selected checkpoints that score the failure value (stored as failed or "
                      "with no score for the window)",
        "j0": {"by_arm": by_arm.nested(), "by_arm_cluster": by_cluster.nested(), "by_arm_fold": by_fold.nested()},
        "all_checkpoints": {"by_arm_bank": every.nested()},
    }


def failure_summary(tables: dict) -> dict:
    """{arm: D0 failure rate of the J_0 checkpoints}: the line next to J_0 in the gate summary."""
    return {arm: (cells.get("D0") or {}).get("rate") for arm, cells in tables["j0"]["by_arm"].items()}
