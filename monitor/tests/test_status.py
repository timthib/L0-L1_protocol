"""The status page shows progress and refuses task-bank records."""

from __future__ import annotations

import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from harness.registry import Registry

from analysis.synthetic import build_ops
from monitor.status import StatusError, render_status


REPO = Path(__file__).resolve().parents[2]
OPS = Path("/share/timotheethibault-local/l0l1/m5-synthetic/ops")
HIDDEN = Path("/share/timotheethibault-local/l0l1/m5-synthetic/hidden-d0")
SNAPSHOT = Path("/share/timotheethibault-local/l0l1/snapshot/harness_only")
PYTHON = "/share/timotheethibault-nfs/miniconda3/bin/python3"


class StatusPageTests(unittest.TestCase):
    def test_page_shows_progress_budget_failures_and_api_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            build_ops(Path(tmp))
            page = render_status(Path(tmp))
        self.assertIn("l0", page)
        self.assertIn("no_feedback", page)
        self.assertIn("independent", page)
        self.assertIn("running", page)
        self.assertIn("stalled", page)
        self.assertIn("1800000 / 2000000 (90.0%)", page)
        self.assertIn("API errors: 7", page)
        for banned in ("D0", "T_eval", "T_test", "J_sel", "s_d0"):
            self.assertNotIn(banned, page)

    def test_a_task_bank_record_is_refused(self):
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
                {"kind": "checkpoint", "s_d0": 0.5, "failed": False, "selected": True},
            )
            with self.assertRaises(StatusError):
                render_status(Path(tmp))


class AgentUserTests(unittest.TestCase):
    def test_status_runs_as_a_user_that_cannot_read_d0(self):
        if OPS.exists():
            for child in OPS.iterdir():
                child.unlink()
        else:
            OPS.mkdir(parents=True, mode=0o755)
        OPS.chmod(0o755)
        build_ops(OPS)
        OPS.chmod(0o755)
        for path in OPS.iterdir():
            path.chmod(0o644)
        HIDDEN.mkdir(parents=True, exist_ok=True)
        secret = HIDDEN / "sealed.txt"
        secret.write_text("sealed\n", encoding="utf-8")
        HIDDEN.chmod(0o700)
        secret.chmod(0o600)
        self.assertTrue(SNAPSHOT.is_dir())
        self.assertEqual(stat.S_IMODE(SNAPSHOT.stat().st_mode), 0o700)

        denied = subprocess.run(
            ["sudo", "-n", "-u", "l0l1agent", PYTHON, "-c", f"open({str(secret)!r})"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(denied.returncode, 0)
        snapshot_denied = subprocess.run(
            ["sudo", "-n", "-u", "l0l1agent", PYTHON, "-c", f"open({str(SNAPSHOT)!r})"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(snapshot_denied.returncode, 0)

        rendered = subprocess.run(
            [
                "sudo",
                "-n",
                "-u",
                "l0l1agent",
                "env",
                "PYTHONDONTWRITEBYTECODE=1",
                f"PYTHONPATH={REPO}",
                "HOME=/var/lib/l0l1agent",
                PYTHON,
                "-m",
                "monitor.status",
                "--registry",
                str(OPS),
                "--render",
            ],
            cwd=str(REPO),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(rendered.returncode, 0, rendered.stderr)
        self.assertIn("Search status", rendered.stdout)
        self.assertIn("stalled", rendered.stdout)
        self.assertNotIn("D0", rendered.stdout)
        self.assertNotIn("T_eval", rendered.stdout)
        source = (REPO / "monitor" / "status.py").read_text(encoding="utf-8")
        self.assertNotIn("snapshot", source)
        self.assertNotIn("harness_only", source)


if __name__ == "__main__":
    unittest.main()
