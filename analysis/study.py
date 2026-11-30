"""Load a registry and run the pre-registered analysis."""

from __future__ import annotations

from pathlib import Path

from analysis.clusters import all_clusters, load_groups
from analysis.diagnostics import (
    ScoreIndex,
    b7_overstatement,
    diversity,
    j0_and_p,
    log_gap,
    rq2,
    rq3,
    rq4_curves,
    run_differences,
)
from analysis.records import CheckpointRec, FrameworkRec, ReferenceRec, Study
from analysis.registry_io import load_rows
from analysis.stats import (
    ALPHA,
    BOOTSTRAP_DRAWS,
    BOOTSTRAP_SEED,
    DELTA,
    FAILURE_S,
    G,
    HOLM_FAMILY,
    Comparison,
    b7_reading,
    compare,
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
        clusters=all_clusters(study.groups),
        d_by_cluster=d_by_cluster,
        by_run=by_run,
        fold_of=fold_of,
    )


def analyse(root: Path) -> dict:
    study = load_study(root)
    index = ScoreIndex(study)
    j0, performance = j0_and_p(study, index)
    primary_comparison = _comparison("l0_vs_independent", study, index, "l0", "independent")
    secondary_comparison = _comparison("l0_vs_no_feedback", study, index, "l0", "no_feedback")
    secondary_raw, _ = sign_flip_p(
        [secondary_comparison.d_by_cluster[cluster] for cluster in secondary_comparison.clusters]
    )
    holm_p = holm([secondary_raw])[0]
    primary = compare(primary_comparison)
    secondary = compare(secondary_comparison, adjust=holm_p)
    primary["reading"] = b7_reading(primary["sign_flip_rejects"], primary["upper95"])
    primary["reading_text"] = reading_text(primary["reading"], "independent sampling")
    secondary["reading"] = b7_reading(secondary["sign_flip_rejects"], secondary["upper95"])
    secondary["reading_text"] = reading_text(secondary["reading"], "no-feedback")
    secondary["in_holm_family"] = True
    primary["in_holm_family"] = False
    # The settled flag is the RQ1 rule. It is not a second claim about no-feedback.
    secondary["settled"] = None
    overstatement = b7_overstatement(study, index, primary["mean"])
    return {
        "constants": {
            "alpha": ALPHA,
            "bootstrap_draws": BOOTSTRAP_DRAWS,
            "bootstrap_seed": BOOTSTRAP_SEED,
            "delta": DELTA,
            "failure_s": FAILURE_S,
            "g": G,
            "sign_flips": 2**G,
        },
        "j0": j0,
        "p": performance,
        "primary": primary,
        "secondary": secondary,
        "holm_family": list(HOLM_FAMILY),
        "rq1_settled": primary["settled"],
        "rq4": rq4_curves(study, index),
        "rq2": rq2(study, index),
        "rq3": rq3(study, index),
        "b7": {
            "delta": DELTA,
            "l0_vs_independent": {
                "mean": primary["mean"],
                "upper95": primary["upper95"],
                "reading": primary["reading"],
                "reading_text": primary["reading_text"],
            },
            "l0_vs_no_feedback": {
                "mean": secondary["mean"],
                "upper95": secondary["upper95"],
                "reading": secondary["reading"],
                "reading_text": secondary["reading_text"],
            },
            **overstatement,
        },
        "diversity": diversity(study),
        "log_gap": log_gap(study, index),
        "gbm_s_d0": {task: study.references[task].s_d0 for task in all_clusters(study.groups)},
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
        "secondary_mean": secondary["mean"],
        "secondary_sign_flip_p": secondary["sign_flip_p"],
        "secondary_holm_p": secondary["holm_p"],
        "secondary_rejects": secondary["sign_flip_rejects"],
        "secondary_reading": secondary["reading"],
        "holm_family": report["holm_family"],
        "failure_s": report["constants"]["failure_s"],
        "delta": report["constants"]["delta"],
    }

