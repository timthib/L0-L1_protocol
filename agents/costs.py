"""The three resources, kept separate.

Candidate.cost is one number. This module never folds tokens, GPU-seconds,
and CPU core-seconds into that number. On a score tie within 1e-6 the
harness is called with equal costs, so the earlier framework wins.
"""

from __future__ import annotations

from dataclasses import dataclass

from harness.scoring import TIE_EPS


@dataclass
class ResourceSpend:
    tokens: int = 0
    gpu_seconds: float = 0.0
    cpu_core_seconds: float = 0.0

    def add(self, other: "ResourceSpend") -> None:
        self.tokens += other.tokens
        self.gpu_seconds += other.gpu_seconds
        self.cpu_core_seconds += other.cpu_core_seconds

    def covers(self, target: "ResourceSpend") -> bool:
        """True when every resource has reached the paired spend."""
        return all(self.matched_against(target).values())

    def matched_against(self, target: "ResourceSpend") -> dict:
        """Each resource compared on its own. Nothing is summed into one cost."""
        return {
            "tokens": self.tokens >= target.tokens,
            "gpu_seconds": self.gpu_seconds >= target.gpu_seconds,
            "cpu_core_seconds": self.cpu_core_seconds >= target.cpu_core_seconds,
        }

    def as_dict(self) -> dict:
        return {
            "tokens": self.tokens,
            "gpu_seconds": self.gpu_seconds,
            "cpu_core_seconds": self.cpu_core_seconds,
        }


def scores_need_a_combined_cost(scores: list[float], eps: float = TIE_EPS) -> bool:
    """True when ranking would have to compare Candidate.cost."""
    for i, left in enumerate(scores):
        for right in scores[i + 1 :]:
            if abs(left - right) < eps:
                return True
    return False
