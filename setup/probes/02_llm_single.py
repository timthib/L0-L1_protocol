#!/usr/bin/env python3
"""One call to the pinned Model Studio snapshot, plus temperature and seed.

Does not call the network when DASHSCOPE_API_KEY is unset. Never prints the key.

Usage: setup/probes/02_llm_single.py
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request

MODEL = "deepseek-v4-flash-0731"
BASE = os.environ.get(
    "DASHSCOPE_BASE_URL",
    "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
).rstrip("/")
URL = BASE + "/chat/completions"
# B.6 planning prices, USD per token. Used only as a probe-cost estimate.
PRICE_IN = 0.14 / 1_000_000
PRICE_OUT = 0.28 / 1_000_000


def redact(text: str) -> str:
    key = os.environ.get("DASHSCOPE_API_KEY") or ""
    if key:
        text = text.replace(key, "[redacted]")
    return text[:400]


def call(payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        URL,
        data=data,
        method="POST",
        headers={
            "Authorization": "Bearer " + os.environ["DASHSCOPE_API_KEY"],
            "Content-Type": "application/json",
        },
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
            status = resp.status
            headers = {k.lower(): v for k, v in resp.headers.items()}
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        status = exc.code
        headers = {k.lower(): v for k, v in exc.headers.items()}
    elapsed = time.perf_counter() - started
    try:
        body = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError:
        body = {"raw": redact(raw.decode("utf-8", "replace"))}
    usage = body.get("usage") if isinstance(body, dict) else None
    if not isinstance(usage, dict):
        usage = {}
    details = usage.get("prompt_tokens_details") or {}
    cached = details.get("cached_tokens") if isinstance(details, dict) else None
    cost = (usage.get("prompt_tokens") or 0) * PRICE_IN + (
        usage.get("completion_tokens") or 0
    ) * PRICE_OUT
    err = body.get("error") if isinstance(body, dict) else None
    err_text = None
    if isinstance(err, dict):
        err_text = redact(f"{err.get('code') or err.get('type')}: {err.get('message')}")
    interesting = {
        k: v
        for k, v in headers.items()
        if "ratelimit" in k or "retry" in k or k in {"x-request-id"}
    }
    return {
        "http_status": status,
        "latency_s": round(elapsed, 3),
        "model_returned": body.get("model") if isinstance(body, dict) else None,
        "usage": {
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
            "cached_tokens": cached,
        },
        "estimated_usd": round(cost, 6),
        "error": err_text,
        "rate_headers": interesting,
        "sent": {k: payload[k] for k in ("model", "temperature", "seed", "max_tokens") if k in payload},
    }


def main() -> int:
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

    base_messages = [
        {"role": "user", "content": "Reply with the single word ok."},
    ]
    primary = call(
        {
            "model": MODEL,
            "messages": base_messages,
            "temperature": 0.7,
            "seed": 12345,
            "max_tokens": 16,
        }
    )
    report = {"url": URL, "pinned_model": MODEL, "with_temperature_and_seed": primary}
    returned = primary.get("model_returned")
    if primary["http_status"] != 200:
        # Split the parameters so a seed rejection is visible on its own.
        report["temperature_only"] = call(
            {
                "model": MODEL,
                "messages": base_messages,
                "temperature": 0.7,
                "max_tokens": 16,
            }
        )
        report["result"] = "no-go"
        report["reason"] = "call with temperature=0.7 and seed was not accepted"
        print(json.dumps(report, indent=2))
        return 1
    if returned != MODEL:
        report["result"] = "no-go"
        report["reason"] = "returned model is not the dated snapshot"
        print(json.dumps(report, indent=2))
        return 3
    report["result"] = "go"
    report["seed_accepted"] = True
    report["temperature_accepted"] = True
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
