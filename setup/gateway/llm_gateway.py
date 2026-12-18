#!/usr/bin/env python3
"""Minimal LLM gateway for the L0-L1 harness.

Binds to loopback, reads DASHSCOPE_API_KEY from the environment, and appends
one JSON line per call with token counts and the run id. Prompts, message
bodies, and the API key are never written to the log.

Usage:
  DASHSCOPE_API_KEY=... python3 setup/gateway/llm_gateway.py
  python3 setup/gateway/llm_gateway.py --stub
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PINNED_MODEL = "deepseek-v4-flash-0731"
DEFAULT_BASE = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
RUN_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
MAX_BODY = 2_000_000


def default_root() -> str:
    if os.environ.get("L0L1_ROOT"):
        return os.environ["L0L1_ROOT"]
    user = os.environ.get("USER") or "timotheethibault"
    return f"/share/{user}-local/l0l1"


def estimate_tokens(body: dict) -> tuple[int, int]:
    """Rough token counts for stub mode. Not used when the upstream reports usage."""
    messages = body.get("messages") or []
    chars = 0
    if isinstance(messages, list):
        for msg in messages:
            if isinstance(msg, dict):
                chars += len(str(msg.get("content") or ""))
    prompt = max(1, chars // 4)
    completion = int(body.get("max_tokens") or 16)
    return prompt, max(1, min(completion, 4096))


class Gateway:
    def __init__(self, upstream: str, log_path: str, stub: bool) -> None:
        self.upstream = upstream.rstrip("/")
        self.log_path = log_path
        self.stub = stub
        os.makedirs(os.path.dirname(log_path), exist_ok=True)

    def log(self, record: dict) -> None:
        record["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        line = json.dumps(record, separators=(",", ":"), sort_keys=True)
        # The record is built only from counters and ids. Refuse a line that
        # somehow contains the key.
        key = os.environ.get("DASHSCOPE_API_KEY") or ""
        if key and key in line:
            record = {"ts": record["ts"], "error": "refused_to_log_secret"}
            line = json.dumps(record)
        with open(self.log_path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        os.chmod(self.log_path, 0o600)

    def handle(self, run_id: str, body: dict) -> tuple[int, dict]:
        requested = body.get("model")
        body = dict(body)
        body["model"] = PINNED_MODEL
        body.pop("stream", None)
        if body.get("stream"):
            pass
        if self.stub or not os.environ.get("DASHSCOPE_API_KEY"):
            if not self.stub:
                self.log(
                    {
                        "run_id": run_id,
                        "status": 503,
                        "model": PINNED_MODEL,
                        "requested_model": requested,
                        "upstream": "not_called",
                        "error": "missing_api_key",
                    }
                )
                return 503, {
                    "error": {
                        "message": "DASHSCOPE_API_KEY is not set; gateway did not call the endpoint",
                        "type": "gateway_config",
                    }
                }
            prompt, completion = estimate_tokens(body)
            payload = {
                "id": "stub",
                "object": "chat.completion",
                "model": PINNED_MODEL,
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": "stub"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": prompt,
                    "completion_tokens": completion,
                    "total_tokens": prompt + completion,
                },
            }
            self.log(
                {
                    "run_id": run_id,
                    "status": 200,
                    "model": PINNED_MODEL,
                    "requested_model": requested,
                    "prompt_tokens": prompt,
                    "completion_tokens": completion,
                    "cached_tokens": None,
                    "upstream": "stub",
                }
            )
            return 200, payload

        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            self.upstream + "/chat/completions",
            data=data,
            method="POST",
            headers={
                "Authorization": "Bearer " + os.environ["DASHSCOPE_API_KEY"],
                "Content-Type": "application/json",
            },
        )
        status = 0
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                status = resp.status
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            status = exc.code
            raw = exc.read()
        except Exception as exc:  # network failure, no body logged
            self.log(
                {
                    "run_id": run_id,
                    "status": 502,
                    "model": PINNED_MODEL,
                    "requested_model": requested,
                    "upstream": "error",
                    "error": type(exc).__name__,
                }
            )
            return 502, {"error": {"message": type(exc).__name__, "type": "upstream"}}

        try:
            payload = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            self.log(
                {
                    "run_id": run_id,
                    "status": status,
                    "model": PINNED_MODEL,
                    "requested_model": requested,
                    "upstream": "bad_json",
                }
            )
            return 502, {"error": {"message": "upstream returned non-json", "type": "upstream"}}

        usage = payload.get("usage") if isinstance(payload, dict) else None
        if not isinstance(usage, dict):
            usage = {}
        details = usage.get("prompt_tokens_details") or {}
        cached = None
        if isinstance(details, dict):
            cached = details.get("cached_tokens")
        self.log(
            {
                "run_id": run_id,
                "status": status,
                "model": payload.get("model") if isinstance(payload, dict) else PINNED_MODEL,
                "requested_model": requested,
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "total_tokens": usage.get("total_tokens"),
                "cached_tokens": cached,
                "upstream": "dashscope",
            }
        )
        return status, payload


class Handler(BaseHTTPRequestHandler):
    gateway: Gateway

    def log_message(self, fmt: str, *args) -> None:
        # Do not write request lines; they can contain query strings.
        return

    def _send(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        if self.path.rstrip("/") in {"/health", "/v1/health"}:
            self._send(
                200,
                {
                    "ok": True,
                    "stub": self.gateway.stub,
                    "model": PINNED_MODEL,
                    "upstream": self.gateway.upstream,
                },
            )
            return
        self._send(404, {"error": {"message": "not found", "type": "gateway"}})

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0].rstrip("/")
        if path not in {"/v1/chat/completions", "/chat/completions"}:
            self._send(404, {"error": {"message": "not found", "type": "gateway"}})
            return
        run_id = self.headers.get("X-Run-Id", "")
        if not RUN_ID_RE.fullmatch(run_id):
            self._send(
                400,
                {"error": {"message": "X-Run-Id header required", "type": "gateway"}},
            )
            return
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0 or length > MAX_BODY:
            self._send(400, {"error": {"message": "invalid body size", "type": "gateway"}})
            return
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            self._send(400, {"error": {"message": "invalid json", "type": "gateway"}})
            return
        if not isinstance(body, dict):
            self._send(400, {"error": {"message": "json object required", "type": "gateway"}})
            return
        if body.get("stream") is True:
            self._send(
                400,
                {"error": {"message": "streaming is not supported", "type": "gateway"}},
            )
            return
        status, payload = self.gateway.handle(run_id, body)
        self._send(status, payload)


def main() -> int:
    parser = argparse.ArgumentParser(description="L0-L1 loopback LLM gateway")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("L0L1_GATEWAY_PORT", "8787")))
    parser.add_argument(
        "--log",
        default=os.environ.get(
            "L0L1_GATEWAY_LOG",
            os.path.join(default_root(), "work", "gateway_logs", "usage.jsonl"),
        ),
    )
    parser.add_argument(
        "--upstream",
        default=os.environ.get("DASHSCOPE_BASE_URL", DEFAULT_BASE),
    )
    parser.add_argument(
        "--stub",
        action="store_true",
        help="Do not call the endpoint. Log estimated tokens and return a fixed completion.",
    )
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost"}:
        print("refusing to bind outside loopback", file=sys.stderr)
        return 2
    gateway = Gateway(args.upstream, args.log, args.stub)
    Handler.gateway = gateway
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(
        json.dumps(
            {
                "listen": f"http://{args.host}:{args.port}",
                "log": args.log,
                "stub": args.stub,
                "model": PINNED_MODEL,
                "upstream": args.upstream,
                "key_set": bool(os.environ.get("DASHSCOPE_API_KEY")),
            }
        ),
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
