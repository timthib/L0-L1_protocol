#!/usr/bin/env bash
# Start the gateway in stub mode and check per-run token logging.
# Does not call Model Studio and does not need the API key.
#
# Usage: setup/probes/09_gateway_stub.sh
set -uo pipefail

if [[ "$(id -un)" == "root" ]]; then
  ROOT="${L0L1_ROOT:-/share/timotheethibault-local/l0l1}"
else
  ROOT="${L0L1_ROOT:-/share/$(id -un)-local/l0l1}"
fi
HERE="$(cd "$(dirname "$0")/.." && pwd)"
LOG="$ROOT/work/gateway_logs/stub_probe.jsonl"
PORT="${L0L1_GATEWAY_PORT:-8787}"
mkdir -p "$(dirname "$LOG")"
rm -f "$LOG"

# shellcheck disable=SC2094
python3 "$HERE/gateway/llm_gateway.py" --stub --port "$PORT" --log "$LOG" > "$ROOT/work/gateway_logs/stub_probe.out" 2>&1 &
PID=$!
cleanup() {
  kill "$PID" >/dev/null 2>&1 || true
  wait "$PID" 2>/dev/null || true
}
trap cleanup EXIT
for _ in 1 2 3 4 5 6 7 8 9 10; do
  if python3 - << PY
import socket
s = socket.socket()
s.settimeout(0.2)
try:
    s.connect(("127.0.0.1", $PORT))
    raise SystemExit(0)
except OSError:
    raise SystemExit(1)
PY
  then
    break
  fi
  sleep 0.1
done

python3 - << PY
import json, urllib.error, urllib.request
port = $PORT
secret = "SECRET_PROMPT_SHOULD_NOT_BE_LOGGED"
body = json.dumps({
    "model": "not-the-pinned-model",
    "max_tokens": 32,
    "messages": [{"role": "user", "content": secret}],
}).encode()
req = urllib.request.Request(
    f"http://127.0.0.1:{port}/v1/chat/completions",
    data=body,
    headers={"Content-Type": "application/json", "X-Run-Id": "probe-run-1"},
)
with urllib.request.urlopen(req, timeout=5) as resp:
    payload = json.loads(resp.read().decode())
    print("http", resp.status, "model", payload.get("model"))
missing = urllib.request.Request(
    f"http://127.0.0.1:{port}/v1/chat/completions",
    data=body,
    headers={"Content-Type": "application/json"},
)
try:
    urllib.request.urlopen(missing, timeout=5)
    print("RESULT missing_run_id=UNEXPECTED")
except urllib.error.HTTPError as exc:
    print("RESULT missing_run_id_status", exc.code)
log_path = "$LOG"
text = open(log_path, encoding="utf-8").read()
print("RESULT log_contains_secret", str(secret in text))
print("RESULT log_contains_run_id", str("probe-run-1" in text))
row = json.loads(text.strip().splitlines()[-1])
print("RESULT log_row", json.dumps({k: row.get(k) for k in ("run_id", "prompt_tokens", "completion_tokens", "upstream", "model", "status")}))
ok = (
    secret not in text
    and row.get("run_id") == "probe-run-1"
    and row.get("upstream") == "stub"
    and row.get("model") == "deepseek-v4-flash-0731"
    and isinstance(row.get("prompt_tokens"), int)
    and row.get("prompt_tokens") > 0
)
print("GATEWAY_STUB_PASS" if ok else "GATEWAY_STUB_FAIL")
raise SystemExit(0 if ok else 1)
PY
rc=$?
echo "GATEWAY_STUB_DONE rc=$rc"
exit "$rc"
