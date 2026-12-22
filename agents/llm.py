"""Every L0 and L1 completion goes through the loopback gateway.

The client sends temperature 0.7, a seed, and X-Run-Id. It does not log the
prompt, the completion, or the API key. The gate width is 35.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request

from harness.budget import LLM_PARALLELISM, LlmGate

GATEWAY_URL = "http://127.0.0.1:8787/v1/chat/completions"
PINNED_MODEL = "deepseek-v4-flash-0731"
TEMPERATURE = 0.7


class CallCapReached(RuntimeError):
    """The tiny run's per-arm call cap."""


class GatewayError(RuntimeError):
    def __init__(self, status: int) -> None:
        super().__init__(f"gateway status {status}")
        self.status = status


class GatewayClient:
    def __init__(
        self,
        run_id: str,
        *,
        call_cap: int,
        gate: LlmGate | None = None,
        url: str = GATEWAY_URL,
    ) -> None:
        if call_cap < 1:
            raise ValueError("call cap must be positive")
        self.run_id = run_id
        self.call_cap = call_cap
        self.url = url
        self.gate = gate if gate is not None else LlmGate(LLM_PARALLELISM)
        self.calls = 0
        self.tokens = 0
        # finish_reason of the last reply ("stop", "length", ...): "length" means the reply
        # was cut at max_tokens (F19). Not part of the return value, so callers stay unchanged.
        self.last_finish_reason: str | None = None
        self._lock = threading.Lock()

    def complete(self, messages: list[dict], seed: int, max_tokens: int) -> tuple[str, int]:
        with self._lock:
            if self.calls >= self.call_cap:
                raise CallCapReached(self.run_id)
        body = {
            "model": PINNED_MODEL,
            "messages": messages,
            "temperature": TEMPERATURE,
            "seed": int(seed),
            "max_tokens": int(max_tokens),
            # Otherwise the reply is spent on a hidden trace and content comes back empty.
            "enable_thinking": False,
        }

        def send() -> dict:
            raw = json.dumps(body).encode("utf-8")
            last_status = 500
            for attempt in range(5):
                request = urllib.request.Request(
                    self.url,
                    data=raw,
                    method="POST",
                    headers={
                        "Content-Type": "application/json",
                        "X-Run-Id": self.run_id,
                    },
                )
                try:
                    with urllib.request.urlopen(request, timeout=180) as response:
                        status = response.status
                        payload = json.loads(response.read().decode("utf-8"))
                    if status == 200:
                        return payload
                    last_status = status
                except urllib.error.HTTPError as exc:
                    last_status = exc.code
                    if exc.code not in (408, 429, 500, 502, 503, 504) or attempt == 4:
                        raise GatewayError(exc.code) from None
                except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
                    last_status = 503
                    if attempt == 4:
                        raise GatewayError(last_status) from None
                time.sleep(min(2**attempt, 16))
            raise GatewayError(last_status)

        payload = self.gate.run(send)
        usage = payload.get("usage") if isinstance(payload, dict) else None
        if not isinstance(usage, dict) or usage.get("total_tokens") is None:
            raise GatewayError(200)
        total = int(usage["total_tokens"])
        choices = payload.get("choices") or []
        content = ""
        finish = None
        if choices and isinstance(choices[0], dict):
            finish = choices[0].get("finish_reason")
            message = choices[0].get("message") or {}
            content = str(message.get("content") or "")
            if not content.strip():
                # Some replies leave the answer in reasoning_content and content empty.
                content = str(message.get("reasoning_content") or "")
        with self._lock:
            self.calls += 1
            self.tokens += total
            self.last_finish_reason = None if finish is None else str(finish)
        return content, total
