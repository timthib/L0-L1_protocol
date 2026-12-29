"""Write the site's raw-results file from the pinned analysis output.

    PYTHONPATH=. python3 monitor/scripts/build_results.py --m11c <extracted F_final>/m11c \
        --archive-sha256 <sha of F_final.tgz> [--out monitor/public/data/results.json]

Inputs, all from the analysis output archive: analysis_report.json (as recorded),
analysis_d14_sensitivity.json (D-14: the affected units counted as failures) and analysis_registry/
(per-run values, recomputed with analysis/; the recomputed report must equal analysis_report.json
or nothing is written).

The file holds numbers only. Readings ("settled", "unresolved", reading texts) are left out on
purpose: the site shows raw results and no interpretation until the study's lead decides otherwise.
The study's lead approved publishing the raw results on 27 Dec 2026; the output is committed.
This script never stages or commits it itself.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from analysis.clusters import clusters_in_role  # noqa: E402
from analysis.diagnostics import ScoreIndex, _elected  # noqa: E402
from analysis.study import analyse_study, load_study  # noqa: E402

ARMS = ("l0", "no_feedback", "independent")
COMPS = (("l0_vs_independent", "primary"), ("l0_vs_no_feedback", "secondary"))
SENS = (("-0.405465", "-log 1.5"), ("-1.386294", "-log 4"))
DEFAULT_OUT = REPO / "monitor" / "public" / "data" / "results.json"


def r(x, n: int = 6):
    if x is None:
        return None
    v = float(x)
    if math.isnan(v) or math.isinf(v):
        return None
    return round(v, n)


def same(a, b) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, float) and isinstance(b, (int, float)):
        return abs(a - b) <= 1e-9
    return a == b


def j_sel(rows: list[dict]) -> float | None:
    by: dict[str, list[float]] = {}
    for row in rows:
        by.setdefault(row["task"], []).append(statistics.mean(row["checkpoints"]))
    return statistics.mean(statistics.median(v) for v in by.values()) if by else None


def interval(v):
    return [r(v[0]), r(v[1])] if v else None


def build(m11c: Path, archive_sha: str) -> dict:
    reports = {
        "main": json.loads((m11c / "analysis_report.json").read_text()),
        "d14": json.loads((m11c / "analysis_d14_sensitivity.json").read_text()),
    }
    study = load_study(m11c / "analysis_registry")
    recomputed = json.loads(json.dumps(analyse_study(study), default=str))
    if not same(recomputed, reports["main"]):
        raise SystemExit("the recomputed report differs from analysis_report.json; nothing written")
    index = ScoreIndex(study)

    tests, sources, arm_sources, curves, measures, fgap, g_diff = [], [], [], [], [], [], []
    for version, rep in reports.items():
        fold_of = {}
        for fold in (1, 2, 3):
            for task in clusters_in_role(study.groups, fold, "T_test"):
                fold_of[task] = fold
        for comp, key in COMPS:
            x = rep[key]
            tests.append({
                "version": version, "comparison": comp, "failure_value": "-log 2",
                "mean": r(x["mean"]), "ci95": interval(x["ci95"]), "two_level_ci95": interval(x["two_level_ci95"]),
                "sign_flip_p": r(x["sign_flip_p"]), "holm_p": r(x["holm_p"]),
                "n_above_0": x["n_clusters_above_0"], "n_sources": x["n_clusters"],
                "fold_means": [r(x["fold_means"][str(f)]) for f in (1, 2, 3)],
                "upper95": r(x["upper95"]), "upper95_two_level": r(x["upper95_two_level"]),
            })
            for fv, label in SENS:
                y = rep["failure_sensitivity"][fv][comp]
                tests.append({
                    "version": version, "comparison": comp, "failure_value": label, "mean": r(y["mean"]),
                    "sign_flip_p": r(y["sign_flip_p"]), "upper95": r(y["upper95"]),
                    "upper95_two_level": r(y["upper95_two_level"]),
                })
            naive = rep["b7"]["arm_gap"][comp]["naive_cluster"]["by_cluster"]
            for g, d in x["D"].items():
                sources.append({"version": version, "comparison": comp, "source": g, "fold": fold_of.get(g),
                                "D": r(d), "naive_N": r(naive.get(g))})
        for arm in ARMS:
            for g, v in rep["j0"][arm].items():
                fr = rep["failure_rates"]["j0"]["by_arm_cluster"][arm].get(g, {})
                d0 = fr.get("D0") if isinstance(fr, dict) else None
                arm_sources.append({"version": version, "arm": arm, "source": g, "j0": r(v), "p": r(rep["p"][arm][g]),
                                    "gbm_d0": r(rep["gbm_s_d0"].get(g)),
                                    "fail_d0": r(d0["rate"]) if isinstance(d0, dict) else None})
        for arm in ("l0", "no_feedback"):
            c = rep["rq4"]["arms"][arm]
            for t, j in zip(c["iteration"], c["j0"]):
                curves.append({"version": version, "arm": arm, "t": t, "j0": r(j)})
            # RQ3 feedback gap at the same five points: J_sel(T_train) − J_sel(T_eval) of L1*(r, t), mean over runs.
            for t, g in enumerate(rep["rq3"]["arms"][arm]["feedback_gap"] or [], start=1):
                fgap.append({"version": version, "arm": arm, "t": t, "gap": r(g)})
        for v in rep["rq2"]["g_independent_minus_l0"]:
            g_diff.append({"version": version, "value": r(v)})

        def m(group, measure, arm, mean, ci=None, note=None):
            measures.append({"version": version, "group": group, "measure": measure, "arm": arm, "mean": r(mean),
                             "lo": r(ci[0]) if ci else None, "hi": r(ci[1]) if ci else None, "note": note})

        for arm in ARMS:
            m("J0", "J₀, mean over test sources", arm, statistics.mean(rep["j0"][arm].values()))
            m("J0", "P, last checkpoint only, mean over test sources", arm, statistics.mean(rep["p"][arm].values()))
            lg = rep["log_gap"][arm]
            m("J0", "Log gap to gradient boosting", arm, lg["mean"],
              note=f"{lg['tasks_in_ratio']} sources where boosting beats seasonal naive by 5%")
            fr = rep["failure_rates"]["j0"]["by_arm"][arm]["D0"]
            m("failure", "Failure share on the sealed year", arm, fr["rate"] if isinstance(fr, dict) else fr)
        for arm in ARMS:
            b = rep["b7"]["by_arm"][arm]
            m("b7", "Overstatement from tasks: election score − sealed", arm, b["eval_minus_sealed"]["mean"], b["eval_minus_sealed"]["ci95"])
            m("b7", "Overstatement from tasks: training score − sealed", arm, b["train_minus_sealed"]["mean"], b["train_minus_sealed"]["ci95"])
            m("b7", "Overstatement from the period", arm, rep["b7"]["period"][arm]["mean"], rep["b7"]["period"][arm]["ci95"])
        for comp, _ in COMPS:
            ag = rep["b7"]["arm_gap"][comp]
            m("b7", f"Naive arm gap − sealed arm gap ({'independent' if comp.endswith('independent') else 'no feedback'})",
              "contrast", ag["naive_minus_sealed"]["mean"], ag["naive_minus_sealed"]["ci95"])
        c4 = rep["rq4_contrast"]
        m("rq4", "Rise over rounds, guided − no feedback: [G(5)−G(1)] − [NF(5)−NF(1)]", "contrast", c4["mean"], c4["ci95"])
        for arm in ARMS:
            q = rep["rq2"][arm]
            m("rq2", "Optimism of the election", arm, q["optimism_mean"], q["optimism_ci95"])
            if q.get("pi_cluster"):
                m("rq2", "Model-election percentile π", arm, q["pi_cluster"]["mean"], q["pi_cluster"]["ci95"])
        g = rep["rq2"]["g_independent_minus_l0_cluster"]
        m("rq2", "Election gap, independent − guided", "contrast", g["mean"], g["ci95"])
        for arm in ARMS:
            o = rep["rq3"]["arms"][arm]
            m("rq3", "Overfit to training sources", arm, o["overfit_train_mean"], o["overfit_train_ci95"])
            m("rq3", "Overfit to election sources", arm, o["overfit_eval_mean"], o["overfit_eval_ci95"])
        for arm in ARMS:
            h = rep["handover"]["arms"][arm]
            m("handover", "Drop from training to election score, 4 handed over", arm, h["drop_mean"], note=f"spread {h['drop_spread']:.3f}")
            m("handover", "Round the handed-over frameworks came from", arm, h["origin_iteration_mean"])
            dv = rep["diversity"]["arms"][arm]
            m("diversity", "Framework distance (1 − Jaccard)", arm, dv["distance_mean"], note=f"spread {dv['distance_spread']:.3f}")
            m("diversity", "Model families per run", arm, dv["families_mean"], note=f"spread {dv['families_spread']:.3f}")
        for arm, n in rep["rq4"]["runs_with_fewer_than_5_outer_iterations"].items():
            m("rq4", "Runs with fewer than 5 rounds", arm, n)

    d14_units: dict[tuple, int] = {}
    for unit in reports["d14"]["d14_sensitivity"]["units"]:
        key = (int(unit[0]), str(unit[1]), int(unit[2]))
        d14_units[key] = d14_units.get(key, 0) + 1
    per_run = {}
    for fold in (1, 2, 3):
        test = clusters_in_role(study.groups, fold, "T_test")
        for arm in ARMS:
            for run in study.runs(arm, fold):
                fw = _elected(study, arm, fold, run)
                j0 = {t: index.task_score(arm, fold, run, fw.name, t, "D0", "mean") for t in test}
                n_fw = sum(1 for f in study.frameworks if f.arm == arm and f.fold == fold and f.run_index == run)
                per_run[(fold, arm, run)] = (fw, j0, n_fw)
    runs = []
    for (fold, arm, run), (fw, j0, n_fw) in per_run.items():
        row = {"run_id": f"m9-f{fold}-{arm}-r{run}", "fold": fold, "arm": arm, "run": run, "elected": fw.name,
               "elected_iteration": fw.outer_iteration, "n_frameworks": n_fw,
               "jsel_train": r(j_sel(fw.train_rows)), "jsel_eval": r(j_sel(fw.eval_rows)),
               "j0_mean": r(statistics.mean(j0.values())), "d14_units": d14_units.get((fold, arm, run), 0)}
        if arm == "l0":
            for other, key in (("independent", "d_vs_independent"), ("no_feedback", "d_vs_no_feedback")):
                oj0 = per_run[(fold, other, run)][1]
                row[key] = r(statistics.mean(j0[t] - oj0[t] for t in j0))
        runs.append(row)

    return {
        "schema": 1,
        "source": {
            "archive_sha256": archive_sha,
            "analysis_commit": "analysis/ tree sha256 93bd65f71a183345bea080287f861311aa6e39bd4e5b17789949b34fa0625870, as pinned by test plan v3",
            "note": "Per-run values are recomputed from the analysis registry with the pinned analysis code; the recomputed report equals the official one exactly.",
        },
        "tests": tests, "sources": sources, "arm_sources": arm_sources, "curves": curves,
        "measures": measures, "runs": runs, "feedback_gap": fgap, "election_gap_diff": g_diff,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--m11c", type=Path, required=True)
    p.add_argument("--archive-sha256", required=True)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    a = p.parse_args()
    data = build(a.m11c, a.archive_sha256)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(data, allow_nan=False, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {a.out} ({len(data['runs'])} runs)")


if __name__ == "__main__":
    main()
