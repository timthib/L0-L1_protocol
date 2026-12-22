"""T_train reports. No-feedback keeps the frameworks and drops every score."""

from __future__ import annotations

import hashlib
import re

SCORE_LINE = re.compile(
    r"(J_sel|j_sel|overfit_gap|selection_gap|s_eval|s_sel|s_score|\bscore\b|−log|-log)",
    re.IGNORECASE,
)


# Design choice C2: L0's report (arm l0 only) also shows, per framework, the share of L1 runs
# that ended with a valid model, the top error labels and the stop reasons. Set to False to keep
# the report at J_sel and the two gaps only. No-feedback never gets these lines either way.
REPORT_FAILURES = True
TOP_ERRORS = 3


def feedback_report(rows: list[dict], *, failures: bool = False) -> str:
    """One block per framework. rows carry the harness numbers for this arm only.

    The gaps read n/a when no run of the framework ended with a valid model: the 0.000 they
    would show is no evidence of fit (F11). `failures` adds the C2 lines (arm l0 only).
    """
    lines = ["bank: T_train", "windows_shown: none beyond the training report"]
    for row in rows:
        valid = row.get("valid_runs")
        no_model = valid is not None and int(valid) == 0
        lines.append(f"framework: {row['name']}")
        lines.append(f"framework_hash: {row['framework_hash']}")
        if row.get("t_1") is not None:
            lines.append(f"t_1: {_t1_text(row)}")
        lines.append(f"J_sel: {row['j_sel']:.8f}")
        if no_model:
            lines.append("overfit_gap: n/a (no valid model)")
            lines.append("selection_gap: n/a (no valid model)")
        else:
            lines.append(f"overfit_gap: {row['overfit_gap']:.8f}")
            lines.append(f"selection_gap: {row['selection_gap']:.8f}")
        lines.append(f"checkpoint_count: {row['checkpoint_count']}")
        if failures:
            lines.extend(failure_lines(row))
    return "\n".join(lines) + "\n"


def _t1_text(row: dict) -> str:
    used = int(row["t_1"])
    asked = row.get("t_1_requested")
    if asked is None or str(asked) == str(used):
        return str(used)
    return f"{used} (config.yaml said {asked!s:.40})"


def failure_lines(row: dict) -> list[str]:
    """C2: valid-model share, the most frequent error labels and the stop reasons, counted per
    L1 run. Labels are class names or harness labels; they carry no data values."""
    runs = row.get("runs")
    if runs is None:
        return []
    out = [f"valid_model_runs: {int(row.get('valid_runs') or 0)} of {int(runs)}"]
    errors = row.get("error_counts") or {}
    top = sorted(errors.items(), key=lambda kv: (-int(kv[1]), kv[0]))[:TOP_ERRORS]
    out.append("top_errors: " + ("; ".join(f"{label} in {count} runs" for label, count in top) if top else "none"))
    stops = row.get("stop_counts") or {}
    ordered = sorted(stops.items(), key=lambda kv: (-int(kv[1]), kv[0]))
    out.append("stop_reasons: " + ("; ".join(f"{label} in {count} runs" for label, count in ordered)
                                   if ordered else "none"))
    return out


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
