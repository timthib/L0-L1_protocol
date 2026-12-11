"""Which tasks each fold may load in the search, and the loader.

The search loads T_train (steps 3-5) and T_eval (step 6). It never loads T_test, and never
anything at or after D0_START: `pilot.bank.load_d1_task` keeps D1 only and refuses a D0
timestamp. Planning (dry run, L0's task description) uses only the cluster assignment and the
task calendar, never a series file.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from data.lib.windows import TASKS
from experiment.config import FOLDS

REPO = Path(__file__).resolve().parents[1]
CLUSTERS = REPO / "clusters_assigment" / "cluster_assignment.json"
SEARCH_ROLES = ("T_train", "T_eval")

# Same calendar list the pilot gave L0 (the GBM / HW-1 feature set, agents' interface).
CALENDAR = [
    "time_index",
    "hour (hourly tasks only)",
    "dayofweek",
    "month",
    "sin_m_1",
    "cos_m_1",
    "sin_m_2",
    "cos_m_2",
    "sin_year_1",
    "cos_year_1",
    "sin_year_2",
    "cos_year_2",
]


class SealError(RuntimeError):
    """A search process asked for T_test, D0, or a task outside its fold role."""


def load_groups(path: Path = CLUSTERS) -> dict[str, tuple[str, ...]]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    return {k: tuple(v) for k, v in doc["groups"].items()}


def fold_banks(fold: int, groups: dict[str, tuple[str, ...]] | None = None) -> dict[str, tuple[str, ...]]:
    groups = groups or load_groups()
    g_train, g_eval, g_test = FOLDS[fold]
    banks = {"T_train": groups[g_train], "T_eval": groups[g_eval], "T_test": groups[g_test]}
    if set(banks["T_test"]) & (set(banks["T_train"]) | set(banks["T_eval"])):
        raise SealError(f"fold {fold}: a T_test cluster is also in T_train or T_eval")
    return banks


def search_tasks(fold: int, role: str, limit: int | None = None,
                 groups: dict[str, tuple[str, ...]] | None = None) -> tuple[str, ...]:
    """Tasks the search may use in this role. T_test is refused here, by name."""
    if role not in SEARCH_ROLES:
        raise SealError(f"the search never loads {role}")
    tasks = tuple(sorted(fold_banks(fold, groups)[role]))
    return tasks if limit is None else tasks[:limit]


def l0_spec(train_tasks: tuple[str, ...]) -> dict:
    """L0's task-type description from the calendar only (no series read).

    For fold 1 this is the text the M7 pilot gave L0. It names T_train tasks only.
    """
    kinds: list[str] = []
    hs: list[str] = []
    ms: list[str] = []
    for name in train_tasks:
        spec = TASKS[name]
        kind = f"{spec.frequency} (H={spec.H}, m={spec.m})"
        if kind not in kinds:
            kinds.append(kind)
        if str(spec.H) not in hs:
            hs.append(str(spec.H))
        if str(spec.m) not in ms:
            ms.append(str(spec.m))

    def _or(items: list[str]) -> str:
        return items[0] if len(items) == 1 else ", ".join(items[:-1]) + ", or " + items[-1]

    return {
        "task": f"T_train ({', '.join(train_tasks)})",
        "frequency": ", ".join(kinds),
        "H": f"task-dependent ({_or(hs)} via history.horizon / task_spec)",
        "m": f"task-dependent ({_or(ms)} via history.m / task_spec)",
        "calendar": list(CALENDAR),
    }


def load_bank(fold: int, role: str, scratch: Path, limit: int | None = None) -> tuple[dict, list[dict]]:
    """Load the D1 of every task of this fold's role. Refuses T_test and checks the windows."""
    from pilot.bank import load_d1_task  # data deps only on the server path

    tasks = search_tasks(fold, role, limit)
    sealed = set(fold_banks(fold)["T_test"])
    held: dict = {}
    public: list[dict] = []
    try:
        for name in tasks:
            if name in sealed:  # defence in depth; search_tasks already refuses the role
                raise SealError(f"{name} is a T_test cluster of fold {fold}")
            item, summary = load_d1_task(name, scratch)
            summary = dict(summary, bank=role, fold=fold)
            held[name] = item
            public.append(summary)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    bad_counts = [row["task"] for row in public if not row["origins_table_match"]]
    if bad_counts:
        raise RuntimeError(f"D1 window origin counts differ from data/spec/windows.json: {bad_counts}")
    bad_hash = [row["task"] for row in public if not row["agent_hash_match"]]
    if bad_hash:
        raise RuntimeError(f"agent-visible D1 parquet hashes differ from manifest.json: {bad_hash}")
    dropped = [row["task"] for row in public if not row["scale_ok"]]
    if dropped:
        raise RuntimeError(f"MASE scale below 1e-8 after m = 1 (must be on the hashed drop list): {dropped}")
    return held, public
