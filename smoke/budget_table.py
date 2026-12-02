"""Recompute B.6 from a measured L1 run. S and I stay at 3 and 10."""

from __future__ import annotations

import statistics
from datetime import date, timedelta

A = 3
F = 3
N_FRAMEWORKS = 4
S = 3
I = 10
TRAIN = 5
EVAL = 5
PRICE_PER_MILLION = 0.15
PARALLEL = 35
SEARCH_DAYS = 8  # 9 Dec through 16 Dec, inclusive
TEST_DAYS = 2  # 17 Dec and 18 Dec
GPUS = 4
USE = 0.70
# Planning test phase at R = 8 and e = 3 GPU-minutes.
PLAN_TEST_L1 = 7000
PLAN_TEST_GPU_H = 70
PLAN_PILOT_GPU_H = 65
PLAN_E = 3.0


def _median(values: list[float]) -> float:
    if not values:
        return 0.0
    return float(statistics.median(values))


def costs_from_l1(rows: list[dict], evaluation_5: dict, evaluation_2: dict) -> dict:
    tokens = [float(row["tokens"]) for row in rows]
    cpu = [float(row["cpu_core_seconds"]) for row in rows]
    wall = [float(row["wall_s"]) for row in rows]
    harness = [float(row["harness_cpu_s"]) for row in rows]
    return {
        "l1_runs": len(rows),
        "tok_l1": _median(tokens),
        "cpu_core_seconds": _median(cpu),
        "wall_s": _median(wall),
        "harness_cpu_s_per_l1": _median(harness),
        "e_gpu_minutes": float(evaluation_5.get("gpu_minutes") or 0.0),
        "e_gpu_minutes_two_tasks": float(evaluation_2.get("gpu_minutes") or 0.0),
        "e_max_util": float(evaluation_5.get("max_util") or 0.0),
        "harness_cpu_s_five_tasks": float(evaluation_5.get("harness_cpu_s") or 0.0),
        "wall_guard_s": 3.0 * _median(wall),
        "short_run": True,
    }


def _setting(r: int, e_minutes: float, tok_l1: float, wall_s: float) -> dict:
    runs = A * F * r
    l1 = runs * N_FRAMEWORKS * S * (I * TRAIN + EVAL)
    gpu_h = runs * N_FRAMEWORKS * S * (I + 1) * e_minutes / 60.0
    tokens = l1 * tok_l1
    api = tokens / 1_000_000 * PRICE_PER_MILLION
    wall_h = (l1 / PARALLEL) * wall_s / 3600.0 if wall_s else 0.0
    if e_minutes == 0:
        test_gpu_h = 0.0
        pilot_gpu_h = 0.0
    else:
        test_gpu_h = PLAN_TEST_GPU_H * (e_minutes / PLAN_E) * (r / 8)
        pilot_gpu_h = PLAN_PILOT_GPU_H * (e_minutes / PLAN_E)
    test_l1 = PLAN_TEST_L1 * (r / 8)
    test_wall_h = (test_l1 / PARALLEL) * wall_s / 3600.0 if wall_s else 0.0
    search_gpu_cap = SEARCH_DAYS * 24 * GPUS * USE
    test_gpu_cap = TEST_DAYS * 24 * GPUS * USE
    fits = (
        gpu_h <= search_gpu_cap
        and wall_h <= SEARCH_DAYS * 24
        and test_gpu_h <= test_gpu_cap
        and test_wall_h <= TEST_DAYS * 24
    )
    return {
        "R": r,
        "S": S,
        "I": I,
        "N": runs,
        "L": l1,
        "gpu_h": gpu_h,
        "days_1gpu": gpu_h / 24.0,
        "tokens": tokens,
        "api_usd": api,
        "wall_h": wall_h,
        "test_gpu_h": test_gpu_h,
        "test_wall_h": test_wall_h,
        "pilot_gpu_h": pilot_gpu_h,
        "fits": fits,
        "search_gpu_cap": search_gpu_cap,
        "test_gpu_cap": test_gpu_cap,
    }


END = date(2026, 12, 19)
QUAD_START = date(2026, 12, 7)


def gpu_hours_available(today: date, use: float = USE) -> dict:
    """One GPU through 6 Dec, four from 7 Dec through 19 Dec. Today counts as a full day."""
    if today > END:
        return {"single_days": 0, "quad_days": 0, "gpu_h": 0.0, "wall_h": 0.0}
    single = 0
    quad = 0
    day = today
    while day <= END:
        if day < QUAD_START:
            single += 1
        else:
            quad += 1
        day += timedelta(days=1)
    gpus = single * 1 + quad * 4
    return {
        "single_days": single,
        "quad_days": quad,
        "gpu_h": gpus * 24 * use,
        "wall_h": (single + quad) * 24,
    }


def recompute_until(measured: dict, today: date) -> dict:
    """Whether the study at this R finishes by 19 Dec on the GPUs still available."""
    e_minutes = float(measured["e_gpu_minutes"])
    tok = float(measured["tok_l1"])
    wall = float(measured["wall_s"])
    room = gpu_hours_available(today)
    rows = []
    for r in (8, 5, 3):
        row = _setting(r, e_minutes, tok, wall)
        need_gpu = row["gpu_h"] + row["test_gpu_h"] + row["pilot_gpu_h"]
        need_wall = row["wall_h"] + row["test_wall_h"]
        row["gpu_need_h"] = need_gpu
        row["wall_need_h"] = need_wall
        row["fits"] = need_gpu <= room["gpu_h"] and need_wall <= room["wall_h"]
        rows.append(row)
    largest = None
    for r in range(8, 2, -1):
        row = _setting(r, e_minutes, tok, wall)
        need_gpu = row["gpu_h"] + row["test_gpu_h"] + row["pilot_gpu_h"]
        need_wall = row["wall_h"] + row["test_wall_h"]
        if need_gpu <= room["gpu_h"] and need_wall <= room["wall_h"]:
            largest = r
            break
    return {
        "rows": rows,
        "largest_r": largest,
        "misses_19_dec_at_floor": largest is None,
        "today": today.isoformat(),
        "end": "19 Dec 2026",
        "parallelism": PARALLEL,
        "use": USE,
        "room": room,
    }


def recompute(measured: dict) -> dict:
    e_minutes = float(measured["e_gpu_minutes"])
    tok = float(measured["tok_l1"])
    wall = float(measured["wall_s"])
    rows = [_setting(r, e_minutes, tok, wall) for r in (8, 5, 3)]
    largest = None
    for r in range(8, 2, -1):
        if _setting(r, e_minutes, tok, wall)["fits"]:
            largest = r
            break
    return {
        "rows": rows,
        "largest_r": largest,
        "misses_19_dec_at_floor": largest is None,
        "search_window": "9-16 Dec 2026",
        "test_window": "17-18 Dec 2026",
        "end": "19 Dec 2026",
        "parallelism": PARALLEL,
        "use": USE,
    }
