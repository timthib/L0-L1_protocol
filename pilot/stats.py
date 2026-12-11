"""Cluster-level variance and signal estimators for the M7 pilot on Fold 1 T_train.

Each of the five T_train tasks (ARXIV, ENERGINET, GIOS, TREASURY, ZENODO) is its own cluster.
"""

from __future__ import annotations

import math
import statistics
from typing import Mapping, Sequence

from harness.selection import Candidate, select_one

FOLD_1_CLUSTERS: tuple[str, ...] = ("ARXIV", "ENERGINET", "GIOS", "TREASURY", "ZENODO")
PLANNED_R: int = 8
PLANNED_S: int = 3
MDE_FACTOR: float = 0.65


def _stdev(values: Sequence[float]) -> float:
    if len(values) < 2:
        return 0.0
    return float(statistics.stdev(values))


def _rms(sds: Sequence[float]) -> float:
    if not sds:
        return 0.0
    return float(math.sqrt(math.fsum(s * s for s in sds) / len(sds)))


def _mean(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    return float(math.fsum(values) / len(values))


def seed_checkpoint_mean(checkpoints: Sequence[float]) -> float:
    if not checkpoints:
        raise ValueError("checkpoint list cannot be empty")
    return _mean(checkpoints)


def cluster_score_over_seeds(seed_checkpoints: Mapping[int | str, Sequence[float]]) -> float:
    """Cluster-level score on one task: median over S seeds of the checkpoint mean."""
    if not seed_checkpoints:
        raise ValueError("need at least one seed")
    per_seed = [
        seed_checkpoint_mean(scores)
        for _, scores in sorted(seed_checkpoints.items(), key=lambda kv: int(kv[0]))
    ]
    return float(statistics.median(per_seed))


def cluster_seed_sd(seed_checkpoints: Mapping[int | str, Sequence[float]]) -> float:
    """Sample SD across the S seeds of the checkpoint-mean score on one cluster."""
    per_seed = [
        seed_checkpoint_mean(scores)
        for _, scores in sorted(seed_checkpoints.items(), key=lambda kv: int(kv[0]))
    ]
    return _stdev(per_seed)


def elect_on_train(frameworks: Sequence[dict]) -> dict:
    """Elect the best framework of a run on T_train by J_sel, with protocol tie-breaks."""
    if not frameworks:
        raise ValueError("run has no evaluated frameworks")
    candidates = [
        Candidate(
            id=str(fw["name"]),
            score=float(fw["j_sel"]),
            cost=0.0,
            iteration=int(fw["iteration"]),
            position=int(fw["position"]),
            payload=fw,
        )
        for fw in frameworks
    ]
    winner = select_one(candidates)
    if winner is None:
        raise ValueError("could not elect a framework")
    return dict(winner.payload)  # type: ignore[arg-type]


def compute_pilot_statistics(
    l0_runs: Sequence[dict],
    independent_runs: Sequence[dict],
    clusters: Sequence[str] = FOLD_1_CLUSTERS,
    planned_r: int = PLANNED_R,
    planned_s: int | None = None,
) -> dict:
    """Compute sigma_Delta, MDE, SD_seed, SD_run, signal check, and gate results."""
    if len(l0_runs) != len(independent_runs) or not l0_runs:
        raise ValueError("L0 and independent runs must be non-empty and paired 1-to-1")

    l0_by_r = {int(r["run_index"]): r for r in l0_runs}
    ind_by_r = {int(r["run_index"]): r for r in independent_runs}
    if set(l0_by_r) != set(ind_by_r):
        raise ValueError("L0 and independent run indices must match")
    run_indices = sorted(l0_by_r)

    l0_winners: dict[int, dict] = {}
    ind_winners: dict[int, dict] = {}
    for r in run_indices:
        l0_winners[r] = elect_on_train(l0_by_r[r]["frameworks"])
        ind_winners[r] = elect_on_train(ind_by_r[r]["frameworks"])

    # 1. Cluster-level scores and paired differences d(r, g) and D(g)
    l0_cluster_by_run: dict[str, list[float]] = {c: [] for c in clusters}
    ind_cluster_by_run: dict[str, list[float]] = {c: [] for c in clusters}
    diff_by_cluster_run: dict[str, list[float]] = {c: [] for c in clusters}
    per_run_diffs: dict[int, dict[str, float]] = {}

    for r in run_indices:
        per_run_diffs[r] = {}
        for c in clusters:
            y_l0 = cluster_score_over_seeds(l0_winners[r]["task_seed_checkpoints"][c])
            y_ind = cluster_score_over_seeds(ind_winners[r]["task_seed_checkpoints"][c])
            d_rc = y_l0 - y_ind
            l0_cluster_by_run[c].append(y_l0)
            ind_cluster_by_run[c].append(y_ind)
            diff_by_cluster_run[c].append(d_rc)
            per_run_diffs[r][c] = d_rc

    d_by_cluster: dict[str, float] = {
        c: _mean(diff_by_cluster_run[c]) for c in clusters
    }
    sigma_delta = _stdev([d_by_cluster[c] for c in clusters])
    mde = MDE_FACTOR * sigma_delta
    mde_half = 0.5 * mde

    sigma_delta_by_run = {
        r: _stdev([per_run_diffs[r][c] for c in clusters]) for r in run_indices
    }
    all_rc_diffs = [per_run_diffs[r][c] for r in run_indices for c in clusters]
    sigma_delta_pooled_rc = _stdev(all_rc_diffs)

    # 2. SD_seed across seeds of the cluster-level score
    selected_seed_sds_by_cluster: dict[str, list[float]] = {c: [] for c in clusters}
    all_seed_sds_by_cluster: dict[str, list[float]] = {c: [] for c in clusters}
    within_fw_jsel_seed_sds: list[float] = []

    for r in run_indices:
        for winner in (l0_winners[r], ind_winners[r]):
            for c in clusters:
                sd_c = cluster_seed_sd(winner["task_seed_checkpoints"][c])
                selected_seed_sds_by_cluster[c].append(sd_c)

    for arm_runs in (l0_runs, independent_runs):
        for run in arm_runs:
            for fw in run["frameworks"]:
                tsc = fw["task_seed_checkpoints"]
                seed_keys = sorted(next(iter(tsc.values())).keys(), key=lambda k: int(k))
                jsel_by_seed = []
                for sk in seed_keys:
                    s_means = [seed_checkpoint_mean(tsc[c][sk]) for c in clusters]
                    jsel_by_seed.append(_mean(s_means))
                for c in clusters:
                    sd_c = cluster_seed_sd(tsc[c])
                    all_seed_sds_by_cluster[c].append(sd_c)
                within_fw_jsel_seed_sds.append(_stdev(jsel_by_seed))

    sd_seed_by_cluster_selected_rms = {
        c: _rms(selected_seed_sds_by_cluster[c]) for c in clusters
    }
    sd_seed_by_cluster_selected_mean = {
        c: _mean(selected_seed_sds_by_cluster[c]) for c in clusters
    }
    sd_seed_by_cluster_all_rms = {
        c: _rms(all_seed_sds_by_cluster[c]) for c in clusters
    }
    sd_seed_by_cluster_all_mean = {
        c: _mean(all_seed_sds_by_cluster[c]) for c in clusters
    }

    sd_seed_selected_rms = _rms(
        [sd for c in clusters for sd in selected_seed_sds_by_cluster[c]]
    )
    sd_seed_selected_mean = _mean(
        [sd for c in clusters for sd in selected_seed_sds_by_cluster[c]]
    )
    sd_seed_all_rms = _rms(
        [sd for c in clusters for sd in all_seed_sds_by_cluster[c]]
    )
    sd_seed_all_mean = _mean(
        [sd for c in clusters for sd in all_seed_sds_by_cluster[c]]
    )
    sd_seed = sd_seed_selected_rms if sd_seed_selected_rms > 0.0 else sd_seed_all_rms

    # 3. SD_run across runs of the cluster-level score
    sd_run_l0_by_cluster = {c: _stdev(l0_cluster_by_run[c]) for c in clusters}
    sd_run_ind_by_cluster = {c: _stdev(ind_cluster_by_run[c]) for c in clusters}
    sd_run_diff_by_cluster = {c: _stdev(diff_by_cluster_run[c]) for c in clusters}

    sd_run_l0_rms = _rms(list(sd_run_l0_by_cluster.values()))
    sd_run_ind_rms = _rms(list(sd_run_ind_by_cluster.values()))
    sd_run_diff_rms = _rms(list(sd_run_diff_by_cluster.values()))
    sd_run_pooled_arms_rms = _rms(
        list(sd_run_l0_by_cluster.values()) + list(sd_run_ind_by_cluster.values())
    )
    sd_run_l0_mean = _mean(list(sd_run_l0_by_cluster.values()))
    sd_run_ind_mean = _mean(list(sd_run_ind_by_cluster.values()))
    sd_run_diff_mean = _mean(list(sd_run_diff_by_cluster.values()))

    l0_run_jsels = [float(l0_winners[r]["j_sel"]) for r in run_indices]
    ind_run_jsels = [float(ind_winners[r]["j_sel"]) for r in run_indices]
    sd_run_jsel_l0 = _stdev(l0_run_jsels)
    sd_run_jsel_ind = _stdev(ind_run_jsels)

    sd_run = sd_run_pooled_arms_rms
    sd_run_over_sqrt_r = sd_run / math.sqrt(float(planned_r))
    sd_run_diff_over_sqrt_r = sd_run_diff_rms / math.sqrt(float(planned_r))

    # 4. Signal check: between-framework spread within one iteration vs across-seed spread
    between_fw_jsel_sds: list[float] = []
    between_fw_jsel_ranges: list[float] = []
    between_fw_cluster_sds: dict[str, list[float]] = {c: [] for c in clusters}

    for arm_runs in (l0_runs, independent_runs):
        for run in arm_runs:
            by_iter: dict[int, list[dict]] = {}
            for fw in run["frameworks"]:
                by_iter.setdefault(int(fw["iteration"]), []).append(fw)
            for _, iter_fws in sorted(by_iter.items()):
                if len(iter_fws) < 2:
                    continue
                jsels = [float(fw["j_sel"]) for fw in iter_fws]
                between_fw_jsel_sds.append(_stdev(jsels))
                between_fw_jsel_ranges.append(max(jsels) - min(jsels))
                for c in clusters:
                    c_scores = [
                        cluster_score_over_seeds(fw["task_seed_checkpoints"][c])
                        for fw in iter_fws
                    ]
                    between_fw_cluster_sds[c].append(_stdev(c_scores))

    between_fw_sd_rms = _rms(between_fw_jsel_sds)
    between_fw_sd_mean = _mean(between_fw_jsel_sds)
    between_fw_range_mean = _mean(between_fw_jsel_ranges)
    across_seed_jsel_sd_rms = _rms(within_fw_jsel_seed_sds)
    across_seed_jsel_sd_mean = _mean(within_fw_jsel_seed_sds)

    between_fw_cluster_sd_rms = _rms(
        [sd for c in clusters for sd in between_fw_cluster_sds[c]]
    )
    between_fw_cluster_sd_mean = _mean(
        [sd for c in clusters for sd in between_fw_cluster_sds[c]]
    )

    signal_ratio_jsel = (
        between_fw_sd_rms / across_seed_jsel_sd_rms
        if across_seed_jsel_sd_rms > 0.0
        else (math.inf if between_fw_sd_rms > 0.0 else 0.0)
    )
    signal_ratio_cluster = (
        between_fw_cluster_sd_rms / sd_seed_all_rms
        if sd_seed_all_rms > 0.0
        else (math.inf if between_fw_cluster_sd_rms > 0.0 else 0.0)
    )
    signal_clearly_larger = bool(
        between_fw_sd_rms > 1e-6 and signal_ratio_jsel >= 2.0
    )

    # 5. Gate evaluations
    # Seed gate, corrected 10 Dec 2026 (deviation D-1 in methodology.md): L0 and the
    # election see the median over S seeds, so the gate uses SD_seed / sqrt(S), the
    # standard error of the S-seed result, not the single-seed spread SD_seed.
    s_used = planned_s if planned_s is not None else PLANNED_S
    sd_seed_over_sqrt_s = sd_seed / math.sqrt(float(s_used))
    seed_gate_pass = bool(mde > 0.0 and sd_seed_over_sqrt_s <= mde_half)
    run_gate_pass = bool(mde > 0.0 and sd_run_over_sqrt_r <= mde_half)

    return {
        "clusters": list(clusters),
        "r_pilot": len(run_indices),
        "planned_r": planned_r,
        "s": s_used,
        "d_by_cluster": d_by_cluster,
        "mean_d": _mean([d_by_cluster[c] for c in clusters]),
        "per_run_diffs": {str(r): per_run_diffs[r] for r in run_indices},
        "l0_cluster_means": {c: _mean(l0_cluster_by_run[c]) for c in clusters},
        "independent_cluster_means": {c: _mean(ind_cluster_by_run[c]) for c in clusters},
        "l0_run_j_sel": {str(r): float(l0_winners[r]["j_sel"]) for r in run_indices},
        "independent_run_j_sel": {str(r): float(ind_winners[r]["j_sel"]) for r in run_indices},
        "l0_elected": {
            str(r): {
                "name": l0_winners[r]["name"],
                "framework_hash": l0_winners[r]["framework_hash"],
                "iteration": l0_winners[r]["iteration"],
                "position": l0_winners[r]["position"],
                "j_sel": l0_winners[r]["j_sel"],
            }
            for r in run_indices
        },
        "independent_elected": {
            str(r): {
                "name": ind_winners[r]["name"],
                "framework_hash": ind_winners[r]["framework_hash"],
                "iteration": ind_winners[r]["iteration"],
                "position": ind_winners[r]["position"],
                "j_sel": ind_winners[r]["j_sel"],
            }
            for r in run_indices
        },
        "sigma_delta": sigma_delta,
        "sigma_delta_by_run": {str(r): sigma_delta_by_run[r] for r in run_indices},
        "sigma_delta_pooled_rc": sigma_delta_pooled_rc,
        "mde": mde,
        "mde_half": mde_half,
        "sd_seed": sd_seed,
        "sd_seed_over_sqrt_s": sd_seed_over_sqrt_s,
        "sd_seed_selected_rms": sd_seed_selected_rms,
        "sd_seed_selected_mean": sd_seed_selected_mean,
        "sd_seed_all_rms": sd_seed_all_rms,
        "sd_seed_all_mean": sd_seed_all_mean,
        "sd_seed_by_cluster_selected_rms": sd_seed_by_cluster_selected_rms,
        "sd_seed_by_cluster_selected_mean": sd_seed_by_cluster_selected_mean,
        "sd_seed_by_cluster_all_rms": sd_seed_by_cluster_all_rms,
        "sd_seed_by_cluster_all_mean": sd_seed_by_cluster_all_mean,
        "sd_run": sd_run,
        "sd_run_over_sqrt_r": sd_run_over_sqrt_r,
        "sd_run_l0_rms": sd_run_l0_rms,
        "sd_run_ind_rms": sd_run_ind_rms,
        "sd_run_diff_rms": sd_run_diff_rms,
        "sd_run_diff_over_sqrt_r": sd_run_diff_over_sqrt_r,
        "sd_run_l0_mean": sd_run_l0_mean,
        "sd_run_ind_mean": sd_run_ind_mean,
        "sd_run_diff_mean": sd_run_diff_mean,
        "sd_run_l0_by_cluster": sd_run_l0_by_cluster,
        "sd_run_ind_by_cluster": sd_run_ind_by_cluster,
        "sd_run_diff_by_cluster": sd_run_diff_by_cluster,
        "sd_run_jsel_l0": sd_run_jsel_l0,
        "sd_run_jsel_ind": sd_run_jsel_ind,
        "signal": {
            "between_fw_jsel_sd_rms": between_fw_sd_rms,
            "between_fw_jsel_sd_mean": between_fw_sd_mean,
            "between_fw_jsel_range_mean": between_fw_range_mean,
            "across_seed_jsel_sd_rms": across_seed_jsel_sd_rms,
            "across_seed_jsel_sd_mean": across_seed_jsel_sd_mean,
            "between_fw_cluster_sd_rms": between_fw_cluster_sd_rms,
            "between_fw_cluster_sd_mean": between_fw_cluster_sd_mean,
            "across_seed_cluster_sd_rms": sd_seed_all_rms,
            "across_seed_cluster_sd_mean": sd_seed_all_mean,
            "ratio_jsel_rms": signal_ratio_jsel if math.isfinite(signal_ratio_jsel) else None,
            "ratio_cluster_rms": signal_ratio_cluster if math.isfinite(signal_ratio_cluster) else None,
            "clearly_larger": signal_clearly_larger,
            "reading": (
                "signal_above_seed_noise"
                if signal_clearly_larger
                else "null_rq1_expected_b7_2_leads"
            ),
        },
        "gates": {
            "seed_gate_pass": seed_gate_pass,
            "run_gate_pass": run_gate_pass,
            "both_noise_gates_pass": bool(seed_gate_pass and run_gate_pass),
        },
    }
