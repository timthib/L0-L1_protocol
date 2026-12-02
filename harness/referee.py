"""Score one window, then apply the three checks before D1_score counts."""

from __future__ import annotations

import math

from harness.checks import leakage_free, predictions_bit_identical, relative_error_ok
from harness.contract import RollTrace, roll_forward
from harness.models import SeasonalNaive
from harness.scoring import FAILURE_S, TaskDropped, choose_m, score_from_mae
from harness.series import Series, Window


def _finite(value: object) -> bool:
    if value is None:
        return False
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    return math.isfinite(number)


def seasonal_lag(prefix: list, m: int, step: int) -> float:
    """The value seasonal naive would repeat at this horizon step.

    The lag walks forward inside the horizon. A later step that would repeat
    an earlier missing lag is missing too.
    """
    if m < 1 or step < 0:
        return math.nan
    buffer = list(prefix)
    value = math.nan
    for _ in range(step + 1):
        src = len(buffer) - m
        if src < 0 or not _finite(buffer[src]):
            value = math.nan
        else:
            value = float(buffer[src])
        buffer.append(value)
    return value


def _horizon_ok(trace: RollTrace, window: Window, horizon: int) -> bool:
    if len(trace.predicts) != len(window.origins):
        return False
    return all(len(record.forecast) == horizon for record in trace.predicts)


def account_window(trace: RollTrace, series: Series, window: Window, m: int) -> tuple[float | None, int]:
    """MAE on scoreable steps, and the count of steps omitted for a missing lag.

    A step is scoreable when the origin is scored, the target is finite, and
    the seasonal-naive lag is finite. A non-finite forecast on a scoreable
    step voids the window. One omitted step does not. None means no scoreable
    step remains, or a scoreable step has a non-finite forecast.
    """
    total = 0.0
    count = 0
    omitted = 0
    for record, origin in zip(trace.predicts, window.origins):
        if not origin.scored:
            continue
        prefix = series.values[: origin.index]
        for step, predicted in enumerate(record.forecast):
            lag = seasonal_lag(prefix, m, step)
            index = origin.index + step
            target = series.values[index] if index < len(series.values) else None
            if not _finite(lag):
                omitted += 1
            if not _finite(target) or not _finite(lag):
                continue
            if not _finite(predicted):
                return None, omitted
            total += abs(float(predicted) - float(target))
            count += 1
    if count == 0:
        return None, omitted
    return total / count, omitted


def omitted_lag_steps(series: Series, window: Window, m: int, horizon: int) -> int:
    """Scored-origin steps whose seasonal lag is missing. The count is logged."""
    omitted = 0
    for origin in window.origins:
        if not origin.scored:
            continue
        prefix = series.values[: origin.index]
        for step in range(horizon):
            if not _finite(seasonal_lag(prefix, m, step)):
                omitted += 1
    return omitted


def window_mae(trace: RollTrace, series: Series, window: Window, m: int) -> float | None:
    """Mean absolute error on scoreable steps. See account_window."""
    mae, _omitted = account_window(trace, series, window, m)
    return mae


def score_window(
    model: object,
    series: Series,
    window: Window,
    horizon: int,
    m: int,
    frequency: str,
    train_end: int,
) -> float:
    """Refit once, roll forward, and return s. Invalid output is the failure value.

    The scale is the in-sample seasonal-naive MAE on the training prefix only.
    """
    train = series.values[: train_end + 1]
    used_m, scale, _note = choose_m(train, m, frequency)
    if scale is None:
        raise TaskDropped("MASE scale is below 1e-8")
    try:
        trace = roll_forward(model, series, window, horizon, m=m, frequency=frequency)
    except Exception:
        return FAILURE_S
    if not _horizon_ok(trace, window, horizon):
        return FAILURE_S
    model_mae, _omitted = account_window(trace, series, window, used_m)
    if model_mae is None:
        return FAILURE_S
    baseline = roll_forward(SeasonalNaive(used_m), series, window, horizon)
    naive_mae, _naive_omitted = account_window(baseline, series, window, used_m)
    if naive_mae is None:
        return FAILURE_S
    if model_mae == 0.0 and naive_mae == 0.0:
        return 0.0
    if naive_mae <= 0:
        return FAILURE_S
    return score_from_mae(model_mae, naive_mae)


def score_after_checks(
    model: object,
    rerun: object,
    series: Series,
    sel_window: Window,
    score_window_spec: Window,
    horizon: int,
    m: int,
    frequency: str,
    train_end: int,
) -> tuple[float, bool]:
    """Validity, the 5% D1_sel re-run, and leakage. Then s on D1_score.

    Returns the score and whether the two D1_sel forecasts were bit-identical.
    The re-run is a separate fit. It is not the window's single scoring fit.
    """
    used_m, _scale, _note = choose_m(series.values[: train_end + 1], m, frequency)
    try:
        first = roll_forward(model, series, sel_window, horizon, m=m, frequency=frequency)
        second = roll_forward(rerun, series, sel_window, horizon, m=m, frequency=frequency)
    except Exception:
        return FAILURE_S, False
    bit_identical = predictions_bit_identical(
        [record.forecast for record in first.predicts],
        [record.forecast for record in second.predicts],
    )
    logged = window_mae(first, series, sel_window, used_m)
    rerun_error = window_mae(second, series, sel_window, used_m)
    # A non-finite value on an omitted step is not an invalid forecast.
    # A non-finite value on a scoreable step makes window_mae return None.
    valid = _horizon_ok(first, sel_window, horizon) and _horizon_ok(second, sel_window, horizon)
    stable = (
        logged is not None
        and rerun_error is not None
        and relative_error_ok(logged, rerun_error)
    )
    clean = leakage_free(first, sel_window) and leakage_free(second, sel_window)
    if not (valid and stable and clean):
        return FAILURE_S, bit_identical
    # A fresh object would be required if fit mutates into a one-shot model.
    # The same instance is refit once on the scoring window, which is the rule.
    value = score_window(model, series, score_window_spec, horizon, m, frequency, train_end)
    return value, bit_identical


def empty_run_checkpoint_scores(completed: int) -> list[float]:
    """A run with no completed iteration has no iteration index and one failure score.

    `checkpoint_iterations(0)` stays empty. This score is still the single checkpoint.
    """
    if completed != 0:
        raise ValueError("this score is only for a run with no completed iteration")
    return [FAILURE_S]
