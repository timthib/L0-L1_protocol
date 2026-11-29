"""Log relative MASE.

s = -log(MASE / MASE_naive). A failure is -log 2, which is the score of a
model twice as bad as seasonal naive. A real forecast worse than that keeps
its real value.
"""

from __future__ import annotations

import math

FAILURE_S = -math.log(2.0)
TIE_EPS = 1e-6
SCALE_FLOOR = 1e-8


class TaskDropped(Exception):
    """The MASE scale is still below 1e-8 after the m = 1 fallback."""


def mase_scale(train_values: list[float | None], m: int) -> float | None:
    """In-sample MAE of seasonal naive on D1_train. Missing pairs are ignored."""
    if m < 1 or len(train_values) <= m:
        return None
    total = 0.0
    count = 0
    for i in range(m, len(train_values)):
        current = train_values[i]
        previous = train_values[i - m]
        if current is None or previous is None:
            continue
        total += abs(current - previous)
        count += 1
    if count == 0:
        return None
    return total / count


def choose_m(
    train_values: list[float | None], m: int, frequency: str
) -> tuple[int, float | None, str]:
    """Season length, scale, and the note. None scale means the task is dropped."""
    used = m
    note = "frequency rule"
    if frequency == "weekly" and len(train_values) < 3 * 52:
        used = 1
        note = "weekly history shorter than 3*52, m=1"
    scale = mase_scale(train_values, used)
    if scale is not None and scale < SCALE_FLOOR and used != 1:
        scale = mase_scale(train_values, 1)
        used = 1
        note = "scale below 1e-8, recomputed with m=1"
    if scale is None or scale < SCALE_FLOOR:
        return used, None, note
    return used, scale, note


def log_relative_mase(model_mase: float, naive_mase: float) -> float:
    if naive_mase <= 0 or model_mase < 0:
        raise ValueError("MASE values must be positive for the naive and non-negative for the model")
    return -math.log(model_mase / naive_mase)


def score_from_mae(model_mae: float, naive_mae: float) -> float:
    """The scale cancels, so the MAE ratio is the MASE ratio."""
    if naive_mae <= 0 or model_mae < 0:
        raise ValueError("MAE values must be positive for the naive and non-negative for the model")
    return -math.log(model_mae / naive_mae)
