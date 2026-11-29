#!/usr/bin/env bash
# Container inventory for M1. One command, read-only.
# Usage: setup/probes/01_inventory.sh
set -uo pipefail

if [[ "$(id -un)" == "root" ]]; then
  ROOT="${L0L1_ROOT:-/share/timotheethibault-local/l0l1}"
else
  ROOT="${L0L1_ROOT:-/share/$(id -un)-local/l0l1}"
fi

expand_cpus() {
  local spec="$1" n=0 part a b
  IFS=',' read -ra parts <<< "$spec"
  for part in "${parts[@]}"; do
    if [[ "$part" == *-* ]]; then
      a="${part%-*}"
      b="${part#*-}"
      n=$((n + b - a + 1))
    elif [[ -n "$part" ]]; then
      n=$((n + 1))
    fi
  done
  echo "$n"
}

echo "=== identity ==="
echo "date: $(date -Is)"
echo "whoami: $(id -un)"
echo "id: $(id)"
echo "hostname: $(hostname)"
echo "root: $ROOT"

echo "=== os ==="
if [[ -r /etc/os-release ]]; then
  # shellcheck disable=SC1091
  . /etc/os-release
  echo "os: ${PRETTY_NAME:-unknown}"
fi
echo "kernel: $(uname -srvmo)"

echo "=== cpu ==="
echo "nproc: $(nproc)"
echo "nproc_all: $(nproc --all)"
if [[ -r /sys/fs/cgroup/cpuset.cpus.effective ]]; then
  cpuset="$(tr -d '[:space:]' < /sys/fs/cgroup/cpuset.cpus.effective)"
  echo "cpuset_effective_count: $(expand_cpus "$cpuset")"
fi
lscpu | awk '/^Model name|^CPU\(s\)|^Thread|^Core\(s\)|^Socket|^Architecture/'

echo "=== memory ==="
free -h
echo -n "memory.max: "; cat /sys/fs/cgroup/memory.max 2>/dev/null || echo missing
echo -n "memory.current: "; cat /sys/fs/cgroup/memory.current 2>/dev/null || echo missing
echo -n "memory.high: "; cat /sys/fs/cgroup/memory.high 2>/dev/null || echo missing
awk '/MemTotal|MemAvailable|SwapTotal/ {print}' /proc/meminfo

echo "=== disk ==="
df -hT / /share/"$(id -un)"-local /share/public-local 2>/dev/null || df -hT / "$ROOT"

echo "=== python ==="
command -v python3 || true
python3 --version 2>&1 || true
command -v conda || true
conda -V 2>/dev/null || true
python3 -c 'import sys; print("executable", sys.executable)' 2>/dev/null || true
for mod in psutil pynvml httpx; do
  if python3 -c "import ${mod}" >/dev/null 2>&1; then
    python3 -c "import ${mod}; print('${mod}', getattr(${mod}, '__version__', 'ok'))" 2>/dev/null || echo "$mod import_ok"
  else
    echo "$mod missing"
  fi
done

echo "=== cgroup ==="
echo "fstype: $(findmnt -n -o FSTYPE /sys/fs/cgroup 2>/dev/null || echo unknown)"
echo -n "controllers: "; cat /sys/fs/cgroup/cgroup.controllers 2>/dev/null || echo missing
echo
echo -n "subtree_control: "; cat /sys/fs/cgroup/cgroup.subtree_control 2>/dev/null || echo missing
echo
echo -n "cgroup.type: "; cat /sys/fs/cgroup/cgroup.type 2>/dev/null || echo missing
echo
echo -n "cpu.max: "; cat /sys/fs/cgroup/cpu.max 2>/dev/null || echo missing
echo
if [[ -r /sys/fs/cgroup/user.slice/user-$(id -u).slice/cgroup.controllers ]]; then
  echo -n "user_slice_controllers: "
  cat "/sys/fs/cgroup/user.slice/user-$(id -u).slice/cgroup.controllers"
  echo
  echo -n "user_slice_subtree: "
  cat "/sys/fs/cgroup/user.slice/user-$(id -u).slice/cgroup.subtree_control"
  echo
fi
systemctl show "user@$(id -u).service" -p Delegate -p DelegateControllers 2>/dev/null || true
echo -n "systemd-run: "
if systemd-run --user --scope --collect --quiet true >/dev/null 2>&1; then
  echo "user_scope_ok"
else
  echo "user_scope_failed"
fi
if systemd-run --system --scope --collect --quiet true >/dev/null 2>&1; then
  echo "systemd-run system: ok"
else
  echo "systemd-run system: denied"
fi

echo "=== privileges ==="
if sudo -n true >/dev/null 2>&1; then
  echo "sudo_noninteractive: yes"
else
  echo "sudo_noninteractive: no ($(sudo -n true 2>&1 | head -1))"
fi
echo -n "l0l1agent: "; id l0l1agent 2>/dev/null || echo "absent"
echo -n "l0l1harness: "; id l0l1harness 2>/dev/null || echo "absent"
echo "curl: $(command -v curl || echo missing)"
echo "wget: $(command -v wget || echo missing)"
echo "iptables: $(command -v iptables || echo missing)"
echo "setfacl: $(command -v setfacl || echo missing)"

echo "=== key presence (value not printed) ==="
python3 - << 'PY'
import os
v = os.environ.get("DASHSCOPE_API_KEY")
print("DASHSCOPE_API_KEY:", "set" if v else "unset")
PY

echo "=== gpu ==="
if command -v nvidia-smi >/dev/null 2>&1; then
  nvidia-smi --query-gpu=index,name,driver_version,memory.total,memory.used,utilization.gpu,accounting.mode --format=csv
  echo "--- compute apps (host pids may be outside this pid namespace) ---"
  nvidia-smi --query-compute-apps=gpu_bus_id,pid,used_gpu_memory --format=csv
else
  echo "nvidia-smi missing"
fi

echo "=== layout ==="
ls -ld "$ROOT" "$ROOT/repo" "$ROOT/wt-m1" "$ROOT/wt-m2" "$ROOT/data" "$ROOT/snapshot" "$ROOT/work" "$ROOT/registry" 2>&1 || true
echo "INVENTORY_DONE"
