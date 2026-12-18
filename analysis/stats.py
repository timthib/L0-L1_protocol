"""J_0, P, D(g), and the pre-registered checks.

J_0 is the mean over checkpoints. P is the last checkpoint only. A failed
checkpoint scores -log 2 (sensitivities: -log 1.5 and -log 4, see
`failure_value`). The sign-flip enumerates all 2^G flips. The two-level
bootstrap resamples the runs inside each fold, then the clusters. Holm is
applied only to the secondary family.

G is 15. Under the fold-3 fallback of methodology D-7 a whole fold is dropped
and G is 10; no other size is accepted. The B.7 (1) readings follow D-5.
"""

from __future__ import annotations

import contextlib
import math
import random
import statistics
from dataclasses import dataclass

from harness.scoring import FAILURE_S
from harness.selection import j_sel


ALPHA = 0.05
BOOTSTRAP_DRAWS = 10_000
BOOTSTRAP_SEED = 20261130
DELTA = math.log(1.05)
G = 15
# Methodology D-7: if fold 3's search cannot finish in time it is dropped whole, leaving 10 clusters.
G_ALLOWED = (15, 10)
# The appendix repeats the analysis with these failure values (step 4): -log 1.5 and -log 4.
FAILURE_SENSITIVITIES = (-math.log(1.5), -math.log(4.0))

_failure_value = FAILURE_S


@contextlib.contextmanager
def failure_value(value: float):
    """Score failed checkpoints with `value` inside the block (the failure sensitivities).

    Only the scores read in the analysis change: J_0, P, D(g) and the diagnostics. Selection on
    D1_sel, the hand-over and the election used the scores of the run and are kept as they were.
    """
    global _failure_value
    previous = _failure_value
    _failure_value = float(value)
    try:
        yield
    finally:
        _failure_value = previous

# L0 against no-feedback. The primary comparison is not in this family.
# ADAS is not in the experiment, so the family has this one comparison.
HOLM_FAMILY = ("l0_vs_no_feedback",)


def mean(values: list[float]) -> float:
    if not values:
        raise ValueError("a mean needs at least one value")
    return math.fsum(values) / len(values)


def percentile(sorted_values: list[float], p: float) -> float:
    """Linear percentile. p is between 0 and 1. sorted_values is ascending."""
    if not 0.0 <= p <= 1.0:
        raise ValueError("percentile p is between 0 and 1")
    if not sorted_values:
        raise ValueError("percentile needs values")
    if len(sorted_values) == 1:
        return sorted_values[0]
    position = p * (len(sorted_values) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    weight = position - lower
    return sorted_values[lower] * (1.0 - weight) + sorted_values[upper] * weight


def checkpoint_score(failed: bool, stored: float | None) -> float:
    """A failed checkpoint scores -log 2 (or the sensitivity value). A missing score is a failure too."""
    if failed or stored is None:
        return _failure_value
    return float(stored)


def aggregate_seeds(seed_values: dict[int, list[float]], how: str) -> float:
    """Median over seeds. `mean` averages checkpoints. `last` keeps the last one."""
    if not seed_values:
        raise ValueError("a task score needs at least one seed")
    per_seed: list[float] = []
    for scores in seed_values.values():
        if not scores:
            raise ValueError("a seed with no checkpoint score cannot enter J_0")
        if how == "mean":
            per_seed.append(mean(scores))
        elif how == "last":
            per_seed.append(scores[-1])
        else:
            raise ValueError(how)
    return statistics.median(per_seed)


def j_sel_from_rows(rows: list[dict]) -> float:
    """rows are {task, seed, checkpoints} on the search scoring window."""
    flat: dict[tuple[str, int], list[float]] = {}
    for row in rows:
        flat[(str(row["task"]), int(row["seed"]))] = [float(value) for value in row["checkpoints"]]
    return j_sel(flat)


def task_difference(left: dict[str, float], right: dict[str, float], tasks: list[str]) -> float:
    """Mean over the cluster's tasks of L0 minus the other arm."""
    if not tasks:
        raise ValueError("a cluster difference needs its tasks")
    return mean([left[task] - right[task] for task in tasks])


def sign_of(value: float) -> int:
    if value > 0:
        return 1
    if value < 0:
        return -1
    return 0


def sign_flip_p(values: list[float]) -> tuple[float, int]:
    """One-sided sign-flip. A zero stays in and contributes 0.

    The p-value is the share of the 2^G flipped means that are at least as
    large as the observed mean. The observed sign pattern is one of the flips.
    """
    observed = math.fsum(values)
    count = 0
    flips = 1 << len(values)
    for mask in range(flips):
        total = 0.0
        for index, value in enumerate(values):
            total += value if (mask >> index) & 1 else -value
        if total >= observed - 1e-9:
            count += 1
    return count / flips, flips


def cluster_bootstrap(
    values: list[float], rng: random.Random, draws: int = BOOTSTRAP_DRAWS
) -> list[float]:
    """Resample the clusters with replacement and return the draw means, sorted."""
    if not values:
        raise ValueError("the cluster bootstrap needs the cluster values")
    size = len(values)
    means = []
    for _ in range(draws):
        sample = [values[rng.randrange(size)] for _ in range(size)]
        means.append(mean(sample))
    means.sort()
    return means


def interval_95(sorted_means: list[float]) -> tuple[float, float]:
    return percentile(sorted_means, 0.025), percentile(sorted_means, 0.975)


def upper_95(sorted_means: list[float]) -> float:
    """One-sided 95% cluster-bootstrap upper bound: the 95th percentile."""
    return percentile(sorted_means, 0.95)


def check_g(size: int) -> None:
    if size not in G_ALLOWED:
        raise ValueError(f"D(g) is computed on G = 15 clusters (10 under the D-7 fallback), not {size}")


def cluster_summary(values: dict[str, float]) -> dict:
    """Mean of per-cluster values and its cluster-bootstrap 95% interval. A measurement, not a test."""
    ordered = [values[key] for key in sorted(values)]
    draws = cluster_bootstrap(ordered, random.Random(BOOTSTRAP_SEED))
    low, high = interval_95(draws)
    return {"mean": mean(ordered), "ci95": [low, high], "n_clusters": len(ordered),
            "excludes_0": not (low <= 0.0 <= high), "by_cluster": dict(values)}


def two_level_means(
    fold_runs: dict[int, list[dict[str, float]]],
    rng: random.Random,
    draws: int = BOOTSTRAP_DRAWS,
) -> list[float]:
    """Resample the runs inside each fold, then the clusters.

    fold_runs maps a fold to one dict per run, and that dict maps a test
    cluster to d(r, g). Clusters in one fold share the resampled runs.
    """
    if not fold_runs:
        raise ValueError("the two-level bootstrap needs the folds")
    means = []
    for _ in range(draws):
        rebuilt: dict[str, float] = {}
        for runs in fold_runs.values():
            if not runs:
                raise ValueError("a fold with no runs cannot be resampled")
            drawn = [runs[rng.randrange(len(runs))] for _ in range(len(runs))]
            for cluster in runs[0]:
                rebuilt[cluster] = mean([item[cluster] for item in drawn])
        keys = list(rebuilt)
        check_g(len(keys))
        sampled = [rebuilt[keys[rng.randrange(len(keys))]] for _ in range(len(keys))]
        means.append(mean(sampled))
    means.sort()
    return means


def holm(p_values: list[float]) -> list[float]:
    """Holm adjusted p-values, returned in the input order."""
    if not p_values:
        return []
    order = sorted(range(len(p_values)), key=lambda index: (p_values[index], index))
    adjusted = [0.0] * len(p_values)
    running = 0.0
    family = len(p_values)
    for rank, index in enumerate(order):
        raw = min(1.0, (family - rank) * p_values[index])
        running = max(running, raw)
        adjusted[index] = min(1.0, running)
    return adjusted


def b7_reading(settled: bool, upper: float, upper_two_level: float, delta: float = DELTA) -> str:
    """The three readings in B.7 (1), as tightened by methodology D-5. The first match is the reading.

    "claim" needs RQ1 settled (sign-flip, two-level interval excluding 0, all folds positive), not the
    sign-flip alone. "rules_out_delta" needs both one-sided 95% upper bounds below delta.
    """
    if settled:
        return "claim"
    if upper < delta and upper_two_level < delta:
        return "rules_out_delta"
    return "unresolved"


def reading_text(reading: str, comparator: str) -> str:
    if reading == "claim":
        return f"L0 is more efficient than {comparator} (settled)"
    if reading == "rules_out_delta":
        return (
            f"guided search does not beat {comparator} by delta or more, "
            "at this budget, on these clusters"
        )
    if reading == "unresolved":
        return "unresolved"
    raise ValueError(reading)


@dataclass(frozen=True)
class Comparison:
    name: str
    clusters: list[str]
    d_by_cluster: dict[str, float]
    by_run: dict[int, list[dict[str, float]]]
    fold_of: dict[str, int]


def compare(comparison: Comparison, *, adjust: float | None = None) -> dict:
    """Mean of D(g), both intervals, the sign-flip, and whether RQ1 is settled.

    `adjust` is the Holm p-value when this comparison is in the secondary
    family. The primary comparison passes None and is not adjusted.
    """
    if any(cluster not in comparison.d_by_cluster for cluster in comparison.clusters):
        raise ValueError("a cluster is missing from D(g)")
    ordered = [comparison.d_by_cluster[cluster] for cluster in comparison.clusters]
    check_g(len(ordered))
    estimate = mean(ordered)
    rng = random.Random(BOOTSTRAP_SEED)
    cluster_draws = cluster_bootstrap(ordered, rng)
    level_draws = two_level_means(comparison.by_run, rng)
    ci = interval_95(cluster_draws)
    level = interval_95(level_draws)
    raw_p, flips = sign_flip_p(ordered)
    if flips != 2 ** len(ordered):
        raise ValueError("the sign-flip enumerates 2^G flips")
    fold_means = {}
    for fold, runs in sorted(comparison.by_run.items()):
        # D(g) is the mean over runs. The fold mean is the mean of those D(g).
        clusters = list(runs[0])
        fold_means[str(fold)] = mean([comparison.d_by_cluster[cluster] for cluster in clusters])
    signs = [sign_of(value) for value in fold_means.values()]
    folds_agree = len(set(signs)) == 1
    passes = (raw_p if adjust is None else adjust) < ALPHA
    includes_0 = level[0] <= 0.0 <= level[1]
    settled = bool(passes and not includes_0 and folds_agree and signs[0] == 1)
    above = sum(1 for value in ordered if value > 0)
    upper = upper_95(cluster_draws)
    upper_two_level = upper_95(level_draws)
    reading = b7_reading(settled, upper, upper_two_level)
    return {
        "mean": estimate,
        "ci95": [ci[0], ci[1]],
        "upper95": upper,
        "upper95_two_level": upper_two_level,
        # B.7 (1): the smallest gain the design rules out, as a MASE ratio change (e^U - 1).
        "smallest_gain_ruled_out": math.exp(upper) - 1.0,
        "smallest_gain_ruled_out_two_level": math.exp(upper_two_level) - 1.0,
        "reading": reading,
        "sign_flip_passes_but_not_settled": bool(passes and not settled),
        "n_clusters_above_0": above,
        "n_clusters": len(ordered),
        "zeros_kept": sum(1 for value in ordered if value == 0),
        "sign_flip_p": raw_p,
        "sign_flips": flips,
        "sign_flip_rejects": passes if adjust is None else adjust < ALPHA,
        "holm_p": adjust,
        "two_level_ci95": [level[0], level[1]],
        "two_level_includes_0": includes_0,
        "fold_means": fold_means,
        "folds_agree_in_sign": folds_agree,
        "pooled_is_a_result": folds_agree,
        "settled": settled,
        "n_folds": len(fold_means),
        "D": {cluster: comparison.d_by_cluster[cluster] for cluster in comparison.clusters},
    }
