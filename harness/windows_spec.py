"""Read window counts from the M2 spec. Counts and status only, never series values."""

from __future__ import annotations

import json
from pathlib import Path

WINDOW_NAMES = ("D1_train", "D1_eval", "D1_sel", "D1_score", "D0")


def default_windows_path() -> Path:
    return Path(__file__).resolve().parents[1] / "data" / "spec" / "windows.json"


def load_counts(path: Path | None = None) -> dict[str, dict]:
    """Per-task status, frequency, H, m, and scored-origin counts.

    The returned dict has no values, no scale, and no origin timestamps.
    """
    spec_path = path if path is not None else default_windows_path()
    document = json.loads(spec_path.read_text(encoding="utf-8"))
    counts: dict[str, dict] = {}
    for task, body in document["tasks"].items():
        windows = body["windows"]
        counts[task] = {
            "status": body["status"],
            "frequency": body["frequency"],
            "H": body["H"],
            "m": body["m_used"],
            "n_scored": {name: windows[name]["n_scored"] for name in WINDOW_NAMES},
        }
    return counts
