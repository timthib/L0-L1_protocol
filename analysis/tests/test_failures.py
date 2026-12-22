"""F18: failure-rate tables beside J_0, per arm, cluster, fold and window."""

from __future__ import annotations

import dataclasses
import shutil
import unittest

from analysis.clusters import fold_where
from analysis.diagnostics import ScoreIndex
from analysis.failures import checkpoint_failed, failure_summary, failure_tables
from analysis.records import CheckpointRec
from analysis.study import analyse_study, gate_summary, load_study
from analysis.tests.test_synthetic import EFFECT, SYNTHETIC_ROOT, _ensure


def _row(**kw) -> CheckpointRec:
    base = dict(arm="l0", fold=1, run_index=1, framework="f", task="T", bank="T_test", seed=0, checkpoint=1,
                t_c=1, model="m", failed=False, s_d0=0.1, s_d1_score=0.1, e_after=None, selected=True)
    base.update(kw)
    return CheckpointRec(**base)


def test_checkpoint_failed_follows_checkpoint_score():
    assert not checkpoint_failed(_row(), "D0")
    assert checkpoint_failed(_row(failed=True), "D1_score")
    assert checkpoint_failed(_row(s_d0=None), "D0") and not checkpoint_failed(_row(s_d0=None), "D1_score")


class FailureTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        SYNTHETIC_ROOT.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(SYNTHETIC_ROOT).free < 2 * 1024**3:
            raise unittest.SkipTest("private disk has under 2 GiB free")
        _ensure(EFFECT, "effect")
        cls.study = load_study(EFFECT)

    def test_no_failures_in_the_planted_registry(self):
        tables = failure_tables(self.study, ScoreIndex(self.study))
        for arm, cells in tables["j0"]["by_arm"].items():
            self.assertEqual(cells["D0"]["failed"], 0, arm)
            self.assertGreater(cells["D0"]["n"], 0)
        self.assertEqual(set(tables["j0"]["by_arm"]), {"l0", "no_feedback", "independent"})

    def test_failed_checkpoints_are_counted_by_arm_cluster_fold_and_window(self):
        cluster = self.study.groups["C"][0]
        fold = fold_where(self.study.groups, cluster, "T_test")
        study = dataclasses.replace(self.study, checkpoints=[
            dataclasses.replace(r, failed=True) if (r.arm == "l0" and r.task == cluster) else
            (dataclasses.replace(r, s_d0=None) if (r.arm == "independent" and r.task == cluster) else r)
            for r in self.study.checkpoints])
        tables = failure_tables(study, ScoreIndex(study))
        j0 = tables["j0"]
        self.assertEqual(j0["by_arm_cluster"]["l0"][cluster]["D0"]["rate"], 1.0)
        self.assertEqual(j0["by_arm_cluster"]["l0"][cluster]["D1_score"]["rate"], 1.0)
        self.assertEqual(j0["by_arm_cluster"]["independent"][cluster]["D0"]["rate"], 1.0)
        self.assertEqual(j0["by_arm_cluster"]["independent"][cluster]["D1_score"]["rate"], 0.0)
        self.assertEqual(j0["by_arm_cluster"]["no_feedback"][cluster]["D0"]["rate"], 0.0)
        l0 = j0["by_arm"]["l0"]["D0"]
        self.assertAlmostEqual(l0["rate"], round(1 / 15, 4), places=3)
        self.assertGreater(j0["by_arm_fold"]["l0"][str(fold)]["D0"]["failed"], 0)
        report = analyse_study(study)
        self.assertEqual(gate_summary(report)["failure_rate_d0_by_arm"], failure_summary(report["failure_rates"]))
