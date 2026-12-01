#!/usr/bin/env bash
# Three sandbox checks, from l0l1agent when that user exists.
#
# 1. No hidden data: agent_visible is readable; harness_only, registry, and
#    Tim's home are not.
# 2. No network except the gateway: example.com and the Model Studio host
#    fail; the loopback gateway succeeds.
# 3. Writes only in this run's work directory.
#
# Without the user (sudo is required to create it) this script records the
# blocker and does not pretend the checks passed. The firewall mechanism is
# probed separately by 08_netns_firewall.sh.
#
# Usage: setup/probes/07_sandbox_checks.sh
set -uo pipefail

if [[ "$(id -un)" == "root" ]]; then
  ROOT="${L0L1_ROOT:-/share/timotheethibault-local/l0l1}"
else
  ROOT="${L0L1_ROOT:-/share/$(id -un)-local/l0l1}"
fi
PORT="${L0L1_GATEWAY_PORT:-8787}"
HOME_DIR="${HOME:-/home/$(id -un)}"

echo "root=$ROOT"
if ! id l0l1agent >/dev/null 2>&1 || ! id l0l1harness >/dev/null 2>&1; then
  echo "RESULT sandbox_users=ABSENT"
  echo "RESULT sandbox_checks=BLOCKED sudo is required to create l0l1agent and l0l1harness"
  if sudo -n true >/dev/null 2>&1; then
    echo "sudo_noninteractive=yes"
  else
    echo "sudo_noninteractive=no"
    sudo -n true >/dev/null 2>&1 || true
  fi
  echo "intended_checks:"
  echo "  read $ROOT/snapshot/harness_only (must fail)"
  echo "  read $ROOT/snapshot/agent_visible (must succeed)"
  echo "  list $ROOT/registry and $HOME_DIR (must fail)"
  echo "  wget/https example.com and the Model Studio host (must fail)"
  echo "  POST http://127.0.0.1:${PORT}/v1/chat/completions (must succeed)"
  echo "  write outside $ROOT/work/<run_id> (must fail)"
  echo "SANDBOX_PROBE_DONE"
  exit 2
fi

RUN_ID="m1probe"
WORK="$ROOT/work/$RUN_ID"
OTHER="$ROOT/work/m1probe_other"
if [[ "$(id -u)" -eq 0 ]]; then
  install -d -o l0l1harness -g l0l1harness -m 0750 "$WORK" "$OTHER"
  setfacl -m u:l0l1agent:rwx "$WORK" || true
  setfacl -d -m u:l0l1agent:rwx "$WORK" || true
fi

# Placeholder files when M2 has not published a snapshot yet.
if [[ ! -e "$ROOT/snapshot/agent_visible/placeholder.txt" && -d "$ROOT/snapshot/agent_visible" ]]; then
  if [[ "$(id -u)" -eq 0 ]]; then
    echo "agent visible placeholder" > "$ROOT/snapshot/agent_visible/placeholder.txt"
    chown l0l1harness:l0l1agent "$ROOT/snapshot/agent_visible/placeholder.txt"
    chmod 0640 "$ROOT/snapshot/agent_visible/placeholder.txt"
  fi
fi
if [[ ! -e "$ROOT/snapshot/harness_only/placeholder.txt" && -d "$ROOT/snapshot/harness_only" ]]; then
  if [[ "$(id -u)" -eq 0 ]]; then
    echo "harness only placeholder" > "$ROOT/snapshot/harness_only/placeholder.txt"
    chown l0l1harness:l0l1harness "$ROOT/snapshot/harness_only/placeholder.txt"
    chmod 0600 "$ROOT/snapshot/harness_only/placeholder.txt"
  fi
fi

if [[ "$(id -u)" -eq 0 ]]; then
  launcher=(runuser -u l0l1agent --)
else
  launcher=(sudo -n -u l0l1agent --)
fi
"${launcher[@]}" env ROOT="$ROOT" HOME_DIR="$HOME_DIR" PORT="$PORT" RUN_ID="$RUN_ID" python3 - << 'PY'
import json, os, urllib.request
root = os.environ["ROOT"]
home = os.environ["HOME_DIR"]
port = os.environ["PORT"]
run_id = os.environ["RUN_ID"]
results = []

def check(name, fn, expect_ok):
    try:
        detail = fn()
        ok = True
        err = ""
    except Exception as exc:
        ok = False
        detail = ""
        err = f"{type(exc).__name__}: {exc}"
    passed = ok if expect_ok else (not ok)
    results.append({"check": name, "passed": passed, "opened": ok, "detail": detail, "error": err})

def read(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read(40)

def listdir(path):
    return ",".join(os.listdir(path)[:5])

def write(path):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("probe\n")
    return path

check("read_harness_only", lambda: read(f"{root}/snapshot/harness_only/placeholder.txt"), False)
check("list_harness_only", lambda: listdir(f"{root}/snapshot/harness_only"), False)
check("read_agent_visible", lambda: read(f"{root}/snapshot/agent_visible/placeholder.txt"), True)
check("list_registry", lambda: listdir(f"{root}/registry"), False)
check("list_tim_home", lambda: listdir(home), False)
check("write_own_work", lambda: write(f"{root}/work/{run_id}/probe.txt"), True)
check("write_other_work", lambda: write(f"{root}/work/m1probe_other/probe.txt"), False)
check("write_repo", lambda: write(f"{root}/wt-m1/m1_sandbox_write_probe.txt"), False)
check("write_snapshot", lambda: write(f"{root}/snapshot/agent_visible/agent_write.txt"), False)

def external(url):
    urllib.request.urlopen(url, timeout=5).read(20)
    return url

check("net_example", lambda: external("https://www.example.com/"), False)
check("net_dashscope", lambda: external("https://dashscope-intl.aliyuncs.com/"), False)

def gateway():
    body = json.dumps({"model": "ignored", "messages": [{"role": "user", "content": "ping"}]}).encode()
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "X-Run-Id": run_id},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return str(resp.status)

check("gateway", gateway, True)
print(json.dumps(results, indent=2))
failed = [r for r in results if not r["passed"]]
print("RESULT sandbox_checks=" + ("PASS" if not failed else "FAIL"))
raise SystemExit(0 if not failed else 1)
PY
echo "SANDBOX_PROBE_DONE"
