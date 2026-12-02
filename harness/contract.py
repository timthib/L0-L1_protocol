"""One fit per window, then a predict at each origin.

The harness builds both slices. predict receives values strictly before the
origin, plus the timestamp of that origin. fit receives history through
fit_end and nothing after it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from harness.series import AccessGuard, History, Series, Window


@dataclass
class PredictRecord:
    origin_index: int
    history_end: int
    forecast: list[float]
    guard: AccessGuard


@dataclass
class RollTrace:
    fit_end: int
    fit_length: int
    fit_history: History
    fit_guard: AccessGuard
    predicts: list[PredictRecord] = field(default_factory=list)

    @property
    def fit_calls(self) -> int:
        return 1


def roll_forward(
    model: object,
    series: Series,
    window: Window,
    horizon: int,
    *,
    m: int | None = None,
    frequency: str | None = None,
) -> RollTrace:
    """Refit once on this window, then roll forward over its origins."""
    fit_guard = AccessGuard()
    fit_history = series.history(window.fit_end + 1, horizon, fit_guard, m=m, frequency=frequency)
    model.fit(fit_history)
    predicts: list[PredictRecord] = []
    for origin in window.origins:
        guard = AccessGuard()
        history = series.history(
            origin.index, horizon, guard, include_origin_time=True, m=m, frequency=frequency
        )
        forecast = [float(v) for v in model.predict(history, origin.index)]
        predicts.append(PredictRecord(origin.index, history.end_index, forecast, guard))
    return RollTrace(window.fit_end, len(fit_history), fit_history, fit_guard, predicts)
