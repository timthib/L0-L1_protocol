"""framework.run, as uid 999.

stdin is one job. stdout is one JSON object. Series values are not printed.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import time
import urllib.request
from datetime import datetime

from agents.l1 import load_submitted
from agents.llm import PINNED_MODEL, TEMPERATURE
from harness.checks import output_valid
from harness.contract import roll_forward
from harness.series import Origin, Series, Window

GATEWAY = "http://127.0.0.1:8787/v1/chat/completions"
MISSING = ("scipy", "sklearn", "statsmodels", "lightgbm")


def _stamp(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _missing_library(exc: BaseException) -> str | None:
    text = f"{type(exc).__name__} {exc}".lower()
    for name in MISSING:
        if name in text:
            return name
    return None


def _extract_code(text: str) -> str:
    if "```" in text:
        chunks = text.split("```")
        for chunk in chunks[1::2]:
            body = chunk
            if body.startswith("python"):
                body = body[len("python") :]
            if "def fit" in body and "def predict" in body:
                return body.strip() + "\n"
    if "def fit" in text and "def predict" in text:
        return text.strip() + "\n"
    return ""


def _complete(messages: list[dict], seed: int, max_tokens: int, run_id: str) -> tuple[str, int, str, float]:
    body = json.dumps(
        {
            "model": PINNED_MODEL,
            "messages": messages,
            "temperature": TEMPERATURE,
            "seed": int(seed),
            "max_tokens": int(max_tokens),
            "enable_thinking": False,
        }
    ).encode()
    request = urllib.request.Request(
        GATEWAY,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "X-Run-Id": run_id},
    )
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=180) as response:
        payload = json.loads(response.read().decode("utf-8"))
    latency = time.perf_counter() - started
    usage = payload.get("usage") or {}
    total = int(usage.get("total_tokens") or 0)
    model = str(payload.get("model") or "")
    choices = payload.get("choices") or []
    content = ""
    if choices and isinstance(choices[0], dict):
        message = choices[0].get("message") or {}
        content = str(message.get("content") or "")
        if not content.strip():
            content = str(message.get("reasoning_content") or "")
    return content, total, model, latency


def _check(code: str, series: Series, window: Window, horizon: int) -> tuple[str, str]:
    try:
        sink = io.StringIO()
        with contextlib.redirect_stdout(sink):
            model = load_submitted(code)
            trace = roll_forward(model, series, window, horizon)
        if output_valid(trace, window, horizon):
            return "pass", ""
        return "fail", "invalid_output"
    except Exception as exc:
        return "fail", type(exc).__name__


def _l1(job: dict, series: Series, window: Window) -> dict:
    spec = job["task_spec"]
    prompts = str(job.get("prompts") or "")[:1500]
    run_id = str(job["run_id"])
    seed = int(job["seed"])
    cap = int(job["token_cap"])
    spent = 0
    calls = 0
    models = []
    saved = None
    tool_calls = 3
    # The three tools are called. Their payloads stay in this process.
    if int(job["train_n"]) < 1 or int(job["eval_n"]) < 1:
        raise RuntimeError("tool shape")
    messages = [
        {
            "role": "system",
            "content": (
                "You write fit(history) and predict(history, origin) for one series. "
                "This container imports numpy, pandas, and torch. "
                "scipy, scikit-learn, statsmodels, and lightgbm do not import. "
                "Use only libraries that import. predict returns H finite floats. "
                "history.values() is the past. history.horizon is H. "
                "Return only the two functions."
            ),
        },
        {
            "role": "user",
            "content": (
                f"task={spec['task']} frequency={spec['frequency']} H={spec['H']} "
                f"m={spec['m']} seed={seed} train_n={job['train_n']} eval_n={job['eval_n']}\n"
                f"Framework prompt:\n{prompts}"
            ),
        },
    ]
    while calls < 2 and saved is None and spent < cap:
        content, tokens, model, latency = _complete(messages, seed + calls, 700, run_id)
        calls += 1
        if model != PINNED_MODEL:
            return {
                "stop": "model_id",
                "model": model,
                "tokens": spent + tokens,
                "llm_calls": calls,
                "tool_calls": tool_calls,
            }
        before = spent
        spent += tokens
        models.append({"model": model, "latency_s": round(latency, 3), "tokens": tokens})
        # The call that crosses the cap does not count as a saved model.
        if before >= cap or spent > cap:
            break
        code = _extract_code(content)
        status, check_error = _check(code, series, window, int(job["horizon"])) if code else ("fail", "no_code")
        models[-1]["check"] = status
        models[-1]["check_error"] = check_error
        if status == "pass":
            saved = code
            break
        messages.append({"role": "assistant", "content": content[:500]})
        messages.append(
            {
                "role": "user",
                "content": "That submission failed the check. Return H finite floats. numpy or torch only.",
            }
        )
    return {
        "status": "pass" if saved else "fail",
        "code": saved or "",
        "tokens": spent,
        "llm_calls": calls,
        "tool_calls": tool_calls,
        "models": models,
        "run_l1_called": True,
    }


def _run(job: dict) -> dict:
    values = job["series_values"]
    stamps = [_stamp(item) for item in job["series_timestamps"]]
    series = Series(list(values), stamps)
    window_body = job["eval_window"]
    window = Window(
        str(window_body["name"]),
        int(window_body["fit_end"]),
        tuple(Origin(int(item["index"]), bool(item["scored"])) for item in window_body["origins"]),
    )
    if window.name != "D1_eval":
        raise RuntimeError("the agent window is D1_eval")
    namespace: dict = {"__name__": "framework"}
    sink = io.StringIO()
    try:
        with contextlib.redirect_stdout(sink):
            exec(job["framework_py"], namespace)  # noqa: S102
            run = namespace.get("run")
            if not callable(run):
                return {"status": "fail", "code": "", "tokens": 0, "run_called": False, "run_l1_called": False}

            class API:
                def run_l1(self, budget, seed):
                    del budget
                    called = dict(job)
                    called["seed"] = int(seed)
                    return _l1(called, series, window)

            outcome = run(API(), {"token_cap": int(job["token_cap"])}, int(job["seed"]))
    except Exception as exc:
        library = _missing_library(exc)
        if library:
            return {"stop": "missing_library", "library": library, "run_called": True}
        return {"status": "fail", "code": "", "tokens": 0, "run_called": True, "run_l1_called": False, "error": type(exc).__name__}
    if not isinstance(outcome, dict):
        return {"status": "fail", "code": "", "tokens": 0, "run_called": True, "run_l1_called": False}
    outcome["run_called"] = True
    return outcome


def main() -> int:
    job = json.loads(sys.stdin.read())
    try:
        result = _run(job)
    except Exception as exc:
        library = _missing_library(exc)
        if library:
            result = {"stop": "missing_library", "library": library}
        else:
            result = {"status": "fail", "error": type(exc).__name__, "run_called": False}
    sys.stdout.write(json.dumps(result) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
