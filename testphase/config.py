"""Fixed values of the test phase (test plan, sections 1, 4 and 10)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from experiment import config as C

REPO = Path(__file__).resolve().parents[1]
PACKAGE = Path(__file__).resolve().parent

SEARCH_ROOT = C.M9_ROOT  # the frozen M9 search root (read only)
M11_ROOT = C.ROOT / "m11"  # everything the test phase writes
ARMS = C.ARMS
RQ4_ARMS = C.RQ4_ARMS
ROLES = ("T_test", "T_train", "T_eval")
ACTIVE_FOLD_SETS = ((1, 2, 3), (1, 2))  # all folds, or folds 1-2 under the D-7 fallback

# Harness v2 for every test-phase L1 run and every scoring job (proposed deviation D-8, 22 Dec
# 2026, before any D0 score): missing values disclosed as None, safe standard-library imports,
# common builtins and `__name__`, module/name in ImportError and NameError feedback, L1's latest
# answer kept whole (older ones cut to 500 characters as in v1), failed code recorded. The M9 search ran v1. See m12/D8_DEVIATION.md.
HARNESS_V2 = True

# e(m; after) of a model whose output is invalid on D1_score or D0 (RQ2 (a)): worse than any
# real forecast. Finite, so the registry JSON stays standard.
E_FAIL = 1e12


def hw1_seeds(s: int) -> tuple[int, ...]:
    """HW-1 uses seeds 9001 ... 9000 + S (test plan, section 1)."""
    return tuple(9000 + k for k in range(1, s + 1))


@dataclass(frozen=True)
class TPConfig:
    root: Path = M11_ROOT
    search_root: Path = SEARCH_ROOT
    r: int = C.R_FIXED
    s: int = C.S_FIXED
    parallel_gate: int = C.PARALLEL_GATE  # L1 inner loops in flight (the 35-wide API limit)
    score_parallel: int = 32  # scoring jobs in flight, outside the LLM slots (set from free -g)
    infra_retries: int = 10
    infra_backoff_s: tuple[float, ...] = (30.0, 60.0, 120.0, 300.0, 600.0, 900.0, 1800.0, 1800.0, 1800.0, 1800.0)
    # Tests only: limit the tasks per role. None (the real value) runs every task of the role.
    tasks_limit: int | None = None
    # RQ2 (a) and (b) need D1_score and D0 of every model of M(L1*, tau, k, last), not only the
    # selected one, on T_test. Always on for the real runs.
    rq2_all_models: bool = True

    def fold_dir(self, fold: int) -> Path:
        return self.root / f"fold{fold}"
