"""Power re-simulation of the full RQ1 "settled" rule and the D-5 readings, from the pilot's per-run data.

    python -m m8.power_sim --summary pilot/pilot_summary.json --draws 2000
    python -m m8.power_sim --summary pilot/pilot_summary.json --draws 2000 --json out.json

Closes `> OPEN Q-M8-POWER` in `m8/test_plan.template.md` (section 6). Reads only the pilot summary
(T_train statistics of fold 1). Never reads D0, T_eval or T_test, never uses the network, and refuses
a summary that is not a committed, unmodified git-tracked file unless `--allow-untracked` is given
(for tests).

What is simulated (plan section 9, methodology D-5), with the analysis code's own definitions
(`analysis/stats.py`, `compare` and `b7_reading`):

- sign-flip: exact one-sided sign-flip over all 2^G patterns of D(g), p < alpha = 0.05, a flipped sum
  counting when it is >= the observed sum - 1e-9;
- settled: the sign-flip passes, the two-level bootstrap 95% interval [q0.025, q0.975] excludes 0
  (runs resampled within each fold, then clusters), and every fold mean of D(g) is > 0;
- "no gain of delta or more" (D-5): not settled, and both one-sided 95% upper bounds, U (cluster
  bootstrap) and U_2L (two-level), are below delta = log 1.05;
- unresolved: otherwise.

Designs: R = 8 runs per fold, 3 folds x 5 test clusters (G = 15), and the D-7 fallback, 2 folds x 5
test clusters (G = 10). The bootstrap uses the plan's 10,000 draws by default.

Noise model. The pilot gives d(r, c) = L0 minus independent sampling for 5 runs x 5 clusters, the runs
shared across the clusters (one fold), exactly the structure of one fold of the real design. It is
recomputed from the per-framework checkpoint scores at the first S seeds with `pilot.stats` (so a
summary extended beyond S seeds is cut back to the S the experiment uses), and checked against
`statistics.per_run_diffs` when the seed count is S. It is split into

    d(r, c) = mean + a(c) + e(r, c),   a(c) = D(c) - mean,   e(r, c) = d(r, c) - D(c).

One simulated fold draws 5 pilot clusters with replacement (its test clusters) and 8 pilot runs with
replacement (its runs, shared by the fold's clusters, as in the real design), and sets

    d_sim(i, j) = theta + a'(k_j) + lambda * e(r_i, k_j),

with theta the true effect. The pilot mean is removed, so theta is the true mean of D. lambda =
sqrt(R_p / (R_p - 1)) makes the resampled run noise unbiased for the within-cluster run variance s_e^2.
a' rescales the centred cluster effects so that one draw has variance tau^2:

- `deconvolved` (default): tau^2 = max(0, sigma_Delta^2 - s_e^2 / R_p), the between-cluster variance
  once the pilot's own run noise (R_p runs) is taken out of sigma_Delta;
- `raw`: tau^2 = sigma_Delta^2, the plan's normal-approximation scale; more conservative, because the
  pilot's run noise is then counted twice.

The noise draws are shared across the true effects (common random numbers), so the columns of one
table are compared on the same draws.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from analysis.stats import ALPHA, BOOTSTRAP_DRAWS, DELTA, G_ALLOWED
from harness.selection import j_sel
from pilot.stats import FOLD_1_CLUSTERS, compute_pilot_statistics

DEFAULT_SEED = 20261218
DEFAULT_DRAWS = 2000
R_PLANNED = 8
S_PLANNED = 3
CLUSTERS_PER_FOLD = 5
MDE_PLAN = 0.144
EFFECTS = (0.0, DELTA, MDE_PLAN, 0.17)
# analysis.stats.sign_flip_p counts a flipped sum when it is >= observed - 1e-9.
SIGN_FLIP_TOL = 1e-9


@dataclass(frozen=True)
class Design:
    name: str
    folds: int
    clusters_per_fold: int = CLUSTERS_PER_FOLD
    runs: int = R_PLANNED

    @property
    def g(self) -> int:
        return self.folds * self.clusters_per_fold

    def label(self) -> str:
        return f"{self.folds} folds x {self.clusters_per_fold} clusters (G = {self.g}), R = {self.runs}"


DESIGNS = (Design("main", 3), Design("fallback_fold3_dropped", 2))


# --- reading the pilot summary -------------------------------------------------------------------

def check_committed(path: Path) -> None:
    """Refuse a summary that is not a git-tracked file with no uncommitted change."""
    path = path.resolve()
    if not path.is_file():
        raise SystemExit(f"power_sim: {path} is not a file")
    try:
        top = subprocess.run(["git", "-C", str(path.parent), "rev-parse", "--show-toplevel"],
                             check=True, capture_output=True, text=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        raise SystemExit(f"power_sim: {path} is not inside a git repository; "
                         "commit the summary first (or pass --allow-untracked in tests)") from None
    rel = str(path.relative_to(Path(top).resolve()))
    tracked = subprocess.run(["git", "-C", top, "ls-files", "--error-unmatch", "--", rel],
                             capture_output=True, text=True)
    if tracked.returncode != 0:
        raise SystemExit(f"power_sim: {rel} is not tracked by git; commit it first "
                         "(or pass --allow-untracked in tests)")
    clean = subprocess.run(["git", "-C", top, "diff", "--quiet", "HEAD", "--", rel],
                           capture_output=True, text=True)
    if clean.returncode != 0:
        raise SystemExit(f"power_sim: {rel} differs from the committed version; "
                         "the simulation reads committed files only")


def _seed_keys(summary: dict) -> list[str]:
    seeds: set[str] = set()
    for arm in ("l0_runs", "independent_runs"):
        for run in summary[arm]:
            for fw in run["frameworks"]:
                for per_seed in fw["task_seed_checkpoints"].values():
                    seeds.update(str(k) for k in per_seed)
    return sorted(seeds, key=int)


def _restrict_runs(runs: list[dict], keep: list[str], clusters: list[str]) -> list[dict]:
    """Copy the runs with each framework cut to the `keep` seeds and its J_sel recomputed on them."""
    out = []
    for run in runs:
        frameworks = []
        for fw in run["frameworks"]:
            tsc = fw["task_seed_checkpoints"]
            cut = {}
            for c in clusters:
                missing = [k for k in keep if k not in tsc[c]]
                if missing:
                    raise ValueError(f"framework {fw['name']} has no seed {missing} on {c}")
                cut[c] = {k: list(tsc[c][k]) for k in keep}
            grouped = {(c, int(k)): [float(v) for v in cut[c][k]] for c in clusters for k in keep}
            frameworks.append({**fw, "task_seed_checkpoints": cut, "j_sel": float(j_sel(grouped))})
        out.append({"run_index": run["run_index"], "frameworks": frameworks})
    return out


def pilot_run_differences(summary: dict, s: int = S_PLANNED) -> tuple[np.ndarray, list[str], dict]:
    """d(r, c) as an (R_p, C) array from the pilot summary, at the first S seeds.

    Uses `l0_runs[*].frameworks[*]` {name, framework_hash, iteration, position, task_seed_checkpoints}
    and `run_index`, re-elected on T_train with `pilot.stats`. Falls back to `statistics.per_run_diffs`
    when the summary has no per-framework data, and only if that was computed at S seeds.
    """
    stats = summary.get("statistics") or {}
    clusters = list(stats.get("clusters") or FOLD_1_CLUSTERS)
    stored = stats.get("per_run_diffs")
    have_frameworks = all(
        summary.get(arm) and all(run.get("frameworks") for run in summary[arm])
        for arm in ("l0_runs", "independent_runs"))
    info: dict = {"clusters": clusters}
    if have_frameworks:
        seeds = _seed_keys(summary)
        if len(seeds) < s:
            raise ValueError(f"the pilot summary has {len(seeds)} seeds, fewer than S = {s}")
        keep = seeds[:s]
        l0 = _restrict_runs(summary["l0_runs"], keep, clusters)
        ind = _restrict_runs(summary["independent_runs"], keep, clusters)
        recomputed = compute_pilot_statistics(l0, ind, clusters=clusters, planned_s=s)
        diffs = recomputed["per_run_diffs"]
        info.update(source="per-framework checkpoints (l0_runs, independent_runs), re-elected at S seeds",
                    seeds_used=[int(k) for k in keep], seeds_in_summary=[int(k) for k in seeds],
                    sigma_delta_at_s=recomputed["sigma_delta"])
        if stored is not None and len(seeds) == s:
            for r, row in stored.items():
                for c in clusters:
                    if abs(float(row[c]) - float(diffs[str(r)][c])) > 1e-9:
                        raise ValueError(f"statistics.per_run_diffs[{r}][{c}] does not match the "
                                         "per-framework data; the summary schema has changed")
            info["checked_against_statistics_per_run_diffs"] = True
    elif stored is not None:
        if int(stats.get("s") or 0) != s:
            raise ValueError(f"statistics.per_run_diffs was computed at S = {stats.get('s')}, not {s}, "
                             "and the summary has no per-framework data to recompute it")
        diffs = stored
        info["source"] = "statistics.per_run_diffs"
    else:
        raise ValueError("the pilot summary has neither l0_runs/independent_runs frameworks "
                         "nor statistics.per_run_diffs")
    runs = sorted(diffs, key=int)
    matrix = np.array([[float(diffs[r][c]) for c in clusters] for r in runs], dtype=float)
    if matrix.shape[0] < 2 or matrix.shape[1] < 2:
        raise ValueError(f"need at least 2 runs and 2 clusters, got {matrix.shape}")
    info["runs"] = [int(r) for r in runs]
    return matrix, clusters, info


@dataclass(frozen=True)
class NoiseModel:
    effects: np.ndarray     # a'(c), centred and rescaled, shape (C,)
    residuals: np.ndarray   # lambda * e(r, c), shape (R_p, C)
    components: dict


def noise_model(d: np.ndarray, cluster_spread: str = "deconvolved") -> NoiseModel:
    r_p, n_c = d.shape
    cluster_means = d.mean(axis=0)
    centred = cluster_means - cluster_means.mean()
    residuals = d - cluster_means
    sigma_delta = float(np.std(cluster_means, ddof=1))
    s_e2 = float(np.mean(np.var(d, axis=0, ddof=1)))
    if cluster_spread == "deconvolved":
        tau2 = max(0.0, sigma_delta ** 2 - s_e2 / r_p)
    elif cluster_spread == "raw":
        tau2 = sigma_delta ** 2
    else:
        raise ValueError(cluster_spread)
    pop_var = float(np.mean(centred ** 2))
    scale = math.sqrt(tau2 / pop_var) if pop_var > 0 else 0.0
    lam = math.sqrt(r_p / (r_p - 1))
    return NoiseModel(
        effects=centred * scale,
        residuals=residuals * lam,
        components={
            "pilot_runs": r_p, "pilot_clusters": n_c,
            "pilot_mean_d": float(cluster_means.mean()),
            "sigma_delta": sigma_delta,
            "sd_run_within_cluster": math.sqrt(s_e2),
            "tau_between_cluster": math.sqrt(tau2),
            "cluster_spread": cluster_spread,
        },
    )


# --- the statistics, vectorised ------------------------------------------------------------------

_SIGN_CACHE: dict[int, np.ndarray] = {}


def _signs(g: int) -> np.ndarray:
    """All 2^g sign patterns, shape (2^g, g); bit i of the mask set means +1, as in analysis.stats."""
    if g not in _SIGN_CACHE:
        masks = np.arange(1 << g, dtype=np.int64)[:, None]
        bits = (masks >> np.arange(g, dtype=np.int64)) & 1
        _SIGN_CACHE[g] = np.where(bits == 1, 1.0, -1.0)
    return _SIGN_CACHE[g]


def sign_flip_p(values: np.ndarray, chunk: int = 256) -> np.ndarray:
    """Exact one-sided sign-flip p-values for each row of `values` (N, G)."""
    values = np.atleast_2d(np.asarray(values, dtype=float))
    signs = _signs(values.shape[1])
    out = np.empty(values.shape[0])
    for start in range(0, values.shape[0], chunk):
        block = values[start:start + chunk]
        observed = block.sum(axis=1, keepdims=True)
        flipped = block @ signs.T
        out[start:start + chunk] = (flipped >= observed - SIGN_FLIP_TOL).mean(axis=1)
    return out


def bootstrap_bounds(d: np.ndarray, rng: np.random.Generator, boot_draws: int,
                     cluster_idx: np.ndarray | None = None, run_idx: np.ndarray | None = None,
                     cluster_idx_2l: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """Cluster and two-level bootstrap percentiles for each replicate.

    d is (N, F, R, K): replicate, fold, run, test cluster. Returns q0.95 of the cluster bootstrap (U),
    and q0.025, q0.975, q0.95 of the two-level bootstrap. Index arrays may be passed (tests);
    otherwise they are drawn from `rng`.
    """
    n, f, r, k = d.shape
    g = f * k
    big_d = d.mean(axis=2).reshape(n, g)  # D(g), folds in order
    if cluster_idx is None:
        cluster_idx = rng.integers(0, g, size=(n, boot_draws, g))
    one = np.take_along_axis(big_d[:, None, :], cluster_idx, axis=2).mean(axis=2)
    if run_idx is None:
        run_idx = rng.integers(0, r, size=(n, f, boot_draws, r))
    rebuilt = np.empty((n, boot_draws, f, k))
    for fold in range(f):
        # (N, B, R, K): the drawn runs of this fold, all of its clusters.
        picked = np.take_along_axis(d[:, fold][:, None, :, :], run_idx[:, fold][:, :, :, None], axis=2)
        rebuilt[:, :, fold, :] = picked.mean(axis=2)
    rebuilt = rebuilt.reshape(n, boot_draws, g)
    if cluster_idx_2l is None:
        cluster_idx_2l = rng.integers(0, g, size=(n, boot_draws, g))
    two = np.take_along_axis(rebuilt, cluster_idx_2l, axis=2).mean(axis=2)
    q_one = np.percentile(one, 95.0, axis=1)
    q_two = np.percentile(two, [2.5, 97.5, 95.0], axis=1)
    return {"u": q_one, "low_2l": q_two[0], "high_2l": q_two[1], "u_2l": q_two[2]}


def outcomes(d0: np.ndarray, bounds: dict[str, np.ndarray], theta: float, delta: float = DELTA,
             alpha: float = ALPHA) -> dict[str, np.ndarray]:
    """The plan's decisions for each replicate at true effect theta, from the effect-free draws.

    Every bootstrap mean and fold mean is linear in d, so adding theta to d adds theta to them.
    The sign-flip is recomputed on D(g) + theta.
    """
    n, f, _, k = d0.shape
    big_d = d0.mean(axis=2).reshape(n, f * k) + theta
    p = sign_flip_p(big_d)
    passes = p < alpha
    low, high = bounds["low_2l"] + theta, bounds["high_2l"] + theta
    excludes_0 = ~((low <= 0.0) & (0.0 <= high))
    fold_means = big_d.reshape(n, f, k).mean(axis=2)
    folds_positive = np.all(fold_means > 0.0, axis=1)
    settled = passes & excludes_0 & folds_positive
    no_gain = ~settled & (bounds["u"] + theta < delta) & (bounds["u_2l"] + theta < delta)
    return {"p": p, "sign_flip": passes, "settled": settled, "no_gain": no_gain,
            "unresolved": ~settled & ~no_gain, "u": bounds["u"] + theta, "u_2l": bounds["u_2l"] + theta}


def draw_noise(model: NoiseModel, design: Design, n: int, rng: np.random.Generator) -> np.ndarray:
    """Effect-free d(r, g) for n replicates: shape (n, folds, runs, clusters per fold)."""
    n_runs, n_c = model.residuals.shape
    k = rng.integers(0, n_c, size=(n, design.folds, design.clusters_per_fold))
    r = rng.integers(0, n_runs, size=(n, design.folds, design.runs))
    resid = model.residuals[r[..., :, None], k[..., None, :]]  # (n, F, R, K)
    return model.effects[k][:, :, None, :] + resid


def simulate(model: NoiseModel, design: Design, draws: int, boot_draws: int, seed: int,
             effects=EFFECTS, chunk: int = 25) -> dict:
    if design.g not in G_ALLOWED:
        raise ValueError(f"the analysis accepts G in {G_ALLOWED}, not {design.g}")
    rng = np.random.default_rng(seed)
    keys = ("sign_flip", "settled", "no_gain", "unresolved")
    counts = {theta: {key: 0 for key in keys} for theta in effects}
    u_sum = {theta: 0.0 for theta in effects}
    u2_sum = {theta: 0.0 for theta in effects}
    for start in range(0, draws, chunk):
        m = min(chunk, draws - start)
        d0 = draw_noise(model, design, m, rng)
        bounds = bootstrap_bounds(d0, rng, boot_draws)
        for theta in effects:
            out = outcomes(d0, bounds, theta)
            for key in keys:
                counts[theta][key] += int(out[key].sum())
            u_sum[theta] += float(out["u"].sum())
            u2_sum[theta] += float(out["u_2l"].sum())
    rows = []
    for theta in effects:
        row = {"true_mean_d": float(theta)}
        for key in keys:
            prob = counts[theta][key] / draws
            row[f"p_{key}"] = prob
            row[f"mc_se_{key}"] = math.sqrt(prob * (1 - prob) / draws)
        row["mean_u"] = u_sum[theta] / draws
        row["mean_u_two_level"] = u2_sum[theta] / draws
        rows.append(row)
    return {"design": design.name, "label": design.label(), "folds": design.folds,
            "clusters_per_fold": design.clusters_per_fold, "g": design.g, "r": design.runs,
            "rows": rows}


# --- output --------------------------------------------------------------------------------------

def _effect_label(theta: float) -> str:
    if math.isclose(theta, 0.0):
        return "0"
    if math.isclose(theta, DELTA):
        return f"δ = {DELTA:.3f}"
    if math.isclose(theta, MDE_PLAN):
        return f"{MDE_PLAN:.3f} (the MDE)"
    return f"{theta:.3f}"


def _pct(prob: float) -> str:
    value = 100.0 * prob
    if 0.0 < value < 0.5:
        return "< 1%"
    return f"{value:.0f}%"


def markdown(report: dict) -> str:
    lines = []
    meta = report["meta"]
    comp = meta["noise"]
    for result in report["designs"]:
        lines.append(f"**{result['label']}**, simulated on the per-run pilot data "
                     f"({meta['draws']} draws, {meta['boot_draws']} bootstrap draws, seed {meta['seed']}).")
        lines.append("")
        lines.append("| True mean D | Sign-flip passes | Settled | No gain ≥ δ | Unresolved |")
        lines.append("| --- | --- | --- | --- | --- |")
        for row in result["rows"]:
            lines.append(f"| {_effect_label(row['true_mean_d'])} | {_pct(row['p_sign_flip'])} | "
                         f"{_pct(row['p_settled'])} | {_pct(row['p_no_gain'])} | {_pct(row['p_unresolved'])} |")
        lines.append("")
    worst = max(row[f"mc_se_{k}"] for res in report["designs"] for row in res["rows"]
                for k in ("sign_flip", "settled", "no_gain", "unresolved"))
    lines.append(f"Noise: pilot d(r, c) at S = {meta['s']} ({comp['pilot_runs']} runs x "
                 f"{comp['pilot_clusters']} clusters), σ_Δ = {comp['sigma_delta']:.3f}, within-cluster "
                 f"run SD = {comp['sd_run_within_cluster']:.3f}, between-cluster SD used = "
                 f"{comp['tau_between_cluster']:.3f} ({comp['cluster_spread']}). Runs are shared within a "
                 f"fold. Largest Monte Carlo standard error: {100 * worst:.1f} points.")
    return "\n".join(lines) + "\n"


def run(summary_path: Path, draws: int, boot_draws: int, seed: int, s: int = S_PLANNED,
        cluster_spread: str = "deconvolved", effects=EFFECTS, designs=DESIGNS,
        allow_untracked: bool = False) -> dict:
    if not allow_untracked:
        check_committed(summary_path)
    summary = json.loads(Path(summary_path).read_text(encoding="utf-8"))
    for flag in ("d0_loaded", "t_eval_loaded", "t_test_loaded"):
        if summary.get(flag):
            raise SystemExit(f"power_sim: the pilot summary says {flag} = true; refusing to read it")
    d, clusters, info = pilot_run_differences(summary, s=s)
    model = noise_model(d, cluster_spread)
    started = time.perf_counter()
    results = [simulate(model, design, draws, boot_draws, seed + i, effects)
               for i, design in enumerate(designs)]
    return {
        "meta": {"summary": str(summary_path), "draws": draws, "boot_draws": boot_draws, "seed": seed,
                 "s": s, "alpha": ALPHA, "delta": DELTA, "effects": [float(e) for e in effects],
                 "pilot": info, "noise": model.components,
                 "seconds": round(time.perf_counter() - started, 3)},
        "designs": results,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Power of the RQ1 'settled' rule and the D-5 readings, "
                                            "simulated on the per-run pilot data.")
    p.add_argument("--summary", type=Path, required=True, help="the committed pilot/pilot_summary.json")
    p.add_argument("--draws", type=int, default=DEFAULT_DRAWS, help="simulated studies per design")
    p.add_argument("--boot-draws", type=int, default=BOOTSTRAP_DRAWS,
                   help=f"bootstrap draws per simulated study (plan: {BOOTSTRAP_DRAWS})")
    p.add_argument("--seed", type=int, default=DEFAULT_SEED)
    p.add_argument("--s", type=int, default=S_PLANNED, help="seeds per evaluation (plan: 3)")
    p.add_argument("--cluster-spread", choices=("deconvolved", "raw"), default="deconvolved")
    p.add_argument("--json", type=Path, help="also write the full result as JSON here ('-' for stdout)")
    p.add_argument("--allow-untracked", action="store_true", help="tests only: read an uncommitted file")
    args = p.parse_args(argv)
    if args.draws < 1 or args.boot_draws < 1:
        p.error("--draws and --boot-draws must be positive")
    report = run(args.summary, args.draws, args.boot_draws, args.seed, s=args.s,
                 cluster_spread=args.cluster_spread, allow_untracked=args.allow_untracked)
    if args.json is not None and str(args.json) == "-":
        print(json.dumps(report, indent=2))
        return 0
    print(markdown(report), end="")
    print(f"\n({report['meta']['seconds']:.1f} s)", file=sys.stderr)
    if args.json is not None:
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
