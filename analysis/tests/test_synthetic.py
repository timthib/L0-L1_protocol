"""The planted effect is recovered. The planted null is not rejected."""

from __future__ import annotations

import math
import shutil
import unittest
from pathlib import Path

from analysis.clusters import all_clusters, clusters_in_role, load_groups
from analysis.diagnostics import rq4_curves
from analysis.records import CheckpointRec, FrameworkRec, Study
from analysis.diagnostics import ScoreIndex
from analysis.study import analyse
from analysis.synthetic import (
    IS_LEVEL,
    L0_CURVE,
    L0_EVAL_D0,
    L0_TEST_D0,
    L0_TRAIN_D0,
    NF_LEVEL,
    NULL_DIFF,
    build_scenario,
)
from analysis.stats import mean


import os
import tempfile

# On the server the planted registries live on the private disk. Elsewhere (a laptop or a cloud
# session) they are built in a temporary directory. L0L1_SYNTHETIC_ROOT overrides both.
_SERVER_ROOT = Path("/share/timotheethibault-local/l0l1/m5-synthetic")
SYNTHETIC_ROOT = Path(os.environ.get("L0L1_SYNTHETIC_ROOT", "")) if os.environ.get("L0L1_SYNTHETIC_ROOT") else (
    _SERVER_ROOT if _SERVER_ROOT.parent.exists() else Path(tempfile.gettempdir()) / "l0l1-m5-synthetic"
)
EFFECT = SYNTHETIC_ROOT / "effect"
NULL = SYNTHETIC_ROOT / "null"


def _ensure(root: Path, scenario: str) -> None:
    marker = root / ".complete"
    if marker.exists():
        return
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True, mode=0o700)
    build_scenario(root, scenario)
    root.chmod(0o700)
    marker.write_text("ok\n", encoding="utf-8")
    marker.chmod(0o600)


class PlantedRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        SYNTHETIC_ROOT.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(SYNTHETIC_ROOT).free
        if free < 2 * 1024**3:
            raise unittest.SkipTest("private disk has under 2 GiB free")
        _ensure(EFFECT, "effect")
        _ensure(NULL, "null")
        cls.effect = analyse(EFFECT)
        cls.null = analyse(NULL)

    def test_planted_effect_rejects_and_the_interval_stays_positive(self):
        primary = self.effect["primary"]
        self.assertEqual(primary["n_clusters"], 15)
        self.assertEqual(primary["sign_flips"], 32768)
        self.assertEqual(primary["sign_flip_p"], 1 / 32768)
        self.assertTrue(primary["sign_flip_rejects"])
        self.assertGreater(primary["ci95"][0], 0)
        self.assertGreater(primary["two_level_ci95"][0], 0)
        self.assertFalse(primary["two_level_includes_0"])
        self.assertTrue(primary["folds_agree_in_sign"])
        self.assertTrue(primary["pooled_is_a_result"])
        self.assertTrue(self.effect["rq1_settled"])
        self.assertAlmostEqual(primary["mean"], 0.5 - IS_LEVEL)
        self.assertEqual(primary["n_clusters_above_0"], 15)
        self.assertFalse(primary["in_holm_family"])
        self.assertIsNone(primary["holm_p"])
        self.assertEqual(primary["reading"], "claim")

    def test_planted_null_on_the_secondary_comparison_does_not_reject(self):
        secondary = self.effect["secondary"]
        self.assertEqual(secondary["n_clusters"], 15)
        self.assertEqual(secondary["zeros_kept"], 15)
        self.assertEqual(secondary["sign_flips"], 32768)
        self.assertEqual(secondary["sign_flip_p"], 1.0)
        self.assertEqual(secondary["holm_p"], secondary["sign_flip_p"])
        self.assertFalse(secondary["sign_flip_rejects"])
        self.assertTrue(secondary["in_holm_family"])
        self.assertEqual(self.effect["holm_family"], ["l0_vs_no_feedback"])
        self.assertNotIn("l0_vs_independent", self.effect["holm_family"])
        self.assertEqual(secondary["reading"], "rules_out_delta")
        self.assertLess(secondary["upper95"], self.effect["constants"]["delta"])

    def test_null_scenario_does_not_reject(self):
        primary = self.null["primary"]
        self.assertEqual(primary["n_clusters"], 15)
        self.assertEqual(primary["zeros_kept"], 1)
        self.assertEqual(primary["D"]["ZENODO"], 0.0)
        self.assertEqual(primary["n_clusters_above_0"], 8)
        self.assertEqual(primary["sign_flip_p"], 12952 / 32768)
        self.assertGreaterEqual(primary["sign_flip_p"], 0.05)
        self.assertFalse(primary["sign_flip_rejects"])
        self.assertTrue(primary["two_level_includes_0"])
        self.assertFalse(primary["folds_agree_in_sign"])
        self.assertFalse(primary["pooled_is_a_result"])
        self.assertFalse(self.null["rq1_settled"])
        self.assertAlmostEqual(primary["mean"], sum(NULL_DIFF.values()) / 15)

    def test_j0_is_the_checkpoint_mean_and_p_is_the_last(self):
        self.assertTrue(all(math.isclose(value, 0.5) for value in self.effect["j0"]["l0"].values()))
        self.assertTrue(all(math.isclose(value, 0.75) for value in self.effect["p"]["l0"].values()))
        self.assertTrue(all(math.isclose(value, IS_LEVEL) for value in self.effect["j0"]["independent"].values()))
        self.assertTrue(all(math.isclose(value, NF_LEVEL) for value in self.effect["j0"]["no_feedback"].values()))
        self.assertAlmostEqual(mean(L0_TEST_D0), 0.5)
        self.assertEqual(L0_TEST_D0[-1], 0.75)

    def test_rq4_has_five_points_and_no_test(self):
        curve = self.effect["rq4"]
        self.assertFalse(curve["tests_per_point"])
        self.assertEqual(curve["runs_with_fewer_than_5_outer_iterations"], {"l0": 0, "no_feedback": 0})
        self.assertEqual(curve["arms"]["l0"]["j0"], [0.125, 0.25, 0.375, 0.4375, 0.5])
        self.assertEqual(curve["arms"]["no_feedback"]["j0"], [NF_LEVEL] * 5)
        self.assertNotIn("sign_flip_p", curve)
        self.assertEqual(sorted(L0_CURVE), [1, 2, 3, 4])

    def test_diagnostics_match_the_planted_constants(self):
        rq2 = self.effect["rq2"]
        self.assertAlmostEqual(rq2["l0"]["pi_mean"], 0.5)
        self.assertAlmostEqual(rq2["l0"]["optimism_mean"], -0.25)
        self.assertFalse(rq2["tested"])
        self.assertAlmostEqual(rq2["g_independent_minus_l0_mean"], 0.46875)
        rq3 = self.effect["rq3"]["arms"]["l0"]
        self.assertAlmostEqual(rq3["overfit_train_mean"], L0_TRAIN_D0[0] - 0.5)
        self.assertAlmostEqual(rq3["overfit_eval_mean"], L0_EVAL_D0[0] - 0.5)
        self.assertEqual(rq3["feedback_gap"], [-0.03125 * t for t in (1, 2, 3, 4, 5)])
        self.assertFalse(self.effect["rq3"]["tested"])
        self.assertAlmostEqual(self.effect["b7"]["naive_gap_mean"], 0.71875 - 0.8125)
        self.assertAlmostEqual(self.effect["b7"]["period"]["l0"]["mean"], 0.125)
        self.assertEqual(self.effect["log_gap"]["l0"]["tasks_left_out"], 0)
        self.assertAlmostEqual(self.effect["log_gap"]["l0"]["mean"], 2.0)
        self.assertAlmostEqual(self.effect["diversity"]["arms"]["l0"]["families_mean"], 5.0)
        self.assertGreater(self.effect["diversity"]["arms"]["l0"]["distance_mean"], 0.0)
        self.assertIn("distance_by_iteration", self.effect["diversity"]["arms"]["l0"])
        self.assertFalse(self.effect["diversity"]["tested"])

    def test_a5_outputs_on_the_planted_effect(self):
        # D-5 readings with both upper bounds; the smallest gain ruled out is reported.
        b7 = self.effect["b7"]
        self.assertEqual(b7["l0_vs_independent"]["reading"], "claim")
        self.assertTrue(b7["l0_vs_independent"]["settled"])
        self.assertEqual(b7["l0_vs_no_feedback"]["reading"], "rules_out_delta")
        self.assertLess(b7["l0_vs_no_feedback"]["upper95_two_level"], self.effect["constants"]["delta"])
        # B.7 (2): per-cluster intervals, and naive minus sealed for both comparisons.
        for arm in ("l0", "no_feedback", "independent"):
            self.assertEqual(len(b7["by_arm"][arm]["eval_minus_sealed"]["ci95"]), 2)
        for name in ("l0_vs_independent", "l0_vs_no_feedback"):
            self.assertIsNotNone(b7["arm_gap"][name]["naive_minus_sealed"])
        # RQ4 contrast: L0 rises from 0.125 to 0.5, no-feedback is flat.
        self.assertAlmostEqual(self.effect["rq4_contrast"]["mean"], 0.375)
        self.assertFalse(self.effect["rq4_contrast"]["tested"])
        # Intervals for pi and for G(IS) - G(L0).
        self.assertEqual(len(self.effect["rq2"]["l0"]["pi_cluster"]["ci95"]), 2)
        self.assertEqual(len(self.effect["rq2"]["g_independent_minus_l0_cluster"]["ci95"]), 2)
        # Hand-over, described per arm; feedback gap read as L0 minus no-feedback.
        self.assertIn("origin_iteration_mean", self.effect["handover"]["arms"]["l0"])
        self.assertEqual(len(self.effect["rq3"]["feedback_gap_l0_minus_no_feedback"]), 5)
        # Failure sensitivities at -log 1.5 and -log 4.
        self.assertEqual(len(self.effect["failure_sensitivity"]), 2)
        self.assertFalse(self.effect["constants"]["d7_fold3_dropped"])

    def test_fold3_fallback_runs_on_ten_clusters(self):
        from analysis.study import analyse_study, load_study

        study = load_study(EFFECT)
        study.frameworks = [item for item in study.frameworks if item.fold != 3]
        study.checkpoints = [item for item in study.checkpoints if item.fold != 3]
        report = analyse_study(study)
        self.assertTrue(report["constants"]["d7_fold3_dropped"])
        self.assertEqual(report["primary"]["n_clusters"], 10)
        self.assertEqual(report["primary"]["sign_flips"], 1024)
        self.assertEqual(report["primary"]["reading"], "claim")
        self.assertEqual(len(report["j0"]["l0"]), 10)

    def test_null_diff_covers_every_cluster(self):
        self.assertEqual(set(NULL_DIFF), set(all_clusters(load_groups())))


class ShortRunTests(unittest.TestCase):
    def test_a_run_with_three_outer_iterations_contributes_three_points(self):
        groups = load_groups()
        test_tasks = clusters_in_role(groups, 1, "T_test")
        frameworks = []
        checkpoints = []
        for arm in ("l0", "no_feedback"):
            for iteration in (1, 2, 3):
                frameworks.append(
                    FrameworkRec(
                        arm=arm,
                        fold=1,
                        run_index=0,
                        name=f"i{iteration}p0",
                        outer_iteration=iteration,
                        position=0,
                        cost=1.0,
                        source="def run(api, budget, seed):\n    return Ridge()\n",
                        prompts="",
                        train_rows=[
                            {"task": task, "seed": 0, "checkpoints": [float(iteration)]}
                            for task in clusters_in_role(groups, 1, "T_train")
                        ],
                        eval_rows=[
                            {"task": task, "seed": 0, "checkpoints": [float(iteration)]}
                            for task in clusters_in_role(groups, 1, "T_eval")
                        ],
                        n_e=1,
                        outer_completed=3,
                    )
                )
                for task in test_tasks:
                    checkpoints.append(
                        CheckpointRec(
                            arm=arm,
                            fold=1,
                            run_index=0,
                            framework=f"i{iteration}p0",
                            task=task,
                            bank="T_test",
                            seed=0,
                            checkpoint=1,
                            t_c=1,
                            model="selected",
                            failed=False,
                            s_d0=float(iteration) / 10,
                            s_d1_score=float(iteration) / 10,
                            e_after=1.0,
                            selected=True,
                        )
                    )
        study = Study(groups=groups, frameworks=frameworks, checkpoints=checkpoints)
        curve = rq4_curves(study, ScoreIndex(study))
        self.assertEqual(curve["arms"]["l0"]["j0"], [0.1, 0.2, 0.3])
        self.assertEqual(curve["runs_with_fewer_than_5_outer_iterations"]["l0"], 1)
        self.assertFalse(curve["tests_per_point"])


if __name__ == "__main__":
    unittest.main()
