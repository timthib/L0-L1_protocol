"""Gate re-evaluation at a candidate (S, R) and the wall-clock fit, from the pilot summary.

Reads only `pilot_summary.json` (T_train statistics). Never reads D0, T_eval, or T_test.

Why this exists. `pilot.stats` evaluates the run gate at PLANNED_R = 8. The plan may be
hashed at a different R (B.6: the largest R that fits, floor 3). The run gate must hold at
the R that is hashed, so it is recomputed here: SD_run / sqrt(R) <= MDE / 2.

Rules carried from methodology / Tim (4 Dec 2026):
- never waive a gate;
- never lower R to pay for S;
- S only from the pilot's measured seeds (max 6).

Wall-fit arithmetic follows B.6 at I = OUTER_I (D-4): search L1 runs = 9R * S * 5 * (n*I + n_E)
(25,920 at S = 3, R = 8, I = 5),
test-phase L1 runs = 7000 * (R / 8) * (S / 3), one L1 run's wall = inner loop + mean
per-task scoring wall, 35 L1 runs in parallel. The per-run wall is a parameter, because
the B.6 value (595.157 s) predates the pilot and has not been re-measured (open question
Q-M8-WALL in m8/OPEN_QUESTIONS.md).
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

CST = timezone(timedelta(hours=8))

R_FLOOR = 3
R_TARGET = 8
S_MAX = 6
SEED_ORDER: tuple[int, ...] = (101, 202, 303, 404, 505, 606)

# B.6, measured 3 Dec 2026 (M6 closeout).
INNER_LOOP_WALL_S = 193.803
MEAN_TASK_SCORE_WALL_S = 401.354
PER_L1_WALL_S = INNER_LOOP_WALL_S + MEAN_TASK_SCORE_WALL_S  # 595.157
PARALLEL = 35
CPU_PER_L1_CORE_S = 28.539 + 644.406  # 672.945
CORES = 128

# Default calendar (methodology D-10, 23 Dec 2026): access lasts through 25 Dec, so all work (search,
# freezes, test phase, the D0 batch and the copy off the server) ends by 25 Dec 2026, 18:00 CST.
DEFAULT_END = datetime(2026, 12, 25, 18, 0, tzinfo=CST)  # D-10 (23 Dec 2026)

# Outer iterations and frameworks (methodology D-4): n = n_E = 4, I = 5 for every arm.
OUTER_I = 5
N_PER_ITER = 4
N_E = 4
TASKS_PER_BANK = 5


def l1_runs_per_search_run(s: int, outer_i: int = OUTER_I) -> int:
    """B.6: I*n*S*|T_train| + n_E*S*|T_eval| L1 runs in one search run (360 at S = 3, I = 5)."""
    return (outer_i * N_PER_ITER + N_E) * s * TASKS_PER_BANK

# Declared waivers (methodology, "Deviations recorded before the hash"). D-2: the search runs at
# S = 3 with the seed gate failed. A waiver is never inferred: the caller names it, and it must be
# written in methodology.md and match the S it was declared for.
WAIVERS = {"D-2": {"s": 3, "r": 8, "marker": "**D-2. The search runs at S = 3 with the seed gate failed.**"}}

# RQ4 (B.4): for L0 and no-feedback, the top n_E at each earlier outer checkpoint are also run on
# T_eval during the search. Planning value: n_E = 4 extra frameworks per such run (the upper bound
# is 16). Per run: 4 frameworks x S x 5 tasks.
RQ4_EXTRA_FRAMEWORKS_PLANNING = 4


def rq4_extra_l1_runs(s: int, r: int, extra_frameworks: float = RQ4_EXTRA_FRAMEWORKS_PLANNING) -> float:
    """2 arms (L0, no-feedback) x 3 folds x R runs x extra frameworks x S seeds x 5 T_eval tasks."""
    return 2 * 3 * r * extra_frameworks * s * 5


def search_l1_runs(s: int, r: int, outer_i: int = OUTER_I) -> int:
    """L = A*F*R * l1_runs_per_search_run = 9R * S * 5 * (n*I + n_E); 25,920 at S = 3, R = 8, I = 5."""
    return 9 * r * l1_runs_per_search_run(s, outer_i)


def test_l1_runs(s: int, r: int) -> float:
    """B.6: about 7000 L1 runs at R = 8, S = 3; scaled linearly in R and S."""
    return 7000.0 * (r / 8.0) * (s / 3.0)


@dataclass(frozen=True)
class GateResult:
    s: int
    r: int
    sigma_delta: float
    mde: float
    mde_half: float
    sd_seed: float
    sd_run: float
    sd_run_over_sqrt_r: float
    sd_seed_over_sqrt_s: float
    seed_gate_pass: bool
    run_gate_pass: bool
    r_min_for_run_gate: int


@dataclass(frozen=True)
class WallResult:
    s: int
    r: int
    search_hours: float
    test_hours: float
    total_hours: float
    available_hours: float
    cpu_core_seconds: float
    cpu_available_core_seconds: float
    fits: bool


def gates_at(stats: dict, s: int, r: int) -> GateResult:
    """Re-evaluate both noise gates at (S, R) from a pilot `statistics` block.

    Seed gate: SD_seed / sqrt(S) <= MDE/2 (corrected 10 Dec, methodology D-1; L0 and the election
    see the median over S seeds, not one seed). Run gate: SD_run / sqrt(R) <= MDE/2.
    S is not a free parameter here: SD_seed and sigma_Delta were measured at the
    summary's S. The caller must pass that S; `check_summary_s` enforces it.
    """
    if r < 1:
        raise ValueError("R is at least 1")
    mde = float(stats["mde"])
    mde_half = 0.5 * mde
    sd_seed = float(stats["sd_seed"])
    sd_run = float(stats["sd_run"])
    ratio = sd_run / math.sqrt(float(r))
    seed_ratio = sd_seed / math.sqrt(float(s))
    r_min = math.inf if mde_half <= 0 else math.ceil((sd_run / mde_half) ** 2 - 1e-12)
    return GateResult(
        s=s,
        r=r,
        sigma_delta=float(stats["sigma_delta"]),
        mde=mde,
        mde_half=mde_half,
        sd_seed=sd_seed,
        sd_run=sd_run,
        sd_run_over_sqrt_r=ratio,
        sd_seed_over_sqrt_s=seed_ratio,
        seed_gate_pass=bool(mde > 0 and seed_ratio <= mde_half),
        run_gate_pass=bool(mde > 0 and ratio <= mde_half),
        r_min_for_run_gate=int(max(1, r_min)) if math.isfinite(r_min) else 10**9,
    )


def wall_fit(
    s: int,
    r: int,
    *,
    start: datetime,
    end: datetime = DEFAULT_END,
    per_l1_wall_s: float = PER_L1_WALL_S,
    parallel: int = PARALLEL,
    scoring_parallel: int | None = None,
    models_scored_per_l1: float = 1.0,
    inner_wall_s: float = INNER_LOOP_WALL_S,
    score_wall_s: float = MEAN_TASK_SCORE_WALL_S,
    rq4_extra_frameworks: float = 0.0,
    outer_i: int = OUTER_I,
    cpu_l1_s: float = 28.539,
    cpu_model_s: float = 644.406,
) -> WallResult:
    """Search + test phase must finish between `start` and `end`.

    Coupled (B.6, `scoring_parallel=None`): each L1 run holds one of the `parallel` LLM slots for
    its inner loop and its scoring, `per_l1_wall_s` in total. This is what `pilot/runner.py` does.

    Decoupled (`scoring_parallel=P`): the inner loop holds an LLM slot (INNER_LOOP_WALL_S); scoring
    runs in P separate CPU slots (MEAN_TASK_SCORE_WALL_S per scored model, `models_scored_per_l1`
    models per L1 run). The two pipelines overlap, so the wall is the slower of the two.
    """
    if end <= start:
        raise ValueError("end must be after start")
    runs_search, runs_test = search_l1_runs(s, r, outer_i), test_l1_runs(s, r)
    runs_search += rq4_extra_l1_runs(s, r, rq4_extra_frameworks) if rq4_extra_frameworks else 0.0
    if scoring_parallel is None:
        unit = per_l1_wall_s + (models_scored_per_l1 - 1.0) * score_wall_s
        search_h = runs_search * unit / parallel / 3600.0
        test_h = runs_test * unit / parallel / 3600.0
    else:
        def _h(n: float) -> float:
            llm = n * inner_wall_s / parallel
            score = n * models_scored_per_l1 * score_wall_s / scoring_parallel
            return max(llm, score) / 3600.0
        search_h, test_h = _h(runs_search), _h(runs_test)
    total = search_h + test_h
    available = (end - start).total_seconds() / 3600.0
    # CPU-seconds per L1 inner loop and per scored model. Defaults: the M6 debrief. D-8 renders
    # with the M9 measurements (scoring jobs averaged 13.3 CPU-s, not 644).
    cpu = (runs_search + runs_test) * (cpu_l1_s + cpu_model_s * models_scored_per_l1)
    cpu_avail = CORES * (end - start).total_seconds()
    return WallResult(
        s=s,
        r=r,
        search_hours=search_h,
        test_hours=test_h,
        total_hours=total,
        available_hours=available,
        cpu_core_seconds=cpu,
        cpu_available_core_seconds=cpu_avail,
        fits=bool(total <= available and cpu <= cpu_avail),
    )


def largest_r_that_fits(s: int, **kw) -> int:
    best = 0
    for r in range(1, R_TARGET + 1):
        if wall_fit(s, r, **kw).fits:
            best = r
    return best


def summary_s(summary: dict) -> int:
    cfg = summary.get("config") or {}
    seeds = cfg.get("seeds")
    if seeds:
        return len(seeds)
    return int(cfg.get("s") or summary.get("statistics", {}).get("s") or 3)


def summary_seeds(summary: dict) -> list[int]:
    cfg = summary.get("config") or {}
    seeds = cfg.get("seeds")
    if seeds:
        return [int(x) for x in seeds]
    return list(SEED_ORDER[: summary_s(summary)])


def check_summary_s(summary: dict, s: int) -> None:
    measured = summary_s(summary)
    if s != measured:
        raise ValueError(f"S={s} was not measured; the pilot summary has S={measured}")
    seeds = summary_seeds(summary)
    if list(seeds) != list(SEED_ORDER[: len(seeds)]):
        raise ValueError(f"seed list {seeds} is not the approved order {SEED_ORDER}")
    if s > S_MAX:
        raise ValueError(f"S={s} exceeds the approved maximum S={S_MAX}")


@dataclass(frozen=True)
class Decision:
    s: int
    r: int | None
    ok: bool
    reason: str
    gates: GateResult | None
    wall: WallResult | None


def check_waiver(name: str | None, s: int, methodology: Path | None = None) -> dict | None:
    """A named waiver must be declared in methodology.md and match the measured S."""
    if name is None:
        return None
    if name not in WAIVERS:
        raise ValueError(f"unknown waiver {name!r}; declared waivers: {sorted(WAIVERS)}")
    w = WAIVERS[name]
    methodology = methodology or Path(__file__).resolve().parents[1] / "methodology.md"
    if w["marker"] not in methodology.read_text(encoding="utf-8"):
        raise ValueError(f"waiver {name} is not declared in {methodology}")
    if s != w["s"]:
        raise ValueError(f"waiver {name} was declared for S = {w['s']}, not S = {s}")
    return dict(w, name=name)


def decide(summary: dict, *, start: datetime, end: datetime = DEFAULT_END,
           per_l1_wall_s: float = PER_L1_WALL_S, scoring_parallel: int | None = None,
           models_scored_per_l1: float = 1.0, inner_wall_s: float = INNER_LOOP_WALL_S,
           score_wall_s: float = MEAN_TASK_SCORE_WALL_S, rq4_extra_frameworks: float = 0.0,
           waiver: str | None = None, outer_i: int = OUTER_I, cpu_l1_s: float = 28.539,
           cpu_model_s: float = 644.406) -> Decision:
    """Smallest R >= the run-gate minimum that also fits; never below the floor.

    Returns ok=False (stop for Tim) when the seed gate fails, or when no R satisfies both the
    run gate and the wall. R is never lowered to pay for S. This function proposes; Tim confirms.
    The one exception is a declared waiver (`waiver="D-2"`): the seed gate failure is then
    recorded, not passed, and R is the R the waiver fixed. The run gate and the wall still apply.
    """
    s = summary_s(summary)
    check_summary_s(summary, s)
    stats = summary["statistics"]
    w = check_waiver(waiver, s)
    g_target = gates_at(stats, s, R_TARGET)
    kw = dict(start=start, end=end, per_l1_wall_s=per_l1_wall_s,
              scoring_parallel=scoring_parallel, models_scored_per_l1=models_scored_per_l1,
              inner_wall_s=inner_wall_s, score_wall_s=score_wall_s,
              rq4_extra_frameworks=rq4_extra_frameworks, outer_i=outer_i, cpu_l1_s=cpu_l1_s,
              cpu_model_s=cpu_model_s)
    if not g_target.seed_gate_pass:
        if w is None:
            return Decision(s, None, False, "seed gate fails at the measured S", g_target, None)
        r = int(w["r"])
        g, wall = gates_at(stats, s, r), wall_fit(s, r, **kw)
        if not g.run_gate_pass:
            return Decision(s, None, False, f"run gate fails at R = {r} (waiver {w['name']} covers the seed gate only)", g, wall)
        if not wall.fits:
            return Decision(s, None, False, f"R = {r} does not finish by the end date", g, wall)
        return Decision(s, r, True, f"seed gate fails, waived as {w['name']}; run gate passes and the wall fits", g, wall)
    r_need = max(R_FLOOR, g_target.r_min_for_run_gate)
    r_fit = largest_r_that_fits(s, **kw)
    if r_need > R_TARGET:
        return Decision(s, None, False,
                        f"run gate needs R >= {r_need}, above the target R = {R_TARGET}",
                        g_target, wall_fit(s, R_TARGET, **kw))
    if r_fit < r_need:
        return Decision(s, None, False,
                        f"run gate needs R >= {r_need} but the wall fits only R = {r_fit} at S = {s}",
                        gates_at(stats, s, r_need), wall_fit(s, r_need, **kw))
    # The plan's rule: target R = 8, else the largest R that fits (floor 3). Here also >= r_need.
    r = min(R_TARGET, r_fit)
    return Decision(s, r, True, "both gates pass and the wall fits",
                    gates_at(stats, s, r), wall_fit(s, r, **kw))


def _parse_time(text: str) -> datetime:
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=CST)
    return dt


def main() -> int:
    p = argparse.ArgumentParser(description="Gates at (S, R) and wall fit from pilot_summary.json.")
    p.add_argument("--summary", type=Path, required=True)
    p.add_argument("--start", required=True, help="search start, ISO time; CST if no offset")
    p.add_argument("--end", default=DEFAULT_END.isoformat())
    p.add_argument("--per-l1-wall-s", type=float, default=PER_L1_WALL_S)
    p.add_argument("--scoring-parallel", type=int, help="score in N CPU slots outside the LLM gate")
    p.add_argument("--models-scored-per-l1", type=float, default=1.0)
    p.add_argument("--inner-wall-s", type=float, default=INNER_LOOP_WALL_S)
    p.add_argument("--score-wall-s", type=float, default=MEAN_TASK_SCORE_WALL_S)
    p.add_argument("--rq4-extra-frameworks", type=float, default=RQ4_EXTRA_FRAMEWORKS_PLANNING,
                   help="extra T_eval frameworks per L0/no-feedback run for RQ4 (planning 4, max 16)")
    p.add_argument("--waiver", choices=sorted(WAIVERS), help="a waiver declared in methodology.md")
    args = p.parse_args()
    wkw = dict(per_l1_wall_s=args.per_l1_wall_s, scoring_parallel=args.scoring_parallel,
               models_scored_per_l1=args.models_scored_per_l1,
               inner_wall_s=args.inner_wall_s, score_wall_s=args.score_wall_s,
               rq4_extra_frameworks=args.rq4_extra_frameworks)
    summary = json.loads(args.summary.read_text(encoding="utf-8"))
    start, end = _parse_time(args.start), _parse_time(args.end)
    s = summary_s(summary)
    table = []
    for r in range(R_FLOOR, R_TARGET + 1):
        g = gates_at(summary["statistics"], s, r)
        w = wall_fit(s, r, start=start, end=end, **wkw)
        table.append({"r": r, "run_gate_pass": g.run_gate_pass,
                      "sd_run_over_sqrt_r": round(g.sd_run_over_sqrt_r, 4),
                      "total_hours": round(w.total_hours, 1), "fits": w.fits})
    d = decide(summary, start=start, end=end, waiver=args.waiver, **wkw)
    out = {
        "s": s,
        "seeds": summary_seeds(summary),
        "available_hours": round((end - start).total_seconds() / 3600.0, 1),
        "wall_model": wkw,
        "by_r": table,
        "decision": {"ok": d.ok, "s": d.s, "r": d.r, "reason": d.reason,
                     "gates": asdict(d.gates) if d.gates else None,
                     "wall": asdict(d.wall) if d.wall else None},
    }
    print(json.dumps(out, indent=2))
    return 0 if d.ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
