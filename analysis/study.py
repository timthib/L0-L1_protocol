"""Load a registry and run the pre-registered analysis."""

from __future__ import annotations

from pathlib import Path

from analysis.clusters import all_clusters, load_groups
from analysis.diagnostics import (
    ScoreIndex,
    active_folds,
    b7_overstatement,
    diversity,
    handover_diagnostics,
    j0_and_p,
    log_gap,
    rq2,
    rq3,
    rq4_contrast,
    rq4_curves,
    run_differences,
    tested_clusters,
)
from analysis.failures import failure_summary, failure_tables
from analysis.records import CheckpointRec, FrameworkRec, ReferenceRec, Study
from analysis.registry_io import load_rows
from analysis.stats import (
    ALPHA,
    BOOTSTRAP_DRAWS,
    BOOTSTRAP_SEED,
    DELTA,
    FAILURE_S,
    FAILURE_SENSITIVITIES,
    G,
    HOLM_FAMILY,
    Comparison,
    b7_reading,
    compare,
    failure_value,
    holm,
    reading_text,
    sign_flip_p,
)


def _number(payload: dict, key: str) -> float | None:
    if key not in payload or payload[key] is None:
        return None
    return float(payload[key])


def load_study(root: Path, groups: dict[str, list[str]] | None = None) -> Study:
    grouped = groups if groups is not None else load_groups()
    study = Study(groups=grouped)
    for identity, payload in load_rows(root):
        kind = payload.get("kind")
        if kind == "framework":
            study.frameworks.append(
                FrameworkRec(
                    arm=str(payload["arm"]),
                    fold=int(payload["fold"]),
                    run_index=int(payload["run_index"]),
                    name=identity.framework,
                    outer_iteration=int(payload["outer_iteration"]),
                    position=int(payload["position"]),
                    cost=float(payload["cost"]),
                    source=str(payload["framework_py"]),
                    prompts=str(payload["prompts"]),
                    train_rows=list(payload["train_scores"]),
                    eval_rows=list(payload["eval_scores"]),
                    n_e=int(payload["n_e"]),
                    outer_completed=int(payload["outer_completed"]),
                )
            )
        elif kind == "checkpoint":
            study.checkpoints.append(
                CheckpointRec(
                    arm=str(payload["arm"]),
                    fold=int(payload["fold"]),
                    run_index=int(payload["run_index"]),
                    framework=identity.framework,
                    task=identity.task,
                    bank=identity.bank,
                    seed=identity.seed,
                    checkpoint=identity.checkpoint,
                    t_c=identity.t_c,
                    model=identity.model,
                    failed=bool(payload["failed"]),
                    s_d0=_number(payload, "s_d0"),
                    s_d1_score=_number(payload, "s_d1_score"),
                    e_after=_number(payload, "e_after"),
                    selected=bool(payload["selected"]),
                    estimator_classes=tuple(payload.get("estimator_classes", ())),
                )
            )
        elif kind == "reference":
            study.references[identity.task] = ReferenceRec(
                task=identity.task,
                s_d0=float(payload["s_d0"]),
                s_d1_score=float(payload["s_d1_score"]),
            )
        else:
            raise ValueError(f"unknown registry record {kind}")
    if not study.checkpoints:
        raise ValueError("registry has no checkpoint scores")
    if len(study.references) != G:
        raise ValueError("the gradient-boosting reference needs one row per cluster")
    return study


def _comparison(name: str, study: Study, index: ScoreIndex, left: str, right: str) -> Comparison:
    d_by_cluster, by_run, fold_of = run_differences(study, index, left, right)
    return Comparison(
        name=name,
        clusters=tested_clusters(study),
        d_by_cluster=d_by_cluster,
        by_run=by_run,
        fold_of=fold_of,
    )


def _tests(study: Study, index: ScoreIndex) -> tuple[dict, dict]:
    """RQ1 and the secondary comparison, with the B.7 (1) readings of methodology D-5."""
    primary_comparison = _comparison("l0_vs_independent", study, index, "l0", "independent")
    secondary_comparison = _comparison("l0_vs_no_feedback", study, index, "l0", "no_feedback")
    secondary_raw, _ = sign_flip_p(
        [secondary_comparison.d_by_cluster[cluster] for cluster in secondary_comparison.clusters]
    )
    holm_p = holm([secondary_raw])[0]
    primary = compare(primary_comparison)
    secondary = compare(secondary_comparison, adjust=holm_p)
    primary["reading_text"] = reading_text(primary["reading"], "independent sampling")
    secondary["reading_text"] = reading_text(secondary["reading"], "no-feedback")
    secondary["in_holm_family"] = True
    primary["in_holm_family"] = False
    return primary, secondary


def analyse(root: Path) -> dict:
    study = load_study(root)
    return analyse_study(study)


def analyse_study(study: Study) -> dict:
    index = ScoreIndex(study)
    folds = active_folds(study)
    if folds not in ([1, 2, 3], [1, 2]):
        raise ValueError(f"the analysis runs on folds 1-3, or 1-2 under the D-7 fallback; found {folds}")
    j0, performance = j0_and_p(study, index)
    primary, secondary = _tests(study, index)
    overstatement = b7_overstatement(study, index, {"l0_vs_independent": primary["D"],
                                                    "l0_vs_no_feedback": secondary["D"]})
    sensitivities = {}
    for value in FAILURE_SENSITIVITIES:
        with failure_value(value):
            p_sens, s_sens = _tests(study, ScoreIndex(study))
        sensitivities[f"{value:.6f}"] = {
            name: {key: result[key] for key in ("mean", "sign_flip_p", "settled", "upper95",
                                                "upper95_two_level", "reading")}
            for name, result in (("l0_vs_independent", p_sens), ("l0_vs_no_feedback", s_sens))
        }
    return {
        "constants": {
            "alpha": ALPHA,
            "bootstrap_draws": BOOTSTRAP_DRAWS,
            "bootstrap_seed": BOOTSTRAP_SEED,
            "delta": DELTA,
            "failure_s": FAILURE_S,
            "failure_sensitivities": list(FAILURE_SENSITIVITIES),
            "g": primary["n_clusters"],
            "g_planned": G,
            "folds": folds,
            "d7_fold3_dropped": folds == [1, 2],
            "sign_flips": primary["sign_flips"],
        },
        "j0": j0,
        "p": performance,
        "primary": primary,
        "secondary": secondary,
        "holm_family": list(HOLM_FAMILY),
        "rq1_settled": primary["settled"],
        "rq4": rq4_curves(study, index),
        "rq4_contrast": rq4_contrast(study, index),
        "rq2": rq2(study, index),
        "rq3": rq3(study, index),
        "b7": {
            "delta": DELTA,
            "l0_vs_independent": {
                key: primary[key] for key in ("mean", "upper95", "upper95_two_level", "smallest_gain_ruled_out",
                                              "smallest_gain_ruled_out_two_level", "settled", "reading",
                                              "reading_text", "sign_flip_passes_but_not_settled")
            },
            "l0_vs_no_feedback": {
                key: secondary[key] for key in ("mean", "upper95", "upper95_two_level", "smallest_gain_ruled_out",
                                                "smallest_gain_ruled_out_two_level", "settled", "reading",
                                                "reading_text", "sign_flip_passes_but_not_settled")
            },
            **overstatement,
        },
        "failure_sensitivity": sensitivities,
        "failure_rates": failure_tables(study, index),
        "handover": handover_diagnostics(study),
        "diversity": diversity(study),
        "log_gap": log_gap(study, index),
        "gbm_s_d0": {task: study.references[task].s_d0 for task in tested_clusters(study)},
    }


def gate_summary(report: dict) -> dict:
    """The decision numbers. No per-checkpoint scores and no series."""
    primary = report["primary"]
    secondary = report["secondary"]
    return {
        "primary_mean": primary["mean"],
        "primary_ci95": primary["ci95"],
        "primary_two_level_ci95": primary["two_level_ci95"],
        "primary_sign_flip_p": primary["sign_flip_p"],
        "primary_rejects": primary["sign_flip_rejects"],
        "primary_n_above_0": primary["n_clusters_above_0"],
        "primary_folds_agree": primary["folds_agree_in_sign"],
        "rq1_settled": report["rq1_settled"],
        "primary_reading": primary["reading"],
        "primary_upper95": primary["upper95"],
        "primary_upper95_two_level": primary["upper95_two_level"],
        "n_clusters": primary["n_clusters"],
        "secondary_mean": secondary["mean"],
        "secondary_sign_flip_p": secondary["sign_flip_p"],
        "secondary_holm_p": secondary["holm_p"],
        "secondary_rejects": secondary["sign_flip_rejects"],
        "secondary_reading": secondary["reading"],
        "holm_family": report["holm_family"],
        "failure_s": report["constants"]["failure_s"],
        "failure_rate_d0_by_arm": failure_summary(report["failure_rates"]),
        "delta": report["constants"]["delta"],
    }

