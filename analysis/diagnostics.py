"""RQ2, RQ3, RQ4, B.7 (2), and the two diversity measures.

These are measurements. None of them is a further test, and RQ4 does not
test the five points.
"""

from __future__ import annotations

import math
import random
import re
import statistics

from harness.checkpoints import checkpoint_iterations
from harness.selection import Candidate, elect, handover

from analysis.clusters import all_clusters, clusters_in_role, fold_where
from analysis.records import CheckpointRec, FrameworkRec, Study
from analysis.stats import (
    BOOTSTRAP_DRAWS,
    BOOTSTRAP_SEED,
    cluster_bootstrap,
    cluster_summary,
    interval_95,
    j_sel_from_rows,
    mean,
)

ARMS = ("l0", "no_feedback", "independent")


def active_folds(study: Study) -> list[int]:
    """Folds in which every arm has runs. All three, unless the D-7 fallback dropped fold 3."""
    return [fold for fold in (1, 2, 3) if all(study.runs(arm, fold) for arm in ARMS)]


def tested_clusters(study: Study) -> list[str]:
    """Clusters whose T_test fold is active: 15, or 10 under the D-7 fallback."""
    folds = set(active_folds(study))
    return [c for c in all_clusters(study.groups) if fold_where(study.groups, c, "T_test") in folds]


FAMILIES = (
    "naive and seasonal naive",
    "exponential smoothing",
    "ARIMA",
    "Theta",
    "linear and ridge",
    "tree boosting",
    "neural network",
    "ensemble",
    "other",
)

CLASS_FAMILY = {
    "Naive": "naive and seasonal naive",
    "SeasonalNaive": "naive and seasonal naive",
    "ExponentialSmoothing": "exponential smoothing",
    "SimpleExpSmoothing": "exponential smoothing",
    "ETS": "exponential smoothing",
    "ARIMA": "ARIMA",
    "SARIMAX": "ARIMA",
    "AutoARIMA": "ARIMA",
    "Theta": "Theta",
    "Ridge": "linear and ridge",
    "LinearRegression": "linear and ridge",
    "Lasso": "linear and ridge",
    "LGBMRegressor": "tree boosting",
    "LGBM": "tree boosting",
    "XGBRegressor": "tree boosting",
    "LSTM": "neural network",
    "GRU": "neural network",
    "MLP": "neural network",
    "MedianEnsemble": "ensemble",
    "VotingRegressor": "ensemble",
}

GBM_MASE_CUTOFF = -math.log(0.95)


def strip_python_comments(text: str) -> str:
    """Drop # comments and string literals. Whitespace is not a token later."""
    out: list[str] = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char in ("'", '"'):
            quote = char
            if text[index : index + 3] == quote * 3:
                end = text.find(quote * 3, index + 3)
                index = length if end == -1 else end + 3
                continue
            index += 1
            while index < length and text[index] != quote:
                index += 2 if text[index] == "\\" else 1
            index += 1
            continue
        if char == "#":
            end = text.find("\n", index)
            index = length if end == -1 else end
            continue
        out.append(char)
        index += 1
    return "".join(out)


def code_tokens(framework_py: str, prompts: str) -> set[str]:
    text = strip_python_comments(framework_py) + "\n" + strip_python_comments(prompts)
    return set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*|\d+", text))


def jaccard_distance(left: set[str], right: set[str]) -> float:
    if not left and not right:
        return 0.0
    union = left | right
    return 1.0 - (len(left & right) / len(union))


def mean_pairwise_distance(token_sets: list[set[str]]) -> float:
    if len(token_sets) < 2:
        return 0.0
    distances = [
        jaccard_distance(token_sets[i], token_sets[j])
        for i in range(len(token_sets))
        for j in range(i + 1, len(token_sets))
    ]
    return mean(distances)


def _imported_names(source: str) -> set[str]:
    found: set[str] = set()
    pattern = re.compile(r"(?m)^\s*from\s+[\w.]+\s+import\s+([^\n#]+)")
    for match in pattern.finditer(source):
        for part in match.group(1).split(","):
            name = part.strip().split()[0].split(".")[-1]
            if name and name not in {"(", ")"}:
                found.add(name)
    return found


def family_of_source(source: str) -> str:
    """One family, from the classes the framework imports and calls.

    Two families in one framework count as ensemble. An unrecognised
    framework counts as other. The nine names are the B.5 list.
    """
    called = set(re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(", strip_python_comments(source)))
    names = _imported_names(source) | called
    found = {CLASS_FAMILY[name] for name in names if name in CLASS_FAMILY}
    if not found:
        return "other"
    if len(found) > 1:
        return "ensemble"
    return next(iter(found))


def elect_framework(frameworks: list[FrameworkRec], up_to: int, n_e: int) -> FrameworkRec:
    """Top n_E by J_sel on T_train among iterations 1..up_to, then T_eval."""
    pool = [item for item in frameworks if item.outer_iteration <= up_to]
    if not pool:
        raise ValueError("an election needs the frameworks written up to this iteration")
    train_candidates = [
        Candidate(
            id=item.name,
            score=j_sel_from_rows(item.train_rows),
            cost=item.cost,
            iteration=item.outer_iteration,
            position=item.position,
        )
        for item in frameworks_by_name(pool)
    ]
    handed = handover(train_candidates, n_e)
    by_name = {item.name: item for item in pool}
    eval_candidates = [
        Candidate(
            id=item.id,
            score=j_sel_from_rows(by_name[item.id].eval_rows),
            cost=item.cost,
            iteration=item.iteration,
            position=item.position,
        )
        for item in handed
    ]
    winner = elect(eval_candidates).id
    return by_name[winner]


def frameworks_by_name(pool: list[FrameworkRec]) -> list[FrameworkRec]:
    """One record per framework name. Duplicate names are a registry error."""
    seen: set[str] = set()
    ordered: list[FrameworkRec] = []
    for item in pool:
        if item.name in seen:
            raise ValueError(f"framework {item.name} is stored twice in one run")
        seen.add(item.name)
        ordered.append(item)
    return ordered


def _selected_seeds(rows: list[CheckpointRec], window: str) -> dict[int, list[float]]:
    from analysis.stats import checkpoint_score

    selected = [row for row in rows if row.selected]
    if not selected:
        raise ValueError("J_0 needs the selected model at each checkpoint")
    by_seed: dict[int, list[CheckpointRec]] = {}
    for row in selected:
        by_seed.setdefault(row.seed, []).append(row)
    scores: dict[int, list[float]] = {}
    for seed, seed_rows in by_seed.items():
        ordered = sorted(seed_rows, key=lambda row: (row.t_c, row.checkpoint))
        scores[seed] = [
            checkpoint_score(row.failed, row.s_d0 if window == "D0" else row.s_d1_score)
            for row in ordered
        ]
    return scores


def _index_checkpoints(study: Study) -> dict[tuple, list[CheckpointRec]]:
    grouped: dict[tuple, list[CheckpointRec]] = {}
    for row in study.checkpoints:
        key = (row.arm, row.fold, row.run_index, row.framework, row.task)
        grouped.setdefault(key, []).append(row)
    return grouped


class ScoreIndex:
    """Checkpoint rows grouped once, so J_0 does not rescan the registry."""

    def __init__(self, study: Study) -> None:
        self.study = study
        self.grouped = _index_checkpoints(study)

    def task_score(self, arm: str, fold: int, run_index: int, framework: str, task: str, window: str, how: str) -> float:
        from analysis.stats import aggregate_seeds

        rows = self.grouped.get((arm, fold, run_index, framework, task))
        if not rows:
            raise ValueError(f"no scores for {arm} fold {fold} run {run_index} {framework} {task}")
        return aggregate_seeds(_selected_seeds(rows, window), how)

    def rows(self, arm: str, fold: int, run_index: int, framework: str, task: str) -> list[CheckpointRec]:
        rows = self.grouped.get((arm, fold, run_index, framework, task))
        if not rows:
            raise ValueError(f"no scores for {arm} fold {fold} run {run_index} {framework} {task}")
        return rows


def cluster_score(index: ScoreIndex, arm: str, fold: int, run_index: int, framework: str, tasks: list[str], window: str, how: str) -> float:
    return mean(
        [
            index.task_score(arm, fold, run_index, framework, task, window, how)
            for task in tasks
        ]
    )


def rq4_curves(study: Study, index: ScoreIndex) -> dict:
    """Five points, L0 and no-feedback. No test at each point."""
    curves = {}
    short = {}
    for arm in ("l0", "no_feedback"):
        slots: dict[int, list[float]] = {}
        iterations: dict[int, list[int]] = {}
        short_runs = 0
        for fold in (1, 2, 3):
            test_tasks = clusters_in_role(study.groups, fold, "T_test")
            for run_index in study.runs(arm, fold):
                frameworks = study.frameworks_of(arm, fold, run_index)
                completed = frameworks[0].outer_completed
                points = checkpoint_iterations(completed)
                if len(points) < 5:
                    short_runs += 1
                n_e = frameworks[0].n_e
                for position, iteration in enumerate(points):
                    winner = elect_framework(frameworks, iteration, n_e)
                    value = cluster_score(
                        index, arm, fold, run_index, winner.name, test_tasks, "D0", "mean"
                    )
                    slots.setdefault(position, []).append(value)
                    iterations.setdefault(position, []).append(iteration)
        curves[arm] = {
            "position": [position + 1 for position in sorted(slots)],
            "j0": [mean(slots[position]) for position in sorted(slots)],
            "iteration": [
                iterations[position][0] if len(set(iterations[position])) == 1 else None
                for position in sorted(slots)
            ],
        }
        short[arm] = short_runs
    return {
        "arms": curves,
        "runs_with_fewer_than_5_outer_iterations": short,
        "tests_per_point": False,
    }


def _elected(study: Study, arm: str, fold: int, run_index: int) -> FrameworkRec:
    frameworks = study.frameworks_of(arm, fold, run_index)
    return elect_framework(frameworks, frameworks[0].outer_completed, frameworks[0].n_e)


def j0_and_p(study: Study, index: ScoreIndex) -> tuple[dict, dict]:
    """Per cluster, the mean over the runs of the fold where the cluster is tested."""
    j0: dict[str, dict[str, float]] = {}
    performance: dict[str, dict[str, float]] = {}
    for arm in ("l0", "no_feedback", "independent"):
        j0[arm] = {}
        performance[arm] = {}
        for cluster in tested_clusters(study):
            fold = fold_where(study.groups, cluster, "T_test")
            j_values = []
            p_values = []
            for run_index in study.runs(arm, fold):
                winner = _elected(study, arm, fold, run_index)
                j_values.append(
                    index.task_score(arm, fold, run_index, winner.name, cluster, "D0", "mean")
                )
                p_values.append(
                    index.task_score(arm, fold, run_index, winner.name, cluster, "D0", "last")
                )
            j0[arm][cluster] = mean(j_values)
            performance[arm][cluster] = mean(p_values)
    return j0, performance


def run_differences(study: Study, index: ScoreIndex, left: str, right: str) -> tuple[dict[str, float], dict[int, list[dict[str, float]]], dict[str, int]]:
    """d(r, g) for the test fold of each cluster, then D(g) = mean over runs."""
    by_run: dict[int, list[dict[str, float]]] = {1: [], 2: [], 3: []}
    fold_of: dict[str, int] = {}
    for fold in (1, 2, 3):
        tasks = clusters_in_role(study.groups, fold, "T_test")
        left_runs = study.runs(left, fold)
        right_runs = study.runs(right, fold)
        if left_runs != right_runs:
            raise ValueError("runs are paired by fold and run index")
        for run_index in left_runs:
            left_fw = _elected(study, left, fold, run_index)
            right_fw = _elected(study, right, fold, run_index)
            differences = {}
            for task in tasks:
                left_j = index.task_score(left, fold, run_index, left_fw.name, task, "D0", "mean")
                right_j = index.task_score(right, fold, run_index, right_fw.name, task, "D0", "mean")
                differences[task] = left_j - right_j
                fold_of[task] = fold
            by_run[fold].append(differences)
    by_run = {fold: runs for fold, runs in by_run.items() if runs}  # D-7: a dropped fold has no runs
    d_by_cluster = {}
    for cluster, fold in fold_of.items():
        d_by_cluster[cluster] = mean([item[cluster] for item in by_run[fold]])
    return d_by_cluster, by_run, fold_of


def _last_models(rows: list[CheckpointRec]) -> dict[int, list[CheckpointRec]]:
    by_seed: dict[int, list[CheckpointRec]] = {}
    for row in rows:
        by_seed.setdefault(row.seed, []).append(row)
    grouped: dict[int, list[CheckpointRec]] = {}
    for seed, seed_rows in by_seed.items():
        last = max(row.t_c for row in seed_rows)
        grouped[seed] = [row for row in seed_rows if row.t_c == last]
    return grouped


def _pi(models: list[CheckpointRec]) -> float | None:
    if len(models) < 2:
        return None
    selected = [row for row in models if row.selected]
    if len(selected) != 1:
        raise ValueError("the last checkpoint needs one selected model")
    chosen = selected[0].e_after
    if chosen is None:
        raise ValueError("model election needs e_after")
    worse = 0
    for row in models:
        if row.e_after is None:
            raise ValueError("model election needs e_after")
        if row.e_after > chosen:
            worse += 1
    return worse / (len(models) - 1)


def _optimism(models: list[CheckpointRec]) -> float | None:
    from analysis.stats import checkpoint_score

    if len(models) < 2:
        return None
    selected = [row for row in models if row.selected]
    if len(selected) != 1:
        raise ValueError("optimism needs one selected model")

    def gap(row: CheckpointRec) -> float:
        return checkpoint_score(row.failed, row.s_d1_score) - checkpoint_score(row.failed, row.s_d0)

    others = [row for row in models if not row.selected]
    return gap(selected[0]) - mean([gap(row) for row in others])


def rq2(study: Study, index: ScoreIndex) -> dict:
    """Model election, optimism, and the framework-election gap. Not tests.

    Each is reported as a mean with a cluster-bootstrap 95% interval over the tested clusters. The
    election gap G is also kept per run, as in B.5; the paired comparison G(IS) - G(L0) is taken per
    cluster (mean over runs of the paired difference) so it has a cluster interval too.
    """
    report = {}
    g_cluster: dict[str, dict[str, float]] = {}
    g_by_arm: dict[str, list[float]] = {}
    clusters = tested_clusters(study)
    for arm in ARMS:
        pi_by_cluster: dict[str, list[float]] = {cluster: [] for cluster in clusters}
        optimism_by_cluster: dict[str, list[float]] = {cluster: [] for cluster in clusters}
        g_runs: list[float] = []
        g_per_cluster: dict[str, list[float]] = {cluster: [] for cluster in clusters}
        for fold in active_folds(study):
            test_tasks = clusters_in_role(study.groups, fold, "T_test")
            for run_index in study.runs(arm, fold):
                winner = _elected(study, arm, fold, run_index)
                j_eval = j_sel_from_rows(winner.eval_rows)
                j0_test = cluster_score(index, arm, fold, run_index, winner.name, test_tasks, "D0", "mean")
                g_runs.append(j_eval - j0_test)
                for task in test_tasks:
                    g_per_cluster[task].append(
                        j_eval - index.task_score(arm, fold, run_index, winner.name, task, "D0", "mean"))
                    models = _last_models(index.rows(arm, fold, run_index, winner.name, task))
                    for seed_models in models.values():
                        pi_value = _pi(seed_models)
                        if pi_value is not None:
                            pi_by_cluster[task].append(pi_value)
                        optimism = _optimism(seed_models)
                        if optimism is not None:
                            optimism_by_cluster[task].append(optimism)
        pi_cluster = {c: mean(v) for c, v in pi_by_cluster.items() if v}
        cluster_optimism = [mean(optimism_by_cluster[cluster]) for cluster in clusters]
        draws = cluster_bootstrap(cluster_optimism, random.Random(BOOTSTRAP_SEED), BOOTSTRAP_DRAWS)
        report[arm] = {
            "pi_mean": mean([v for vals in pi_by_cluster.values() for v in vals]) if pi_cluster else None,
            "pi_defined": sum(len(v) for v in pi_by_cluster.values()),
            "pi_cluster": cluster_summary(pi_cluster) if pi_cluster else None,
            "optimism_mean": mean(cluster_optimism),
            "optimism_spread": statistics.stdev(cluster_optimism) if len(cluster_optimism) > 1 else 0.0,
            "optimism_ci95": list(interval_95(draws)),
            "g_by_run": g_runs,
            "g_mean": mean(g_runs),
        }
        g_by_arm[arm] = g_runs
        g_cluster[arm] = {c: mean(v) for c, v in g_per_cluster.items()}
    paired = [g_by_arm["independent"][i] - g_by_arm["l0"][i] for i in range(len(g_by_arm["l0"]))]
    report["g_independent_minus_l0"] = paired
    report["g_independent_minus_l0_mean"] = mean(paired)
    report["g_independent_minus_l0_cluster"] = cluster_summary(
        {c: g_cluster["independent"][c] - g_cluster["l0"][c] for c in clusters})
    report["tested"] = False
    return report


def rq3(study: Study, index: ScoreIndex) -> dict:
    """Overfit by the fold rotation, and the feedback gap. Not tests.

    A cluster enters a gap only when both folds the gap needs are active (all of them, unless the D-7
    fallback dropped a fold). The feedback gap is read as L0 minus no-feedback: each arm's gap alone
    mixes overfit with the change from T_train to T_eval tasks, which is common to both arms.
    """
    report: dict = {"tested": False, "arms": {}}
    folds = set(active_folds(study))
    for arm in ARMS:
        gaps = {"overfit_train": {}, "overfit_eval": {}}
        for cluster in all_clusters(study.groups):
            test_fold = fold_where(study.groups, cluster, "T_test")
            if test_fold not in folds:
                continue
            j_test = _role_j0(study, index, arm, cluster, test_fold)
            for key, role in (("overfit_train", "T_train"), ("overfit_eval", "T_eval")):
                fold = fold_where(study.groups, cluster, role)
                if fold in folds:
                    gaps[key][cluster] = _role_j0(study, index, arm, cluster, fold) - j_test
        arm_report = {}
        for key, values in gaps.items():
            ordered = [values[c] for c in all_clusters(study.groups) if c in values]
            ci = interval_95(cluster_bootstrap(ordered, random.Random(BOOTSTRAP_SEED))) if ordered else (None, None)
            arm_report[key] = values
            arm_report[f"{key}_mean"] = mean(ordered) if ordered else None
            arm_report[f"{key}_ci95"] = list(ci)
        arm_report["feedback_gap"] = _feedback_gap(study, arm) if arm in ("l0", "no_feedback") else None
        report["arms"][arm] = arm_report
    l0_gap, nf_gap = report["arms"]["l0"]["feedback_gap"], report["arms"]["no_feedback"]["feedback_gap"]
    report["feedback_gap_l0_minus_no_feedback"] = [a - b for a, b in zip(l0_gap, nf_gap)]
    return report


def _role_j0(study: Study, index: ScoreIndex, arm: str, cluster: str, fold: int) -> float:
    values = []
    for run_index in study.runs(arm, fold):
        winner = _elected(study, arm, fold, run_index)
        values.append(index.task_score(arm, fold, run_index, winner.name, cluster, "D0", "mean"))
    return mean(values)


def _feedback_gap(study: Study, arm: str) -> list[float]:
    """Mean over runs of J_sel(T_train) - J_sel(T_eval) at each RQ4 point."""
    slots: dict[int, list[float]] = {}
    for fold in active_folds(study):
        for run_index in study.runs(arm, fold):
            frameworks = study.frameworks_of(arm, fold, run_index)
            points = checkpoint_iterations(frameworks[0].outer_completed)
            n_e = frameworks[0].n_e
            for position, iteration in enumerate(points):
                winner = elect_framework(frameworks, iteration, n_e)
                gap = j_sel_from_rows(winner.train_rows) - j_sel_from_rows(winner.eval_rows)
                slots.setdefault(position, []).append(gap)
    return [mean(slots[position]) for position in sorted(slots)]


def diversity(study: Study) -> dict:
    """Framework distance and the number of model families. Not tests."""
    report: dict = {"families": list(FAMILIES), "tested": False, "arms": {}}
    for arm in ("l0", "no_feedback", "independent"):
        distances = []
        family_counts = []
        by_iteration: dict[int, list[float]] = {}
        for fold in (1, 2, 3):
            for run_index in study.runs(arm, fold):
                frameworks = study.frameworks_of(arm, fold, run_index)
                tokens = [code_tokens(item.source, item.prompts) for item in frameworks]
                distances.append(mean_pairwise_distance(tokens))
                families = {family_of_source(item.source) for item in frameworks}
                family_counts.append(len(families))
                if arm in ("l0", "no_feedback"):
                    iterations = {item.outer_iteration for item in frameworks}
                    for iteration in iterations:
                        group = [item for item in frameworks if item.outer_iteration == iteration]
                        group_tokens = [code_tokens(item.source, item.prompts) for item in group]
                        by_iteration.setdefault(iteration, []).append(mean_pairwise_distance(group_tokens))
        arm_report = {
            "distance_by_run": distances,
            "distance_mean": mean(distances),
            "distance_spread": statistics.stdev(distances) if len(distances) > 1 else 0.0,
            "families_by_run": family_counts,
            "families_mean": mean([float(value) for value in family_counts]),
            "families_spread": statistics.stdev(family_counts) if len(family_counts) > 1 else 0.0,
        }
        if by_iteration:
            arm_report["distance_by_iteration"] = [
                mean(by_iteration[iteration]) for iteration in sorted(by_iteration)
            ]
        report["arms"][arm] = arm_report
    return report


def b7_overstatement(study: Study, index: ScoreIndex, sealed: dict[str, dict[str, float]]) -> dict:
    """How far a naive evaluation sits from the sealed one (B.7 (2)). Measurements, not tests.

    `sealed` maps a comparison ("l0_vs_independent", "l0_vs_no_feedback") to its D(g) by cluster.
    Every quantity is a per-cluster value, averaged over runs, with a cluster-bootstrap interval:

    - from the tasks, per arm: J_sel(L1*; T_eval) - J_0(L1*; g) on each test cluster g, and the same
      with the search score J_sel(L1*; T_train);
    - of the arm gap: the naive gap N(g), J_sel on cluster g in its T_eval role of L0's elected framework
      minus the other arm's, next to the sealed D(g) of g's T_test role, and the difference N(g) - D(g);
    - from the period: see `_period_gap`.
    """
    folds = active_folds(study)
    clusters = tested_clusters(study)
    elected: dict[tuple[int, int], dict[str, FrameworkRec]] = {}
    for fold in folds:
        for run_index in study.runs("l0", fold):
            elected[(fold, run_index)] = {arm: _elected(study, arm, fold, run_index) for arm in ARMS}

    by_arm: dict[str, dict] = {}
    for arm in ARMS:
        eval_minus = {c: [] for c in clusters}
        train_minus = {c: [] for c in clusters}
        eval_by_run: list[float] = []
        train_by_run: list[float] = []
        for (fold, run_index), winners in elected.items():
            winner = winners[arm]
            j_eval = j_sel_from_rows(winner.eval_rows)
            j_train = j_sel_from_rows(winner.train_rows)
            test_tasks = clusters_in_role(study.groups, fold, "T_test")
            j0_test = cluster_score(index, arm, fold, run_index, winner.name, test_tasks, "D0", "mean")
            eval_by_run.append(j_eval - j0_test)
            train_by_run.append(j_train - j0_test)
            for task in test_tasks:
                j0 = index.task_score(arm, fold, run_index, winner.name, task, "D0", "mean")
                eval_minus[task].append(j_eval - j0)
                train_minus[task].append(j_train - j0)
        by_arm[arm] = {
            "eval_minus_sealed_by_run": eval_by_run,
            "train_minus_sealed_by_run": train_by_run,
            "eval_minus_sealed_mean": mean(eval_by_run),
            "train_minus_sealed_mean": mean(train_by_run),
            "eval_minus_sealed": cluster_summary({c: mean(v) for c, v in eval_minus.items()}),
            "train_minus_sealed": cluster_summary({c: mean(v) for c, v in train_minus.items()}),
        }

    gaps = {}
    for name, right in (("l0_vs_independent", "independent"), ("l0_vs_no_feedback", "no_feedback")):
        naive_values: dict[str, list[float]] = {}
        naive_by_run: list[float] = []
        for (fold, run_index), winners in elected.items():
            naive_by_run.append(j_sel_from_rows(winners["l0"].eval_rows) - j_sel_from_rows(winners[right].eval_rows))
            for task in clusters_in_role(study.groups, fold, "T_eval"):
                left = _task_j_sel(winners["l0"].eval_rows, task)
                other = _task_j_sel(winners[right].eval_rows, task)
                naive_values.setdefault(task, []).append(left - other)
        naive = {c: mean(v) for c, v in naive_values.items()}
        d_sealed = sealed[name]
        both = [c for c in all_clusters(study.groups) if c in naive and c in d_sealed]
        gaps[name] = {
            "naive_gap_by_run": naive_by_run,
            "naive_gap_mean": mean(naive_by_run),
            "naive_cluster": cluster_summary(naive),
            "sealed_cluster_mean": mean(list(d_sealed.values())),
            "naive_minus_sealed": cluster_summary({c: naive[c] - d_sealed[c] for c in both}) if both else None,
        }
    primary = gaps["l0_vs_independent"]
    period = _period_gap(study, index)
    return {
        "by_arm": by_arm,
        "arm_gap": gaps,
        # Kept under their earlier names for the L0 - independent sampling gap.
        "naive_gap_by_run": primary["naive_gap_by_run"],
        "naive_gap_mean": primary["naive_gap_mean"],
        "naive_cluster": primary["naive_cluster"]["by_cluster"],
        "naive_cluster_mean": primary["naive_cluster"]["mean"],
        "naive_cluster_ci95": primary["naive_cluster"]["ci95"],
        "sealed_gap_mean": primary["sealed_cluster_mean"],
        "period": period,
        "tested": False,
    }


def _task_j_sel(rows: list[dict], task: str) -> float:
    """The task piece of J_sel: median over seeds of the mean over checkpoints."""
    from analysis.stats import aggregate_seeds

    seeds: dict[int, list[float]] = {}
    for row in rows:
        if row["task"] != task:
            continue
        seeds[int(row["seed"])] = [float(value) for value in row["checkpoints"]]
    if not seeds:
        raise ValueError(f"J_sel has no rows for {task}")
    return aggregate_seeds(seeds, "mean")


def _period_gap(study: Study, index: ScoreIndex) -> dict:
    """Δ_time per arm: framework period gap minus the gradient-boosting period gap."""
    report = {}
    for arm in ARMS:
        by_cluster = {}
        for cluster in tested_clusters(study):
            reference = study.references[cluster]
            tree_gap = reference.s_d1_score - reference.s_d0
            fold = fold_where(study.groups, cluster, "T_test")
            gaps = []
            for run_index in study.runs(arm, fold):
                winner = _elected(study, arm, fold, run_index)
                j_score = index.task_score(
                    arm, fold, run_index, winner.name, cluster, "D1_score", "mean"
                )
                j0 = index.task_score(arm, fold, run_index, winner.name, cluster, "D0", "mean")
                gaps.append((j_score - j0) - tree_gap)
            by_cluster[cluster] = mean(gaps)
        values = [by_cluster[cluster] for cluster in tested_clusters(study)]
        ci = interval_95(cluster_bootstrap(values, random.Random(BOOTSTRAP_SEED)))
        report[arm] = {"by_cluster": by_cluster, "mean": mean(values), "ci95": list(ci)}
    return report


def log_gap(study: Study, index: ScoreIndex) -> dict:
    """s(framework) / s(GBM) where the tree beats seasonal naive by at least 5%."""
    report = {}
    for arm in ("l0", "no_feedback", "independent"):
        ratios = []
        left_out = 0
        for cluster in tested_clusters(study):
            tree = study.references[cluster].s_d0
            if tree < GBM_MASE_CUTOFF:
                left_out += 1
                continue
            fold = fold_where(study.groups, cluster, "T_test")
            per_run = []
            for run_index in study.runs(arm, fold):
                winner = _elected(study, arm, fold, run_index)
                j0 = index.task_score(arm, fold, run_index, winner.name, cluster, "D0", "mean")
                per_run.append(j0 / tree)
            ratios.append(mean(per_run))
        report[arm] = {
            "mean": mean(ratios) if ratios else None,
            "tasks_left_out": left_out,
            "tasks_in_ratio": len(ratios),
            "tested": False,
        }
    return report


def rq4_contrast(study: Study, index: ScoreIndex) -> dict:
    """The pre-registered RQ4 contrast: [L0(last) - L0(first)] - [NF(last) - NF(first)].

    Per tested cluster, mean over runs, on J_0 of the framework elected at the first and the last outer
    checkpoint; cluster-bootstrap 95% interval. Described, not tested.
    """
    per_arm: dict[str, dict[str, float]] = {}
    for arm in ("l0", "no_feedback"):
        rise: dict[str, list[float]] = {}
        for fold in active_folds(study):
            test_tasks = clusters_in_role(study.groups, fold, "T_test")
            for run_index in study.runs(arm, fold):
                frameworks = study.frameworks_of(arm, fold, run_index)
                points = checkpoint_iterations(frameworks[0].outer_completed)
                n_e = frameworks[0].n_e
                first = elect_framework(frameworks, points[0], n_e)
                last = elect_framework(frameworks, points[-1], n_e)
                for task in test_tasks:
                    j_first = index.task_score(arm, fold, run_index, first.name, task, "D0", "mean")
                    j_last = index.task_score(arm, fold, run_index, last.name, task, "D0", "mean")
                    rise.setdefault(task, []).append(j_last - j_first)
        per_arm[arm] = {c: mean(v) for c, v in rise.items()}
    clusters = [c for c in tested_clusters(study) if c in per_arm["l0"] and c in per_arm["no_feedback"]]
    summary = cluster_summary({c: per_arm["l0"][c] - per_arm["no_feedback"][c] for c in clusters})
    summary.update({"l0_rise_mean": mean([per_arm["l0"][c] for c in clusters]),
                    "no_feedback_rise_mean": mean([per_arm["no_feedback"][c] for c in clusters]),
                    "tested": False})
    return summary


def handover_diagnostics(study: Study) -> dict:
    """The hand-over, described per arm: where the handed-over frameworks came from, and their drop.

    For each run: the outer iteration of each of the n_E handed-over frameworks, and the mean over them of
    J_sel(T_train) - J_sel(T_eval). The drop mixes winner's bias with the change of tasks, so it is read
    only as a comparison between arms (paired by fold and run). Not tests.
    """
    report: dict = {"tested": False, "arms": {}}
    drops: dict[str, dict[tuple[int, int], float]] = {}
    for arm in ARMS:
        origins: list[int] = []
        drop_by_run: dict[tuple[int, int], float] = {}
        for fold in active_folds(study):
            for run_index in study.runs(arm, fold):
                frameworks = frameworks_by_name(study.frameworks_of(arm, fold, run_index))
                n_e = frameworks[0].n_e
                candidates = [
                    Candidate(id=item.name, score=j_sel_from_rows(item.train_rows), cost=item.cost,
                              iteration=item.outer_iteration, position=item.position)
                    for item in frameworks
                ]
                handed = handover(candidates, n_e)
                by_name = {item.name: item for item in frameworks}
                origins.extend(item.iteration for item in handed)
                drop_by_run[(fold, run_index)] = mean([
                    j_sel_from_rows(by_name[item.id].train_rows) - j_sel_from_rows(by_name[item.id].eval_rows)
                    for item in handed
                ])
        counts: dict[int, int] = {}
        for value in origins:
            counts[value] = counts.get(value, 0) + 1
        report["arms"][arm] = {
            "origin_iteration_mean": mean([float(v) for v in origins]),
            "origin_iteration_counts": {str(k): counts[k] for k in sorted(counts)},
            "drop_mean": mean(list(drop_by_run.values())),
            "drop_spread": statistics.stdev(list(drop_by_run.values())) if len(drop_by_run) > 1 else 0.0,
        }
        drops[arm] = drop_by_run
    for other in ("independent", "no_feedback"):
        keys = [k for k in drops["l0"] if k in drops[other]]
        report[f"drop_l0_minus_{other}"] = mean([drops["l0"][k] - drops[other][k] for k in keys]) if keys else None
    return report

