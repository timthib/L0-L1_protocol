"""The production bundle must not carry the sample fixture or sealed keys."""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

MONITOR = Path(__file__).resolve().parents[2]
DIST = MONITOR / "dist"

NEEDLES = (
    "SAMPLE-FIXTURE-8f3c1a9e",
    '"D0":',
    '"D1_sel":',
    '"D1_score":',
    '"series":',
    '"values":',
)


class SealTests(unittest.TestCase):
    def test_production_build_has_no_sample_and_no_sealed_keys(self) -> None:
        subprocess.run(["npm", "run", "build"], cwd=MONITOR, check=True, capture_output=True)
        bundled = []
        for path in DIST.rglob("*"):
            if path.is_file():
                bundled.append(path.read_text(encoding="utf-8", errors="replace"))
        text = "\n".join(bundled)
        for needle in NEEDLES:
            self.assertNotIn(needle, text)
        self.assertFalse((DIST / "data" / "live.json").exists())
        self.assertFalse((DIST / "data" / "results.json").exists())


if __name__ == "__main__":
    unittest.main()
