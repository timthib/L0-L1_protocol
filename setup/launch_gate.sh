#!/usr/bin/env bash
# Launch gate for the sandbox (F21). Read-only: it changes no rule, file or run.
#
# Run it right before any launch (G1 pilot, search, test phase) and after every
# reboot. It exits 0 only if every check passes, and prints one line per check
# and a final LAUNCH_GATE=PASS or LAUNCH_GATE=FAIL. It sends no LLM request:
# the gateway check opens a TCP connection and closes it, so it costs nothing.
#
# Checks
#   firewall_rules   the L0L1_AGENT chain and its OUTPUT jump are loaded (root only;
#                    iptables rules do not survive a reboot, see l0l1-firewall.service)
#   uid              the agent process really runs as l0l1agent
#   net_*            as l0l1agent: no DNS, no outside TCP over IPv4 or IPv6, no other
#                    loopback port, and the gateway port reachable
#   read_*           as l0l1agent: data/, snapshot/harness_only, registry/, the
#                    operator's home and every path in L0L1_DENY_READ are unreadable;
#                    snapshot/agent_visible is readable
#   leak_canary      as l0l1agent, with the agent interpreter: the in-process leakage
#                    tests (harness/tests/test_leakage.py) pass, and no library route
#                    to a frame, file or builtins handle is found (torch included)
#
# Usage
#   sudo setup/launch_gate.sh
#   sudo L0L1_DENY_READ=/path/a:/path/b setup/launch_gate.sh
#   setup/launch_gate.sh            # without root: firewall_rules is skipped and
#                                   # the gate fails unless L0L1_GATE_NO_ROOT=1
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ "$(id -un)" == "root" ]]; then
  ROOT="${L0L1_ROOT:-/share/timotheethibault-local/l0l1}"
  OPERATOR_HOME="$(getent passwd "${SUDO_USER:-timotheethibault}" | cut -d: -f6)"
else
  ROOT="${L0L1_ROOT:-/share/$(id -un)-local/l0l1}"
  OPERATOR_HOME="${HOME:-}"
fi
PORT="${L0L1_GATEWAY_PORT:-8787}"
AGENT_PYTHON="${L0L1_AGENT_PYTHON:-/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python}"
FAILED=0

report() {  # name PASS|FAIL detail
  printf 'CHECK %-22s %s %s\n' "$1" "$2" "${3:-}"
  if [[ "$2" != "PASS" ]]; then FAILED=1; fi
}

if ! id l0l1agent >/dev/null 2>&1; then
  report agent_user FAIL "user l0l1agent does not exist"
  echo "LAUNCH_GATE=FAIL"
  exit 1
fi
AGENT_UID="$(id -u l0l1agent)"

# 1. Firewall rules are loaded.
if [[ "$(id -u)" -eq 0 ]]; then
  chain="$(iptables -S L0L1_AGENT 2>/dev/null || true)"
  jump="$(iptables -S OUTPUT 2>/dev/null | grep -- "--uid-owner $AGENT_UID" | grep -c -- "-j L0L1_AGENT" || true)"
  if [[ "$chain" == *"--dport $PORT -j ACCEPT"* && "$chain" == *"-j REJECT"* && "$jump" -ge 1 ]]; then
    report firewall_rules PASS "chain and OUTPUT jump present for uid $AGENT_UID"
  else
    report firewall_rules FAIL "run: sudo setup/apply_firewall.sh"
  fi
  if command -v ip6tables >/dev/null 2>&1 && ip6tables -L OUTPUT >/dev/null 2>&1; then
    if ip6tables -S L0L1_AGENT 2>/dev/null | grep -q -- "-j REJECT"; then
      report firewall_rules_v6 PASS
    else
      report firewall_rules_v6 FAIL "run: sudo setup/apply_firewall.sh"
    fi
  fi
  launcher=(runuser -u l0l1agent --)
else
  if [[ "${L0L1_GATE_NO_ROOT:-0}" == "1" ]]; then
    report firewall_rules PASS "skipped without root (L0L1_GATE_NO_ROOT=1); behaviour is checked below"
  else
    report firewall_rules FAIL "not root: cannot list iptables (set L0L1_GATE_NO_ROOT=1 to rely on the behaviour checks)"
  fi
  launcher=(sudo -n -u l0l1agent --)
fi

if [[ ! -x "$AGENT_PYTHON" ]]; then
  AGENT_PYTHON="$(command -v python3)"
fi

# 2-4. Behaviour as l0l1agent.
"${launcher[@]}" env \
  AGENT_UID="$AGENT_UID" PORT="$PORT" ROOT="$ROOT" OPERATOR_HOME="$OPERATOR_HOME" \
  DENY_READ="${L0L1_DENY_READ:-}" PYTHONPATH="$REPO" PYTHONDONTWRITEBYTECODE=1 \
  "$AGENT_PYTHON" "$REPO/setup/probes/10_launch_gate_agent.py"
status=$?
if [[ $status -ne 0 ]]; then FAILED=1; fi

if [[ $FAILED -eq 0 ]]; then
  echo "LAUNCH_GATE=PASS"
  exit 0
fi
echo "LAUNCH_GATE=FAIL"
exit 1
