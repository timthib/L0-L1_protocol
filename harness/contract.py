"""One fit per window, then a predict at each origin.

The harness builds both slices. predict receives values strictly before the
origin, plus the timestamp of that origin. fit receives history through
fit_end and nothing after it.

Isolation (F2, design choice C3). Each fit and each predict runs on a fresh
worker thread. A thread's stack starts empty, so the model's frames lead back
(f_back, tracebacks, inspect.stack, pandas.eval(level=...)) only to the small
runner in this module, which holds the model's own method and the one sliced
copy for that call. The full series, the window and every later slice live
only on the calling thread, which the model's stack never contains. Each slice
is built only after the previous call has returned, so no frame anywhere holds
a later slice while model code runs.

What threads cannot stop: process-wide handles such as sys._current_frames(),
gc.get_objects(), a function's __globals__ or raw memory reads. Those are
refused statically by harness.codescan.scan before the code is loaded. See
that module for the list and for what is left.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field

from harness.series import AccessGuard, History, Series, Window


@dataclass
class PredictRecord:
    origin_index: int
    history_end: int
    forecast: list[float]
    guard: AccessGuard


@dataclass
class RollTrace:
    fit_end: int
    fit_length: int
    fit_history: History
    fit_guard: AccessGuard
    predicts: list[PredictRecord] = field(default_factory=list)

    @property
    def fit_calls(self) -> int:
        return 1


def _isolated(method, *args):
    """Call method(*args) on a new thread and return its result or raise its exception.

    The worker's stack holds only `_work`, `method`, `args` and `box`. The caller's
    frames (roll_forward, the referee, the model process) are on another thread.
    """
    box: list = []

    def _work() -> None:
        try:
            box.append((True, method(*args)))
        except BaseException as exc:  # noqa: BLE001  handed back to the caller unchanged
            box.append((False, exc))

    worker = threading.Thread(target=_work, name="l0l1-model", daemon=True)
    worker.start()
    worker.join()
    del worker
    if not box:
        raise RuntimeError("the model call ended without a result")
    ok, value = box.pop()
    if ok:
        return value
    # The exception's traceback holds only worker frames. Clear it before it
    # travels up this thread, so a model that kept a reference to it cannot
    # later follow it into the caller's frames.
    value.__traceback__ = None
    raise value


def _forecast(predict, history: History, origin: int) -> list[float]:
    """Runs on the model thread, so a model-defined __float__ or __iter__ does too."""
    return [float(v) for v in predict(history, origin)]


def roll_forward(
    model: object,
    series: Series,
    window: Window,
    horizon: int,
    *,
    m: int | None = None,
    frequency: str | None = None,
) -> RollTrace:
    """Refit once on this window, then roll forward over its origins."""
    fit_guard = AccessGuard()
    fit_history = series.history(window.fit_end + 1, horizon, fit_guard, m=m, frequency=frequency)
    _isolated(model.fit, fit_history)
    predicts: list[PredictRecord] = []
    for origin in window.origins:
        guard = AccessGuard()
        history = series.history(
            origin.index, horizon, guard, include_origin_time=True, m=m, frequency=frequency
        )
        forecast = _isolated(_forecast, model.predict, history, origin.index)
        predicts.append(PredictRecord(origin.index, history.end_index, forecast, guard))
    return RollTrace(window.fit_end, len(fit_history), fit_history, fit_guard, predicts)
