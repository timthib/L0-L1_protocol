"""One gateway call. The concurrency ramp is not run again."""

from __future__ import annotations

import json
import time
import urllib.request

from agents.llm import PINNED_MODEL

URL = "http://127.0.0.1:8787/v1/chat/completions"


def one_call() -> dict:
    body = json.dumps(
        {
            "model": PINNED_MODEL,
            "messages": [{"role": "user", "content": "Reply with the single word ready."}],
            "temperature": 0.7,
            "seed": 1,
            "max_tokens": 16,
            "enable_thinking": False,
        }
    ).encode()
    request = urllib.request.Request(
        URL,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "X-Run-Id": "m6-endpoint"},
    )
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=180) as response:
        status = response.status
        payload = json.loads(response.read().decode("utf-8"))
    latency = time.perf_counter() - started
    usage = payload.get("usage") if isinstance(payload, dict) else {}
    if not isinstance(usage, dict):
        usage = {}
    model = payload.get("model") if isinstance(payload, dict) else None
    return {
        "pass": status == 200 and model == PINNED_MODEL,
        "status": status,
        "model": model,
        "pinned": PINNED_MODEL,
        "latency_s": round(latency, 3),
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "total_tokens": usage.get("total_tokens"),
        "parallelism_retested": False,
        "parallelism": 35,
        "parallelism_note": "M1 revised parallelism from about 50 to 35. This row does not rerun that ramp.",
    }
