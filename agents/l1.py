"""L1's tool loop.

get_train, get_eval, task_spec, and submit_model. The check on D1_eval
returns pass or fail. It does not return a score. Thirty calls per
iteration. Ten minutes per fit.
"""

from __future__ import annotations

import math
import multiprocessing as mp

from harness.checks import output_valid
from harness.contract import roll_forward
from harness.series import Series, Window

TOOL_CALL_LIMIT = 30
FIT_TIMEOUT_S = 600
TOOLS = ("task_spec", "get_train", "get_eval", "submit_model")


class ToolLimit(Exception):
    pass


class SubmittedModel:
    def __init__(self, fit, predict) -> None:
        self._fit = fit
        self._predict = predict

    def fit(self, history) -> None:
        self._fit(history)

    def predict(self, history, origin):
        return self._predict(history, origin)


def load_submitted(code: str) -> SubmittedModel:
    """Build fit and predict from the submitted source. No imports, no files."""
    safe = {
        "range": range,
        "len": len,
        "int": int,
        "float": float,
        "list": list,
        "None": None,
        "True": True,
        "False": False,
    }
    namespace = {"__builtins__": safe, "math": math}
    exec(code, namespace)  # noqa: S102  the source is the submitted model
    fit = namespace.get("fit")
    predict = namespace.get("predict")
    if not callable(fit) or not callable(predict):
        raise ValueError("submit_model needs fit and predict")
    return SubmittedModel(fit, predict)


def _check_worker(code: str, values: list, timestamps: list, fit_end: int, origins: list, horizon: int, queue) -> None:
    try:
        model = load_submitted(code)
        series = Series(values, timestamps)
        window = Window("D1_eval", fit_end, tuple(origins))
        trace = roll_forward(model, series, window, horizon)
        queue.put("pass" if output_valid(trace, window, horizon) else "fail")
    except Exception:
        queue.put("fail")


def check_on_eval(
    code: str,
    series: Series,
    window: Window,
    horizon: int,
    timeout_s: float = FIT_TIMEOUT_S,
) -> str:
    """Fit and require H finite values on D1_eval. The result is pass or fail."""
    if window.name != "D1_eval":
        raise ValueError("submit_model is checked on D1_eval")
    ctx = mp.get_context("fork")
    queue = ctx.Queue()
    proc = ctx.Process(
        target=_check_worker,
        args=(
            code,
            list(series.values),
            list(series.timestamps),
            window.fit_end,
            list(window.origins),
            horizon,
            queue,
        ),
    )
    proc.start()
    proc.join(timeout_s)
    if proc.is_alive():
        proc.kill()
        proc.join()
        return "fail"
    if queue.empty():
        return "fail"
    status = queue.get()
    return status if status in {"pass", "fail"} else "fail"


class ToolSession:
    """One L1 iteration. The payload has train, eval, and task_spec only."""

    def __init__(self, payload: dict, series: Series, eval_window: Window, horizon: int, timeout_s: float = FIT_TIMEOUT_S) -> None:
        self.payload = payload
        self.series = series
        self.eval_window = eval_window
        self.horizon = horizon
        self.timeout_s = timeout_s
        self.calls = 0
        self.submitted: list[dict] = []

    def handle(self, request: dict) -> dict:
        self.calls += 1
        if self.calls > TOOL_CALL_LIMIT:
            return {"ok": False, "error": "tool_limit"}
        tool = request.get("tool")
        if tool not in TOOLS:
            return {"ok": False, "error": "unknown_tool"}
        if tool == "task_spec":
            return {"ok": True, "result": self.payload["task_spec"]}
        if tool == "get_train":
            return {"ok": True, "result": self.payload["train"]}
        if tool == "get_eval":
            return {"ok": True, "result": self.payload["eval"]}
        code = request.get("code")
        if not isinstance(code, str) or not code.strip():
            return {"ok": True, "result": {"status": "fail"}}
        status = check_on_eval(code, self.series, self.eval_window, self.horizon, self.timeout_s)
        if status == "pass":
            self.submitted.append({"code": code, "status": status})
        return {"ok": True, "result": {"status": status}}
