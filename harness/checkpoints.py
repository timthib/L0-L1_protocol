"""Checkpoint iterations.

With K completed iterations and K at least 5:
t_j = 1 + round(j * (K - 1) / 4) for j = 0..4, halves rounded up.
With K below 5, every iteration is a checkpoint.
A run with no completed iteration has no iteration index; the caller scores
one failure checkpoint.
"""

from __future__ import annotations


def round_half_up(value: float) -> int:
    """Round a non-negative number to the nearest integer, halves upward."""
    if value < 0:
        raise ValueError("checkpoint rounding is defined on non-negative counts")
    return int(value + 0.5)


def checkpoint_iterations(completed: int) -> list[int]:
    """Return the 1-based iteration index of each checkpoint.

    K = 6 -> 1, 2, 4, 5, 6. K = 3 -> 1, 2, 3. K = 0 -> empty.
    """
    if completed < 0:
        raise ValueError("completed iterations cannot be negative")
    if completed < 5:
        return list(range(1, completed + 1))
    span = completed - 1
    return [1 + round_half_up(j * span / 4) for j in range(5)]
