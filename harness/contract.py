"""One fit per window, then a predict at each origin.

The harness builds both slices. predict receives values strictly before the
origin, plus the timestamp of that origin. fit receives history through
fit_end and nothing after it.

Isolation (F2, design choice C3). Each fit and each predict runs on a separate
model thread (one per process). Its stack starts empty, so the model's frames lead back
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


class _ModelThread:
    """One long-lived thread per process that runs every model call.

    One thread, not one per call: libgomp (LightGBM, torch, sklearn) keeps a thread
    pool per calling thread, and pools of several threads compete for the cores.
    A fresh thread per call made a LightGBM fit about 10x slower (0.03 s -> 0.32 s).
    All model work now runs on this one thread, so there is one pool.

    The thread's own frame holds the inbox and the job being run, and nothing else.
    The caller puts one job, waits for its result, and only then builds the next slice.
    """

    def __init__(self) -> None:
        import queue

        self._lock = threading.Lock()
        self._inbox: queue.SimpleQueue = queue.SimpleQueue()
        self._outbox: queue.SimpleQueue = queue.SimpleQueue()
        self._pid = None
        self._thread = None

    def _ensure(self) -> None:
        import os

        # A forked child inherits this object but not the thread.
        if self._thread is None or self._pid != os.getpid() or not self._thread.is_alive():
            import queue

            self._inbox = queue.SimpleQueue()
            self._outbox = queue.SimpleQueue()
            self._pid = os.getpid()
            self._thread = threading.Thread(
                target=_serve, args=(self._inbox, self._outbox), name="l0l1-model", daemon=True
            )
            self._thread.start()

    def call(self, method, args):
        with self._lock:
            self._ensure()
            self._inbox.put((method, args))
            return self._outbox.get()


def _serve(inbox, outbox) -> None:
    while True:
        job = inbox.get()
        try:
            outbox.put((True, job[0](*job[1])))
        except BaseException as exc:  # noqa: BLE001  handed back to the caller unchanged
            outbox.put((False, exc))
        del job


_MODEL_THREAD = _ModelThread()


def _isolated(method, *args):
    """Call method(*args) on the model thread and return its result or raise its exception.

    The model thread's stack holds only `_serve` and the current job. The caller's
    frames (roll_forward, the referee, the model process) are on another thread.
    """
    ok, value = _MODEL_THREAD.call(method, args)
    if ok:
        return value
    # The exception's traceback holds only model-thread frames. Clear it before it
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
