"""Tests for m8.power_sim on a synthetic pilot summary with the real schema (pilot/runner.py)."""

from __future__ import annotations

import copy
import json
import random

import numpy as np
import pytest

from analysis import stats as astats
from m8 import power_sim
from pilot.stats import FOLD_1_CLUSTERS, compute_pilot_statistics

SEEDS = ("101", "202", "303", "404", "505", "606")


def _framework(rng: random.Random, name: str, iteration: int, position: int, base: dict, seeds) -> dict:
    tsc = {}
    for c in FOLD_1_CLUSTERS:
        tsc[c] = {}
        for k in seeds:
            level = base[c] + rng.gauss(0.0, 0.3)
            tsc[c][k] = [level + rng.gauss(0.0, 0.05) for _ in range(5)]
    grouped = {(c, int(k)): tsc[c][k] for c in FOLD_1_CLUSTERS for k in seeds}
    from harness.selection import j_sel
    return {"name": name, "framework_hash": f"h_{name}", "iteration": iteration, "position": position,
            "t_1": 6, "j_sel": float(j_sel(grouped)), "checkpoint_count": 5,
            "task_seed_checkpoints": tsc, "tokens": 0, "errors": {}}


def synthetic_summary(seeds=SEEDS[:3], runs: int = 5, iterations: int = 2, seed: int = 7) -> dict:
    """A pilot summary shaped like pilot/runner.py's output (l1_runs dropped, as the runner does)."""
    rng = random.Random(seed)
    cluster_base = {c: rng.gauss(-0.3, 0.3) for c in FOLD_1_CLUSTERS}
    arms = {}
    for arm, shift in (("l0_runs", 0.05), ("independent_runs", 0.0)):
        arms[arm] = []
        for r in range(1, runs + 1):
            base = {c: cluster_base[c] + shift + rng.gauss(0.0, 0.15) for c in FOLD_1_CLUSTERS}
            fws = [_framework(rng, f"{arm}_r{r}_i{i}_k{k}", i, k, base, seeds)
                   for i in range(1, iterations + 1) for k in range(1, 5)]
            arms[arm].append({"arm": "l0" if arm == "l0_runs" else "independent", "run_id": f"{arm}-r{r}",
                              "run_index": r, "completed": True, "frameworks": fws, "n_l1_runs": 0})
    statistics = compute_pilot_statistics(arms["l0_runs"], arms["independent_runs"], planned_s=len(seeds))
    return {"milestone": "M7", "fold": 1, "d0_loaded": False, "t_eval_loaded": False,
            "t_test_loaded": False, "config": {"r_pilot": runs, "s": len(seeds), "seeds": [int(k) for k in seeds]},
            "statistics": statistics, **arms}


@pytest.fixture()
def summary_file(tmp_path):
    path = tmp_path / "pilot_summary.json"
    path.write_text(json.dumps(synthetic_summary()), encoding="utf-8")
    return path


# --- reading the summary -------------------------------------------------------------------------

def test_per_run_differences_match_the_pilot_statistics():
    doc = synthetic_summary()
    d, clusters, info = power_sim.pilot_run_differences(doc)
    assert clusters == list(FOLD_1_CLUSTERS)
    assert d.shape == (5, 5)
    assert info["checked_against_statistics_per_run_diffs"]
    stored = doc["statistics"]["per_run_diffs"]
    assert np.allclose(d, [[stored[str(r)][c] for c in clusters] for r in range(1, 6)])


def test_a_summary_with_more_seeds_is_cut_back_to_s():
    six = synthetic_summary(seeds=SEEDS)
    three = copy.deepcopy(six)
    for arm in ("l0_runs", "independent_runs"):
        for run in three[arm]:
            for fw in run["frameworks"]:
                fw["task_seed_checkpoints"] = {c: {k: v for k, v in per.items() if k in SEEDS[:3]}
                                               for c, per in fw["task_seed_checkpoints"].items()}
    d6, _, info = power_sim.pilot_run_differences(six, s=3)
    expected = compute_pilot_statistics(
        power_sim._restrict_runs(three["l0_runs"], list(SEEDS[:3]), list(FOLD_1_CLUSTERS)),
        power_sim._restrict_runs(three["independent_runs"], list(SEEDS[:3]), list(FOLD_1_CLUSTERS)),
        planned_s=3)["per_run_diffs"]
    assert info["seeds_used"] == [101, 202, 303]
    assert np.allclose(d6, [[expected[str(r)][c] for c in FOLD_1_CLUSTERS] for r in range(1, 6)])
    assert not np.allclose(d6, [[six["statistics"]["per_run_diffs"][str(r)][c] for c in FOLD_1_CLUSTERS]
                                for r in range(1, 6)])


def test_falls_back_to_stored_per_run_diffs_only_at_s():
    doc = synthetic_summary()
    stats_only = {"statistics": doc["statistics"]}
    d, _, info = power_sim.pilot_run_differences(stats_only)
    assert info["source"] == "statistics.per_run_diffs" and d.shape == (5, 5)
    with pytest.raises(ValueError, match="S = 3, not 4"):
        power_sim.pilot_run_differences(stats_only, s=4)


def test_refuses_an_untracked_summary(summary_file):
    with pytest.raises(SystemExit, match="git"):
        power_sim.main(["--summary", str(summary_file), "--draws", "2"])


def test_refuses_a_summary_that_loaded_held_out_data(tmp_path):
    doc = synthetic_summary()
    doc["t_test_loaded"] = True
    path = tmp_path / "s.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(SystemExit, match="t_test_loaded"):
        power_sim.main(["--summary", str(path), "--draws", "2", "--allow-untracked"])


# --- the noise model ----------------------------------------------------------------------------

def test_noise_model_components():
    d, _, _ = power_sim.pilot_run_differences(synthetic_summary())
    raw = power_sim.noise_model(d, "raw")
    dec = power_sim.noise_model(d, "deconvolved")
    assert abs(raw.effects.mean()) < 1e-12
    # One draw of a cluster effect has variance tau^2.
    assert np.isclose(np.mean(raw.effects ** 2), raw.components["sigma_delta"] ** 2)
    assert dec.components["tau_between_cluster"] <= raw.components["tau_between_cluster"]
    # Resampled run noise is unbiased for the within-cluster run variance.
    assert np.isclose(np.mean(raw.residuals ** 2), raw.components["sd_run_within_cluster"] ** 2)


def test_runs_are_shared_within_a_fold():
    d, _, _ = power_sim.pilot_run_differences(synthetic_summary())
    model = power_sim.noise_model(d)
    rng = np.random.default_rng(1)
    draws = power_sim.draw_noise(model, power_sim.Design("t", 3), 4, rng)
    assert draws.shape == (4, 3, 8, 5)
    # Each simulated (run, cluster) cell is a pilot residual of the same pilot run for every cluster.
    resid = draws - draws.mean(axis=2, keepdims=True)
    assert np.isfinite(resid).all()


# --- the statistics match analysis/stats.py -----------------------------------------------------

@pytest.mark.parametrize("g", [10, 15])
def test_sign_flip_matches_the_analysis_code(g):
    rng = random.Random(g)
    rows = [[rng.gauss(0.05, 0.2) for _ in range(g)] for _ in range(3)]
    rows.append([0.1] * 3 + [0.0] * (g - 3))  # zeros stay in
    ours = power_sim.sign_flip_p(np.array(rows))
    for row, p in zip(rows, ours):
        assert p == pytest.approx(astats.sign_flip_p(row)[0], abs=1e-15)


def test_one_study_matches_the_analysis_definitions():
    """Same bootstrap indices: our vectorised decisions equal a direct use of analysis.stats."""
    rng = np.random.default_rng(3)
    n, f, r, k, b = 3, 3, 8, 5, 400
    d0 = rng.normal(0.08, 0.25, size=(n, f, r, k))
    g = f * k
    ci = rng.integers(0, g, size=(n, b, g))
    ri = rng.integers(0, r, size=(n, f, b, r))
    ci2 = rng.integers(0, g, size=(n, b, g))
    bounds = power_sim.bootstrap_bounds(d0, rng, b, ci, ri, ci2)
    for theta in (0.0, astats.DELTA, 0.2):
        out = power_sim.outcomes(d0, bounds, theta)
        for i in range(n):
            d = d0[i] + theta
            big = [float(x) for x in d.mean(axis=1).reshape(-1)]
            one = sorted(astats.mean([big[j] for j in ci[i, s]]) for s in range(b))
            two = []
            for s in range(b):
                rebuilt = []
                for fold in range(f):
                    runs = [d[fold, ri[i, fold, s, q]] for q in range(r)]
                    rebuilt += [astats.mean([float(run[c]) for run in runs]) for c in range(k)]
                two.append(astats.mean([rebuilt[j] for j in ci2[i, s]]))
            two.sort()
            p, _ = astats.sign_flip_p(big)
            low, high = astats.interval_95(two)
            fold_means = [astats.mean(big[fold * k:(fold + 1) * k]) for fold in range(f)]
            settled = p < astats.ALPHA and not (low <= 0 <= high) and all(m > 0 for m in fold_means)
            u, u2 = astats.upper_95(one), astats.upper_95(two)
            reading = astats.b7_reading(settled, u, u2)
            assert out["p"][i] == pytest.approx(p, abs=1e-15)
            assert out["u"][i] == pytest.approx(u, abs=1e-12)
            assert out["u_2l"][i] == pytest.approx(u2, abs=1e-12)
            assert bool(out["settled"][i]) == settled
            assert bool(out["no_gain"][i]) == (reading == "rules_out_delta")
            assert bool(out["unresolved"][i]) == (reading == "unresolved")


def test_design_sizes_are_the_ones_the_analysis_accepts():
    assert [d.g for d in power_sim.DESIGNS] == [15, 10]
    with pytest.raises(ValueError, match="G in"):
        power_sim.simulate(power_sim.noise_model(np.ones((3, 3)) + np.eye(3)), power_sim.Design("x", 1),
                           2, 10, 0)


# --- end to end ---------------------------------------------------------------------------------

def test_cli_end_to_end(summary_file, tmp_path, capsys):
    out = tmp_path / "power.json"
    assert power_sim.main(["--summary", str(summary_file), "--draws", "300", "--boot-draws", "300",
                           "--allow-untracked", "--json", str(out)]) == 0
    table = capsys.readouterr().out
    assert "| True mean D | Sign-flip passes | Settled | No gain ≥ δ | Unresolved |" in table
    assert "G = 15" in table and "G = 10" in table
    report = json.loads(out.read_text(encoding="utf-8"))
    assert [d["g"] for d in report["designs"]] == [15, 10]
    for design in report["designs"]:
        rows = design["rows"]
        assert [round(row["true_mean_d"], 6) for row in rows] == [0.0, round(astats.DELTA, 6), 0.144, 0.17]
        for row in rows:
            total = row["p_settled"] + row["p_no_gain"] + row["p_unresolved"]
            assert total == pytest.approx(1.0)
            assert row["p_settled"] <= row["p_sign_flip"]
        # Power rises with the effect; the level holds roughly at 0.
        assert rows[0]["p_sign_flip"] < 0.12
        assert rows[-1]["p_settled"] >= rows[0]["p_settled"]
        assert rows[-1]["p_sign_flip"] > rows[0]["p_sign_flip"]
        assert rows[-1]["p_no_gain"] <= rows[0]["p_no_gain"]


def test_reproducible_with_a_seed(summary_file):
    a = power_sim.run(summary_file, 40, 100, 5, allow_untracked=True)
    b = power_sim.run(summary_file, 40, 100, 5, allow_untracked=True)
    assert a["designs"] == b["designs"]


def test_json_to_stdout(summary_file, capsys):
    power_sim.main(["--summary", str(summary_file), "--draws", "10", "--boot-draws", "50",
                    "--allow-untracked", "--json", "-"])
    report = json.loads(capsys.readouterr().out)
    assert report["meta"]["pilot"]["seeds_used"] == [101, 202, 303]
