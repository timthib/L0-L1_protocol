#!/usr/bin/env python3
"""Concurrency ramp against the pinned Model Studio snapshot.

Small calls (~200 input tokens, max 50 output) at 1, 10, 25, 50, 75 parallel,
about 40 calls each. Stops at the first level where more than 5% fail.
If 25-wide small calls stay under that failure rate, continues with realistic
calls (~8000 input tokens, max 1000 output) at 25 and then 50 parallel,
about 50 calls each.

Stops before the estimated cost passes 2 USD (B.6 prices: $0.14 / M input,
$0.28 / M output). Never prints the API key. Does not call the network when
DASHSCOPE_API_KEY is unset.

Usage: setup/probes/03_llm_concurrency.py
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import statistics
import sys
import time

MODEL = "deepseek-v4-flash-0731"
BASE = os.environ.get(
    "DASHSCOPE_BASE_URL",
    "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
).rstrip("/")
URL = BASE + "/chat/completions"
PRICE_IN = 0.14 / 1_000_000
PRICE_OUT = 0.28 / 1_000_000
COST_CAP_USD = 2.0
FAIL_LIMIT = 0.05


def redact(text: str) -> str:
    key = os.environ.get("DASHSCOPE_API_KEY") or ""
    if key:
        text = text.replace(key, "[redacted]")
    return text[:240]


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * p
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return ordered[lo]
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (rank - lo)


def prompt_text(approx_tokens: int) -> str:
    # One repeated word is about one token on the DeepSeek tokenizer. The
    # response usage fields are the measurement; this is only the target size.
    return "forecast " * approx_tokens


async def one_call(client, payload: dict, sem: asyncio.Semaphore) -> dict:
    async with sem:
        started = time.perf_counter()
        try:
            response = await client.post(URL, json=payload)
            elapsed = time.perf_counter() - started
            try:
                body = response.json()
            except Exception:
                body = {}
        except Exception as exc:
            return {
                "ok": False,
                "status": None,
                "latency_s": round(time.perf_counter() - started, 3),
                "error": redact(f"{type(exc).__name__}: {exc}"),
                "usage": {},
                "rate_headers": {},
            }
    usage = body.get("usage") if isinstance(body, dict) else {}
    if not isinstance(usage, dict):
        usage = {}
    details = usage.get("prompt_tokens_details") or {}
    cached = details.get("cached_tokens") if isinstance(details, dict) else None
    headers = {
        k: v
        for k, v in response.headers.items()
        if "ratelimit" in k.lower() or "retry" in k.lower()
    }
    ok = response.status_code == 200 and body.get("model") == MODEL
    err = None
    if not ok:
        error = body.get("error") if isinstance(body, dict) else None
        if isinstance(error, dict):
            err = redact(
                f"{response.status_code} {error.get('code') or error.get('type')}: {error.get('message')}"
            )
        elif isinstance(body, dict) and body.get("message"):
            err = redact(f"{response.status_code} {body.get('message')}")
        else:
            err = f"http {response.status_code}"
        names = ",".join(sorted(k.lower() for k in response.headers.keys()))
        headers["_header_names"] = names
        for hk, hv in response.headers.items():
            lk = hk.lower()
            if lk in {"retry-after", "x-request-id"} or "ratelimit" in lk or "retry" in lk:
                headers[lk] = redact(str(hv))[:120]
    return {
        "ok": ok,
        "status": response.status_code,
        "latency_s": round(elapsed, 3),
        "error": err,
        "model": body.get("model") if isinstance(body, dict) else None,
        "usage": {
            "prompt_tokens": usage.get("prompt_tokens") or 0,
            "completion_tokens": usage.get("completion_tokens") or 0,
            "cached_tokens": cached or 0,
        },
        "rate_headers": headers,
    }


def summarise(level: dict, results: list[dict], wall_s: float) -> dict:
    lat = [r["latency_s"] for r in results if r["latency_s"] is not None]
    ok = [r for r in results if r["ok"]]
    prompt = sum(r["usage"].get("prompt_tokens", 0) for r in results)
    completion = sum(r["usage"].get("completion_tokens", 0) for r in results)
    cached = sum(r["usage"].get("cached_tokens", 0) for r in results)
    cost = prompt * PRICE_IN + completion * PRICE_OUT
    errors: dict[str, int] = {}
    rate_headers: dict[str, str] = {}
    statuses: dict[str, int] = {}
    for r in results:
        statuses[str(r["status"])] = statuses.get(str(r["status"]), 0) + 1
        if not r["ok"]:
            key = r["error"] or "unknown"
            errors[key] = errors.get(key, 0) + 1
        for hk, hv in r.get("rate_headers", {}).items():
            rate_headers.setdefault(hk, hv)
    n = len(results)
    fail_rate = 1.0 - (len(ok) / n if n else 0.0)
    tokens = prompt + completion
    return {
        "name": level["name"],
        "parallel": level["parallel"],
        "calls": n,
        "successes": len(ok),
        "fail_rate": round(fail_rate, 4),
        "p50_s": round(percentile(lat, 0.50) or 0.0, 3),
        "p95_s": round(percentile(lat, 0.95) or 0.0, 3),
        "wall_s": round(wall_s, 3),
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "cached_tokens": cached,
        "tokens_per_s": round(tokens / wall_s, 1) if wall_s else None,
        "completion_tokens_per_s": round(completion / wall_s, 1) if wall_s else None,
        "mean_completion_tokens": round(
            statistics.mean([r["usage"].get("completion_tokens", 0) for r in ok]), 1
        )
        if ok
        else None,
        "estimated_usd": round(cost, 4),
        "statuses": statuses,
        "errors": errors,
        "rate_headers": rate_headers,
        "mean_prompt_tokens": round(statistics.mean([r["usage"].get("prompt_tokens", 0) for r in ok]), 1)
        if ok
        else None,
    }


async def run_level(level: dict) -> dict:
    import httpx

    payload = {
        "model": MODEL,
        "temperature": 0.7,
        "seed": 12345,
        "max_tokens": level["max_tokens"],
        "messages": [
            {
                "role": "user",
                "content": prompt_text(level["approx_in"])
                + (
                    "\nWrite about 700 words of neutral technical prose on how a "
                    "seasonal naive forecast is computed. Use full paragraphs and "
                    "do not stop after one sentence."
                    if level["kind"] == "realistic"
                    else "\nReply with one short sentence about a seasonal naive forecast."
                ),
            }
        ],
    }
    timeout = httpx.Timeout(level["timeout_s"], connect=15.0)
    sem = asyncio.Semaphore(level["parallel"])
    limits = httpx.Limits(
        max_connections=level["parallel"],
        max_keepalive_connections=level["parallel"],
    )
    started = time.perf_counter()
    async with httpx.AsyncClient(
        timeout=timeout,
        limits=limits,
        headers={"Authorization": "Bearer " + os.environ["DASHSCOPE_API_KEY"]},
    ) as client:
        results = await asyncio.gather(
            *[one_call(client, payload, sem) for _ in range(level["calls"])]
        )
    wall = time.perf_counter() - started
    return summarise(level, list(results), wall)


def planned_levels() -> list[dict]:
    small = []
    for width in (1, 10, 25, 50, 75):
        small.append(
            {
                "name": f"small_{width}",
                "kind": "small",
                "parallel": width,
                "calls": 40,
                "approx_in": 200,
                "max_tokens": 50,
                "timeout_s": 90.0,
                # Worst-case estimate before the call, used for the $2 cap.
                "estimate_in": 400,
                "estimate_out": 50,
            }
        )
    realistic = []
    # --realistic-width N runs that one realistic width and skips 25 and 50.
    if "--realistic-width" in sys.argv:
        widths = (int(sys.argv[sys.argv.index("--realistic-width") + 1]),)
    else:
        widths = (25, 50)
    for width in widths:
        realistic.append(
            {
                "name": f"realistic_{width}",
                "kind": "realistic",
                "parallel": width,
                "calls": 50,
                "approx_in": 8000,
                "max_tokens": 1000,
                "timeout_s": 180.0,
                "estimate_in": 12000,
                "estimate_out": 1000,
            }
        )
    return small + realistic


def estimate_usd(level: dict) -> float:
    return level["calls"] * (
        level["estimate_in"] * PRICE_IN + level["estimate_out"] * PRICE_OUT
    )


async def main_async() -> int:
    if not os.environ.get("DASHSCOPE_API_KEY"):
        print(
            json.dumps(
                {
                    "result": "blocked",
                    "reason": "DASHSCOPE_API_KEY is unset. No request was sent.",
                    "url": URL,
                    "model": MODEL,
                }
            )
        )
        return 2
    try:
        import httpx  # noqa: F401
    except ImportError:
        print(json.dumps({"result": "blocked", "reason": "httpx is not installed"}))
        return 2

    only = None
    if "--only" in sys.argv:
        only = sys.argv[sys.argv.index("--only") + 1]
    spent = 0.0
    reports = []
    # The small ramp already cleared 75. --only realistic repeats the long calls.
    highest_ok_small = 75 if only == "realistic" else 0
    stop_reason = None
    for level in planned_levels():
        if only == "realistic" and level["kind"] != "realistic":
            continue
        if level["kind"] == "realistic" and highest_ok_small < 25:
            stop_reason = "realistic calls skipped because small calls did not hold at 25"
            break
        if level["kind"] == "realistic" and level["parallel"] > highest_ok_small:
            stop_reason = (
                f"skipped {level['name']}: above the last reliable small width {highest_ok_small}"
            )
            continue
        next_cost = estimate_usd(level)
        if spent + next_cost > COST_CAP_USD:
            stop_reason = f"stopped before {level['name']}: estimate would pass ${COST_CAP_USD:.2f}"
            break
        summary = await run_level(level)
        spent += summary["estimated_usd"]
        summary["spent_usd"] = round(spent, 4)
        reports.append(summary)
        print(json.dumps(summary), flush=True)
        if summary["fail_rate"] > FAIL_LIMIT:
            stop_reason = (
                f"stopped at {level['name']}: fail_rate {summary['fail_rate']:.1%} > 5%"
            )
            break
        if level["kind"] == "small":
            highest_ok_small = level["parallel"]
        if spent >= COST_CAP_USD:
            stop_reason = f"reached cost cap after {level['name']}"
            break

    realistic_ok = [
        r["parallel"]
        for r in reports
        if r["name"].startswith("realistic_") and r["fail_rate"] <= FAIL_LIMIT
    ]
    small_ok = [
        r["parallel"]
        for r in reports
        if r["name"].startswith("small_") and r["fail_rate"] <= FAIL_LIMIT
    ]
    usable = max(realistic_ok or small_ok or [0])
    result = "go" if usable >= 50 else "no-go"
    if not reports:
        result = "blocked"
    out = {
        "result": result,
        "usable_parallelism": usable,
        "highest_reliable_small": max(small_ok or [0]),
        "highest_reliable_realistic": max(realistic_ok or [0]),
        "spent_usd": round(spent, 4),
        "stop_reason": stop_reason,
        "levels": reports,
    }
    print(json.dumps(out, indent=2))
    return 0 if result == "go" else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main_async()))
