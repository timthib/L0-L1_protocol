"""Rebuild m7-runs/archive from preserved run dirs and state/."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pilot.archive import archive_completed_runs, archive_m7_runs
from pilot.runner import M7_RUNS_ROOT


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else M7_RUNS_ROOT
    summary_path = root / "pilot_summary.json"
    if summary_path.exists():
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        archive_root = archive_completed_runs(
            root, summary["l0_runs"], summary["independent_runs"]
        )
    else:
        archive_root = archive_m7_runs(root)
    manifest = json.loads((archive_root / "manifest.json").read_text(encoding="utf-8"))
    print(json.dumps({"n_jobs": manifest.get("n_jobs"), "archive": str(archive_root)}))
    return 0 if int(manifest.get("n_jobs") or 0) > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())