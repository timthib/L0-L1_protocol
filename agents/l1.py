"""L1's tool loop.

get_train, get_eval, task_spec, and submit_model. The check on D1_eval
returns pass or fail. It does not return a score. Thirty calls per
iteration. Ten minutes per fit.
"""

from __future__ import annotations

from harness.series import Series, Window

TOOL_CALL_LIMIT = 30
FIT_TIMEOUT_S = 600
TOOLS = ("task_spec", "get_train", "get_eval", "submit_model")
PINNED_IMPORTS = frozenset(
    {"numpy", "pandas", "scipy", "sklearn", "statsmodels", "lightgbm", "torch"}
)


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


def _pinned_import(name, globals=None, locals=None, fromlist=(), level=0):
    """Import a pinned library. Anything else, including lightgbm when absent, fails closed."""
    if level:
        raise ImportError(name)
    root = name.split(".", 1)[0]
    if root not in PINNED_IMPORTS:
        raise ImportError(root)
    return __import__(name, globals, locals, fromlist, level)


def load_submitted(code: str) -> SubmittedModel:
    """Build fit and predict. Pinned libraries import; other modules do not."""
    safe = {
        "__import__": _pinned_import,
        "__build_class__": __build_class__,
        "range": range,
        "len": len,
        "int": int,
        "float": float,
        "str": str,
        "bool": bool,
        "list": list,
        "tuple": tuple,
        "dict": dict,
        "set": set,
        "abs": abs,
        "min": min,
        "max": max,
        "sum": sum,
        "round": round,
        "enumerate": enumerate,
        "zip": zip,
        "map": map,
        "filter": filter,
        "sorted": sorted,
        "reversed": reversed,
        "any": any,
        "all": all,
        "isinstance": isinstance,
        "callable": callable,
        "iter": iter,
        "next": next,
        "None": None,
        "True": True,
        "False": False,
        "ValueError": ValueError,
        "TypeError": TypeError,
        "ZeroDivisionError": ZeroDivisionError,
        "StopIteration": StopIteration,
        "Exception": Exception,
    }
    namespace = {"__builtins__": safe}
    exec(code, namespace)  # noqa: S102  the source is the submitted model
    fit = namespace.get("fit")
    predict = namespace.get("predict")
    if not callable(fit) or not callable(predict):
        raise ValueError("submit_model needs fit and predict")
    return SubmittedModel(fit, predict)


def check_on_eval(
    code: str,
    series: Series,
    window: Window,
    horizon: int,
    timeout_s: float = FIT_TIMEOUT_S,
) -> str:
    """Fit on D1_eval inside the agent process. The result is pass or fail, never a score."""
    if window.name != "D1_eval":
        raise ValueError("submit_model is checked on D1_eval")
    from agents.modelproc import CheckTimeout, run_as_agent

    try:
        result = run_as_agent(
            {
                "op": "check",
                "code": code,
                "series": _series_payload(series),
                "window": _window_payload(window),
                "horizon": horizon,
            },
            timeout=timeout_s,
        )
    except CheckTimeout:
        return "fail"
    status = result.get("status") if isinstance(result, dict) else None
    return status if status in {"pass", "fail"} else "fail"


def _series_payload(series: Series) -> dict:
    from datetime import datetime

    stamps = []
    for value in series.timestamps:
        if isinstance(value, datetime):
            stamps.append({"__dt__": value.isoformat()})
        else:
            stamps.append(value)
    return {"values": list(series.values), "timestamps": stamps}


def _window_payload(window: Window) -> dict:
    return {
        "name": window.name,
        "fit_end": window.fit_end,
        "origins": [{"index": origin.index, "scored": origin.scored} for origin in window.origins],
    }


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
