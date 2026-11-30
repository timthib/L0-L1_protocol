"""Synthetic registries with a planted effect and a planted null.

Scores are constants. There are no series values. The cluster groups are the
ones in clusters_assigment/cluster_assignment.json. Identity is written by
harness.registry at save time.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from harness.registry import Registry

from analysis.clusters import clusters_in_role, load_groups, role_of


R = 4
OUTER = 5
INNER = 5
N_E = 4
ARMS = ("l0", "no_feedback", "independent")

# Binary-exact checkpoint grids. L0's elected J_0 is 0.5 and P is 0.75.
L0_TEST_D0 = (0.25, 0.375, 0.5, 0.625, 0.75)
L0_TEST_SCORE = (0.625, 0.625, 0.625, 0.625, 0.625)
L0_TRAIN_D0 = (0.625, 0.625, 0.625, 0.625, 0.625)
L0_EVAL_D0 = (0.5625, 0.5625, 0.5625, 0.5625, 0.5625)
NF_LEVEL = 0.5
IS_LEVEL = 0.125
IS_SCORE = 0.25
# J_0 of the framework elected at outer iterations 1..4. Iteration 5 is L0_TEST_D0.
L0_CURVE = {1: 0.125, 2: 0.25, 3: 0.375, 4: 0.4375}
NULL_BASE = 0.5
NULL_DIFF = {
    "FLUNET": 0.25,
    "IRCEL": 0.25,
    "LYFT": 0.25,
    "RIVM": -0.25,
    "TOR": -0.25,
    "ARXIV": 0.25,
    "ENERGINET": 0.25,
    "GIOS": -0.25,
    "TREASURY": -0.25,
    "ZENODO": 0.0,
    "BFE": 0.25,
    "MUENCHEN_RAD": 0.25,
    "STACKEX": 0.25,
    "WATERINFO_VL": -0.25,
    "XVPCA": -0.25,
}
GBM_D0 = 0.25
GBM_SCORE = 0.25

_FAMILY_SOURCE = {
    1: "class SeasonalNaive:\n    pass\n\ndef run(api, budget, seed):\n    return SeasonalNaive()\n",
    2: (
        "from statsmodels.tsa.holtwinters import ExponentialSmoothing\n\n"
        "def run(api, budget, seed):\n    return ExponentialSmoothing(None)\n"
    ),
    3: "class Theta:\n    pass\n\ndef run(api, budget, seed):\n    return Theta()\n",
    4: "from sklearn.linear_model import Ridge\n\ndef run(api, budget, seed):\n    return Ridge(alpha=1.0)\n",
    5: "def run(api, budget, seed):\n    return LGBMRegressor()\n",
}


def train_level(iteration: int, position: int) -> float:
    base = 0.25 + 0.0625 * iteration
    if position == 1:
        base -= 0.03125
    return base


def eval_level(arm: str, iteration: int, position: int) -> float:
    train = train_level(iteration, position)
    if arm == "l0":
        return train + 0.03125 * iteration
    if arm == "independent":
        return train + 0.25
    return train


def framework_text(iteration: int, position: int) -> tuple[str, str]:
    token = f"variant_{iteration}_{position}"
    source = _FAMILY_SOURCE[iteration] + f"\n{token} = {position}\n"
    prompts = f"prompt {token}\n"
    return source, prompts


def _digest(source: str, prompts: str) -> str:
    return hashlib.sha256((source + "\n" + prompts).encode("utf-8")).hexdigest()


def _flat(value: float) -> tuple[float, ...]:
    return tuple(value for _ in range(INNER))


def _score_rows(tasks: list[str], level: float) -> list[dict]:
    return [{"task": task, "seed": 0, "checkpoints": [level] * INNER} for task in tasks]


def _run_id(fold: int, arm: str, run_index: int) -> str:
    return f"f{fold}-{arm}-r{run_index}"


def _save_framework(registry: Registry, *, fold, arm, run_index, iteration, position, source, prompts, train_rows, eval_rows) -> str:
    digest = _digest(source, prompts)
    registry.save_model(
        {
            "run": _run_id(fold, arm, run_index),
            "step": iteration,
            "framework": f"i{iteration}p{position}",
            "framework_hash": digest,
            "task": "-",
            "bank": "framework",
            "seed": 0,
            "checkpoint": 0,
            "t_c": 0,
            "model": "framework",
            "iteration_built": 0,
            "parent": "",
        },
        {
            "kind": "framework",
            "arm": arm,
            "fold": fold,
            "run_index": run_index,
            "outer_iteration": iteration,
            "position": position,
            "cost": 1.0,
            "framework_py": source,
            "prompts": prompts,
            "train_scores": train_rows,
            "eval_scores": eval_rows,
            "n_e": N_E,
            "outer_completed": OUTER,
        },
    )
    return digest


def _save_grid(registry, *, fold, arm, run_index, iteration, position, digest, task, bank, d0, score, model, selected, e_after) -> None:
    for checkpoint, (s_d0, s_score) in enumerate(zip(d0, score), start=1):
        registry.save_model(
            {
                "run": _run_id(fold, arm, run_index),
                "step": iteration,
                "framework": f"i{iteration}p{position}",
                "framework_hash": digest,
                "task": task,
                "bank": bank,
                "seed": 0,
                "checkpoint": checkpoint,
                "t_c": checkpoint,
                "model": model,
                "iteration_built": checkpoint,
                "parent": digest,
            },
            {
                "kind": "checkpoint",
                "arm": arm,
                "fold": fold,
                "run_index": run_index,
                "failed": False,
                "selected": selected,
                "s_d0": s_d0,
                "s_d1_score": s_score,
                "e_after": e_after,
                "estimator_classes": [],
            },
        )


def _test_grid(scenario: str, arm: str, iteration: int, cluster: str) -> tuple[tuple[float, ...], tuple[float, ...]]:
    if scenario == "null":
        level = NULL_BASE + (NULL_DIFF[cluster] if arm == "l0" else 0.0)
        return _flat(level), _flat(level)
    if iteration < OUTER:
        if arm == "l0":
            return _flat(L0_CURVE[iteration]), _flat(L0_CURVE[iteration])
        if arm == "no_feedback":
            return _flat(NF_LEVEL), _flat(NF_LEVEL)
        return _flat(IS_LEVEL), _flat(IS_SCORE)
    if arm == "l0":
        return L0_TEST_D0, L0_TEST_SCORE
    if arm == "no_feedback":
        return _flat(NF_LEVEL), _flat(NF_LEVEL)
    return _flat(IS_LEVEL), _flat(IS_SCORE)


def _role_grid(scenario: str, arm: str, role: str, cluster: str) -> tuple[tuple[float, ...], tuple[float, ...]] | None:
    """D0 grid for the elected framework on a non-test bank. None if this role is test."""
    if role == "T_test":
        return None
    if scenario == "null":
        level = NULL_BASE + (NULL_DIFF[cluster] if arm == "l0" else 0.0)
        return _flat(level), _flat(level)
    if arm == "l0" and role == "T_train":
        return L0_TRAIN_D0, L0_TRAIN_D0
    if arm == "l0" and role == "T_eval":
        return L0_EVAL_D0, L0_EVAL_D0
    if arm == "no_feedback" and role == "T_train":
        return _flat(0.5625), _flat(0.5625)
    if arm == "no_feedback" and role == "T_eval":
        return _flat(0.53125), _flat(0.53125)
    return _flat(IS_LEVEL), _flat(IS_SCORE)


def build_scenario(root: Path, scenario: str, groups: dict[str, list[str]] | None = None) -> Path:
    if scenario not in {"effect", "null"}:
        raise ValueError("scenario is effect or null")
    grouped = groups if groups is not None else load_groups()
    registry = Registry(root)
    for task in [cluster for members in grouped.values() for cluster in members]:
        registry.save_model(
            {
                "run": "reference",
                "step": 0,
                "framework": "gbm",
                "framework_hash": "0" * 64,
                "task": task,
                "bank": "T_test",
                "seed": 0,
                "checkpoint": 1,
                "t_c": 1,
                "model": "gbm",
                "iteration_built": 1,
                "parent": "",
            },
            {"kind": "reference", "s_d0": GBM_D0, "s_d1_score": GBM_SCORE},
        )
    for fold in (1, 2, 3):
        banks = {
            "T_train": clusters_in_role(grouped, fold, "T_train"),
            "T_eval": clusters_in_role(grouped, fold, "T_eval"),
            "T_test": clusters_in_role(grouped, fold, "T_test"),
        }
        for arm in ARMS:
            for run_index in range(R):
                _write_run(registry, grouped, scenario, fold, arm, run_index, banks)
    return root


def _write_run(registry, groups, scenario, fold, arm, run_index, banks) -> None:
    for iteration in range(1, OUTER + 1):
        for position in (0, 1):
            source, prompts = framework_text(iteration, position)
            train_rows = _score_rows(banks["T_train"], train_level(iteration, position))
            eval_rows = _score_rows(banks["T_eval"], eval_level(arm, iteration, position))
            digest = _save_framework(
                registry,
                fold=fold,
                arm=arm,
                run_index=run_index,
                iteration=iteration,
                position=position,
                source=source,
                prompts=prompts,
                train_rows=train_rows,
                eval_rows=eval_rows,
            )
            if position != 0:
                continue
            for task in banks["T_test"]:
                d0, score = _test_grid(scenario, arm, iteration, task)
                _save_grid(
                    registry,
                    fold=fold,
                    arm=arm,
                    run_index=run_index,
                    iteration=iteration,
                    position=position,
                    digest=digest,
                    task=task,
                    bank="T_test",
                    d0=d0,
                    score=score,
                    model="selected",
                    selected=True,
                    e_after=1.0,
                )
            if iteration != OUTER:
                continue
            for role in ("T_train", "T_eval"):
                for task in banks[role]:
                    grid = _role_grid(scenario, arm, role, task)
                    if grid is None:
                        continue
                    _save_grid(
                        registry,
                        fold=fold,
                        arm=arm,
                        run_index=run_index,
                        iteration=iteration,
                        position=position,
                        digest=digest,
                        task=task,
                        bank=role_of(groups, fold, task),
                        d0=grid[0],
                        score=grid[1],
                        model="selected",
                        selected=True,
                        e_after=1.0,
                    )
            for task in banks["T_test"]:
                _save_alts(registry, fold, arm, run_index, digest, task)


def _save_alts(registry, fold, arm, run_index, digest, task) -> None:
    """Two other models at the last checkpoint, so RQ2's set has size 3."""
    alts = (
        ("alt-1", 0.5, 0.75, 1.5),
        ("alt-2", 0.5, 0.5, 0.5),
    )
    for model, s_d0, s_score, error in alts:
        registry.save_model(
            {
                "run": _run_id(fold, arm, run_index),
                "step": OUTER,
                "framework": f"i{OUTER}p0",
                "framework_hash": digest,
                "task": task,
                "bank": "T_test",
                "seed": 0,
                "checkpoint": INNER,
                "t_c": INNER,
                "model": model,
                "iteration_built": INNER,
                "parent": digest,
            },
            {
                "kind": "checkpoint",
                "arm": arm,
                "fold": fold,
                "run_index": run_index,
                "failed": False,
                "selected": False,
                "s_d0": s_d0,
                "s_d1_score": s_score,
                "e_after": error,
                "estimator_classes": [],
            },
        )


def build_ops(root: Path) -> Path:
    """Search-time run records. No task bank and no scores."""
    registry = Registry(root)
    for fold in (1, 2, 3):
        for arm in ARMS:
            for run_index in range(R):
                payload = {
                    "kind": "run",
                    "arm": arm,
                    "fold": fold,
                    "run_index": run_index,
                    "status": "finished",
                    "iterations_completed": 10,
                    "iterations_planned": 10,
                    "tokens": 500_000,
                    "gpu_seconds": 30.0,
                    "cpu_core_seconds": 80.0,
                    "token_cap": 2_000_000,
                    "gpu_cap": 10_000.0,
                    "cpu_cap": 10_000.0,
                    "checkpoints_failed": 1,
                    "checkpoints_total": 200,
                    "api_errors": 0,
                    "elected": "i5p0",
                }
                if arm == "l0" and fold == 1 and run_index == 0:
                    payload.update(
                        {
                            "status": "running",
                            "iterations_completed": 6,
                            "tokens": 1_800_000,
                            "checkpoints_failed": 4,
                            "checkpoints_total": 80,
                            "api_errors": 2,
                            "elected": "",
                        }
                    )
                if arm == "independent" and fold == 2 and run_index == 1:
                    payload.update(
                        {
                            "status": "stalled",
                            "iterations_completed": 3,
                            "tokens": 400_000,
                            "api_errors": 5,
                            "elected": "",
                        }
                    )
                registry.save_model(
                    {
                        "run": _run_id(fold, arm, run_index),
                        "step": 0,
                        "framework": "-",
                        "framework_hash": "0" * 64,
                        "task": "-",
                        "bank": "run",
                        "seed": 0,
                        "checkpoint": 0,
                        "t_c": 0,
                        "model": "run",
                        "iteration_built": 0,
                        "parent": "",
                    },
                    payload,
                )
    return root
