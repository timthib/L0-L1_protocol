"""Estimate how many L1 seeds S are needed for the M7 seed gate (no new API spend).

Uses checkpoint data already in a finished pilot summary. Bootstrap resamples existing
per-seed checkpoint traces to simulate larger S, then reapplies compute_pilot_statistics.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import random
import statistics
from pathlib import Path

from harness.selection import j_sel

from pilot.bank import FOLD_1_TRAIN
from pilot.stats import MDE_FACTOR, compute_pilot_statistics, elect_on_train

DEFAULT_SUMMARY = Path("m7-runs/pilot_summary.json")
NEXT_SEED_IDS: tuple[int, ...] = (404, 505, 606, 707, 808, 909, 1001, 1102, 1203, 1304, 1405, 1506)


def _existing_seed_keys(fw: dict) -> list[str]:
    tsc = fw.get("task_seed_checkpoints") or {}
    for task in FOLD_1_TRAIN:
        if task in tsc and tsc[task]:
            return sorted(tsc[task].keys(), key=int)
    return []


def recompute_j_sel(fw: dict, seed_keys: list[str]) -> None:
    grouped_cp: dict[tuple[str, int], list[float]] = {}
    for task_name in FOLD_1_TRAIN:
        tsc = fw.get("task_seed_checkpoints") or {}
        per_task = tsc.get(task_name) or {}
        for sk in seed_keys:
            if sk not in per_task:
                raise ValueError(f"missing seed {sk} on {task_name} for {fw.get('name')}")
            grouped_cp[(task_name, int(sk))] = list(per_task[sk])
    fw["j_sel"] = float(j_sel(grouped_cp))


def expand_summary_to_s(summary: dict, target_s: int, rng: random.Random) -> dict:
    if target_s < 1:
        raise ValueError("target_s must be positive")
    runs = copy.deepcopy({"l0_runs": summary["l0_runs"], "independent_runs": summary["independent_runs"]})
    all_runs = runs["l0_runs"] + runs["independent_runs"]
    if not all_runs:
        raise ValueError("summary has no runs")

    sample_keys = _existing_seed_keys(all_runs[0]["frameworks"][0])
    if len(sample_keys) < 2:
        raise ValueError("need at least two seeds in summary to bootstrap")
    if target_s <= len(sample_keys):
        seed_keys = sample_keys[:target_s]
    else:
        extra = target_s - len(sample_keys)
        new_ids = list(NEXT_SEED_IDS[:extra])
        if len(new_ids) < extra:
            raise ValueError(f"target_s={target_s} exceeds configured NEXT_SEED_IDS")
        seed_keys = sample_keys + [str(s) for s in new_ids]

    for run in all_runs:
        for fw in run.get("frameworks") or []:
            tsc = fw.setdefault("task_seed_checkpoints", {})
            for task_name in FOLD_1_TRAIN:
                per_task = tsc.setdefault(task_name, {})
                if target_s <= len(sample_keys):
                    continue
                for new_sk in seed_keys[len(sample_keys) :]:
                    donor = rng.choice(sample_keys)
                    per_task[new_sk] = list(per_task[donor])
            recompute_j_sel(fw, seed_keys)
    return runs


def winners_only_summary(summary: dict) -> dict:
    """Shrink to elected frameworks per run (matches SD_seed selected path)."""
    def _trim(runs: list[dict]) -> list[dict]:
        out = []
        for run in runs:
            fws = run.get("frameworks") or []
            if not fws:
                continue
            winner = elect_on_train(fws)
            out.append({**run, "frameworks": [copy.deepcopy(winner)]})
        return out

    return {
        "l0_runs": _trim(summary["l0_runs"]),
        "independent_runs": _trim(summary["independent_runs"]),
    }


def observed_gates(summary: dict) -> dict:
    st = compute_pilot_statistics(summary["l0_runs"], summary["independent_runs"])
    return {
        "s_observed": len(_existing_seed_keys(summary["l0_runs"][0]["frameworks"][0])),
        "statistics": st,
    }


def sqrt_scaling_estimate(sd_seed: float, mde_half: float, s_observed: int) -> int | None:
    """Crude i.i.d. upper bound: sd_seed ~ 1/sqrt(S)."""
    if mde_half <= 0.0 or sd_seed <= mde_half:
        return s_observed
    ratio = sd_seed / mde_half
    need = int(math.ceil(s_observed * ratio * ratio))
    return need


def bootstrap_seed_gate(
    summary: dict,
    *,
    s_min: int,
    s_max: int,
    n_boot: int,
    seed: int = 0,
    winners_only: bool = True,
) -> dict:
    if winners_only:
        summary = winners_only_summary(summary)
    rng = random.Random(seed)
    base_s = len(_existing_seed_keys(summary["l0_runs"][0]["frameworks"][0]))
    s_min = max(s_min, base_s)
    pass_rate: dict[int, float] = {}
    median_sd: dict[int, float] = {}
    median_mde_half: dict[int, float] = {}

    for target_s in range(s_min, s_max + 1):
        passes = 0
        sd_list: list[float] = []
        mh_list: list[float] = []
        for _ in range(n_boot):
            runs = expand_summary_to_s(summary, target_s, rng)
            st = compute_pilot_statistics(runs["l0_runs"], runs["independent_runs"])
            if st["gates"]["seed_gate_pass"]:
                passes += 1
            sd_list.append(float(st["sd_seed"]))
            mh_list.append(float(st["mde_half"]))
        pass_rate[target_s] = passes / float(n_boot)
        median_sd[target_s] = float(statistics.median(sd_list))
        median_mde_half[target_s] = float(statistics.median(mh_list))

    recommended: int | None = None
    for s in range(s_min, s_max + 1):
        if pass_rate[s] >= 0.80:
            recommended = s
            break

    return {
        "base_s": base_s,
        "n_boot": n_boot,
        "pass_rate": pass_rate,
        "median_sd_seed": median_sd,
        "median_mde_half": median_mde_half,
        "recommended_s_80pct": recommended,
        "winners_only": winners_only,
    }


def archive_readiness(archive_manifest: Path, summary: dict) -> dict:
    manifest = json.loads(archive_manifest.read_text(encoding="utf-8"))
    n_jobs = int(manifest.get("n_jobs") or 0)
    expected = sum(
        len(r.get("frameworks") or [])
        for key in ("l0_runs", "independent_runs")
        for r in summary.get(key) or []
    )
    arch_root = archive_manifest.parent / "frameworks"
    hashes_on_disk = {p.name for p in arch_root.iterdir() if p.is_dir()} if arch_root.is_dir() else set()
    need_hashes = {
        str(fw.get("framework_hash"))
        for key in ("l0_runs", "independent_runs")
        for r in summary.get(key) or []
        for fw in r.get("frameworks") or []
        if fw.get("framework_hash")
    }
    matched = len(need_hashes & hashes_on_disk)
    return {
        "n_jobs_manifest": n_jobs,
        "frameworks_expected": expected,
        "framework_hashes_on_disk": len(hashes_on_disk),
        "framework_hashes_matched": matched,
        "empirical_seed_extend_viable": bool(n_jobs >= expected and n_jobs > 0),
    }


def render_report(
    *,
    summary_path: Path,
    summary: dict,
    observed: dict,
    bootstrap: dict,
    archive: dict | None,
    scaling_s: int | None,
) -> str:
    st = observed["statistics"]
    g = st["gates"]
    lines = [
        "# M7 seed requirement (budget-minimal analysis)",
        "",
        f"**Source summary:** `{summary_path}`",
        "",
        "## What we did",
        "",
        "- Used the **completed Fold 1 pilot at S=3** (checkpoint traces already paid for).",
        "- **No new LLM / gateway calls** and **no `seed_extend` GPU work** for this answer: the framework",
        "  **archive on cluster is empty** (`n_jobs=0`; winners not on disk), so empirical +1-seed L1",
        "  would fail preflight and would not be cheaper than a broken full re-archive.",
        f        f"- Ran **bootstrap resampling** on **elected-winner frameworks only** (matches the selected",
        f"  `SD_seed` path at S=3) for S=4…{max(bootstrap['pass_rate'])} and recomputed `seed_gate_pass`.",
        "",
        "## Observed gates at completed S",
        "",
        f"- **S (observed):** {observed['s_observed']}",
        f"- **σ_Δ:** {st['sigma_delta']:.4f}",
        f"- **MDE:** {st['mde']:.4f} (factor {MDE_FACTOR})",
        f"- **MDE/2 (seed bar):** {st['mde_half']:.4f}",
        f"- **SD_seed:** {st['sd_seed']:.4f}",
        f"- **SD_run / √R:** {st['sd_run_over_sqrt_r']:.4f}",
        f"- **seed_gate_pass:** {g['seed_gate_pass']}",
        f"- **run_gate_pass:** {g['run_gate_pass']}",
        "",
        "## How many seeds?",
        "",
    ]

    if scaling_s is not None:
        lines.append(
            f"- **√S scaling heuristic (optimistic i.i.d.):** about **{scaling_s} seeds** "
            f"needed to bring SD_seed down to MDE/2 (not reliable when the gate also moves with S)."
        )
        lines.append("")

    rec = bootstrap.get("recommended_s_80pct")
    if rec is None:
        lines.append(
            f"- **Bootstrap (80% pass rate, {bootstrap['n_boot']} draws):** seed gate **did not reach "
            f"80%** up to S={max(bootstrap['pass_rate'])}. **Increasing S within this range is unlikely "
            f"to clear the seed gate** without materially different across-seed noise than resampling suggests."
        )
    else:
        lines.append(
            f"- **Bootstrap (80% pass rate):** first S with ≥80% simulated passes: **{rec}**."
        )

    lines.extend(["", "### Bootstrap pass rate by S", "", "| S | P(seed_gate_pass) | median SD_seed | median MDE/2 |", "|---:|---:|---:|---:|"])
    for s in sorted(bootstrap["pass_rate"]):
        lines.append(
            f"| {s} | {bootstrap['pass_rate'][s]:.3f} | "
            f"{bootstrap['median_sd_seed'][s]:.4f} | {bootstrap['median_mde_half'][s]:.4f} |"
        )

    if archive is not None:
        lines.extend(
            [
                "",
                "## Empirical +1-seed path (not run — blocked)",
                "",
                f"- Manifest `n_jobs`: **{archive['n_jobs_manifest']}** (expected **{archive['frameworks_expected']}**).",
                f"- Framework hash coverage in `archive/frameworks/`: **{archive['framework_hashes_matched']}** "
                f"matched of **{archive['frameworks_expected']}** expected.",
                "- Cheapest **API** confirmation would be **one incremental seed** (`seed_extend`, ~tens of M tokens), "
                "but only after a full archive exists.",
                "",
            ]
        )
    lines.extend(
        [
            "",
            "## Recommendation",
            "",
        ]
    )
    if rec is None:
        lines.append(
            "Treat **planned S=3** as sufficient evidence that **seed noise dominates** at half-MDE: "
            "do **not** budget for a long seed chain (404, 505, …) unless the experimental question "
            "changes. Use **R / run gate** results for milestone progression; revisit seeds only if "
            "archive recovery makes a **single** incremental seed cheap enough to falsify this bootstrap."
        )
    else:
        lines.append(
            f"Plan up to **{rec} seeds** if you require the **seed gate** to pass under bootstrap-plausible "
            "noise; confirm with **one** incremental seed once `archive/manifest.json` is restored."
        )

    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="M7 seed-count estimate from an existing pilot summary")
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--archive-manifest", type=Path, default=None)
    parser.add_argument("--s-max", type=int, default=12)
    parser.add_argument("--n-boot", type=int, default=2000)
    parser.add_argument("--json-out", type=Path, default=None)
    parser.add_argument("--md-out", type=Path, default=None)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--all-frameworks",
        action="store_true",
        help="bootstrap over every framework (slow; default is winners-only)",
    )
    args = parser.parse_args()

    summary = json.loads(args.summary.read_text(encoding="utf-8"))
    obs = observed_gates(summary)
    st = obs["statistics"]
    scaling = sqrt_scaling_estimate(float(st["sd_seed"]), float(st["mde_half"]), obs["s_observed"])
    boot = bootstrap_seed_gate(
        summary,
        s_min=obs["s_observed"],
        s_max=args.s_max,
        n_boot=args.n_boot,
        seed=args.seed,
        winners_only=not args.all_frameworks,
    )
    arch = None
    if args.archive_manifest and args.archive_manifest.is_file():
        arch = archive_readiness(args.archive_manifest, summary)

    payload = {
        "summary": str(args.summary),
        "observed": {
            "s": obs["s_observed"],
            "gates": st["gates"],
            "sigma_delta": st["sigma_delta"],
            "mde": st["mde"],
            "mde_half": st["mde_half"],
            "sd_seed": st["sd_seed"],
            "sd_run_over_sqrt_r": st["sd_run_over_sqrt_r"],
        },
        "sqrt_scaling_s": scaling,
        "bootstrap": boot,
        "archive": arch,
    }

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    if args.md_out:
        report = render_report(
            summary_path=args.summary,
            summary=summary,
            observed=obs,
            bootstrap=boot,
            archive=arch,
            scaling_s=scaling,
        )
        args.md_out.parent.mkdir(parents=True, exist_ok=True)
        args.md_out.write_text(report, encoding="utf-8")
        print(f"Wrote {args.md_out}")

    rec = boot.get("recommended_s_80pct")
    print(
        json.dumps(
            {
                "s_observed": obs["s_observed"],
                "seed_gate_pass": st["gates"]["seed_gate_pass"],
                "recommended_s_80pct": rec,
                "sqrt_scaling_s": scaling,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())