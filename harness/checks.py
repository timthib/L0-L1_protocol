"""Checks before a selected model is scored on D1_score.

Any failure yields s = -log 2. Bit-identical predictions are recorded and are
not a pass condition. The reproducibility comparison is the relative error on
D1_sel, and it fails only above 5 percent.
"""

from __future__ import annotations

import math

from harness.contract import RollTrace
from harness.series import Window

RELATIVE_TOLERANCE = 0.05


def output_valid(trace: RollTrace, window: Window, horizon: int) -> bool:
    if len(trace.predicts) != len(window.origins):
        return False
    for record in trace.predicts:
        if len(record.forecast) != horizon:
            return False
        if any(not math.isfinite(value) for value in record.forecast):
            return False
    return True


def relative_error_ok(logged_error: float, rerun_error: float, tolerance: float = RELATIVE_TOLERANCE) -> bool:
    """True when the re-run is within the relative tolerance, inclusive."""
    if logged_error == 0:
        return rerun_error == 0
    return abs(rerun_error - logged_error) / abs(logged_error) <= tolerance


def predictions_bit_identical(first: list[list[float]], second: list[list[float]]) -> bool:
    return first == second


def leakage_free(trace: RollTrace, window: Window) -> bool:
    """fit stops at fit_end. Each predict stops before its origin. No extra reads."""
    if trace.fit_guard.reads:
        return False
    if trace.fit_history.end_index != window.fit_end + 1:
        return False
    if len(trace.predicts) != len(window.origins):
        return False
    for record, origin in zip(trace.predicts, window.origins):
        if record.guard.reads:
            return False
        if record.history_end != origin.index:
            return False
        if record.history_end > origin.index:
            return False
    return True
