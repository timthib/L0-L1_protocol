"""Gradient-boosting reference. One fixed grid, chosen on D1_eval only.

LightGBM, one direct model per horizon step, L1 loss, seed 0.
A tie within 1e-6 goes to fewer trees, then the lower learning rate, then fewer leaves.
"""

from __future__ import annotations

from dataclasses import dataclass

from harness.features import feature_names, feature_row, timestamp_at
from harness.scoring import TIE_EPS
from harness.series import History


@dataclass(frozen=True)
class GridPoint:
    num_leaves: int
    learning_rate: float
    n_estimators: int
    min_child_samples: int = 20
    subsample: float = 0.8
    colsample_bytree: float = 0.8
    objective: str = "regression_l1"
    seed: int = 0

    def as_params(self) -> dict:
        return {
            "num_leaves": self.num_leaves,
            "learning_rate": self.learning_rate,
            "n_estimators": self.n_estimators,
            "min_child_samples": self.min_child_samples,
            "subsample": self.subsample,
            "colsample_bytree": self.colsample_bytree,
            "objective": self.objective,
            "seed": self.seed,
            "verbose": -1,
        }


def _grid() -> tuple[GridPoint, ...]:
    points = []
    for num_leaves in (15, 31):
        for learning_rate in (0.05, 0.1):
            for n_estimators in (200, 500):
                points.append(
                    GridPoint(
                        num_leaves=num_leaves,
                        learning_rate=learning_rate,
                        n_estimators=n_estimators,
                    )
                )
    return tuple(points)


GRID: tuple[GridPoint, ...] = _grid()


def _grid_beats(left: GridPoint, left_score: float, right: GridPoint, right_score: float) -> bool:
    if abs(left_score - right_score) < TIE_EPS:
        return (left.n_estimators, left.learning_rate, left.num_leaves) < (
            right.n_estimators,
            right.learning_rate,
            right.num_leaves,
        )
    return left_score > right_score


def select_grid_point(eval_scores: dict[GridPoint, float], **windows: object) -> GridPoint:
    """Keep the point with the best mean s on D1_eval.

    `windows` is rejected. D1_sel, D1_score, and D0 are not inputs.
    """
    if windows:
        raise ValueError("the grid is chosen on D1_eval only")
    if set(eval_scores) != set(GRID):
        raise ValueError("the fixed eight-point grid is the only set of candidates")
    chosen: GridPoint | None = None
    chosen_score = 0.0
    for point, score in eval_scores.items():
        if isinstance(score, dict):
            raise ValueError("pass the mean s on D1_eval, not per-window scores")
        if chosen is None or _grid_beats(point, float(score), chosen, chosen_score):
            chosen = point
            chosen_score = float(score)
    if chosen is None:
        raise ValueError("the grid is empty")
    return chosen


class DirectLightGBM:
    """One LightGBM model per horizon step. fit imports lightgbm; the grid does not."""

    def __init__(self, point: GridPoint, m: int, frequency: str) -> None:
        if point not in GRID:
            raise ValueError("DirectLightGBM only runs a point from the fixed grid")
        self.point = point
        self.m = m
        self.frequency = frequency
        self._boosters: list[object] = []
        self._horizon = 0

    def fit(self, history: History) -> None:
        import lightgbm as lgb

        values = history.values()
        stamps = history.timestamps()
        self._horizon = history.horizon
        self._boosters = []
        for step in range(history.horizon):
            rows: list[list[float]] = []
            targets: list[float] = []
            last_target = len(values) - step
            for origin in range(0, last_target):
                target_index = origin + step
                target = values[target_index]
                if target is None:
                    continue
                row = feature_row(
                    values, origin, self.m, self.frequency, timestamp_at(stamps, origin)
                )
                if row is None:
                    continue
                rows.append(row)
                targets.append(float(target))
            if not rows:
                raise ValueError("not enough complete rows to fit the direct model")
            booster = lgb.LGBMRegressor(**self.point.as_params())
            booster.fit(rows, targets)
            self._boosters.append(booster)

    def predict(self, history: History, origin: object) -> list[float]:
        del origin
        if len(self._boosters) != history.horizon:
            raise RuntimeError("fit once on this window before predict")
        values = history.values()
        stamps = history.timestamps()
        origin_index = len(values)
        row = feature_row(
            values, origin_index, self.m, self.frequency, timestamp_at(stamps, origin_index)
        )
        if row is None:
            raise ValueError("the origin is missing a lag")
        return [float(booster.predict([row])[0]) for booster in self._boosters]


def column_names(m: int, frequency: str) -> tuple[str, ...]:
    return feature_names(m, frequency)
