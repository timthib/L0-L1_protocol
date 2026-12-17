"""Unit checks for the statistics, before any registry is built."""

from __future__ import annotations

import math
import random
import tempfile
import unittest
from pathlib import Path

from harness.checkpoints import checkpoint_iterations
from harness.registry import Registry
from harness.scoring import FAILURE_S

from analysis.clusters import all_clusters, load_groups
from analysis.diagnostics import (
    code_tokens,
    family_of_source,
    jaccard_distance,
    mean_pairwise_distance,
)
from analysis.registry_io import load_rows
from analysis.stats import (
    ALPHA,
    DELTA,
    Comparison,
    aggregate_seeds,
    b7_reading,
    checkpoint_score,
    compare,
    holm,
    mean,
    sign_flip_p,
)


class ScoreTests(unittest.TestCase):
    def test_failed_checkpoint_is_negative_log_2(self):
        self.assertEqual(checkpoint_score(True, 9.0), FAILURE_S)
        self.assertEqual(checkpoint_score(False, None), FAILURE_S)
        self.assertAlmostEqual(FAILURE_S, -math.log(2.0))

    def test_j0_averages_checkpoints_and_p_keeps_the_last(self):
        seeds = {0: [FAILURE_S, 0.5, 0.25]}
        self.assertAlmostEqual(aggregate_seeds(seeds, "mean"), mean([FAILURE_S, 0.5, 0.25]))
        self.assertEqual(aggregate_seeds(seeds, "last"), 0.25)

    def test_median_over_seeds(self):
        seeds = {0: [0.0], 1: [3.0], 2: [1.0]}
        self.assertEqual(aggregate_seeds(seeds, "mean"), 1.0)

    def test_identity_round_trip_keeps_a_failed_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = Registry(Path(tmp))
            registry.save_model(
                {
                    "run": "f1-l0-r0",
                    "step": 1,
                    "framework": "i1p0",
                    "framework_hash": "abc",
                    "task": "ARXIV",
                    "bank": "T_test",
                    "seed": 0,
                    "checkpoint": 1,
                    "t_c": 1,
                    "model": "selected",
                    "iteration_built": 1,
                    "parent": "abc",
                },
                {
                    "kind": "checkpoint",
                    "arm": "l0",
                    "fold": 1,
                    "run_index": 0,
                    "failed": True,
                    "selected": True,
                    "s_d0": 9.0,
                },
            )
            _identity, payload = load_rows(Path(tmp))[0]
            self.assertTrue(payload["failed"])
            self.assertEqual(checkpoint_score(payload["failed"], payload["s_d0"]), FAILURE_S)


class SignFlipTests(unittest.TestCase):
    def test_all_positive_rejects_with_one_flip_in_32768(self):
        p_value, flips = sign_flip_p([0.375] * 15)
        self.assertEqual(flips, 32768)
        self.assertEqual(p_value, 1 / 32768)
        self.assertLess(p_value, ALPHA)

    def test_a_zero_stays_in_the_flips(self):
        values = [0.25] * 8 + [-0.25] * 6 + [0.0]
        self.assertEqual(len(values), 15)
        p_value, flips = sign_flip_p(values)
        self.assertEqual(flips, 32768)
        self.assertEqual(p_value, 12952 / 32768)
        self.assertGreaterEqual(p_value, ALPHA)

    def test_three_positive_is_one_eighth(self):
        p_value, flips = sign_flip_p([1.0, 1.0, 1.0])
        self.assertEqual(flips, 8)
        self.assertEqual(p_value, 1 / 8)


class HolmTests(unittest.TestCase):
    def test_holm_step_down(self):
        adjusted = holm([0.04, 0.03])
        self.assertAlmostEqual(adjusted[0], 0.06)
        self.assertAlmostEqual(adjusted[1], 0.06)

    def test_a_family_of_one_is_unchanged(self):
        self.assertEqual(holm([0.2]), [0.2])

    def test_readings_follow_d5(self):
        # "claim" needs RQ1 settled; a sign-flip that passes alone is not enough (D-5).
        self.assertEqual(b7_reading(True, 1.0, 1.0), "claim")
        # "rules out delta" needs both upper bounds below delta.
        self.assertEqual(b7_reading(False, DELTA / 2, DELTA / 2), "rules_out_delta")
        self.assertEqual(b7_reading(False, DELTA / 2, DELTA + 0.01), "unresolved")
        self.assertEqual(b7_reading(False, DELTA + 1, DELTA / 2), "unresolved")
        self.assertAlmostEqual(DELTA, math.log(1.05))


class DecisionTests(unittest.TestCase):
    def test_sign_flip_can_pass_while_the_two_level_interval_includes_0(self):
        clusters = [f"c{index}" for index in range(15)]
        fold_members = {1: clusters[:5], 2: clusters[5:10], 3: clusters[10:]}
        by_run = {}
        for fold, members in fold_members.items():
            by_run[fold] = [{cluster: value for cluster in members} for value in (2.0, 2.0, 2.0, -4.0)]
        comparison = Comparison(
            name="l0_vs_independent",
            clusters=clusters,
            d_by_cluster={cluster: 0.5 for cluster in clusters},
            by_run=by_run,
            fold_of={cluster: 1 for cluster in clusters},
        )
        result = compare(comparison)
        self.assertTrue(result["sign_flip_rejects"])
        self.assertTrue(result["two_level_includes_0"])
        self.assertTrue(result["folds_agree_in_sign"])
        self.assertFalse(result["settled"])
        self.assertGreater(result["ci95"][0], 0)
        # D-5: a passing sign-flip that is not settled is not read as a claim.
        self.assertNotEqual(result["reading"], "claim")
        self.assertTrue(result["sign_flip_passes_but_not_settled"])
        self.assertGreaterEqual(result["upper95_two_level"], result["upper95"] - 1e-12)

    def test_folds_that_disagree_in_sign_are_not_a_result(self):
        clusters = [f"c{index}" for index in range(15)]
        by_run = {}
        d_by_cluster = {}
        for fold, members in {1: clusters[:5], 2: clusters[5:10], 3: clusters[10:]}.items():
            sign = {1: 1.0, 2: -1.0, 3: 1.0}[fold]
            by_run[fold] = [{cluster: sign for cluster in members}]
            for cluster in members:
                d_by_cluster[cluster] = sign
        result = compare(
            Comparison("l0_vs_independent", clusters, d_by_cluster, by_run, {})
        )
        self.assertFalse(result["folds_agree_in_sign"])
        self.assertFalse(result["pooled_is_a_result"])
        self.assertFalse(result["settled"])


class DiversityTests(unittest.TestCase):
    def test_comments_and_whitespace_do_not_change_the_distance(self):
        left = "def run(api, budget, seed):\n    return Ridge(alpha=1.0)\n"
        right = "def run(api, budget, seed):\n    return Ridge(alpha=1.0)  # note\n\n"
        self.assertEqual(jaccard_distance(code_tokens(left, ""), code_tokens(right, "")), 0.0)
        other = "def run(api, budget, seed):\n    return Theta()\n"
        self.assertGreater(jaccard_distance(code_tokens(left, ""), code_tokens(other, "")), 0.0)

    def test_families_follow_the_fixed_list(self):
        self.assertEqual(
            family_of_source("from sklearn.linear_model import Ridge\n\ndef run(api, budget, seed):\n    return Ridge(alpha=1.0)\n"),
            "linear and ridge",
        )
        self.assertEqual(family_of_source("def run(api, budget, seed):\n    return SeasonalNaive()\n"), "naive and seasonal naive")
        self.assertEqual(
            family_of_source("def run(api, budget, seed):\n    return MedianEnsemble(Ridge(), Theta())\n"),
            "ensemble",
        )
        self.assertEqual(family_of_source("def run(api, budget, seed):\n    return 1\n"), "other")
        tokens = [code_tokens("def run(api, budget, seed):\n    return Ridge()\n", "a"), code_tokens("def run(api, budget, seed):\n    return Theta()\n", "b")]
        self.assertGreater(mean_pairwise_distance(tokens), 0.0)

    def test_outer_checkpoints_at_five_and_at_three(self):
        self.assertEqual(checkpoint_iterations(5), [1, 2, 3, 4, 5])
        self.assertEqual(checkpoint_iterations(3), [1, 2, 3])

    def test_groups_are_the_assignment_file(self):
        groups = load_groups()
        self.assertEqual(len(all_clusters(groups)), 15)
        self.assertEqual(groups["A"], ["ARXIV", "ENERGINET", "GIOS", "TREASURY", "ZENODO"])
        self.assertEqual(groups["C"], ["FLUNET", "IRCEL", "LYFT", "RIVM", "TOR"])


class BootstrapSmoke(unittest.TestCase):
    def test_constant_interval_is_the_constant(self):
        from analysis.stats import cluster_bootstrap, interval_95, upper_95

        draws = cluster_bootstrap([0.375] * 15, random.Random(0), draws=20)
        self.assertEqual(interval_95(draws), (0.375, 0.375))
        self.assertEqual(upper_95(draws), 0.375)


if __name__ == "__main__":
    unittest.main()


class FallbackAndSensitivityTests(unittest.TestCase):
    def _comparison(self, folds):
        clusters, by_run, d_by_cluster = [], {}, {}
        for fold in folds:
            members = [f"f{fold}c{index}" for index in range(5)]
            clusters.extend(members)
            by_run[fold] = [{cluster: 0.3 for cluster in members} for _ in range(4)]
            d_by_cluster.update({cluster: 0.3 for cluster in members})
        return Comparison("l0_vs_independent", clusters, d_by_cluster, by_run, {})

    def test_ten_clusters_under_the_d7_fallback(self):
        result = compare(self._comparison((1, 2)))
        self.assertEqual(result["n_clusters"], 10)
        self.assertEqual(result["sign_flips"], 1024)
        self.assertEqual(result["sign_flip_p"], 1 / 1024)
        self.assertEqual(result["n_folds"], 2)
        self.assertTrue(result["settled"])
        self.assertEqual(result["reading"], "claim")

    def test_other_cluster_counts_are_refused(self):
        comparison = self._comparison((1,))
        with self.assertRaises(ValueError):
            compare(comparison)

    def test_failure_value_is_substituted_only_inside_the_block(self):
        from analysis.stats import FAILURE_SENSITIVITIES, failure_value

        self.assertEqual(checkpoint_score(True, 1.0), FAILURE_S)
        for value in FAILURE_SENSITIVITIES:
            with failure_value(value):
                self.assertEqual(checkpoint_score(True, 1.0), value)
                self.assertEqual(checkpoint_score(False, 0.25), 0.25)
        self.assertEqual(checkpoint_score(True, 1.0), FAILURE_S)
        self.assertAlmostEqual(FAILURE_SENSITIVITIES[0], -math.log(1.5))
        self.assertAlmostEqual(FAILURE_SENSITIVITIES[1], -math.log(4.0))

