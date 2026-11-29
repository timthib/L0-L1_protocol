"""Reference forecasters the harness owns: seasonal naive, naive, and drift.

Seasonal naive repeats the value from m steps earlier, recursively when the
horizon is longer than m. fit does not choose rows.
"""

from __future__ import annotations

import math

from harness.series import History


class SeasonalNaive:
    def __init__(self, m: int) -> None:
        if m < 1:
            raise ValueError("m must be at least 1")
        self.m = m

    def fit(self, history: History) -> None:
        self._fitted_on = len(history)

    def predict(self, history: History, origin: object) -> list[float]:
        del origin
        buffer = list(history.values())
        out: list[float] = []
        for _ in range(history.horizon):
            src = len(buffer) - self.m
            if src < 0 or buffer[src] is None:
                out.append(math.nan)
            else:
                out.append(float(buffer[src]))
            buffer.append(out[-1])
        return out


class Naive:
    """Repeat the last observed value."""

    def fit(self, history: History) -> None:
        self._fitted_on = len(history)

    def predict(self, history: History, origin: object) -> list[float]:
        del origin
        last = _last_finite(history.values())
        if last is None:
            return [math.nan] * history.horizon
        return [last] * history.horizon


class Drift:
    """Last value plus h times the mean one-step change of the history."""

    def fit(self, history: History) -> None:
        self._fitted_on = len(history)

    def predict(self, history: History, origin: object) -> list[float]:
        del origin
        values = [float(v) for v in history.values() if v is not None]
        if len(values) < 2:
            return [math.nan] * history.horizon
        slope = (values[-1] - values[0]) / (len(values) - 1)
        return [values[-1] + (h + 1) * slope for h in range(history.horizon)]


def _last_finite(values: list[float | None]) -> float | None:
    for value in reversed(values):
        if value is not None and math.isfinite(value):
            return float(value)
    return None
