"""Best-so-far checkpoint scoring (methodology step 4), for the search scorer.

The M7 pilot's `pilot.runner.score_l1_checkpoints` scores only the L1 run's final passing model
and copies that score to every checkpoint at or after the first passing iteration. The protocol
says: at checkpoint c, take every model built up to iteration t(c), select the best on D1_sel,
score that one on D1_score. Those agree only when the last model is also the best on D1_sel at
every checkpoint.

This module implements the protocol rule. It needs each iteration's passing model, which
`smoke/agent_entry.py` records only when the job sets `record_iteration_code` (off in the pilot).
The pilot scorer is not changed, so the running seed chain keeps one scoring rule across all of
its seeds. Using this for the search, and whether to rescore the pilot, is open question
Q-M8-SCORING.

Cost note: the protocol scores every model on D1_sel. With one passing model per iteration that
is up to T_1 scoring jobs per L1 run instead of one (identical code is cached), which feeds the
B.6 wall fit (open question Q-M8-WALL).
"""

from __future__ import annotations

import statistics
from typing import Callable

from harness.checkpoints import checkpoint_iterations
from harness.referee import empty_run_checkpoint_scores
from harness.scoring import FAILURE_S
from harness.selection import Candidate, select_one

# score_fn(code) -> {"s_sel": float, "s_score": float, "s_eval": float, "error": str, ...}
ScoreFn = Callable[[str], dict]


def _models(iterations: list[dict], completed: int) -> list[tuple[int, str]]:
    out = []
    for idx, item in enumerate(iterations[:completed], start=1):
        if item.get("check") != "pass":
            continue
        code = str(item.get("code") or "")
        if not code.strip():
            if "code" not in item:
                raise ValueError("iteration records carry no code; run L1 with record_iteration_code")
            continue
        out.append((int(item.get("iteration") or idx), code))
    return out


def best_so_far_checkpoints(iterations: list[dict], completed: int, score_fn: ScoreFn) -> dict:
    """Checkpoint scores by the protocol rule.

    A model whose scoring failed (error, or s_sel at the failure value) is still a candidate with
    its failure s_sel; a real model beats it. A checkpoint with no passing model scores −log 2.
    Ties within 1e-6 on D1_sel go to the earlier iteration (costs are equal here).
    """
    if completed <= 0 or not iterations:
        cps = empty_run_checkpoint_scores(0)
        return {"checkpoints": cps, "checkpoint_indices": [], "selected_iterations": [],
                "checkpoint_mean": float(statistics.fmean(cps)), "models_scored": 0, "errors": []}

    models = _models(iterations, completed)
    scored: dict[int, dict] = {}
    errors: set[str] = set()
    for it, code in models:
        res = score_fn(code)
        scored[it] = res
        if res.get("error"):
            errors.add(f"score:{res['error']}")

    indices = checkpoint_iterations(completed)
    cps: list[float] = []
    chosen: list[int | None] = []
    for tc in indices:
        pool = [
            Candidate(id=str(it), score=float(scored[it].get("s_sel", FAILURE_S)), cost=0.0,
                      iteration=it, position=0, payload=float(scored[it].get("s_score", FAILURE_S)))
            for it, _ in models if it <= tc
        ]
        best = select_one(pool)
        if best is None:
            cps.append(FAILURE_S)
            chosen.append(None)
        else:
            cps.append(float(best.payload))  # type: ignore[arg-type]
            chosen.append(best.iteration)
    last = chosen[-1] if chosen else None
    return {
        "checkpoints": cps,
        "checkpoint_indices": indices,
        "selected_iterations": chosen,
        "checkpoint_mean": float(statistics.fmean(cps)),
        "s_sel": float(scored[last]["s_sel"]) if last else FAILURE_S,
        "s_eval": float(scored[last].get("s_eval", FAILURE_S)) if last else FAILURE_S,
        "s_score": cps[-1],
        "models_scored": len(models),
        "errors": sorted(errors),
    }


def legacy_pilot_checkpoints(iterations: list[dict], completed: int, final_s_score: float) -> list[float]:
    """The M7 pilot rule, for comparison: final model's score from the first passing iteration on."""
    first = next((i for i, it in enumerate(iterations[:completed], start=1) if it.get("check") == "pass"), None)
    out = []
    for tc in checkpoint_iterations(completed):
        ok = first is not None and tc >= first and final_s_score != FAILURE_S
        out.append(final_s_score if ok else FAILURE_S)
    return out or [FAILURE_S]
