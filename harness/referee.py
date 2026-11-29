"""Score one window, then apply the three checks before D1_score counts."""

from __future__ import annotations

import math

from harness.checks import leakage_free, output_valid, predictions_bit_identical, relative_error_ok
from harness.contract import RollTrace, roll_forward
from harness.models import SeasonalNaive
from harness.scoring import FAILURE_S, TaskDropped, choose_m, score_from_mae
from harness.series import Series, Window


def window_mae(trace: RollTrace, series: Series, window: Window) -> float | None:
    """Mean absolute error over scored origins and finite targets. Gaps are skipped."""
    total = 0.0
    count = 0
    for record, origin in zip(trace.predicts, window.origins):
        if not origin.scored:
            continue
        for step, predicted in enumerate(record.forecast):
            if not math.isfinite(predicted):
                return None
            index = origin.index + step
            if index >= len(series.values):
                return None
            actual = series.values[index]
            if actual is None:
                continue
            total += abs(predicted - actual)
            count += 1
    if count == 0:
        return None
    return total / count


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
        trace = roll_forward(model, series, window, horizon)
    except Exception:
        return FAILURE_S
    if not output_valid(trace, window, horizon):
        return FAILURE_S
    model_mae = window_mae(trace, series, window)
    if model_mae is None:
        return FAILURE_S
    baseline = roll_forward(SeasonalNaive(used_m), series, window, horizon)
    naive_mae = window_mae(baseline, series, window)
    if naive_mae is None or naive_mae <= 0:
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
    try:
        first = roll_forward(model, series, sel_window, horizon)
        second = roll_forward(rerun, series, sel_window, horizon)
    except Exception:
        return FAILURE_S, False
    bit_identical = predictions_bit_identical(
        [record.forecast for record in first.predicts],
        [record.forecast for record in second.predicts],
    )
    logged = window_mae(first, series, sel_window)
    rerun_error = window_mae(second, series, sel_window)
    valid = output_valid(first, sel_window, horizon) and output_valid(second, sel_window, horizon)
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
