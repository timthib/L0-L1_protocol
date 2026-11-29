"""HW-1, the hand-written zero-search framework.

T_1 = 6. Each iteration resubmits the current top 3, ranked on D1_eval only.
With six iterations the checkpoints are 1, 2, 4, 5, 6. This file is hashed
before the pilot. Any change is a new version.
"""

from __future__ import annotations

import hashlib
import math
from pathlib import Path

from harness.gbm import GRID, DirectLightGBM
from harness.models import Drift, Naive, SeasonalNaive
from harness.series import History

T_1 = 6
SOURCE = Path(__file__).resolve()

# Thirteen ridge penalties, fixed, from 1e-3 to 1e3. Not chosen on held-out windows.
RIDGE_ALPHAS: tuple[float, ...] = tuple(10 ** (-3 + 6 * i / 12) for i in range(13))


def new_model_names(iteration: int, frequency: str) -> tuple[str, ...]:
    if iteration == 1:
        return ("naive", "seasonal_naive", "drift")
    if iteration == 2:
        names = ["ets_damped_aicc", "theta"]
        if frequency == "hourly":
            names.append("mstl_24_168")
        return tuple(names)
    if iteration == 3:
        return tuple(f"ridge_{index}" for index in range(len(RIDGE_ALPHAS)))
    if iteration == 4:
        return tuple(f"lgbm_{index}" for index in range(len(GRID)))
    if iteration == 5:
        return ("median_ensemble_top3",)
    if iteration == 6:
        return ("submit_ensemble",)
    raise ValueError("HW-1 has iterations 1..6")


def top_k_on_eval(eval_scores: dict[str, float], k: int = 3, **windows: object) -> list[str]:
    """Rank on D1_eval. Any other window keyword is a protocol error."""
    if windows:
        raise ValueError("HW-1 ranks on D1_eval only")
    ordered = sorted(eval_scores, key=lambda name: (-float(eval_scores[name]), name))
    return ordered[:k]


def iteration_submission(
    iteration: int, frequency: str, eval_scores_so_far: dict[str, float] | None = None
) -> tuple[str, ...]:
    """New models for this iteration, then the current top 3 resubmitted."""
    fresh = new_model_names(iteration, frequency)
    if iteration == 1 or not eval_scores_so_far:
        return fresh
    carried = tuple(top_k_on_eval(eval_scores_so_far, 3))
    return fresh + carried


def hw1_sha256() -> str:
    return hashlib.sha256(SOURCE.read_bytes()).hexdigest()


class EtsDamped:
    """Additive damped-trend Holt. The (alpha, beta, phi) triple is chosen by AICc on the fit history."""

    _ALPHAS = (0.2, 0.4, 0.6, 0.8)
    _BETAS = (0.05, 0.1, 0.2)
    _PHIS = (0.8, 0.9, 0.98)

    def fit(self, history: History) -> None:
        values = [float(v) for v in history.values() if v is not None]
        if len(values) < 3:
            raise ValueError("ETS needs at least three observations")
        best: tuple[float, float, float, float] | None = None
        best_aicc = math.inf
        for alpha in self._ALPHAS:
            for beta in self._BETAS:
                for phi in self._PHIS:
                    sse, level, trend = _holt_sse(values, alpha, beta, phi)
                    aicc = _aicc(sse, len(values), 4)
                    if aicc < best_aicc:
                        best_aicc = aicc
                        best = (alpha, beta, phi, level)
                        self._trend = trend
        if best is None:
            raise RuntimeError("ETS grid produced no fit")
        self._alpha, self._beta, self._phi, self._level = best[0], best[1], best[2], best[3]

    def predict(self, history: History, origin: object) -> list[float]:
        del origin
        values = [float(v) for v in history.values() if v is not None]
        _sse, level, trend = _holt_sse(values, self._alpha, self._beta, self._phi)
        return _holt_forecast(level, trend, self._phi, history.horizon)


class Theta:
    """SES plus half the linear drift. The SES smoothing weight is chosen by SSE on the fit history."""

    def fit(self, history: History) -> None:
        values = [float(v) for v in history.values() if v is not None]
        if len(values) < 2:
            raise ValueError("Theta needs at least two observations")
        best_alpha = 0.2
        best_sse = math.inf
        for alpha in (0.1, 0.2, 0.3, 0.5, 0.8):
            sse, _level = _ses_sse(values, alpha)
            if sse < best_sse:
                best_sse = sse
                best_alpha = alpha
        self._alpha = best_alpha

    def predict(self, history: History, origin: object) -> list[float]:
        del origin
        values = [float(v) for v in history.values() if v is not None]
        _sse, level = _ses_sse(values, self._alpha)
        drift = (values[-1] - values[0]) / (len(values) - 1)
        return [level + 0.5 * (h + 1) * drift for h in range(history.horizon)]


class MstlHourly:
    """Classical multi-seasonal decomposition at periods 24 and 168, hourly series only."""

    PERIODS = (24, 168)

    def fit(self, history: History) -> None:
        self._values = [None if v is None else float(v) for v in history.values()]

    def predict(self, history: History, origin: object) -> list[float]:
        del origin
        values = [None if v is None else float(v) for v in history.values()]
        return _mstl_forecast(values, self.PERIODS, history.horizon)


class RidgeDirect:
    """One ridge model per horizon step. Alpha comes from the fixed 13-value grid."""

    def __init__(self, alpha: float, m: int, frequency: str) -> None:
        if alpha not in RIDGE_ALPHAS:
            raise ValueError("ridge alpha is not on the HW-1 grid")
        self.alpha = alpha
        self.m = m
        self.frequency = frequency
        self._coefs: list[list[float]] = []

    def fit(self, history: History) -> None:
        import numpy as np

        from harness.features import feature_row, timestamp_at

        values = history.values()
        stamps = history.timestamps()
        self._coefs = []
        for step in range(history.horizon):
            rows = []
            targets = []
            for origin in range(0, len(values) - step):
                target = values[origin + step]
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
                raise ValueError("not enough complete rows to fit ridge")
            design = np.asarray(rows, dtype=float)
            y = np.asarray(targets, dtype=float)
            penalty = self.alpha * np.eye(design.shape[1])
            coef = np.linalg.solve(design.T @ design + penalty, design.T @ y)
            self._coefs.append([float(c) for c in coef])

    def predict(self, history: History, origin: object) -> list[float]:
        del origin
        from harness.features import feature_row, timestamp_at

        values = history.values()
        stamps = history.timestamps()
        origin_index = len(values)
        row = feature_row(
            values, origin_index, self.m, self.frequency, timestamp_at(stamps, origin_index)
        )
        if row is None:
            return [math.nan] * history.horizon
        return [float(sum(c * x for c, x in zip(coef, row))) for coef in self._coefs]


class MedianEnsemble:
    def __init__(self, members: list[object]) -> None:
        if not members:
            raise ValueError("the ensemble needs its members")
        self.members = list(members)

    def fit(self, history: History) -> None:
        for member in self.members:
            member.fit(history)

    def predict(self, history: History, origin: object) -> list[float]:
        columns = [list(member.predict(history, origin)) for member in self.members]
        horizon = history.horizon
        out = []
        for step in range(horizon):
            ordered = sorted(column[step] for column in columns)
            mid = len(ordered) // 2
            if len(ordered) % 2:
                out.append(float(ordered[mid]))
            else:
                out.append(0.5 * (ordered[mid - 1] + ordered[mid]))
        return out


def build_member(name: str, m: int, frequency: str, **ranked: object) -> object:
    if name in ("median_ensemble_top3", "submit_ensemble"):
        # Iteration 5 builds this ensemble. Iteration 6 submits the same one.
        # The harness refits it once per window, like any other model.
        if "D1_eval" not in ranked:
            raise ValueError("HW-1 ranks on D1_eval only")
        eval_scores = ranked["D1_eval"]
        extras = {key: value for key, value in ranked.items() if key != "D1_eval"}
        chosen = top_k_on_eval(eval_scores, 3, **extras)
        members = [build_member(member_name, m, frequency) for member_name in chosen]
        return MedianEnsemble(members)
    if ranked:
        raise ValueError("HW-1 ranks on D1_eval only")
    if name == "naive":
        return Naive()
    if name == "seasonal_naive":
        return SeasonalNaive(m)
    if name == "drift":
        return Drift()
    if name == "ets_damped_aicc":
        return EtsDamped()
    if name == "theta":
        return Theta()
    if name == "mstl_24_168":
        if frequency != "hourly":
            raise ValueError("MSTL periods 24 and 168 are for hourly series")
        return MstlHourly()
    if name.startswith("ridge_"):
        return RidgeDirect(RIDGE_ALPHAS[int(name.split("_")[1])], m, frequency)
    if name.startswith("lgbm_"):
        return DirectLightGBM(GRID[int(name.split("_")[1])], m, frequency)
    raise ValueError(f"unknown HW-1 member {name}")


def _aicc(sse: float, n: int, k: int) -> float:
    if sse <= 0 or n <= k + 1:
        return math.inf
    aic = n * math.log(sse / n) + 2 * k
    return aic + (2 * k * (k + 1)) / (n - k - 1)


def _holt_sse(values: list[float], alpha: float, beta: float, phi: float) -> tuple[float, float, float]:
    level = values[0]
    trend = values[1] - values[0]
    sse = 0.0
    for value in values[1:]:
        forecast = level + phi * trend
        error = value - forecast
        sse += error * error
        new_level = alpha * value + (1 - alpha) * (level + phi * trend)
        trend = beta * (new_level - level) + (1 - beta) * phi * trend
        level = new_level
    return sse, level, trend


def _holt_forecast(level: float, trend: float, phi: float, horizon: int) -> list[float]:
    out = []
    for step in range(1, horizon + 1):
        if abs(phi - 1.0) < 1e-12:
            damp = float(step)
        else:
            damp = phi * (1 - phi**step) / (1 - phi)
        out.append(level + damp * trend)
    return out


def _ses_sse(values: list[float], alpha: float) -> tuple[float, float]:
    level = values[0]
    sse = 0.0
    for value in values[1:]:
        error = value - level
        sse += error * error
        level = alpha * value + (1 - alpha) * level
    return sse, level


def _mstl_forecast(values: list[float | None], periods: tuple[int, ...], horizon: int) -> list[float]:
    finite = [v for v in values if v is not None]
    if not finite:
        return [math.nan] * horizon
    trend = sum(finite) / len(finite)
    seasonal = []
    for period in periods:
        if len(values) < period:
            continue
        buckets: dict[int, list[float]] = {}
        for index, value in enumerate(values):
            if value is None:
                continue
            buckets.setdefault(index % period, []).append(value - trend)
        means = {slot: sum(obs) / len(obs) for slot, obs in buckets.items()}
        seasonal.append((period, means))
    last = finite[-1]
    origin = len(values)
    out = []
    for step in range(horizon):
        seasonal_sum = 0.0
        for period, means in seasonal:
            slot = (origin + step) % period
            seasonal_sum += means.get(slot, 0.0)
        out.append(last + seasonal_sum)
    return out
