"""D-14 sensitivity analysis: the pre-registered analysis with every re-drawn unit counted as a failed L1 run.

Rule confirmed by Timothee on 25 Dec 2026, 20:21 Paris (loop/deviations/D-14.md): main analysis =
recorded units; sensitivity = the 32 re-drawn units counted as failed runs; both reported.

A failed L1 run is written by testphase/records.py checkpoint_records as: every "selected" checkpoint
row failed=True with s_d0, s_d1_score and e_after None, and no RQ2 per-iteration rows. This script
loads the registry with the locked analysis code (analysis.study.load_study), rewrites the rows of
the listed units in memory that way, and runs the locked analysis.study.analyse_study. The registry
and analysis/ are not changed. This file lives outside the locked paths.

Prints only per-unit row counts (no scores). The full report goes to --out; the decision summary
(gate_summary) goes to --summary-out. Both are for Timothee only.

Usage (on the server, repo at cc999c2):
  $P loop/bin/d14_sensitivity.py --registry $R/m11c/analysis_registry \
      --out $R/m11c/analysis_d14_sensitivity.json --summary-out $R/m11c/analysis_d14_sensitivity_summary.json
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path

# Run from the repo root (cd $R/repo); the script itself may sit outside the repo.
sys.path.insert(0, str(Path.cwd()))

# fold, arm, run_index, framework, task, seed  (copied from loop/deviations/D-14.md)
REDRAWN = [
    (2, "no_feedback", 5, "beta-2", "GIOS", 2501),
    (2, "l0", 5, "alpha", "ENERGINET", 2503),
    (2, "independent", 8, "beta", "ENERGINET", 2802),
    (1, "l0", 5, "delta", "RIVM", 1503),
    (1, "l0", 2, "gamma_lightgbm", "RIVM", 1201),
    (1, "independent", 5, "beta-3", "RIVM", 1502),
    (1, "no_feedback", 1, "gamma-5", "RIVM", 1102),
    (1, "no_feedback", 1, "gamma-5", "ENERGINET", 1103),
    (1, "l0", 3, "alpha", "ARXIV", 1301),
    (1, "l0", 7, "gamma-2", "FLUNET", 1702),
    (1, "l0", 7, "gamma-2", "IRCEL", 1702),
    (1, "l0", 7, "gamma-2", "RIVM", 1702),
    (1, "l0", 7, "gamma-2", "GIOS", 1703),
    (1, "l0", 8, "beta", "IRCEL", 1803),
    (1, "independent", 8, "robust_ensemble", "XVPCA", 1802),
    (3, "independent", 4, "daily_robust_arima", "STACKEX", 3402),
    (3, "independent", 4, "daily_robust_arima", "FLUNET", 3401),
    (3, "independent", 4, "daily_robust_arima", "ENERGINET", 3403),
    (3, "no_feedback", 1, "gamma-2", "IRCEL", 3102),
    (3, "no_feedback", 1, "gamma-2", "RIVM", 3101),
    (3, "no_feedback", 7, "gamma", "RIVM", 3701),
    (3, "no_feedback", 7, "gamma", "RIVM", 3702),
    (3, "no_feedback", 8, "sigma_damped_trend", "XVPCA", 3802),
    (3, "no_feedback", 8, "sigma_damped_trend", "FLUNET", 3801),
    (3, "no_feedback", 8, "sigma_damped_trend", "FLUNET", 3803),
    (3, "no_feedback", 8, "sigma_damped_trend", "IRCEL", 3801),
    (3, "no_feedback", 8, "sigma_damped_trend", "IRCEL", 3802),
    (3, "no_feedback", 8, "sigma_damped_trend", "IRCEL", 3803),
    (3, "no_feedback", 8, "sigma_damped_trend", "LYFT", 3801),
    (3, "no_feedback", 8, "sigma_damped_trend", "GIOS", 3803),
    (3, "independent", 8, "gamma_ensemble", "IRCEL", 3802),
    (3, "independent", 8, "gamma_ensemble", "RIVM", 3802),
]


def key_of(c) -> tuple:
    return (int(c.fold), str(c.arm), int(c.run_index), str(c.framework), str(c.task), int(c.seed))


def as_failed(study, units: list[tuple]) -> tuple[object, dict]:
    wanted = set(units)
    counts = {u: {"selected_rows": 0, "rq2_rows_dropped": 0} for u in units}
    out = []
    for c in study.checkpoints:
        k = key_of(c)
        if k not in wanted:
            out.append(c)
        elif c.selected:
            out.append(dataclasses.replace(c, failed=True, s_d0=None, s_d1_score=None, e_after=None))
            counts[k]["selected_rows"] += 1
        else:
            counts[k]["rq2_rows_dropped"] += 1
    return dataclasses.replace(study, checkpoints=out), counts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--summary-out", type=Path, required=True)
    args = ap.parse_args()
    for p in (args.out, args.summary_out):
        if p.exists():
            raise SystemExit(f"{p} exists; refusing to overwrite")
    assert len(REDRAWN) == 32 and len(set(REDRAWN)) == 32
    from analysis.study import analyse_study, gate_summary, load_study

    study = load_study(args.registry)
    changed, counts = as_failed(study, REDRAWN)
    missing = [u for u, n in counts.items() if n["selected_rows"] == 0]
    for u, n in counts.items():
        print("unit", *u, "selected_rows", n["selected_rows"], "rq2_rows_dropped", n["rq2_rows_dropped"])
    if missing:
        raise SystemExit(f"{len(missing)} listed units have no checkpoint rows; nothing written")
    report = analyse_study(changed)
    report["d14_sensitivity"] = {"units": [list(u) for u in REDRAWN],
                                 "rows": {" ".join(map(str, u)): n for u, n in counts.items()}}
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    args.summary_out.write_text(json.dumps(gate_summary(report), indent=2) + "\n")
    print("units 32, all matched; report and summary written (not printed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
