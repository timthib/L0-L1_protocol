"""Checks on the built snapshot. They compare timestamps, flags, and hashes."""

import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

import pyarrow.parquet as pq

from data.build_snapshot import ROOT, WORKTREE, main
from data.lib.windows import DISRUPTION_END, DISRUPTION_START, TASKS

UTC = timezone.utc


def _stamp(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


class SnapshotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest_sha = main()
        cls.windows = json.loads((WORKTREE / "data" / "spec" / "windows.json").read_text(encoding="utf-8"))

    def test_second_build_matches(self):
        again = main()
        self.assertEqual(again, self.manifest_sha)

    def test_views_gaps_d0_and_disruption(self):
        for task, spec in TASKS.items():
            entry = self.windows["tasks"][task]
            if entry.get("status") == "blocked" or "windows" not in entry:
                continue
            visible = pq.read_table(ROOT / "snapshot" / "agent_visible" / f"{task}.parquet")
            harness = pq.read_table(ROOT / "snapshot" / "harness_only" / f"{task}.parquet")
            vis_ts = visible.column("timestamp").to_pylist()
            harness_ts = harness.column("timestamp").to_pylist()
            eval_end = _stamp(entry["windows"]["D1_eval"]["end"])
            self.assertTrue(vis_ts)
            self.assertEqual(max(vis_ts), eval_end)
            self.assertGreater(max(harness_ts), eval_end)
            position = {stamp: i for i, stamp in enumerate(harness_ts)}
            for name in ("D1_train", "D1_eval", "D1_sel", "D1_score", "D0"):
                window = entry["windows"][name]
                end = _stamp(window["end"])
                for origin in window["origins"]:
                    start = position[_stamp(origin["timestamp"])]
                    self.assertLessEqual(harness_ts[start + spec.H - 1], end)
            gaps = harness.column("is_structural_gap").to_pylist()
            values = harness.column("value").to_pylist()
            self.assertEqual(sum(1 for flag, value in zip(gaps, values) if flag and value is not None), 0)
            self.assertEqual(entry["windows"]["D0"]["n_origins"], 12)
            previous = None
            for name in ("D1_eval", "D1_sel", "D1_score", "D0"):
                window = entry["windows"][name]
                end = window["end"]
                for origin in window["origins"]:
                    self.assertLessEqual(origin["timestamp"], end)
                if previous and window["origins"]:
                    self.assertGreater(window["origins"][0]["timestamp"], previous)
                previous = end if name != "D0" else previous
            if task == "FLUNET":
                flags = harness.column("in_disruption_period").to_pylist()
                stamps = harness.column("timestamp").to_pylist()
                for stamp, flag in zip(stamps, flags):
                    inside = DISRUPTION_START <= stamp <= DISRUPTION_END
                    self.assertEqual(flag, inside)
                for origin in entry["windows"]["D1_eval"]["origins"] + entry["windows"]["D1_sel"]["origins"]:
                    if origin["reason"].startswith("forecast window intersects"):
                        self.assertFalse(origin["scored"])


if __name__ == "__main__":
    unittest.main()
