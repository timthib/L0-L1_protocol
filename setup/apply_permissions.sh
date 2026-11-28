#!/usr/bin/env bash
# Owners and modes for the sandbox. Re-run after M2 finishes writing the
# snapshot, and again any time the tree is recreated. Idempotent.
#
# Does not modify $ROOT/data. Does not print secrets.
#
#   sudo setup/apply_permissions.sh                 # apply to the real tree
#   setup/apply_permissions.sh --dry-run            # print actions
#   sudo setup/apply_permissions.sh grant-run ID    # one work directory
#
# M1 did not run this against $ROOT/snapshot or $ROOT/data. Those directories
# belong to the M2 agent until Tim applies this script.
set -euo pipefail

DRY=0
ACTION="apply"
RUN_ID=""
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY=1
  shift || true
fi
if [[ "${1:-}" == "grant-run" ]]; then
  ACTION="grant-run"
  RUN_ID="${2:-}"
  if [[ -z "$RUN_ID" || ! "$RUN_ID" =~ ^[A-Za-z0-9_.:-]{1,128}$ ]]; then
    echo "grant-run needs a run id of letters, digits, _ . : -" >&2
    exit 2
  fi
elif [[ -n "${1:-}" ]]; then
  echo "unknown argument: $1" >&2
  exit 2
fi

if [[ "$(id -un)" == "root" ]]; then
  ROOT="${L0L1_ROOT:-/share/timotheethibault-local/l0l1}"
else
  ROOT="${L0L1_ROOT:-/share/$(id -un)-local/l0l1}"
fi

run() {
  if [[ "$DRY" -eq 1 ]]; then
    printf 'DRY'
    printf ' %q' "$@"
    printf '\n'
  else
    "$@"
  fi
}

require_root() {
  if [[ "$DRY" -eq 1 ]]; then
    return
  fi
  if [[ "$(id -u)" -ne 0 ]]; then
    echo "apply_permissions.sh must run as root (sudo), or pass --dry-run." >&2
    exit 1
  fi
}

ensure_user() {
  local name="$1" home="$2"
  if [[ "$DRY" -eq 1 ]]; then
    echo "DRY useradd --system --user-group --home-dir $home --create-home --shell /usr/sbin/nologin $name  # if missing"
    return
  fi
  if id "$name" >/dev/null 2>&1; then
    echo "user $name already exists: $(id "$name")"
    return
  fi
  useradd --system --user-group --home-dir "$home" --create-home --shell /usr/sbin/nologin "$name"
  chmod 700 "$home"
  echo "created $name"
}

ensure_acl() {
  if command -v setfacl >/dev/null 2>&1; then
    return
  fi
  if [[ "$DRY" -eq 1 ]]; then
    echo "DRY apt-get install -y acl"
    return
  fi
  apt-get install -y acl
}

grant_run() {
  local dest="$ROOT/work/$RUN_ID"
  # Owner is the harness. The agent is granted write only on this directory
  # via ACL, so other run directories stay inaccessible.
  run install -d -o l0l1harness -g l0l1harness -m 0750 "$dest"
  if [[ "$DRY" -eq 1 ]]; then
    echo "DRY setfacl -m u:l0l1agent:rwx $dest"
    echo "DRY setfacl -d -m u:l0l1agent:rwx $dest"
  else
    setfacl -m u:l0l1agent:rwx "$dest"
    setfacl -d -m u:l0l1agent:rwx "$dest"
  fi
  echo "granted $dest"
}

apply_tree() {
  ensure_user l0l1agent /var/lib/l0l1agent
  ensure_user l0l1harness /var/lib/l0l1harness
  ensure_acl

  run install -d -o l0l1harness -g l0l1harness -m 0755 "$ROOT/snapshot"
  run install -d -o l0l1harness -g l0l1agent -m 2750 "$ROOT/snapshot/agent_visible"
  run install -d -o l0l1harness -g l0l1harness -m 0700 "$ROOT/snapshot/harness_only"
  run install -d -o l0l1harness -g l0l1harness -m 0700 "$ROOT/registry"
  # 0751: the agent can traverse to a known run directory and cannot list siblings.
  run install -d -o l0l1harness -g l0l1harness -m 0751 "$ROOT/work"

  if [[ "$DRY" -eq 0 && -d "$ROOT/snapshot/agent_visible" ]]; then
    chown -R l0l1harness:l0l1agent "$ROOT/snapshot/agent_visible"
    find "$ROOT/snapshot/agent_visible" -type d -exec chmod 2750 {} +
    find "$ROOT/snapshot/agent_visible" -type f -exec chmod 0640 {} +
    setfacl -R -m g:l0l1agent:rX "$ROOT/snapshot/agent_visible"
    setfacl -R -d -m g:l0l1agent:rX "$ROOT/snapshot/agent_visible"
  elif [[ "$DRY" -eq 1 ]]; then
    echo "DRY chown/chmod/setfacl agent_visible for group read, no group write"
  fi

  if [[ "$DRY" -eq 0 && -d "$ROOT/snapshot/harness_only" ]]; then
    chown -R l0l1harness:l0l1harness "$ROOT/snapshot/harness_only"
    find "$ROOT/snapshot/harness_only" -type d -exec chmod 0700 {} +
    find "$ROOT/snapshot/harness_only" -type f -exec chmod 0600 {} +
  fi
  if [[ "$DRY" -eq 0 && -d "$ROOT/registry" ]]; then
    chown l0l1harness:l0l1harness "$ROOT/registry"
    chmod 0700 "$ROOT/registry"
    # Files already in the registry stay harness-only.
    find "$ROOT/registry" -mindepth 1 -exec chown l0l1harness:l0l1harness {} +
    find "$ROOT/registry" -type d -exec chmod 0700 {} +
    find "$ROOT/registry" -type f -exec chmod 0600 {} +
  fi

  # Tim's home and the git worktrees are intentionally not modified.
  echo "permissions_ok root=$ROOT"
  echo "not_modified: $ROOT/data, home directory, git worktrees"
}

require_root
if [[ "$ACTION" == "grant-run" ]]; then
  ensure_acl
  if [[ "$DRY" -eq 0 ]] && ! id l0l1harness >/dev/null 2>&1; then
    echo "l0l1harness is missing. Run without grant-run first." >&2
    exit 1
  fi
  grant_run
else
  apply_tree
fi
