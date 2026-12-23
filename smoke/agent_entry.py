"""framework.run, as uid 999.

stdin is one job. stdout is one JSON object. Series values are not printed.
"""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime

from agents.l1 import (FIT_TIMEOUT_S, PROMPT_CHAR_LIMIT, TOOL_CALL_LIMIT, V2_CHECK_TIMEOUT_S,
                       _series_payload, _window_payload)
from agents.llm import PINNED_MODEL, TEMPERATURE
from harness.series import Origin, Series, Window

GATEWAY = "http://127.0.0.1:8787/v1/chat/completions"
MISSING = ("scipy", "sklearn", "statsmodels", "lightgbm")
# The 1 Dec inner loop asked for 700 completion tokens. The submission was cut
# off, and the check then failed. A fit/predict pair has to be allowed to finish.
L1_COMPLETION_TOKENS = 4096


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
    started = time.perf_counter()
    payload = None
    for attempt in range(5):
        request = urllib.request.Request(
            GATEWAY,
            data=body,
            method="POST",
            headers={"Content-Type": "application/json", "X-Run-Id": run_id},
        )
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                payload = json.loads(response.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            if exc.code not in (408, 429, 500, 502, 503, 504) or attempt == 4:
                raise
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            if attempt == 4:
                raise
        time.sleep(min(2**attempt, 16))
    latency = time.perf_counter() - started
    usage = (payload or {}).get("usage") or {}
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


# Harness v2 (rerun, audit 22 Dec): the L1 interface as it really is, with its limits.
SYSTEM_V2 = (
    "You write fit(history) and predict(history, origin) for one time series. Both must be "
    "top-level functions: a class alone is not enough, but the two functions may call one. Helper "
    "functions and classes are fine.\n"
    "Imports that work: numpy, pandas, scipy, scikit-learn (sklearn), statsmodels, lightgbm, torch, "
    "and the standard modules math, cmath, statistics, random, collections, itertools, functools, "
    "operator, heapq, bisect, copy, numbers, decimal, fractions, datetime, warnings, typing, "
    "dataclasses, enum, abc. No other module, no files, no network, no subprocesses, and no "
    "access to stack frames or interpreter internals (such code is refused before it runs).\n"
    "The history object:\n"
    "- history.values(): list of past values, oldest first. Missing steps are None.\n"
    "- history.frame(): pandas DataFrame, one row per past step, column 'value' (NaN where "
    "missing) plus calendar columns when known.\n"
    "- history.timestamps(): timestamps of the past steps. In predict it has one more entry than "
    "values(): the last one is the origin's own timestamp.\n"
    "- len(history), history.horizon (H), history.m (seasonal period), history.frequency.\n"
    "predict(history, origin): origin is the integer index of the first step to forecast; it "
    "equals len(history). Return exactly H finite floats for steps origin to origin+H-1, at every "
    "origin, even when the past has gaps.\n"
    f"Limits: fit plus all predictions of the check must finish within {V2_CHECK_TIMEOUT_S} s on "
    "2 CPU cores and 4 GB of memory. The harness seeds random, numpy and torch; scoring fits the "
    "model twice and both fits must agree within 5 %, so avoid unseeded randomness. "
    "print output is discarded. pandas is 3.x: fillna(method=...) no longer exists, use .ffill() "
    "or .bfill().\n"
    "Reply with one python code block holding the code."
)
# WS3: what the static scan refuses, so L1 can avoid it.
from harness.codescan import REFUSED_FOR_PROMPT as _REFUSED  # noqa: E402

SYSTEM_V2 = SYSTEM_V2.replace(
    "\nReply with one python code block", "\n" + str(_REFUSED).strip() + "\nReply with one python code block"
)

# Harness v2: what each check label means, told back to L1 with the label.
V2_HINTS = {
    "invalid_output": "predict must return exactly H finite floats at every origin",
    "timeout": f"fit plus predictions took longer than {V2_CHECK_TIMEOUT_S} s",
    "check_failed": "the model process crashed or ran out of its 4 GB of memory",
    "no_code": "no python block with def fit and def predict was found",
    "no_fit_predict": ("the code ran but defines no top-level functions fit(history) and "
                       "predict(history, origin); a class alone is not enough, so add these two "
                       "functions (they may call your class)"),
}


def _v2_feedback(label: str) -> str:
    if label.startswith("Rejected:"):
        return f"{label}: the code uses something the harness refuses"
    hint = V2_HINTS.get(label)
    return f"{label}: {hint}" if hint else label


def _fmt(value: float) -> str:
    return f"{value:.4g}"


def _data_summary(series: Series, window: Window) -> str:
    """Harness v2 (design choice C1): a short summary of the values the check fits on. Counts and
    three statistics of D1 training data the model receives anyway; no raw values."""
    past = series.values[: window.fit_end + 1]
    present = [float(v) for v in past if v is not None]
    if not past:
        return "Fit data: empty."
    missing = 100.0 * (len(past) - len(present)) / len(past)
    if not present:
        return f"Fit data: n={len(past)}, all missing."
    mean = sum(present) / len(present)
    return (
        f"Fit data: n={len(past)}, missing={missing:.1f}%, min={_fmt(min(present))}, "
        f"mean={_fmt(mean)}, max={_fmt(max(present))}."
    )


def _check(
    code: str,
    series: Series,
    window: Window,
    horizon: int,
    m: int | None,
    frequency: str | None,
    *,
    series_payload: dict | None = None,
    window_payload: dict | None = None,
    harness_v2: bool = False,
    details: list | None = None,
) -> tuple[str, str]:
    """The fit limit is the harness limit. The child returns pass or fail, never a series."""
    job = {
        "op": "check",
        "harness_v2": bool(harness_v2),
        "code": code,
        "series": series_payload if series_payload is not None else _series_payload(series),
        "window": window_payload if window_payload is not None else _window_payload(window),
        "horizon": horizon,
        "m": m,
        "frequency": frequency,
    }
    proc = subprocess.Popen(
        [sys.executable, "-m", "agents.modelproc"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    try:
        stdout, _stderr = proc.communicate(
            json.dumps(job), timeout=V2_CHECK_TIMEOUT_S if harness_v2 else FIT_TIMEOUT_S
        )
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        return "fail", "timeout"
    line = stdout.strip().splitlines()[-1] if stdout.strip() else ""
    if proc.returncode != 0 or not line:
        return "fail", "check_failed"
    try:
        payload = json.loads(line)
    except json.JSONDecodeError:
        return "fail", "check_failed"
    status = payload.get("status") if isinstance(payload, dict) else None
    if status == "pass":
        return "pass", ""
    reason = payload.get("error") if isinstance(payload, dict) else None
    if details is not None and isinstance(payload, dict) and payload.get("detail"):
        details.append(str(payload["detail"]))
    return "fail", str(reason or "invalid_output")


def _use_tool(used: int) -> bool:
    return used < TOOL_CALL_LIMIT


def _l1(job: dict, series: Series, window: Window) -> dict:
    if job.get("t_1") is not None:
        return _l1_iterations(job, series, window)
    return _l1_short(job, series, window)


def _l1_iterations(job: dict, series: Series, window: Window) -> dict:
    """One framework, one task, one seed. T_1 iterations, each with its tool calls.

    Data-tool payloads stay in this process. Nothing here prints a series.
    """
    t_1 = int(job["t_1"])
    if t_1 < 6 or t_1 > 20:
        raise RuntimeError("T_1 is between 6 and 20")
    spec = job["task_spec"]
    prompts = str(job.get("prompts") or "")[:PROMPT_CHAR_LIMIT]
    run_id = str(job["run_id"])
    seed = int(job["seed"])
    cap = int(job["token_cap"])
    spent = 0
    calls = 0
    tool_calls = 0
    saved = None
    iterations = []
    progress_path = job.get("progress_path")
    series_body = _series_payload(series)
    window_body = _window_payload(window)

    def _write_progress() -> None:
        if not progress_path:
            return
        try:
            Path(str(progress_path)).write_text(
                json.dumps(
                    _iteration_result(saved, spent, calls, tool_calls, t_1, iterations, returned=False)
                ),
                encoding="utf-8",
            )
        except OSError:
            pass

    v2 = bool(job.get("harness_v2"))
    messages = [
        {
            "role": "system",
            "content": SYSTEM_V2 if v2 else (
                "You write fit(history) and predict(history, origin) for one series. "
                "This container imports numpy, pandas, scipy, scikit-learn, statsmodels, "
                "lightgbm, and torch. predict returns H finite floats. "
                "history.values() is the past. history.horizon is H. "
                "Return only the two functions."
            ),
        },
        {
            "role": "user",
            "content": (
                f"task={spec['task']} frequency={spec['frequency']} H={spec['H']} "
                f"m={spec['m']} seed={seed} train_n={job['train_n']} eval_n={job['eval_n']} "
                f"T_1={t_1}\n"
                + (_data_summary(series, window) + "\n" if v2 else "")
                + f"Framework prompt:\n{prompts}"
            ),
        },
    ]
    for iteration in range(1, t_1 + 1):
        if int(job["train_n"]) < 1 or int(job["eval_n"]) < 1:
            raise RuntimeError("tool shape")
        used = 0
        for _name in ("task_spec", "get_train", "get_eval"):
            if not _use_tool(used):
                break
            used += 1
            tool_calls += 1
        attempts = 0
        status = "fail"
        check_error = "no_submit"
        iter_tokens = 0
        passed_code = ""
        failed_code = ""
        details: list[str] = []
        api_error = ""
        while attempts < 2 and status != "pass" and spent < cap and _use_tool(used):
            try:
                content, tokens, model, latency = _complete(
                    messages, seed + calls, L1_COMPLETION_TOKENS, run_id
                )
            except Exception as exc:
                # Audit F15: an API failure, marked at its source so the search retries it as an
                # outage and never takes a model's own OSError or TimeoutError for one.
                check_error = f"api:{type(exc).__name__}"
                api_error = type(exc).__name__
                break
            calls += 1
            attempts += 1
            if model != PINNED_MODEL:
                return {
                    "stop": "model_id",
                    "model": model,
                    "tokens": spent + tokens,
                    "llm_calls": calls,
                    "tool_calls": tool_calls,
                    "t_1": t_1,
                    "iterations_completed": len(iterations),
                    "returned": False,
                }
            before = spent
            spent += tokens
            iter_tokens += tokens
            if before >= cap or spent > cap:
                _write_progress()
                return _iteration_result(
                    saved, spent, calls, tool_calls, t_1, iterations, returned=False
                )
            used += 1
            tool_calls += 1
            code = _extract_code(content)
            spec = job["task_spec"]
            status, check_error = (
                _check(
                    code,
                    series,
                    window,
                    int(job["horizon"]),
                    spec.get("m"),
                    spec.get("frequency"),
                    series_payload=series_body,
                    window_payload=window_body,
                    harness_v2=v2,
                    details=details,
                )
                if code
                else ("fail", "no_code")
            )
            if status == "pass":
                saved = code
                passed_code = code
            elif code:
                failed_code = code
            # v1 shows L1 only the first 500 characters of each of its answers. v2 keeps the latest
            # answer whole, so L1 can repair the code it just wrote, and cuts the older ones to 500
            # characters as v1 does: whole answers throughout would roughly double the tokens of a
            # run and hit the 62k cap after about 11 calls.
            if v2:
                for old_msg in messages:
                    if old_msg["role"] == "assistant":
                        old_msg["content"] = old_msg["content"][:500]
            messages.append({"role": "assistant", "content": content if v2 else content[:500]})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Iteration {iteration} of {t_1} finished the check with {status}"
                        + (
                            f" ({_v2_feedback(check_error) if v2 else check_error})."
                            if status != "pass" and check_error
                            else "."
                        )
                        + " Submit fit and predict. predict returns H finite floats."
                    ),
                }
            )
            del latency
        record = {
            "iteration": iteration,
            "tokens": iter_tokens,
            "llm_calls": attempts,
            "tool_calls": used,
            "check": status,
            "check_error": check_error,
        }
        if api_error:
            record["api_error"] = api_error
        # Opt-in: the model this iteration built, so the harness can select best so far per
        # checkpoint (methodology step 4). Off for the M7 pilot, whose scoring is unchanged.
        if job.get("record_iteration_code"):
            record["code"] = passed_code
        # Opt-in (replay diagnostics): the last code that failed the check in this iteration.
        if job.get("record_failed_code"):
            record["failed_code"] = failed_code
            record["check_detail"] = details[-1] if details else ""
        iterations.append(record)
        _write_progress()
    return _iteration_result(saved, spent, calls, tool_calls, t_1, iterations, returned=True)


def _iteration_result(saved, spent, calls, tool_calls, t_1, iterations, *, returned: bool) -> dict:
    return {
        "status": "pass" if saved else "fail",
        "code": saved or "",
        "tokens": spent,
        "llm_calls": calls,
        "tool_calls": tool_calls,
        "t_1": t_1,
        "iterations_completed": len(iterations),
        "iterations": iterations,
        "returned": returned and len(iterations) == t_1,
        "run_l1_called": True,
    }


def _l1_short(job: dict, series: Series, window: Window) -> dict:
    spec = job["task_spec"]
    prompts = str(job.get("prompts") or "")[:PROMPT_CHAR_LIMIT]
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
    v2 = bool(job.get("harness_v2"))
    messages = [
        {
            "role": "system",
            "content": SYSTEM_V2 if v2 else (
                "You write fit(history) and predict(history, origin) for one series. "
                "This container imports numpy, pandas, scipy, scikit-learn, statsmodels, "
                "lightgbm, and torch. predict returns H finite floats. "
                "history.values() is the past. history.horizon is H. "
                "Return only the two functions."
            ),
        },
        {
            "role": "user",
            "content": (
                f"task={spec['task']} frequency={spec['frequency']} H={spec['H']} "
                f"m={spec['m']} seed={seed} train_n={job['train_n']} eval_n={job['eval_n']}\n"
                + (_data_summary(series, window) + "\n" if v2 else "")
                + f"Framework prompt:\n{prompts}"
            ),
        },
    ]
    while calls < 2 and saved is None and spent < cap:
        content, tokens, model, latency = _complete(
            messages, seed + calls, L1_COMPLETION_TOKENS, run_id
        )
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
        spec = job["task_spec"]
        status, check_error = (
            _check(
                code,
                series,
                window,
                int(job["horizon"]),
                spec.get("m"),
                spec.get("frequency"),
                harness_v2=v2,
            )
            if code
            else ("fail", "no_code")
        )
        models[-1]["check"] = status
        models[-1]["check_error"] = check_error
        if status == "pass":
            saved = code
            break
        messages.append({"role": "assistant", "content": content[:500]})
        messages.append(
            {
                "role": "user",
                "content": (
                    f"That submission failed the check ({_v2_feedback(check_error)}). "
                    "Return H finite floats."
                    if v2
                    else "That submission failed the check. Return H finite floats. numpy or torch only."
                ),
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

            called_l1: dict[str, object] = {"ok": False, "outcome": None}

            class API:
                def run_l1(self, budget, seed):
                    del budget
                    called = dict(job)
                    if job.get("harness_v2"):
                        # Audit F12: each call would start a fresh token cap, and the framework
                        # could collapse the S seeds into one. One L1 run per job, on its seed;
                        # a second call gets the first call's result again and spends nothing.
                        if called_l1["ok"]:
                            return dict(called_l1["outcome"])
                        called["seed"] = int(job["seed"])
                    else:
                        called["seed"] = int(seed)
                    res = _l1(called, series, window)
                    called_l1["ok"] = True
                    called_l1["outcome"] = res
                    return res

            try:
                outcome = run(API(), {"token_cap": int(job["token_cap"])}, int(job["seed"]))
            except Exception:
                if not called_l1["ok"] and str(job.get("prompts") or "").strip():
                    outcome = API().run_l1({"token_cap": int(job["token_cap"])}, int(job["seed"]))
                else:
                    raise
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
