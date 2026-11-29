"""T_train reports. No-feedback keeps the frameworks and drops every score."""

from __future__ import annotations

import hashlib
import re

SCORE_LINE = re.compile(
    r"(J_sel|j_sel|overfit_gap|selection_gap|s_eval|s_sel|s_score|\bscore\b|−log|-log)",
    re.IGNORECASE,
)


def feedback_report(rows: list[dict]) -> str:
    """One block per framework. rows carry the harness numbers for this arm only."""
    lines = ["bank: T_train", "windows_shown: none beyond the training report"]
    for row in rows:
        lines.append(f"framework: {row['name']}")
        lines.append(f"framework_hash: {row['framework_hash']}")
        lines.append(f"J_sel: {row['j_sel']:.8f}")
        lines.append(f"overfit_gap: {row['overfit_gap']:.8f}")
        lines.append(f"selection_gap: {row['selection_gap']:.8f}")
        lines.append(f"checkpoint_count: {row['checkpoint_count']}")
    return "\n".join(lines) + "\n"


def strip_scores(report: str) -> str:
    """The no-feedback report. Framework lines stay. Score lines go."""
    kept = []
    for line in report.splitlines():
        if SCORE_LINE.search(line):
            continue
        kept.append(line)
    return "\n".join(kept) + ("\n" if kept else "")


def agent_visible_report(report: str, *, show_scores: bool) -> str:
    if show_scores:
        return report
    return strip_scores(report)


def contains_score(report: str) -> bool:
    return SCORE_LINE.search(report) is not None


def hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
