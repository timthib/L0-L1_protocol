#!/usr/bin/env bash
# Re-apply the l0l1agent egress firewall. iptables rules do not survive a
# container restart, so run this again after boot.
#
# The agent uid may open TCP to 127.0.0.1:$PORT (the harness LLM gateway) and
# nothing else, DNS included. The gateway process runs as a different uid, so
# its replies are not subject to this chain.
#
# Requires root in the container's network namespace. Owner match was verified
# in a user+network namespace by setup/probes/08_netns_firewall.sh.
#
# Usage:
#   sudo setup/apply_firewall.sh
#   sudo L0L1_GATEWAY_PORT=8787 setup/apply_firewall.sh
#   sudo setup/apply_firewall.sh --remove
set -euo pipefail

PORT="${L0L1_GATEWAY_PORT:-8787}"
ACTION="apply"
if [[ "${1:-}" == "--remove" ]]; then
  ACTION="remove"
elif [[ -n "${1:-}" ]]; then
  echo "unknown argument: $1" >&2
  exit 2
fi

if [[ "$(id -u)" -ne 0 ]]; then
  echo "apply_firewall.sh must run as root (sudo). Not applying rules." >&2
  exit 1
fi

if ! id l0l1agent >/dev/null 2>&1; then
  echo "user l0l1agent does not exist. Run setup/apply_permissions.sh first." >&2
  exit 1
fi

AGENT_UID="$(id -u l0l1agent)"
CHAIN="L0L1_AGENT"

remove_jump() {
  local bin="$1"
  while "$bin" -D OUTPUT -m owner --uid-owner "$AGENT_UID" -j "$CHAIN" 2>/dev/null; do
    :
  done
}

apply_v4() {
  iptables -N "$CHAIN" 2>/dev/null || true
  iptables -F "$CHAIN"
  remove_jump iptables
  if [[ "$ACTION" == "remove" ]]; then
    iptables -X "$CHAIN" 2>/dev/null || true
    return
  fi
  # New connections only to the loopback gateway. Established packets to that
  # port also match --dport, so the agent's ACKs are allowed. Do not accept
  # sport $PORT: that would let the agent bind the gateway port and connect out.
  iptables -A "$CHAIN" -o lo -p tcp -d 127.0.0.1 --dport "$PORT" -j ACCEPT
  iptables -A "$CHAIN" -j REJECT --reject-with icmp-host-prohibited
  iptables -I OUTPUT 1 -m owner --uid-owner "$AGENT_UID" -j "$CHAIN"
}

apply_v6() {
  if ! command -v ip6tables >/dev/null 2>&1; then
    echo "ip6tables: absent, skipping ipv6"
    return
  fi
  if ! ip6tables -L OUTPUT >/dev/null 2>&1; then
    echo "ip6tables: cannot list OUTPUT, skipping ipv6"
    return
  fi
  ip6tables -N "$CHAIN" 2>/dev/null || true
  ip6tables -F "$CHAIN"
  remove_jump ip6tables
  if [[ "$ACTION" == "remove" ]]; then
    ip6tables -X "$CHAIN" 2>/dev/null || true
    return
  fi
  # The gateway is IPv4 loopback only. Reject all IPv6 from the agent uid.
  ip6tables -A "$CHAIN" -j REJECT --reject-with icmp6-adm-prohibited
  ip6tables -I OUTPUT 1 -m owner --uid-owner "$AGENT_UID" -j "$CHAIN"
}

apply_v4
apply_v6
echo "firewall_${ACTION}_ok uid=${AGENT_UID} port=${PORT}"
iptables -L OUTPUT -n -v | head -20
iptables -L "$CHAIN" -n -v 2>/dev/null || true
