"""Render `m8/test_plan.template.md` into `m8/test_plan.md` from the final pilot summary.

Refuses unless:
- the summary's seed gate passes and the run gate passes at the chosen R (re-evaluated, not
  read from the summary, which evaluates at R = 8);
- `--s` equals the summary's measured S (Tim's confirmation is typed, not inferred);
- `--confirmed-by` is given;
- no `> OPEN` line is left in the template;
- every slot is filled (the environment lock file must exist).

`--draft` writes `m8/test_plan.DRAFT.md` with whatever is known, open questions and empty slots
kept, and a banner. A draft cannot be hashed.

Reads only `pilot_summary.json`; never D0, T_eval, or T_test.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from analysis.stats import BOOTSTRAP_DRAWS, BOOTSTRAP_SEED, HOLM_FAMILY
from m8.feasibility import (
    CST,
    DEFAULT_END,
    PER_L1_WALL_S,
    R_TARGET,
    check_summary_s,
    decide,
    gates_at,
    largest_r_that_fits,
    search_l1_runs,
    summary_s,
    summary_seeds,
)
from m8.hashing import RECORDED, REFERENCES, REPO, file_sha256, git_head, git_tag_exists, ref_sha256

TEMPLATE = REPO / "m8" / "test_plan.template.md"
OUT = REPO / "m8" / "test_plan.md"
DRAFT_OUT = REPO / "m8" / "test_plan.DRAFT.md"
SLOT_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
OPEN_RE = re.compile(r"^> OPEN ", re.MULTILINE)
PLAN_VERSION = "1"

B_RUN_TOKENS_PER_L1 = 62000  # per-L1 token cap
L0_TOKENS = 100000


class RenderError(RuntimeError):
    pass


def _fmt(x: float, nd: int = 4) -> str:
    return f"{x:.{nd}f}"


def build_values(
    summary: dict,
    *,
    s_confirmed: int | None,
    confirmed_by: str | None,
    confirmed_at: str | None,
    search_start: datetime,
    r: int | None = None,
    per_l1_wall_s: float = PER_L1_WALL_S,
    manifest_sha256: str | None = None,
    env_lock: Path | None = None,
    repo: Path = REPO,
    draft: bool = False,
) -> dict[str, str]:
    s = summary_s(summary)
    check_summary_s(summary, s)
    if not draft:
        if s_confirmed is None or s_confirmed != s:
            raise RenderError(f"--s must be given and equal the measured S={s}")
        if not confirmed_by:
            raise RenderError("--confirmed-by is required: Tim confirms the final S")
    stats = summary["statistics"]
    decision = decide(summary, start=search_start, per_l1_wall_s=per_l1_wall_s)
    if r is None:
        r = decision.r
    if r is None:
        if not draft:
            raise RenderError(f"no valid R: {decision.reason}")
        r_slot = None
    else:
        r_slot = int(r)
    vals: dict[str, str] = {
        "PLAN_VERSION": PLAN_VERSION,
        "S": str(s),
        "SEEDS": ", ".join(str(x) for x in summary_seeds(summary)),
        "SIGMA_DELTA": _fmt(stats["sigma_delta"]),
        "MDE": _fmt(stats["mde"]),
        "MDE_HALF": _fmt(0.5 * float(stats["mde"])),
        "SD_SEED": _fmt(stats["sd_seed"]),
        "SD_RUN": _fmt(stats["sd_run"]),
        "SEARCH_START": search_start.isoformat(),
        "PER_L1_WALL_S": f"{per_l1_wall_s:.3f}",
        "R_WALL_FIT": str(largest_r_that_fits(s, start=search_start, end=DEFAULT_END,
                                              per_l1_wall_s=per_l1_wall_s)),
        "L1_PER_RUN": str(220 * s),
        "B_RUN_TOKENS_AT_S": str(220 * s * B_RUN_TOKENS_PER_L1 + L0_TOKENS),
        "BOOTSTRAP_DRAWS": str(BOOTSTRAP_DRAWS),
        "BOOTSTRAP_SEED": str(BOOTSTRAP_SEED),
        "HOLM_FAMILY": ", ".join(HOLM_FAMILY),
        "METHODOLOGY_COMMIT": git_head(repo) or "unknown",
        "METHODOLOGY_TAG_STATUS": "exists" if git_tag_exists("methodology-v1", repo) else "missing",
    }
    signal = stats.get("signal") or {}
    vals["SIGNAL_READING"] = str(signal.get("reading", "unknown"))
    ratio = signal.get("ratio_jsel_rms")
    vals["SIGNAL_RATIO"] = "n/a" if ratio is None else _fmt(float(ratio), 3)

    if r_slot is not None:
        g = gates_at(stats, s, r_slot)
        if not draft and not (g.seed_gate_pass and g.run_gate_pass):
            raise RenderError(f"gates do not pass at S={s}, R={r_slot}: "
                              f"seed={g.seed_gate_pass} run={g.run_gate_pass}")
        if not draft and r_slot < decision.gates.r_min_for_run_gate:  # type: ignore[union-attr]
            raise RenderError("R below the smallest R that passes the run gate")
        if not draft and r_slot > R_TARGET:
            raise RenderError(f"R above the target {R_TARGET}")
        vals.update({
            "R": str(r_slot),
            "N_RUNS": str(9 * r_slot),
            "L_SEARCH": str(search_l1_runs(s, r_slot)),
            "SD_RUN_OVER_SQRT_R": _fmt(g.sd_run_over_sqrt_r),
            "SEED_GATE": "pass" if g.seed_gate_pass else "FAIL",
            "RUN_GATE": "pass" if g.run_gate_pass else "FAIL",
            "R_MIN_RUN_GATE": str(g.r_min_for_run_gate),
        })
    else:
        g = gates_at(stats, s, R_TARGET)
        vals["SEED_GATE"] = "pass" if g.seed_gate_pass else "FAIL"
        vals["R_MIN_RUN_GATE"] = str(g.r_min_for_run_gate)

    if confirmed_by:
        vals["S_CONFIRMED_BY"] = confirmed_by
        vals["S_CONFIRMED_AT"] = confirmed_at or datetime.now(CST).isoformat(timespec="minutes")

    for ref in REFERENCES:
        vals[ref.slot] = ref_sha256(ref, repo)
    for name, slot in (("cluster_assignment", "CLUSTER_ASSIGNMENT_SHA256"), ("hw1", "HW1_SHA256")):
        if vals[slot] != RECORDED[name] and not draft:
            raise RenderError(f"{name} hash {vals[slot]} differs from the recorded {RECORDED[name]}")

    manifest = manifest_sha256 or RECORDED["data_manifest"]
    if manifest != RECORDED["data_manifest"] and not draft:
        raise RenderError("data manifest hash differs from the M2 record")
    vals["DATA_MANIFEST_SHA256"] = manifest

    if env_lock is not None and env_lock.is_file():
        vals["ENV_LOCK_PATH"] = str(env_lock)
        vals["ENV_LOCK_SHA256"] = file_sha256(env_lock)
    elif not draft:
        raise RenderError("--env-lock must name the environment lock file (Q-M8-ENVLOCK)")
    return vals


def fill(template: str, values: dict[str, str]) -> str:
    return SLOT_RE.sub(lambda m: values.get(m.group(1), m.group(0)), template)


def render(template: str, values: dict[str, str], *, draft: bool) -> str:
    if not draft and OPEN_RE.search(template):
        n = len(OPEN_RE.findall(template))
        raise RenderError(f"{n} open question(s) remain in the template; settle them first")
    text = fill(template, values)
    missing = sorted(set(SLOT_RE.findall(text)))
    if missing and not draft:
        raise RenderError(f"unfilled slots: {missing}")
    if draft:
        banner = (
            "<!-- DRAFT: not for hashing. Rendered "
            + datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
            + (f". Unfilled: {', '.join(missing)}" if missing else "")
            + " -->\n\n"
        )
        text = banner + text
    return text


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Render the M8 test plan from pilot_summary.json.")
    p.add_argument("--summary", type=Path, required=True)
    p.add_argument("--search-start", required=True, help="ISO time, CST if no offset")
    p.add_argument("--s", type=int, help="final S as confirmed by Tim")
    p.add_argument("--confirmed-by")
    p.add_argument("--confirmed-at")
    p.add_argument("--r", type=int, help="override R (must pass both gates and fit)")
    p.add_argument("--per-l1-wall-s", type=float, default=PER_L1_WALL_S)
    p.add_argument("--manifest-sha256")
    p.add_argument("--env-lock", type=Path)
    p.add_argument("--draft", action="store_true")
    p.add_argument("--out", type=Path)
    args = p.parse_args(argv)

    start = datetime.fromisoformat(args.search_start)
    if start.tzinfo is None:
        start = start.replace(tzinfo=CST)
    summary = json.loads(args.summary.read_text(encoding="utf-8"))
    try:
        values = build_values(
            summary, s_confirmed=args.s, confirmed_by=args.confirmed_by,
            confirmed_at=args.confirmed_at, search_start=start, r=args.r,
            per_l1_wall_s=args.per_l1_wall_s, manifest_sha256=args.manifest_sha256,
            env_lock=args.env_lock, draft=args.draft,
        )
        text = render(TEMPLATE.read_text(encoding="utf-8"), values, draft=args.draft)
    except (RenderError, ValueError) as exc:
        print(f"render refused: {exc}", file=sys.stderr)
        return 2
    out = args.out or (DRAFT_OUT if args.draft else OUT)
    if out.exists() and not args.draft:
        print(f"render refused: {out} exists; a new version needs a new file", file=sys.stderr)
        return 2
    out.write_text(text, encoding="utf-8")
    print(str(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
