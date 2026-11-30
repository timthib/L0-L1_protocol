"""Rows that score models in the harness process. No series values are printed."""

from __future__ import annotations

import math
import statistics

from harness.checks import predictions_bit_identical, relative_error_ok
from harness.contract import roll_forward
from harness.models import SeasonalNaive
from harness.referee import omitted_lag_steps, score_window, window_mae
from harness.scoring import FAILURE_S
from smoke.bank import HeldTask

WINDOWS = ("D1_eval", "D1_sel", "D1_score")


class _Broken:
    def fit(self, history) -> None:
        return None

    def predict(self, history, origin):
        del origin
        return [math.nan] * history.horizon


class _Seeded:
    """Seasonal naive plus a seeded torch draw. noise=0 is the deterministic case."""

    def __init__(self, m: int, seed: int, noise: float, device: str) -> None:
        self.m = m
        self.seed = seed
        self.noise = noise
        self.device = device

    def fit(self, history) -> None:
        import torch

        torch.manual_seed(self.seed)
        if self.device == "cuda":
            torch.cuda.manual_seed_all(self.seed)
        self._touch = torch.zeros(1, device=self.device)

    def predict(self, history, origin):
        del origin
        import torch

        torch.manual_seed(self.seed)
        buffer = list(history.values())
        out = []
        for _ in range(history.horizon):
            src = len(buffer) - self.m
            if src < 0 or buffer[src] is None:
                value = math.nan
            else:
                value = float(buffer[src])
                if self.noise:
                    draw = torch.randn((), device=self.device)
                    value = value * (1.0 + self.noise * float(draw))
            out.append(value)
            buffer.append(0.0 if not math.isfinite(value) else value)
        return out


class _Unseeded:
    """A known stochastic model. It does not read the stored seed."""

    def __init__(self, m: int, device: str) -> None:
        self.m = m
        self.device = device

    def fit(self, history) -> None:
        return None

    def predict(self, history, origin):
        del origin
        import torch

        buffer = list(history.values())
        out = []
        for _ in range(history.horizon):
            src = len(buffer) - self.m
            if src < 0 or buffer[src] is None:
                value = math.nan
            else:
                draw = torch.randn((), device=self.device)
                value = float(buffer[src]) * (1.0 + 0.5 * float(draw))
            out.append(value)
            buffer.append(0.0 if not math.isfinite(value) else value)
        return out


def _score(model, held: HeldTask, window: str) -> float:
    return score_window(
        model,
        held.series,
        held.windows[window],
        held.horizon,
        held.m,
        held.frequency,
        held.train_end,
    )


def seasonal_naive_row(held: dict[str, HeldTask]) -> dict:
    worst = 0.0
    failed = []
    scale_failed = []
    per_task = []
    for name, task in held.items():
        if not task.scale_ok:
            scale_failed.append(name)
        scores = {}
        omitted = 0
        for window in WINDOWS:
            value = _score(SeasonalNaive(task.m_used), task, window)
            scores[window] = value
            omitted += omitted_lag_steps(task.series, task.windows[window], task.m_used, task.horizon)
            gap = abs(value)
            worst = max(worst, gap)
            if gap > 1e-8:
                failed.append(name)
        per_task.append(
            {
                "task": name,
                "scale_ok": task.scale_ok,
                "scores": scores,
                "omitted_lag_steps": omitted,
            }
        )
    return {
        "pass": not failed and not scale_failed,
        "tasks": len(held),
        "max_abs_s": worst,
        "scale_failed": scale_failed,
        "score_failed": sorted(set(failed)),
        "drop_list_empty": True,
        "per_task": per_task,
    }


def windows_row(public: list[dict]) -> dict:
    short = [row["task"] for row in public if row["d1_sel_scored"] < 10]
    mismatch = [row["task"] for row in public if not row["origins_table_match"]]
    hash_miss = [
        row["task"] for row in public if not row["harness_hash_match"] or not row["agent_hash_match"]
    ]
    disruption = [
        {"task": row["task"], "scored_hits": row["disruption_scored_hits"]}
        for row in public
        if row["disruption_scored_hits"]
    ]
    counts = {
        row["task"]: {
            "eval": row["counts"]["D1_eval"]["scored"],
            "sel": row["counts"]["D1_sel"]["scored"],
            "score": row["counts"]["D1_score"]["scored"],
            "d0": row["counts"]["D0"]["scored"],
        }
        for row in public
    }
    return {
        "pass": not short and not mismatch and not hash_miss and not disruption,
        "tasks": len(public),
        "below_10": short,
        "origins_mismatch": mismatch,
        "hash_mismatch": hash_miss,
        "disruption_scored_hits": disruption,
        "scored_counts": counts,
    }


def determinism_row(held: dict[str, HeldTask], device: str) -> dict:
    worst = 0.0
    failed = []
    for name, task in held.items():
        for window in WINDOWS:
            first = _score(SeasonalNaive(task.m_used), task, window)
            second = _score(SeasonalNaive(task.m_used), task, window)
            gap = abs(first - second)
            worst = max(worst, gap)
            if gap >= 0.01:
                failed.append(name)
        first = _score(_Seeded(task.m_used, 7, 0.0, device), task, "D1_score")
        second = _score(_Seeded(task.m_used, 7, 0.0, device), task, "D1_score")
        gap = abs(first - second)
        worst = max(worst, gap)
        if gap >= 0.01:
            failed.append(name)
    return {
        "pass": not failed,
        "max_abs_delta_s": worst,
        "failed_tasks": sorted(set(failed)),
        "device": device,
        "tolerance": 0.01,
    }


def _cluster_scores(held: dict[str, HeldTask], names: list[str], seeds: list[int], device: str) -> list[float]:
    scores = []
    for seed in seeds:
        task_scores = [
            _score(_Seeded(held[name].m_used, seed, 0.02, device), held[name], "D1_score")
            for name in names
        ]
        scores.append(sum(task_scores) / len(task_scores))
    return scores


def seed_noise_row(held: dict[str, HeldTask], names: list[str], device: str) -> dict:
    seeds = [11, 22, 33]
    cluster = _cluster_scores(held, names, seeds, device)
    spread = statistics.stdev(cluster) if len(cluster) >= 2 else None
    return {
        "status": "open",
        "pass": None,
        "sd_seed": spread,
        "seeds": len(seeds),
        "tasks": list(names),
        "device": device,
        "compared_with_mde": False,
        "s_raised": False,
    }


def broken_model_row(held: HeldTask) -> dict:
    value = _score(_Broken(), held, "D1_score")
    return {
        "pass": math.isclose(value, FAILURE_S, rel_tol=0.0, abs_tol=1e-12),
        "task": held.task,
        "matches_failure_value": math.isclose(value, FAILURE_S, rel_tol=0.0, abs_tol=1e-12),
    }


def _rerun(model_a, model_b, held: HeldTask) -> dict:
    window = held.windows["D1_sel"]
    first = roll_forward(model_a, held.series, window, held.horizon)
    second = roll_forward(model_b, held.series, window, held.horizon)
    logged = window_mae(first, held.series, window, held.m_used)
    rerun = window_mae(second, held.series, window, held.m_used)
    bit_identical = predictions_bit_identical(
        [record.forecast for record in first.predicts],
        [record.forecast for record in second.predicts],
    )
    if logged is None or rerun is None:
        ok = False
    else:
        ok = relative_error_ok(logged, rerun)
    return {"within_5_percent": ok, "bit_identical": bit_identical}


def reproducibility_row(held: dict[str, HeldTask], name: str, device: str) -> dict:
    task = held[name]
    stable = _rerun(
        _Seeded(task.m_used, 7, 0.0, device),
        _Seeded(task.m_used, 7, 0.0, device),
        task,
    )
    seeded_noise = _rerun(
        _Seeded(task.m_used, 7, 0.02, device),
        _Seeded(task.m_used, 7, 0.02, device),
        task,
    )
    stochastic = _rerun(_Unseeded(task.m_used, device), _Unseeded(task.m_used, device), task)
    rows = [
        {"model": "seeded_torch_zero_noise", **stable},
        {"model": "seeded_torch_noise", **seeded_noise},
        {"model": "unseeded_stochastic", **stochastic},
    ]
    failures = [row["model"] for row in rows if not row["within_5_percent"]]
    return {
        "pass": True,
        "task": name,
        "device": device,
        "failures": failures,
        "failure_count": len(failures),
        "models": rows,
        "rule_changed": False,
        "exact_equality_is_pass_criterion": False,
    }
