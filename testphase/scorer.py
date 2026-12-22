"""Test-phase scoring jobs. On the server this module runs as uid 999 in a 2-core, 4 GB scope,
like `agents.modelproc`; in tests and in the synthetic rehearsal it runs in-process.

    echo '<job json>' | python -m testphase.scorer

A job is {"op", "model", "series", "horizon", "train_end", "task": {"m", "frequency"}, "windows"}.
Ops:
- "eval" / "sel": s on D1_eval / D1_sel (one refit on the window, no checks), as in step 4a.
- "score": the three harness checks on D1_sel, then s on D1_score (methodology, "Harness checks
  before scoring"). Also returns whether the checks passed and the model's MAE on D1_score, for
  the pooled error of RQ2 (a).
- "d0": s on the window called "d0". In the D0 batch that window is D0, fit on all of D1 minus
  the gap (`data/lib/windows.py`); in the T_eval rehearsal it is D1_score standing in for D0.
  No checks: they were run on D1_sel when the model was scored on D1_score.
"model" is {"code": "..."} (a model L1 submitted), {"builtin": "gbm", "point": i} (the fixed
grid, `harness/gbm.py`), or {"builtin": "hw1", "name": ..., "ranked": {...}} (`harness/hw1.py`).

The numbers are the harness's: `score_detail` follows `harness.referee.score_window` line by line
and `checks_detail` follows `harness.referee.score_after_checks` (tests assert equality). The
reply holds scores, counts and error class names only, never a series value.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime

from harness.checks import leakage_free, predictions_bit_identical, relative_error_ok
from harness.contract import roll_forward
from harness.models import SeasonalNaive
from harness.referee import _horizon_ok, account_window, seasonal_lag, window_mae, _finite
from harness.scoring import FAILURE_S, choose_m, score_from_mae
from harness.series import Origin, Series, Window

OPS = ("eval", "sel", "score", "d0")


# --- payloads ----------------------------------------------------------------------------------

def series_payload(series: Series) -> dict:
    stamps = []
    for value in series.timestamps:
        stamps.append({"__dt__": value.isoformat()} if isinstance(value, datetime) else value)
    return {"values": [None if v is None else float(v) for v in series.values], "timestamps": stamps}


def window_payload(window: Window) -> dict:
    return {"name": window.name, "fit_end": int(window.fit_end),
            "origins": [{"index": int(o.index), "scored": bool(o.scored)} for o in window.origins]}


def decode_series(payload: dict) -> Series:
    stamps = []
    for item in payload["timestamps"]:
        if isinstance(item, dict) and "__dt__" in item:
            stamps.append(datetime.fromisoformat(item["__dt__"]))
        else:
            stamps.append(item)
    return Series(list(payload["values"]), stamps)


def decode_window(payload: dict) -> Window:
    origins = tuple(Origin(int(o["index"]), bool(o["scored"])) for o in payload["origins"])
    return Window(str(payload["name"]), int(payload["fit_end"]), origins)


# --- models ------------------------------------------------------------------------------------

def build_model(spec: dict, m: int, frequency: str):
    if "code" in spec:
        from agents.l1 import load_submitted
        from testphase.config import HARNESS_V2

        model = load_submitted(str(spec["code"]), v2=HARNESS_V2)
        if HARNESS_V2:
            # Seeded exactly as the search scores it (agents/modelproc.py), so a model elected
            # under v2 is scored the same way on the test windows.
            from agents.modelproc import _Seeded

            return _Seeded(model, 0)
        return model
    kind = spec.get("builtin")
    if kind == "gbm":
        from harness.gbm import GRID, DirectLightGBM

        return DirectLightGBM(GRID[int(spec["point"])], m, frequency)
    if kind == "hw1":
        from harness.hw1 import build_member

        ranked = spec.get("ranked")
        if ranked is None:
            return build_member(str(spec["name"]), m, frequency)
        return build_member(str(spec["name"]), m, frequency, D1_eval=dict(ranked))
    raise ValueError("unknown model spec")


# --- the harness rules, with the details the test phase also needs -------------------------------

def scoreable_count(series: Series, window: Window, m: int, horizon: int) -> int:
    """Steps account_window averages over: scored origin, finite target, finite seasonal lag.
    Depends on the series only, so it is the same for every model of a task."""
    count = 0
    for origin in window.origins:
        if not origin.scored:
            continue
        prefix = series.values[: origin.index]
        for step in range(horizon):
            index = origin.index + step
            target = series.values[index] if index < len(series.values) else None
            if _finite(target) and _finite(seasonal_lag(prefix, m, step)):
                count += 1
    return count


def score_detail(model, series: Series, window: Window, horizon: int, m: int, frequency: str,
                 train_end: int) -> dict:
    """`harness.referee.score_window`, plus validity, the model MAE and its step count."""
    train = series.values[: train_end + 1]
    used_m, scale, _note = choose_m(train, m, frequency)
    out = {"s": FAILURE_S, "valid": False, "mae_sum": None, "mae_count": 0, "fit_length": None,
           "scale": scale, "error": ""}
    if scale is None:
        out["error"] = "TaskDropped"
        return out
    try:
        trace = roll_forward(model, series, window, horizon, m=m, frequency=frequency)
    except Exception as exc:  # noqa: BLE001 - the class name only; a message can echo a value
        out["error"] = type(exc).__name__
        return out
    out["fit_length"] = int(trace.fit_length)
    if not _horizon_ok(trace, window, horizon):
        out["error"] = "invalid_output"
        return out
    model_mae, _omitted = account_window(trace, series, window, used_m)
    if model_mae is None:
        out["error"] = "invalid_output"
        return out
    count = scoreable_count(series, window, used_m, horizon)
    out.update(valid=True, mae_sum=float(model_mae) * count, mae_count=count)
    baseline = roll_forward(SeasonalNaive(used_m), series, window, horizon)
    naive_mae, _naive_omitted = account_window(baseline, series, window, used_m)
    if naive_mae is None:
        out.update(error="naive_invalid")
        return out
    if model_mae == 0.0 and naive_mae == 0.0:
        out["s"] = 0.0
        return out
    if naive_mae <= 0:
        out.update(error="naive_zero")
        return out
    out["s"] = float(score_from_mae(model_mae, naive_mae))
    return out


def checks_detail(first, second, series: Series, sel: Window, horizon: int, m: int, frequency: str,
                  train_end: int) -> tuple[bool, bool, str]:
    """The check part of `harness.referee.score_after_checks`: (passed, bit_identical, error)."""
    used_m, _scale, _note = choose_m(series.values[: train_end + 1], m, frequency)
    try:
        one = roll_forward(first, series, sel, horizon, m=m, frequency=frequency)
        two = roll_forward(second, series, sel, horizon, m=m, frequency=frequency)
    except Exception as exc:  # noqa: BLE001
        return False, False, type(exc).__name__
    bit_identical = predictions_bit_identical([r.forecast for r in one.predicts], [r.forecast for r in two.predicts])
    logged = window_mae(one, series, sel, used_m)
    rerun_error = window_mae(two, series, sel, used_m)
    valid = _horizon_ok(one, sel, horizon) and _horizon_ok(two, sel, horizon)
    stable = logged is not None and rerun_error is not None and relative_error_ok(logged, rerun_error)
    clean = leakage_free(one, sel) and leakage_free(two, sel)
    if not valid:
        return False, bit_identical, "check_invalid"
    if not stable:
        return False, bit_identical, "check_rerun"
    if not clean:
        return False, bit_identical, "check_leakage"
    return True, bit_identical, ""


def failed(op: str, error: str) -> dict:
    if op in ("eval", "sel"):
        return {"s": FAILURE_S, "valid": False, "error": error}
    if op == "score":
        return {"s_score": FAILURE_S, "checks_passed": False, "bit_identical": False, "valid": False,
                "mae_sum": None, "mae_count": 0, "error": error}
    return {"s_d0": FAILURE_S, "valid": False, "mae_sum": None, "mae_count": 0, "fit_length": None,
            "scale": None, "error": error}


def run_job(job: dict) -> dict:
    op = job["op"]
    if op not in OPS:
        raise ValueError("unknown test-phase scoring op")
    series = decode_series(job["series"])
    horizon = int(job["horizon"])
    m = int(job["task"]["m"])
    frequency = str(job["task"]["frequency"])
    train_end = int(job["train_end"])
    windows = {name: decode_window(w) for name, w in job["windows"].items()}
    spec = job["model"]

    def fresh():
        return build_model(spec, m, frequency)

    try:
        if op in ("eval", "sel"):
            d = score_detail(fresh(), series, windows[op], horizon, m, frequency, train_end)
            return {"s": d["s"], "valid": d["valid"], "error": d["error"]}
        if op == "score":
            first, second = fresh(), fresh()
            passed, bit_identical, err = checks_detail(first, second, series, windows["sel"], horizon, m,
                                                       frequency, train_end)
            if not passed:
                return dict(failed(op, err), bit_identical=bit_identical)
            # Refit the same instance once on the scoring window, as the harness does.
            d = score_detail(first, series, windows["score"], horizon, m, frequency, train_end)
            return {"s_score": d["s"], "checks_passed": True, "bit_identical": bit_identical,
                    "valid": d["valid"], "mae_sum": d["mae_sum"], "mae_count": d["mae_count"],
                    "error": d["error"]}
        d = score_detail(fresh(), series, windows["d0"], horizon, m, frequency, train_end)
        return {"s_d0": d["s"], "valid": d["valid"], "mae_sum": d["mae_sum"], "mae_count": d["mae_count"],
                "fit_length": d["fit_length"], "scale": d["scale"], "error": d["error"]}
    except Exception as exc:  # noqa: BLE001 - e.g. the model code does not load
        return failed(op, type(exc).__name__)


def main() -> int:
    job = json.loads(sys.stdin.read())
    saved = sys.stdout
    sys.stdout = open(os.devnull, "w")  # a model's prints never reach the reply
    try:
        result = run_job(job)
    finally:
        sys.stdout.close()
        sys.stdout = saved
    saved.write(json.dumps(result) + "\n")
    saved.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
