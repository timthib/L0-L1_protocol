"""L1's tool loop.

get_train, get_eval, task_spec, and submit_model. The check on D1_eval
returns pass or fail. It does not return a score. Thirty calls per
iteration. Ten minutes per fit.
"""

from __future__ import annotations

import re

from harness.series import Series, Window

TOOL_CALL_LIMIT = 30
FIT_TIMEOUT_S = 600
# Harness v2 (rerun, audit F4): the D1_eval check (one fit and every predict) must end within this.
# Scoring refits about five times inside the 380 s hang guard, so 600 s could never be honoured.
V2_CHECK_TIMEOUT_S = 60
# The framework prompt (L0's prompts.md) L1 receives is cut to this many characters. L0 is told it.
PROMPT_CHAR_LIMIT = 1500
TOOLS = ("task_spec", "get_train", "get_eval", "submit_model")
PINNED_IMPORTS = frozenset(
    {"numpy", "pandas", "scipy", "sklearn", "statsmodels", "lightgbm", "torch"}
)
# Harness v2 (opt-in, for the 22 Dec replay; the search and test phase keep v1): standard-library
# modules with no file, process or network access, which submitted models import routinely.
SAFE_STDLIB = frozenset(
    {"math", "cmath", "statistics", "random", "collections", "itertools", "functools", "operator",
     "heapq", "bisect", "copy", "numbers", "decimal", "fractions", "datetime", "warnings", "typing",
     "dataclasses", "enum", "abc"}
)
V2_IMPORTS = PINNED_IMPORTS | SAFE_STDLIB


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


def _v2_import(name, globals=None, locals=None, fromlist=(), level=0):
    """Harness v2: pinned libraries and SAFE_STDLIB. The refusal names the module."""
    if level:
        raise ImportError(f"relative import {name}", name=name)
    root = name.split(".", 1)[0]
    if root not in V2_IMPORTS:
        raise ImportError(f"{root} is not allowed", name=root)
    return __import__(name, globals, locals, fromlist, level)


def _quiet_print(*args, **kwargs) -> None:
    """Harness v2: print is allowed and discarded (stdout carries the check's JSON)."""
    del args, kwargs


# Harness v2: common builtins whose absence made ordinary code fail with NameError. The sandbox
# is the uid-999 scope, not this table; none of these opens a file, a process or a socket.
V2_BUILTINS = {
    "print": _quiet_print, "getattr": getattr, "hasattr": hasattr, "setattr": setattr,
    "type": type, "object": object, "super": super, "slice": slice, "pow": pow, "divmod": divmod,
    "repr": repr, "format": format, "frozenset": frozenset, "complex": complex,
    "property": property, "staticmethod": staticmethod, "classmethod": classmethod,
    "issubclass": issubclass, "NotImplemented": NotImplemented, "BaseException": BaseException,
    "ArithmeticError": ArithmeticError, "AssertionError": AssertionError,
    "AttributeError": AttributeError, "FloatingPointError": FloatingPointError,
    "ImportError": ImportError, "IndexError": IndexError, "KeyError": KeyError,
    "LookupError": LookupError, "NameError": NameError, "NotImplementedError": NotImplementedError,
    "OverflowError": OverflowError, "RuntimeError": RuntimeError, "Warning": Warning,
    "UserWarning": UserWarning, "RuntimeWarning": RuntimeWarning, "FutureWarning": FutureWarning,
    "DeprecationWarning": DeprecationWarning,
}


class CodeRejected(Exception):
    """Harness v2: the static scan refused the code before it ran (frame walking, os, ...)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _scan(code: str) -> list[str]:
    """Reasons to refuse the code, from harness.codescan (WS3, audit F2). Until that module is
    merged there is nothing to scan with, and the gate G0 refuses a launch without it."""
    try:
        from harness.codescan import scan
    except ImportError:
        return []
    return [str(reason) for reason in scan(code)]


def _guarded_builtins() -> dict:
    """WS3: getattr, setattr, hasattr and delattr that refuse frame and interpreter names at run
    time, where a computed name escapes the static scan. Plain builtins until harness.codescan
    is merged; gate G0 refuses a launch without it."""
    try:
        from harness.codescan import GUARDED_BUILTINS
    except ImportError:
        return {}
    return dict(GUARDED_BUILTINS)


def error_label(exc: BaseException) -> str:
    """Harness v2 feedback: the class name, plus the missing module or name for ImportError and
    NameError. Those are identifiers from the submitted code, never series values; every other
    class keeps the name only, because its message can echo a value."""
    label = type(exc).__name__
    if isinstance(exc, CodeRejected):
        return f"Rejected:{exc.reason}"
    if isinstance(exc, ImportError):
        missing = re.search(r"cannot import name '([^']+)'", str(exc))
        name = getattr(exc, "name", None) or ""
        detail = f"{name}.{missing.group(1)}" if missing and name else name
        return f"{label}:{detail}" if detail else label
    if isinstance(exc, NameError):
        name = getattr(exc, "name", None)
        return f"{label}:{name}" if name else label
    return label


def load_submitted(code: str, *, v2: bool = False) -> SubmittedModel:
    """Build fit and predict. Pinned libraries import; other modules do not.

    v2 (opt-in) adds SAFE_STDLIB, V2_BUILTINS and `__name__`, so a class statement works, and
    refuses code the static scan flags.
    """
    if v2:
        reasons = _scan(code)
        if reasons:
            raise CodeRejected(reasons[0])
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
    if v2:
        safe["__import__"] = _v2_import
        safe.update(V2_BUILTINS)
        safe.update(_guarded_builtins())
        namespace["__name__"] = "submitted_model"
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
    *,
    harness_v2: bool = False,
    m: int | None = None,
    frequency: str | None = None,
) -> str:
    """Fit on D1_eval inside the agent process. The result is pass or fail, never a score."""
    if window.name != "D1_eval":
        raise ValueError("submit_model is checked on D1_eval")
    from agents.modelproc import CheckTimeout, run_as_agent

    try:
        result = run_as_agent(
            {
                "op": "check",
                "harness_v2": bool(harness_v2),
                "code": code,
                "series": _series_payload(series),
                "window": _window_payload(window),
                "horizon": horizon,
                "m": m,
                "frequency": frequency,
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
