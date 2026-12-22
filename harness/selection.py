"""Best-so-far selection, J_sel, hand-over, and the T_eval election.

Scores that differ by less than 1e-6 are equal. The lower evaluation cost
wins a tie. If those costs are equal, the earlier framework wins: iteration,
then position in the iteration. Rankings use average ranks for a tied group.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass

from harness.scoring import TIE_EPS


@dataclass(frozen=True)
class Candidate:
    id: str
    score: float
    cost: float
    iteration: int
    position: int
    payload: object = None


def scores_tied(left: float, right: float, eps: float = TIE_EPS) -> bool:
    return abs(left - right) < eps


def beats(left: Candidate, right: Candidate) -> bool:
    if scores_tied(left.score, right.score):
        if left.cost != right.cost:
            return left.cost < right.cost
        return (left.iteration, left.position) < (right.iteration, right.position)
    return left.score > right.score


def select_one(candidates: list[Candidate]) -> Candidate | None:
    chosen: Candidate | None = None
    for candidate in candidates:
        if chosen is None or beats(candidate, chosen):
            chosen = candidate
    return chosen


def select_ordered(candidates: list[Candidate]) -> list[Candidate]:
    pool = list(candidates)
    ordered: list[Candidate] = []
    while pool:
        winner = select_one(pool)
        if winner is None:
            break
        ordered.append(winner)
        pool = [item for item in pool if item.id != winner.id]
    return ordered


def average_ranks(candidates: list[Candidate]) -> dict[str, float]:
    """Tied scores share the average of the ranks they occupy. 1-based."""
    ordered = select_ordered(candidates)
    ranks: dict[str, float] = {}
    index = 0
    while index < len(ordered):
        end = index
        while end + 1 < len(ordered) and all(
            scores_tied(ordered[earlier].score, ordered[end + 1].score) for earlier in range(index, end + 1)
        ):
            end += 1
        average = 0.5 * ((index + 1) + (end + 1))
        for cursor in range(index, end + 1):
            ranks[ordered[cursor].id] = average
        index = end + 1
    return ranks


def handover(candidates: list[Candidate], n_e: int) -> list[Candidate]:
    """Top n_E by the score on this candidate (J_sel on T_train)."""
    if n_e < 1:
        raise ValueError("n_E is at least 1")
    return select_ordered(candidates)[:n_e]


def elect(handed_over: list[Candidate]) -> Candidate:
    """Highest score on T_eval among the handed-over frameworks."""
    if not handed_over:
        raise ValueError("the election needs the handed-over frameworks")
    winner = select_one(handed_over)
    if winner is None:
        raise ValueError("the election needs the handed-over frameworks")
    return winner


def all_failed(valid_run_counts: list[int]) -> bool:
    """True when no candidate built a valid model in any run (F17).

    The election has no validity floor: such candidates all tie at -log 2 and the earliest
    wins. Callers record this flag beside the elected framework so the analysis can see it.
    """
    return bool(valid_run_counts) and all(int(count) == 0 for count in valid_run_counts)


def j_sel(checkpoint_scores: dict[tuple[str, int], list[float]]) -> float:
    """Mean over tasks of the median over seeds of the mean over checkpoints."""
    if not checkpoint_scores:
        raise ValueError("J_sel needs at least one task")
    by_task: dict[str, list[float]] = {}
    for (task, _seed), scores in checkpoint_scores.items():
        if not scores:
            raise ValueError("a seed with no checkpoint score cannot enter J_sel")
        by_task.setdefault(task, []).append(sum(scores) / len(scores))
    medians = [statistics.median(seed_means) for seed_means in by_task.values()]
    return sum(medians) / len(medians)


def overfit_gap(s_eval: float, s_score: float) -> float:
    return s_eval - s_score


def selection_gap(s_sel: float, s_score: float) -> float:
    return s_sel - s_score


def kendall_tau(left: list[float], right: list[float]) -> float:
    """Kendall agreement, pairs with a tie in either ranking left out."""
    if len(left) != len(right) or len(left) < 2:
        raise ValueError("kendall needs two equal rankings")
    concordant = 0
    discordant = 0
    for i in range(len(left)):
        for j in range(i + 1, len(left)):
            sign_left = left[i] - left[j]
            sign_right = right[i] - right[j]
            product = sign_left * sign_right
            if product > 0:
                concordant += 1
            elif product < 0:
                discordant += 1
    total = concordant + discordant
    if total == 0:
        return 0.0
    return (concordant - discordant) / total


def best_so_far_score(candidates: list[Candidate]) -> float | None:
    """D1_score of the model with the best D1_sel score. None if nobody is valid.

    The candidate score is s on D1_sel. The payload's s_score is the number returned.
    """
    chosen = select_one(candidates)
    if chosen is None:
        return None
    return float(chosen.payload)
