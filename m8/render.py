"""Render `m8/test_plan.template.md` into `m8/test_plan.md` from the final pilot summary.

Refuses unless:
- the summary's seed gate passes and the run gate passes at the chosen R (re-evaluated, not
  read from the summary, which evaluates at R = 8);
- `--s` equals the summary's measured S (Tim's confirmation is typed, not inferred);
- `--confirmed-by` is given;
- no `> OPEN` line is left in the template;
- every slot is filled (the environment lock file must exist);
- `data/spec/windows.json` is committed (not modified, not untracked), hashes to the M2 record,
  and marks no task "blocked".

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
    OUTER_I,
    l1_runs_per_search_run,
    CST,
    DEFAULT_END,
    RQ4_EXTRA_FRAMEWORKS_PLANNING,
    check_waiver,
    rq4_extra_l1_runs,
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
from m8.hashing import (
    RECORDED,
    REFERENCES,
    REPO,
    WINDOWS_SPEC_PATH,
    HashError,
    check_windows_spec,
    file_sha256,
    git_head,
    git_tag_exists,
    git_uncommitted,
    ref_sha256,
)

TEMPLATE = REPO / "m8" / "test_plan.template.md"
OUT = REPO / "m8" / "test_plan.md"
DRAFT_OUT = REPO / "m8" / "test_plan.DRAFT.md"
SLOT_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
OPEN_RE = re.compile(r"^> OPEN ", re.MULTILINE)
PLAN_VERSION = "3"

B_RUN_TOKENS_PER_L1 = 62000  # per-L1 token cap
L0_TOKENS = 100000


class RenderError(RuntimeError):
    pass


def _fmt(x: float, nd: int = 4) -> str:
    return f"{x:.{nd}f}"


SIZING_KEYS = ("sigma_delta", "mde", "mde_half", "sd_seed", "sd_run", "sd_run_over_sqrt_r", "signal")


def apply_sizing(summary: dict, sizing: dict) -> dict:
    """Return a copy of `summary` whose sizing statistics come from `sizing` (a committed file).

    The sizing file must name the same S and seeds as the summary. Only the keys in SIZING_KEYS
    are replaced; per-run data are left as they are.
    """
    import copy
    if sizing.get("s") != summary_s(summary) or list(sizing.get("seeds") or []) != list(summary_seeds(summary)):
        raise RenderError("the sizing file's S and seeds differ from the summary's")
    st = sizing.get("statistics") or {}
    missing = [k for k in SIZING_KEYS if k not in st]
    if missing:
        raise RenderError(f"the sizing file lacks {missing}")
    out = copy.deepcopy(summary)
    for k in SIZING_KEYS:
        out["statistics"][k] = copy.deepcopy(st[k])
    out["statistics"].pop("gates", None)
    return out


def build_values(
    summary: dict,
    *,
    s_confirmed: int | None,
    confirmed_by: str | None,
    confirmed_at: str | None,
    search_start: datetime,
    r: int | None = None,
    per_l1_wall_s: float = PER_L1_WALL_S,
    wall_kw: dict | None = None,
    timing_source: str | None = None,
    manifest_sha256: str | None = None,
    env_lock: Path | None = None,
    repo: Path = REPO,
    draft: bool = False,
    waiver: str | None = None,
) -> dict[str, str]:
    s = summary_s(summary)
    check_summary_s(summary, s)
    w = check_waiver(waiver, s)
    if not draft:
        if s_confirmed is None or s_confirmed != s:
            raise RenderError(f"--s must be given and equal the measured S={s}")
        if not confirmed_by:
            raise RenderError("--confirmed-by is required: Tim confirms the final S")
    stats = summary["statistics"]
    wall_kw = dict(wall_kw or {})
    wall_kw.setdefault("per_l1_wall_s", per_l1_wall_s)
    wall_kw.setdefault("rq4_extra_frameworks", RQ4_EXTRA_FRAMEWORKS_PLANNING)
    decision = decide(summary, start=search_start, waiver=waiver, **wall_kw)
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
        "PILOT_SEEDS": ", ".join(str(x) for x in summary_seeds(summary)),
        "SIGMA_DELTA": _fmt(stats["sigma_delta"]),
        "MDE": _fmt(stats["mde"]),
        "MDE_HALF": _fmt(0.5 * float(stats["mde"])),
        "SD_SEED": _fmt(stats["sd_seed"]),
        "SD_RUN": _fmt(stats["sd_run"]),
        "SEARCH_START": search_start.isoformat(),
        "END_DATE": DEFAULT_END.strftime("%d %b %Y, %H:%M CST").lstrip("0"),
        "OUTER_I": str(OUTER_I),
        "RQ4_EXTRA_FRAMEWORKS": f"{RQ4_EXTRA_FRAMEWORKS_PLANNING:g}",
        "PER_L1_WALL_S": f"{per_l1_wall_s:.3f}",
        "R_WALL_FIT": str(largest_r_that_fits(s, start=search_start, end=DEFAULT_END, **wall_kw)),
        "L1_PER_RUN": str(l1_runs_per_search_run(s)),
        "B_RUN_TOKENS": str(l1_runs_per_search_run(s) * B_RUN_TOKENS_PER_L1 + L0_TOKENS),
        "B_RUN_GPU": str(l1_runs_per_search_run(s) * 72),
        "B_RUN_CPU": str(l1_runs_per_search_run(s) * 1306),
        "SCORING_PARALLEL": (str(wall_kw["scoring_parallel"]) if wall_kw.get("scoring_parallel")
                             else "not separated: scoring holds an LLM slot, as in B.6"),
        "BOOTSTRAP_DRAWS": str(BOOTSTRAP_DRAWS),
        "BOOTSTRAP_SEED": str(BOOTSTRAP_SEED),
        "HOLM_FAMILY": ", ".join(HOLM_FAMILY),
        "METHODOLOGY_COMMIT": git_head(repo) or "unknown",
        "METHODOLOGY_TAG_STATUS": "exists" if git_tag_exists("methodology-v3", repo) else "missing",
    }
    if timing_source:
        vals["TIMING_SOURCE"] = timing_source
    signal = stats.get("signal") or {}
    vals["SIGNAL_READING"] = str(signal.get("reading", "unknown"))
    ratio = signal.get("ratio_jsel_rms")
    vals["SIGNAL_RATIO"] = "n/a" if ratio is None else _fmt(float(ratio), 3)

    def seed_gate_text(g) -> str:
        if g.seed_gate_pass:
            return "pass"
        if w is not None:
            return f"FAIL, waived as deviation {w['name']} (methodology), not a pass"
        return "FAIL"

    if r_slot is not None:
        g = gates_at(stats, s, r_slot)
        seed_ok = g.seed_gate_pass or w is not None
        if not draft and not (seed_ok and g.run_gate_pass):
            raise RenderError(f"gates do not pass at S={s}, R={r_slot}: "
                              f"seed={g.seed_gate_pass} run={g.run_gate_pass}")
        if not draft and w is not None and not g.seed_gate_pass and r_slot != int(w["r"]):
            raise RenderError(f"waiver {w['name']} fixes R = {w['r']}, not R = {r_slot}")
        if not draft and r_slot < decision.gates.r_min_for_run_gate:  # type: ignore[union-attr]
            raise RenderError("R below the smallest R that passes the run gate")
        if not draft and r_slot > R_TARGET:
            raise RenderError(f"R above the target {R_TARGET}")
        vals.update({
            "R": str(r_slot),
            "N_RUNS": str(9 * r_slot),
            "L_SEARCH": str(search_l1_runs(s, r_slot)),
            "SD_RUN_OVER_SQRT_R": _fmt(g.sd_run_over_sqrt_r),
            "SEED_GATE": seed_gate_text(g),
            "SD_SEED_OVER_SQRT_S": _fmt(g.sd_seed_over_sqrt_s),
            "RUN_GATE": "pass" if g.run_gate_pass else "FAIL",
            "L_RQ4": str(int(rq4_extra_l1_runs(s, r_slot))),
            "R_MIN_RUN_GATE": str(g.r_min_for_run_gate),
        })
    else:
        g = gates_at(stats, s, R_TARGET)
        vals["SEED_GATE"] = seed_gate_text(g)
        vals["SD_SEED_OVER_SQRT_S"] = _fmt(g.sd_seed_over_sqrt_s)
        vals["R_MIN_RUN_GATE"] = str(g.r_min_for_run_gate)

    if confirmed_by:
        vals["S_CONFIRMED_BY"] = confirmed_by
        vals["S_CONFIRMED_AT"] = confirmed_at or datetime.now(CST).isoformat(timespec="minutes")

    if not draft and git_uncommitted(WINDOWS_SPEC_PATH, repo):
        raise RenderError(f"{WINDOWS_SPEC_PATH} is modified or untracked; restore it with "
                          f"`git checkout -- {WINDOWS_SPEC_PATH}` before rendering")
    for ref in REFERENCES:
        vals[ref.slot] = ref_sha256(ref, repo)
    for name, slot in (("cluster_assignment", "CLUSTER_ASSIGNMENT_SHA256"), ("hw1", "HW1_SHA256"),
                       ("windows_spec", "WINDOWS_SPEC_SHA256")):
        if vals[slot] != RECORDED[name] and not draft:
            raise RenderError(f"{name} hash {vals[slot]} differs from the recorded {RECORDED[name]}")
    if not draft:
        try:
            check_windows_spec(repo)
        except HashError as exc:
            raise RenderError(str(exc)) from exc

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


def preview_values(repo: Path = REPO) -> dict[str, str]:
    """Everything known before the pilot finishes. S and R stay letters; pilot numbers stay blank."""
    vals = {
        "PLAN_VERSION": PLAN_VERSION + " (preview)",
        "S": "S", "R": "R",
        "N_RUNS": "9 × R", "L_SEARCH": "1080 × S × R", "L1_PER_RUN": "120 × S",
        "B_RUN_TOKENS": "62000 × 120 × S + 100000", "B_RUN_GPU": "72 × 120 × S",
        "B_RUN_CPU": "1306 × 120 × S", "OUTER_I": str(OUTER_I),
        "BOOTSTRAP_DRAWS": str(BOOTSTRAP_DRAWS), "BOOTSTRAP_SEED": str(BOOTSTRAP_SEED),
        "HOLM_FAMILY": ", ".join(HOLM_FAMILY),
        "METHODOLOGY_COMMIT": git_head(repo) or "unknown",
        "DATA_MANIFEST_SHA256": RECORDED["data_manifest"],
    }
    for ref in REFERENCES:
        vals[ref.slot] = ref_sha256(ref, repo)
    vals.update({"END_DATE": DEFAULT_END.strftime("%d %b %Y, %H:%M CST").lstrip("0"),
                 "RQ4_EXTRA_FRAMEWORKS": f"{RQ4_EXTRA_FRAMEWORKS_PLANNING:g}", "L_RQ4": "120 × S × R"})
    blank = ("SD_SEED_OVER_SQRT_S S_CONFIRMED_BY S_CONFIRMED_AT SEARCH_START ENV_LOCK_PATH ENV_LOCK_SHA256 PILOT_SEEDS "
             "SIGMA_DELTA MDE MDE_HALF SD_SEED SEED_GATE SD_RUN SD_RUN_OVER_SQRT_R RUN_GATE "
             "R_MIN_RUN_GATE R_WALL_FIT SIGNAL_READING SIGNAL_RATIO SCORING_PARALLEL TIMING_SOURCE")
    for name in blank.split():
        vals[name] = "⟨" + name.lower().replace("_", " ") + "⟩"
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
    p.add_argument("--summary", type=Path)
    p.add_argument("--search-start", help="ISO time, CST if no offset")
    p.add_argument("--preview", action="store_true",
                   help="write m8/test_plan.PREVIEW.md with S and R as letters; no summary needed")
    p.add_argument("--s", type=int, help="final S as confirmed by Tim")
    p.add_argument("--confirmed-by")
    p.add_argument("--confirmed-at")
    p.add_argument("--r", type=int, help="override R (must pass both gates and fit)")
    p.add_argument("--per-l1-wall-s", type=float, default=PER_L1_WALL_S)
    p.add_argument("--scoring-parallel", type=int)
    p.add_argument("--inner-wall-s", type=float)
    p.add_argument("--score-wall-s", type=float)
    p.add_argument("--models-scored-per-l1", type=float, default=1.0)
    p.add_argument("--cpu-l1-s", type=float, help="CPU-seconds per L1 inner loop (default: M6 debrief)")
    p.add_argument("--cpu-model-s", type=float, help="CPU-seconds per scored model (default: M6 debrief)")
    p.add_argument("--timing-source", help="where the per-run times come from, one line")
    p.add_argument("--manifest-sha256")
    p.add_argument("--env-lock", type=Path)
    p.add_argument("--draft", action="store_true")
    p.add_argument("--waiver", help="a waiver declared in methodology.md, e.g. D-2")
    p.add_argument("--out", type=Path)
    p.add_argument("--sizing", type=Path,
                   help="committed JSON whose sizing statistics replace the summary's (m8/sizing_4dec.json)")
    args = p.parse_args(argv)

    if args.preview:
        out = args.out or REPO / "m8" / "test_plan.PREVIEW.md"
        text = fill(TEMPLATE.read_text(encoding="utf-8"), preview_values())
        out.write_text("<!-- PREVIEW: not for hashing. ⟨...⟩ = filled after the pilot and Tim's "
                       "confirmation. -->\n\n" + text, encoding="utf-8")
        print(str(out))
        return 0
    if not args.summary or not args.search_start:
        p.error("--summary and --search-start are required unless --preview")
    start = datetime.fromisoformat(args.search_start)
    if start.tzinfo is None:
        start = start.replace(tzinfo=CST)
    summary = json.loads(args.summary.read_text(encoding="utf-8"))
    try:
        if args.sizing:
            if not args.draft and git_uncommitted(str(args.sizing.resolve().relative_to(REPO)), REPO):
                raise RenderError(f"{args.sizing} is modified or untracked; commit it before rendering")
            summary = apply_sizing(summary, json.loads(args.sizing.read_text(encoding="utf-8")))
        values = build_values(
            summary, s_confirmed=args.s, confirmed_by=args.confirmed_by,
            confirmed_at=args.confirmed_at, search_start=start, r=args.r,
            per_l1_wall_s=args.per_l1_wall_s, manifest_sha256=args.manifest_sha256,
            wall_kw={k: v for k, v in dict(
                scoring_parallel=args.scoring_parallel, inner_wall_s=args.inner_wall_s,
                score_wall_s=args.score_wall_s, models_scored_per_l1=args.models_scored_per_l1,
                cpu_l1_s=args.cpu_l1_s, cpu_model_s=args.cpu_model_s,
            ).items() if v is not None},
            timing_source=args.timing_source,
            env_lock=args.env_lock, draft=args.draft, waiver=args.waiver,
        )
        text = render(TEMPLATE.read_text(encoding="utf-8"), values, draft=args.draft)
    except (RenderError, HashError, ValueError) as exc:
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
