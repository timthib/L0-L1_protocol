#!/usr/bin/env bash
set -euo pipefail
ROOT=/share/timotheethibault-local/l0l1
WT=$ROOT/wt-m7
PY=/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python
GW_PY=/share/timotheethibault-nfs/miniconda3/bin/python3.14
LOG=$ROOT/m7-runs/pilot.log
OUT=$ROOT/m7-runs/pilot_summary.json
INTL=https://dashscope-intl.aliyuncs.com/compatible-mode/v1

set -a
# shellcheck source=/dev/null
source "$ROOT/.env"
set +a

ensure_gateway() {
  if ! ss -ltnp 2>/dev/null | grep -q ':8787'; then
    nohup env DASHSCOPE_API_KEY="$DASHSCOPE_API_KEY" DASHSCOPE_BASE_URL="$INTL" \
      "$GW_PY" "$WT/setup/gateway/llm_gateway.py" --port 8787 \
      --log "$ROOT/m4-runs/gateway/usage.jsonl" >>/tmp/gw.log 2>&1 &
    sleep 2
  fi
}

health_singapore() {
  "$PY" <<'PY'
import json
import os
import sys
import urllib.error
import urllib.request

key = os.environ["DASHSCOPE_API_KEY"]
body = {
    "model": "deepseek-v4-flash-0731",
    "messages": [{"role": "user", "content": "ping"}],
    "max_tokens": 8,
    "enable_thinking": False,
}
req = urllib.request.Request(
    "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions",
    data=json.dumps(body).encode(),
    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    method="POST",
)
try:
    with urllib.request.urlopen(req, timeout=60) as resp:
        print("OK", resp.status)
except urllib.error.HTTPError as exc:
    print("FAIL", exc.code, exc.read()[:220].decode(errors="replace"))
    sys.exit(1)
PY
}

if [[ -f "$OUT" ]]; then
  echo "[m7-sg] pilot_summary exists, exiting" | tee -a "$LOG"
  exit 0
fi

ensure_gateway
echo "[m7-sg] Singapore retry loop started at $(TZ=Asia/Shanghai date)" >>"$LOG"
while true; do
  if [[ -f "$OUT" ]]; then
    echo "[m7-sg] done at $(TZ=Asia/Shanghai date)" >>"$LOG"
    exit 0
  fi
  if health_singapore >>"$LOG" 2>&1; then
    echo "[m7-sg] Singapore OK, starting pilot.runner at $(TZ=Asia/Shanghai date)" >>"$LOG"
    cd "$WT"
    exec "$PY" -u -m pilot.runner --output "$OUT" 2>&1 | tee -a "$LOG"
  else
    echo "[m7-sg] Singapore not ready, sleep 120s at $(TZ=Asia/Shanghai date)" >>"$LOG"
    sleep 120
  fi
done