"""M7 closeout from the final `pilot_summary.json`: report section + milestones record.

    python -m pilot.closeout --summary $ROOT/m7-runs/pilot_summary.json            # preview
    python -m pilot.closeout --summary ... --search-start 2026-12-05T12:00 --write # after the chain

States, from the summary alone:
- `pass`        seed gate passes at the measured S. M7 closes once Tim confirms S
                (`--s-confirmed-by`); until then the record says "awaiting Tim".
- `fail_s6`     S = 6 and the seed gate still fails: stop for Tim. No search.
- `in_progress` S < 6 and the seed gate fails: the chain has not finished. `--write` refuses.

The run gate is re-evaluated at R = 8, 7, 6 (see m8/feasibility.py): the summary's own run gate
is computed at R = 8 only. Writes replace the text between the markers below, so re-running is
safe. Reads only `pilot_summary.json` (T_train statistics); never D0, T_eval or T_test.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from m8.feasibility import (
    CST,
    R_TARGET,
    S_MAX,
    decide,
    gates_at,
    largest_r_that_fits,
    summary_s,
    summary_seeds,
)

REPO = Path(__file__).resolve().parents[1]
REPORT = REPO / "pilot" / "pilot_report.md"
MILESTONES = REPO / "milestones.md"
START, END = "<!-- m7-closeout:start -->", "<!-- m7-closeout:end -->"
MILESTONE_ANCHOR = "## M8 · Hash the test plan"


class CloseoutError(RuntimeError):
    pass


def state_of(summary: dict) -> str:
    s = summary_s(summary)
    passed = bool(summary.get("statistics", {}).get("gates", {}).get("seed_gate_pass"))
    if passed:
        return "pass"
    if s >= S_MAX:
        return "fail_s6"
    return "in_progress"


def _f(x: float, nd: int = 3) -> str:
    return f"{x:.{nd}f}"


def report_section(summary: dict, *, search_start: datetime | None,
                   s_confirmed_by: str | None = None) -> str:
    st = summary["statistics"]
    s = summary_s(summary)
    seeds = summary_seeds(summary)
    state = state_of(summary)
    g8 = gates_at(st, s, R_TARGET)
    rows = []
    for r in (R_TARGET, 7, 6):
        g = gates_at(st, s, r)
        rows.append(f"| SD_run/√{r} | {_f(g.sd_run_over_sqrt_r)} | "
                    f"{'pass' if g.run_gate_pass else 'fail'} (≤ {_f(g.mde_half)}) |")
    headline = {
        "pass": f"**Seed gate passes at S = {s}.** " + (
            f"Tim confirmed S = {s} ({s_confirmed_by})." if s_confirmed_by
            else "M7 closes when Tim confirms S. Do not hash M8 before that."),
        "fail_s6": f"**Seed gate still fails at S = {s} (the approved maximum). Stop for Tim.** "
                   "No M8 hash, no search.",
        "in_progress": f"Seed chain in progress at S = {s}. Not a closeout.",
    }[state]
    lines = [
        START,
        "## Seed remeasure closeout",
        "",
        headline,
        "",
        f"Seeds {', '.join(map(str, seeds))} (S = {s}). Same archived frameworks; L0 and earlier "
        "seeds not re-run. All gates recomputed on the merged pool.",
        "",
        "| Quantity | Value | Gate |",
        "| --- | --- | --- |",
        f"| σ_Δ | {_f(st['sigma_delta'])} | sets MDE |",
        f"| MDE | {_f(st['mde'])} | 0.65 × σ_Δ |",
        f"| MDE/2 | {_f(0.5 * st['mde'])} | threshold |",
        f"| SD_seed | {_f(st['sd_seed'])} | {'pass' if g8.seed_gate_pass else 'fail'} |",
        f"| SD_run | {_f(st['sd_run'])} | |",
        *rows,
        f"| Smallest R passing the run gate | {g8.r_min_for_run_gate} | target {R_TARGET}, floor 3 |",
        "",
    ]
    sig = st.get("signal") or {}
    if sig:
        ratio = sig.get("ratio_jsel_rms")
        lines += [f"Signal: {sig.get('reading', 'unknown')} (ratio "
                  f"{'n/a' if ratio is None else _f(float(ratio), 2)}).", ""]
    if search_start is not None:
        r_fit = largest_r_that_fits(s, start=search_start)
        lines.append(f"Wall fit from {search_start.isoformat()} to 19 Dec at S = {s}: largest R = {r_fit} "
                     "(B.6 per-L1 wall 595.157 s, 35 parallel).")
        if state == "pass":
            d = decide(summary, start=search_start)
            lines.append(f"Proposed R: {d.r if d.ok else 'none'} ({d.reason}).")
        lines.append("")
    ext = summary.get("seed_extend") or []
    if ext:
        lines += ["| Seed added | Finished (UTC) | L1 jobs | Tokens | CPU core-s | GPU-s |",
                  "| --- | --- | --- | --- | --- | --- |"]
        for e in ext:
            sp = e.get("spend") or {}
            lines.append(f"| {e.get('seed')} | {e.get('finished_utc')} | {e.get('pending_jobs')} | "
                         f"{sp.get('tokens', '')} | {sp.get('cpu_core_seconds', '')} | {sp.get('gpu_seconds', '')} |")
        lines.append("")
    lines.append("Pilot checkpoint scores use the final passing model of each L1 run (see "
                 "`pilot/checkpoint_fidelity.py`, open question Q-M8-SCORING).")
    lines.append(END)
    return "\n".join(lines)


def milestone_record(summary: dict, *, today: str, s_confirmed_by: str | None) -> str:
    st = summary["statistics"]
    s = summary_s(summary)
    g8 = gates_at(st, s, R_TARGET)
    g6 = gates_at(st, s, 6)
    state = state_of(summary)
    nums = (f"S = {s} (seeds {', '.join(map(str, summary_seeds(summary)))}). σ_Δ = {_f(st['sigma_delta'])}, "
            f"MDE = {_f(st['mde'])}, SD_seed = {_f(st['sd_seed'])}, SD_run = {_f(st['sd_run'])}, "
            f"SD_run/√8 = {_f(g8.sd_run_over_sqrt_r)}, SD_run/√6 = {_f(g6.sd_run_over_sqrt_r)}; "
            f"run gate needs R ≥ {g8.r_min_for_run_gate}.")
    if state == "pass":
        tail = (f"Seed gate **pass**. Tim confirmed S = {s} ({s_confirmed_by}). M7 closed." if s_confirmed_by
                else "Seed gate **pass**. M7 closes when Tim confirms S; M8 not hashed yet.")
    elif state == "fail_s6":
        tail = "Seed gate **fail** at the approved maximum S = 6. Stopped for Tim. M8 and the search not started."
    else:
        raise CloseoutError("the chain has not finished")
    return f"{START}\n**Record, {today} (M7 seed remeasure closeout).** {nums} {tail}\n{END}"


def _replace_block(text: str, block: str, anchor: str | None) -> str:
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)
    if pattern.search(text):
        return pattern.sub(lambda _m: block, text, count=1)
    if anchor:
        idx = text.find(anchor)
        if idx < 0:
            raise CloseoutError(f"anchor {anchor!r} not found")
        cut = text.rfind("\n---", 0, idx)
        cut = idx if cut < 0 else cut
        return text[:cut].rstrip("\n") + "\n\n" + block + "\n\n" + text[cut:].lstrip("\n")
    return text.rstrip("\n") + "\n\n" + block + "\n"


def write(summary: dict, *, search_start: datetime | None, today: str,
          s_confirmed_by: str | None, report: Path = REPORT, milestones: Path = MILESTONES) -> None:
    if state_of(summary) == "in_progress":
        raise CloseoutError("seed chain not finished (S < 6 and the seed gate fails); nothing written")
    sec = report_section(summary, search_start=search_start, s_confirmed_by=s_confirmed_by)
    report.write_text(_replace_block(report.read_text(encoding="utf-8"), sec, None), encoding="utf-8")
    rec = milestone_record(summary, today=today, s_confirmed_by=s_confirmed_by)
    milestones.write_text(_replace_block(milestones.read_text(encoding="utf-8"), rec, MILESTONE_ANCHOR),
                          encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="M7 closeout from pilot_summary.json.")
    p.add_argument("--summary", type=Path, required=True)
    p.add_argument("--search-start", help="ISO time, CST if no offset (for the wall-fit line)")
    p.add_argument("--s-confirmed-by", help="who confirmed the final S, e.g. 'Tim, chat 5 Dec 09:10'")
    p.add_argument("--write", action="store_true")
    args = p.parse_args(argv)
    summary = json.loads(args.summary.read_text(encoding="utf-8"))
    start = None
    if args.search_start:
        start = datetime.fromisoformat(args.search_start)
        start = start if start.tzinfo else start.replace(tzinfo=CST)
    today = datetime.now(CST).strftime("%-d %b %Y")
    print(f"state: {state_of(summary)}")
    print(report_section(summary, search_start=start, s_confirmed_by=args.s_confirmed_by))
    if args.write:
        try:
            write(summary, search_start=start, today=today, s_confirmed_by=args.s_confirmed_by)
        except CloseoutError as exc:
            print(f"write refused: {exc}", file=sys.stderr)
            return 2
        print(f"wrote {REPORT} and {MILESTONES}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
