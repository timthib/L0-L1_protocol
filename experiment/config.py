"""Fixed values of the M9 search, and the tiny pre-launch variant.

Every number here is from methodology.md (B.1, B.6, model registry, D-1/D-2) and the M6/M7
records. R, S, I, temperature and the caps are not command-line options: the full launch reads R
and S from the hashed plan and refuses if they differ from these.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path

from agents.llm import PINNED_MODEL, TEMPERATURE
from data.lib.windows import D0_START

UTC = timezone.utc

ROOT = Path("/share/timotheethibault-local/l0l1")
M9_ROOT = ROOT / "m9-runs"
TINY_ROOT = ROOT / "m9-tiny"

ARMS: tuple[str, ...] = ("l0", "no_feedback", "independent")
# B.2 fold table: (T_train, T_eval, T_test) groups.
FOLDS: dict[int, tuple[str, str, str]] = {1: ("A", "B", "C"), 2: ("B", "C", "A"), 3: ("C", "A", "B")}
# RQ4 compares these two arms over outer iterations (B.4); independent sampling has no RQ4 curve.
RQ4_ARMS: frozenset[str] = frozenset({"l0", "no_feedback"})

# Decided and fixed (D-2, settled note of 10 Dec 2026).
R_FIXED = 8
S_FIXED = 3
I_FIXED = 5  # methodology D-4 (17 Dec 2026): I = 5 for every arm
N_FIXED = 4  # frameworks per outer iteration; the pilot and B_run use n = 4
N_E_FIXED = 4
TEMPERATURE_FIXED = 0.7

# B.6: per-L1-run caps (M6), the hang guard, and B_run at n = n_E = 4, S = 3, I = I_FIXED (5, D-4).
LLM_TOKEN_CAP = 62_000
GPU_SECOND_CAP = 72.0
CPU_SECOND_CAP = 1306.0
HANG_GUARD_S = 380.218
# Rerun (audit 22 Dec, F1/F4): one L1 harness for check, sel and score. The M9 search ran v1.
HARNESS_V2 = True
# One fit plus every predict of the D1_eval check under v2 is V2_CHECK_TIMEOUT_S (agents/l1.py).
# Scoring refits about five times inside HANG_GUARD_S, so a model must fit well under a fifth of
# it; L1 is told this number.
L0_TOKENS_IN_B_RUN = 100_000
TOK_L1 = 30_904
PARALLEL_GATE = 35
GPU_COUNT = 8
L0_CALL_CAP = 500
INDEPENDENT_BATCH_CAP = 60  # safety stop; the paired spend or B_run ends it long before

# Model registry: the pinned LLM, its published cutoff (official wording) and the source.
PINNED_LLM = {
    "model_id": PINNED_MODEL,
    "provider": "Alibaba Model Studio (Singapore)",
    "cutoff_wording": "some data collected approximately no later than May 2025",
    "cutoff_month": "2025-05",
    "cutoff_url": (
        "https://cdn.deepseek.com/policies/"
        "DeepSeek_Template_for_the_Public_Summary_of_Training_Content_for_GeneralPurpose_AI_model.pdf"
    ),
}

# B.6 timing basis for the estimate (595.157 s per L1 run, 35 wide; observed $0.38 / M tokens).
INNER_WALL_S = 193.803
SCORE_WALL_S = 401.354
PRICE_OBSERVED_PER_M = 0.38
PRICE_PLANNED_PER_M = 0.15


class ConfigError(RuntimeError):
    pass


def b_run(n: int, n_e: int, s: int, outer_i: int, tasks_per_bank: int = 5) -> dict:
    """B.6: per-L1 caps x (I*n*S*|T_train| + n_E*S*|T_eval|) L1 runs, plus L0 tokens."""
    l1_runs = outer_i * n * s * tasks_per_bank + n_e * s * tasks_per_bank
    return {
        "l1_runs": l1_runs,
        "tokens": LLM_TOKEN_CAP * l1_runs + L0_TOKENS_IN_B_RUN,
        "gpu_seconds": GPU_SECOND_CAP * l1_runs,
        "cpu_core_seconds": CPU_SECOND_CAP * l1_runs,
    }


def run_seeds(fold: int, run_index: int, s: int) -> tuple[int, ...]:
    """seed = 1000*fold + 100*run + k (test plan, section 1); shared by the three arms of a run."""
    if not (1 <= fold <= 3 and 1 <= run_index <= 9 and 1 <= s <= 99):
        raise ValueError("seed rule covers folds 1-3, runs 1-9, S up to 99")
    return tuple(1000 * fold + 100 * run_index + k for k in range(1, s + 1))


@dataclass(frozen=True)
class StudyConfig:
    mode: str = "full"  # "full" or "tiny"
    root: Path = M9_ROOT
    r: int = R_FIXED
    s: int = S_FIXED
    outer_i: int = I_FIXED
    n: int = N_FIXED
    n_e: int = N_E_FIXED
    folds: tuple[int, ...] = (1, 2, 3)
    arms: tuple[str, ...] = ARMS
    run_indices: tuple[int, ...] | None = None  # None = 1..r
    tasks_per_bank: int | None = None  # None = all 5; tiny limits it
    parallel_gate: int = PARALLEL_GATE
    score_parallel: int = 32
    max_concurrent_runs: int = 24
    # An API outage or billing stop is waited out (about 2.3 h in all) before a run gives up;
    # the next launch then resumes it. Short outages heal without anyone at the keyboard.
    infra_retries: int = 10
    infra_backoff_s: tuple[float, ...] = (30.0, 60.0, 120.0, 300.0, 600.0, 900.0, 1800.0, 1800.0, 1800.0, 1800.0)
    b_run: dict = field(default_factory=lambda: b_run(N_FIXED, N_E_FIXED, S_FIXED, I_FIXED))

    @property
    def runs(self) -> tuple[int, ...]:
        return self.run_indices if self.run_indices is not None else tuple(range(1, self.r + 1))

    def seeds(self, fold: int, run_index: int) -> tuple[int, ...]:
        # Tiny keeps the per-run rule and takes its first S seeds.
        return run_seeds(fold, run_index, self.s)

    def run_id(self, fold: int, arm: str, run_index: int) -> str:
        prefix = "m9" if self.mode == "full" else "m9tiny"
        return f"{prefix}-f{fold}-{arm}-r{run_index}"


def full_config(**overrides) -> StudyConfig:
    cfg = StudyConfig(**overrides)
    check_fixed(cfg)
    return cfg


def tiny_config(root: Path = TINY_ROOT, fold: int = 1, **overrides) -> StudyConfig:
    """1 run per arm, 1 fold, I = 1, n = n_E = 2, S = 1, 2 tasks per bank.

    About 25 L1 runs (~0.8M tokens, well under $1). Same code path as the full launch.
    """
    base = dict(
        mode="tiny",
        root=root,
        r=1,
        s=1,
        outer_i=1,
        n=2,
        n_e=2,
        folds=(fold,),
        tasks_per_bank=2,
        max_concurrent_runs=3,
    )
    base.update(overrides)
    return StudyConfig(**base)


def check_fixed(cfg: StudyConfig) -> None:
    """The full launch runs at the decided values only (D-2: no change after the hash)."""
    wrong = {
        name: (getattr(cfg, name), want)
        for name, want in (("r", R_FIXED), ("s", S_FIXED), ("outer_i", I_FIXED), ("n", N_FIXED),
                           ("n_e", N_E_FIXED))
        if getattr(cfg, name) != want
    }
    if cfg.folds != (1, 2, 3) or cfg.arms != ARMS or cfg.tasks_per_bank is not None:
        wrong["scope"] = (cfg.folds, cfg.arms, cfg.tasks_per_bank)
    if wrong:
        raise ConfigError(f"the full launch must use the fixed values; differs: {wrong}")


def check_pinned_llm() -> dict:
    """Model registry gate: published cutoff strictly before D0, temperature 0.7."""
    if TEMPERATURE != TEMPERATURE_FIXED:
        raise ConfigError(f"agents.llm.TEMPERATURE is {TEMPERATURE}, the study fixes 0.7")
    for key in ("model_id", "cutoff_wording", "cutoff_month", "cutoff_url"):
        if not PINNED_LLM.get(key):
            raise ConfigError(f"pinned LLM record has no {key}: the run does not start")
    year, month = (int(x) for x in PINNED_LLM["cutoff_month"].split("-"))
    # A month-level cutoff counts as the last day of that month.
    next_month = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=UTC)
    if next_month > D0_START:
        raise ConfigError("the pinned LLM's cutoff is not strictly before 2025-07-01")
    return dict(PINNED_LLM, temperature=TEMPERATURE)


def with_overrides(cfg: StudyConfig, **kw) -> StudyConfig:
    return replace(cfg, **kw)
