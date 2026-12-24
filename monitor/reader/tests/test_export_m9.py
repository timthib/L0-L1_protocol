"""export_m9.py on a fake search root written by the real Launcher on the fake backend."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
READER = REPO / "monitor" / "reader"
sys.path.insert(0, str(READER))

import export_m9  # noqa: E402

try:
    sys.path.insert(0, str(REPO))
    from experiment.runner import Launcher, code_info
    from experiment.tests.fakes import FakeBackend
    from experiment.tests.test_search import small_cfg
except Exception as exc:  # noqa: BLE001 - the experiment's own dependencies (pyarrow, ...) are missing
    LAUNCHER_ERROR = f"{type(exc).__name__}: {exc}"
else:
    LAUNCHER_ERROR = None


@unittest.skipIf(LAUNCHER_ERROR is not None, f"experiment code not importable: {LAUNCHER_ERROR}")
class ExportM9Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = Path(tempfile.mkdtemp(prefix="export-m9-"))
        cls.root = cls.tmp / "fake-m9-runs"
        cfg = small_cfg(cls.root, folds=(1, 2), r=1, s=2, outer_i=2, n=2, n_e=2, tasks_per_bank=2)
        summary = Launcher(cfg, FakeBackend(), code_info("t" * 64, "l" * 64, None), sleep=lambda s: None).run()
        assert summary["runs_done"] == 6, summary["runs_not_done"]
        cls.doc = export_m9.export(cls.root)

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def copy_root(self) -> Path:
        dest = Path(tempfile.mkdtemp(prefix="export-m9-copy-")) / "root"
        shutil.copytree(self.root, dest)
        self.addCleanup(shutil.rmtree, dest.parent, True)
        return dest

    def test_runs_and_totals_match_the_disk(self) -> None:
        doc = self.doc
        self.assertEqual(doc["totals"]["runs"], 6)
        self.assertEqual(doc["totals"]["runs_by_state"], {"done": 6})
        self.assertEqual(doc["folds_done"], [1, 2])
        on_disk = len(list(self.root.glob("runs/*/l1/*/*/*.json")))
        self.assertEqual(doc["totals"]["l1_runs"], on_disk)
        self.assertEqual(doc["launch"]["test_plan_hash"], "t" * 64)
        self.assertEqual(doc["launch"]["launch_hash"], "l" * 64)
        self.assertTrue(doc["launch"]["model_id"])
        self.assertEqual(doc["root_name"], "fake-m9-runs")
        self.assertEqual(sorted({(r["fold"], r["arm"]) for r in doc["runs"]}),
                         [(f, a) for f in (1, 2) for a in ("independent", "l0", "no_feedback")])

    def test_election_matches_result_json(self) -> None:
        for run in self.doc["runs"]:
            result = json.loads((self.root / "runs" / run["id"] / "result.json").read_text())
            self.assertEqual(run["elected"], result["elected"])
            elected = [f for f in run["frameworks"] if f["elected"]]
            self.assertEqual([f["name"] for f in elected], [result["elected"]])
            self.assertEqual(sorted(f["name"] for f in run["frameworks"] if f["handed"]),
                             sorted(result["handed_over"]))
            self.assertAlmostEqual(elected[0]["eval"], result["j_sel_eval"][result["elected"]], places=3)
            self.assertTrue(all(f["train"] is not None for f in run["frameworks"]))
            self.assertEqual(run["l1"]["files"], run["l1"]["expected"])

    def test_output_has_no_sealed_or_test_keys_and_no_server_path(self) -> None:
        text = json.dumps(self.doc)
        for needle in ('"D0"', "T_test", "m11", "s_score", "s_sel", "checkpoints", str(self.tmp)):
            self.assertNotIn(needle, text)

    def test_missing_l1_file_is_flagged_and_listed(self) -> None:
        root = self.copy_root()
        victim = sorted(root.glob("runs/*l0*/l1/T_train/*/*.json"))[0]
        victim.unlink()
        doc = export_m9.export(root)
        flag = next(f for f in doc["l1_count_flags"] if f["id"] == victim.parents[3].name)
        self.assertEqual(flag["missing"], 1)
        self.assertIn(str(victim.relative_to(victim.parents[3])), flag["listed"])

    def test_refuses_test_phase_and_d0_paths(self) -> None:
        for make in (lambda r: (r / "m11").mkdir(),
                     lambda r: (r / "runs" / "d0_batch").mkdir(),
                     lambda r: next(r.glob("runs/*/l1")).joinpath("T_test").mkdir()):
            root = self.copy_root()
            make(root)
            with self.assertRaises(export_m9.ExportError):
                export_m9.export(root)

    def test_cli_refuses_out_inside_the_repo_and_writes_outside(self) -> None:
        inside = REPO / "monitor" / "data" / "search.json"
        res = subprocess.run([sys.executable, str(READER / "export_m9.py"), "--root", str(self.root),
                              "--out", str(inside)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 2)
        self.assertFalse(inside.exists())
        out = self.tmp / "out" / "search.json"
        res = subprocess.run([sys.executable, str(READER / "export_m9.py"), "--root", str(self.root),
                              "--out", str(out)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(out.read_text())["totals"]["runs"], 6)


if __name__ == "__main__":
    unittest.main()
