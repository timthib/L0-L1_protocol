"""Fail-closed checks for the live export. Fixtures only. No snapshot."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import export
import publish


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def train_identity(framework: str, bank: str | None, digest: str) -> dict:
    identity = {
        "run": "r1",
        "step": 1,
        "framework": framework,
        "framework_hash": "fw-" + digest,
        "task": "ARXIV",
        "seed": 1,
        "checkpoint": 1,
        "t_c": 1,
        "model": "submitted",
        "iteration_built": 1,
        "parent": "",
        "content_hash": digest,
        "bit_identical": True,
    }
    if bank is not None:
        identity["bank"] = bank
    return identity


class ExportTests(unittest.TestCase):
    def test_keeps_train_identity_and_drops_the_rest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "monitor-root"
            repo = Path(tmp) / "repo"
            repo.mkdir()
            arm = root / "l0"
            (arm / "frameworks" / "alpha").mkdir(parents=True)
            (arm / "frameworks" / "alpha" / "framework.py").write_text(
                "def run(api, budget, seed):\n    return api.run_l1(budget, seed)\n",
                encoding="utf-8",
            )
            (arm / "frameworks" / "alpha" / "prompts.md").write_text("prompts\n", encoding="utf-8")
            (arm / "frameworks" / "alpha" / "config.yaml").write_text("n: 2\n", encoding="utf-8")
            (arm / "l0_completions").mkdir()
            (arm / "l0_completions" / "call-1.txt").write_text("CALL_OK\n", encoding="utf-8")
            (arm / "l0_completions" / "call-notes.txt").write_text("BAD_CALL\n", encoding="utf-8")
            (arm / "notes.txt").write_text("NOTE_SENTINEL\n", encoding="utf-8")
            (arm / "series.json").write_text(
                json.dumps({"series": [111.222, 333.444], "marker": "SERIES_FILE_SENTINEL"}),
                encoding="utf-8",
            )
            (arm / "agent_report.txt").write_text("agent report\n", encoding="utf-8")
            (arm / "final_report.txt").write_text("final report\n", encoding="utf-8")
            write_json(
                arm / "caps.json",
                {"tokens": 1000, "gpu_seconds": 7200, "cpu_core_seconds": 120, "note": "ignore"},
            )
            write_json(
                arm / "summary.json",
                {
                    "arm": "l0",
                    "run_id": "run-1",
                    "task": "ARXIV",
                    "llm_calls": 4,
                    "spend": {"tokens": 50, "gpu_seconds": 3600, "cpu_core_seconds": 60},
                    "submits": ["pass", "fail"],
                    "elected": "alpha",
                    "frameworks": [
                        {"name": "alpha", "framework_hash": "hash-alpha", "source": "llm"}
                    ],
                    "readback": {"D0": "SUMMARY_D0"},
                },
            )
            write_json(
                arm / "harness_scores.json",
                [
                    {"name": "alpha", "j_sel": 1.111, "overfit_gap": 0.4, "selection_gap": 0.5},
                    {
                        "name": "eval-only-framework",
                        "bank": "T_eval",
                        "j_sel": 8.888,
                        "overfit_gap": 0.6,
                        "selection_gap": 0.7,
                    },
                    {
                        "name": "alpha",
                        "bank": "T_train",
                        "j_sel": 0.333,
                        "overfit_gap": 0.010101,
                        "selection_gap": 0.020202,
                    },
                    {"name": "test-only-framework", "bank": "T_test", "j_sel": 7.777},
                ],
            )
            write_json(
                arm / "registry" / "train.json",
                {
                    "identity": train_identity("alpha", "T_train", "trainhash"),
                    "payload": {
                        "code": "def fit(history):\n    return history\n",
                        "kind": "fit_predict",
                        "series": [1.25, 2.5, 3.75],
                        "D0": "D0_SENTINEL",
                        "D1_sel": "SEL_SENTINEL",
                        "D1_score": "SCORE_SENTINEL",
                        "meta": {"D0": "NESTED_D0", "y": [4, 5], "label": "keep-label"},
                        "grid": [[9, 8], [7, 6]],
                    },
                },
            )
            write_json(
                arm / "registry" / "eval.json",
                {
                    "identity": train_identity("eval-only-framework", "T_eval", "evalhash"),
                    "payload": {"score": 9.87654321, "D0": "D0_EVAL"},
                },
            )
            write_json(
                arm / "registry" / "missing.json",
                {
                    "identity": train_identity("missing-bank-framework", None, "missinghash"),
                    "payload": {"score": 4.2},
                },
            )
            write_json(
                arm / "registry" / "testbank.json",
                {
                    "identity": train_identity("test-only-framework", "T_test", "testhash"),
                    "payload": {"score": 6.6},
                },
            )
            (arm / "gateway").mkdir()
            (arm / "gateway" / "usage.jsonl").write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "status": 200,
                                "total_tokens": 12,
                                "authorization": "GATEWAY_FIELD_DROPPED",
                            }
                        ),
                        json.dumps({"status": 502, "error": "GATEWAY_FIELD_DROPPED", "total_tokens": 3}),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            out = Path(tmp) / "outside" / "live.json"
            code = export.run(
                ["--root", str(root), "--out", str(out), "--repo", str(repo)]
            )
            self.assertEqual(code, 0)
            text = out.read_text(encoding="utf-8")
            self.assertIn("trainhash", text)
            self.assertIn("alpha", text)
            self.assertIn("def fit(history):", text)
            self.assertIn("keep-label", text)
            self.assertIn("CALL_OK", text)
            self.assertIn("hash-alpha", text)
            self.assertIn("0.333", text)
            self.assertIn("0.010101", text)
            self.assertNotIn("9.87654321", text)
            self.assertNotIn("evalhash", text)
            self.assertNotIn("eval-only-framework", text)
            self.assertNotIn("missing-bank-framework", text)
            self.assertNotIn("missinghash", text)
            self.assertNotIn("testhash", text)
            self.assertNotIn("test-only-framework", text)
            self.assertNotIn("D0_SENTINEL", text)
            self.assertNotIn("NESTED_D0", text)
            self.assertNotIn("SEL_SENTINEL", text)
            self.assertNotIn("SCORE_SENTINEL", text)
            self.assertNotIn("D0_EVAL", text)
            self.assertNotIn("SUMMARY_D0", text)
            self.assertNotIn('"D0"', text)
            self.assertNotIn("1.25", text)
            self.assertNotIn("SERIES_FILE_SENTINEL", text)
            self.assertNotIn("111.222", text)
            self.assertNotIn("NOTE_SENTINEL", text)
            self.assertNotIn("BAD_CALL", text)
            self.assertNotIn("GATEWAY_FIELD_DROPPED", text)
            self.assertNotIn("1.111", text)
            self.assertNotIn("8.888", text)
            self.assertNotIn("7.777", text)
            self.assertNotIn("ignore", text)
            self.assertNotIn('"series"', text)
            feed = json.loads(text)
            self.assertEqual(feed["feed"], "live")
            self.assertEqual(len(feed["runs"]), 1)
            run = feed["runs"][0]
            self.assertIsNone(run["fold"])
            self.assertEqual(run["arm"], "l0")
            self.assertIsNone(run["run"])
            self.assertEqual(run["state"], "finished")
            self.assertEqual(run["spend"]["gpu_hours"], 1.0)
            self.assertEqual(run["spend"]["cpu_minutes"], 1.0)
            self.assertEqual(run["spend"]["gpu_seconds"], 3600)
            self.assertEqual(run["caps"]["tokens"], 1000)
            self.assertEqual(run["gateway_tokens"], 15)
            self.assertEqual(run["checks"]["valid_output"], "not recorded")
            self.assertEqual(run["checks"]["rerun_5pct"], "not recorded")
            self.assertEqual(run["checks"]["leakage"], "not recorded")
            self.assertEqual(run["checks"]["bit_identical"], "not recorded")
            self.assertEqual(run["drilldown"]["registry"][0]["identity"]["bit_identical"], True)
            self.assertEqual(feed["errors"]["failed_submits"][0]["index"], 1)
            self.assertEqual(feed["errors"]["gateway_api_errors"][0]["status"], 502)
            self.assertEqual(feed["errors"]["runs_without_summary"], [])
            self.assertFalse((repo / "monitor" / "data" / "results.json").exists())

    def test_failed_sidecar_and_checks_are_explicit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            run = root / "2" / "l0" / "r1"
            run.mkdir(parents=True)
            (run / "failed.json").write_text("{}\n", encoding="utf-8")
            write_json(
                run / "summary.json",
                {"submits": ["pass"], "spend": {"tokens": 1, "gpu_seconds": 0, "cpu_core_seconds": 0}},
            )
            write_json(
                run / "harness_checks.json",
                {
                    "valid_output": "pass",
                    "rerun_5pct": "fail",
                    "leakage": "pass",
                    "bit_identical": "pass",
                    "D0": "CHECK_D0",
                },
            )
            out = Path(tmp) / "out.json"
            code = export.run(["--root", str(root), "--out", str(out), "--repo", str(Path(tmp) / "repo")])
            self.assertEqual(code, 0)
            feed = json.loads(out.read_text(encoding="utf-8"))
            run_feed = feed["runs"][0]
            self.assertEqual(run_feed["state"], "failed")
            self.assertEqual(run_feed["checks"]["valid_output"], "pass")
            self.assertEqual(run_feed["checks"]["rerun_5pct"], "fail")
            self.assertEqual(run_feed["checks"]["leakage"], "pass")
            self.assertEqual(run_feed["checks"]["bit_identical"], "pass")
            self.assertNotIn("CHECK_D0", out.read_text(encoding="utf-8"))
            self.assertEqual(run_feed["spend"]["gpu_seconds"], 0)

    def test_in_progress_and_nested_run_are_not_invented(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            busy = root / "1" / "no_feedback" / "r3"
            busy.mkdir(parents=True)
            (busy / "agent_report.txt").write_text("partial\n", encoding="utf-8")
            empty = root / "1" / "independent" / "r9"
            empty.mkdir(parents=True)
            out = Path(tmp) / "out" / "live.json"
            code = export.run(["--root", str(root), "--out", str(out), "--repo", str(Path(tmp) / "repo")])
            self.assertEqual(code, 0)
            feed = json.loads(out.read_text(encoding="utf-8"))
            by_arm = {run["arm"]: run for run in feed["runs"]}
            self.assertEqual(set(by_arm), {"no_feedback", "independent"})
            self.assertEqual(by_arm["no_feedback"]["state"], "in_progress")
            self.assertEqual(by_arm["no_feedback"]["fold"], "1")
            self.assertEqual(by_arm["no_feedback"]["run"], "r3")
            self.assertIsNone(by_arm["no_feedback"]["spend"])
            self.assertEqual(by_arm["independent"]["state"], "not_started")
            self.assertEqual(len(feed["errors"]["runs_without_summary"]), 1)
            self.assertNotIn("2", {run["fold"] for run in feed["runs"]})

    def test_readable_raw_exits_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            raw = repo / "data" / "raw"
            raw.mkdir(parents=True)
            (raw / "series.json").write_text('{"values": [42.42], "marker": "RAW_SENTINEL"}\n', encoding="utf-8")
            root = Path(tmp) / "root"
            root.mkdir()
            out = Path(tmp) / "out" / "live.json"
            code = export.run(["--root", str(root), "--out", str(out), "--repo", str(repo)])
            self.assertEqual(code, 3)
            self.assertFalse(out.exists())

    def test_snapshot_fixture_exits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            snapshot = Path(tmp) / "snapshot"
            snapshot.mkdir()
            (snapshot / "blob").write_text("SNAPSHOT_SENTINEL\n", encoding="utf-8")
            root = Path(tmp) / "root"
            root.mkdir()
            out = Path(tmp) / "out.json"
            code = export.run(
                [
                    "--root",
                    str(root),
                    "--out",
                    str(out),
                    "--repo",
                    str(repo),
                    "--snapshot",
                    str(snapshot),
                ]
            )
            self.assertEqual(code, 3)
            self.assertFalse(out.exists())

    def test_export_refuses_a_path_inside_the_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            out = repo / "monitor" / "data" / "live.json"
            root = Path(tmp) / "root"
            root.mkdir()
            repo.mkdir()
            code = export.run(["--root", str(root), "--out", str(out), "--repo", str(repo)])
            self.assertEqual(code, 4)
            self.assertFalse(out.exists())

    def test_publish_refuses_when_either_feed_is_staged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
            data = repo / "monitor" / "data"
            data.mkdir(parents=True)
            live = data / "live.json"
            live.write_text("{}\n", encoding="utf-8")
            results = data / "results.json"
            results.write_text("{}\n", encoding="utf-8")
            subprocess.run(["git", "add", "monitor/data/results.json"], cwd=repo, check=True)
            root = Path(tmp) / "root"
            root.mkdir()
            code = publish.publish(["--root", str(root), "--repo", str(repo)])
            self.assertEqual(code, 6)
            self.assertEqual(live.read_text(encoding="utf-8"), "{}\n")
            self.assertFalse((repo / "monitor" / "data" / "results.json").read_text().startswith('{"feed"'))

    def test_publish_writes_live_only_when_the_index_is_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
            root = repo / "runs"
            (root / "l0").mkdir(parents=True)
            out_live = repo / "monitor" / "data" / "live.json"
            code = publish.publish(["--root", str(root), "--repo", str(repo)])
            self.assertEqual(code, 0)
            self.assertTrue(out_live.is_file())
            self.assertIn('"feed": "live"', out_live.read_text(encoding="utf-8"))
            self.assertFalse((repo / "monitor" / "data" / "results.json").exists())


if __name__ == "__main__":
    unittest.main()
