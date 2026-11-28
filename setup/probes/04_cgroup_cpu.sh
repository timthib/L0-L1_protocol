#!/usr/bin/env bash
# Can this container give each L1 run a cgroup with cpu.max, memory.max, and
# a cpu.stat that counts children? One command.
#
# Usage: setup/probes/04_cgroup_cpu.sh
set -uo pipefail

OUT="${L0L1_PROBE_DIR:-/share/timotheethibault-local/l0l1/work/probe_out}"
mkdir -p "$OUT"
UIDN="$(id -u)"
USER_SLICE="/sys/fs/cgroup/user.slice/user-${UIDN}.slice"

echo "=== controllers ==="
echo -n "root_controllers: "; cat /sys/fs/cgroup/cgroup.controllers 2>/dev/null; echo
echo -n "root_subtree: "; cat /sys/fs/cgroup/cgroup.subtree_control 2>/dev/null; echo
echo -n "user_controllers: "; cat "$USER_SLICE/cgroup.controllers" 2>/dev/null; echo
echo -n "user_subtree: "; cat "$USER_SLICE/cgroup.subtree_control" 2>/dev/null; echo
systemctl show "user@${UIDN}.service" -p Delegate -p DelegateControllers 2>/dev/null || true

echo "=== enable cpu controller (expect denial without root) ==="
python3 - << PY
def try_write(path):
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("+cpu")
        print(f"enable {path}: ok")
    except OSError as exc:
        print(f"enable {path}: {exc.errno} {exc.strerror}")
try_write("/sys/fs/cgroup/user.slice/cgroup.subtree_control")
try_write("$USER_SLICE/cgroup.subtree_control")
PY

echo "=== cpu.stat on a user scope, including children ==="
stat_out="$(systemd-run --user --scope --collect bash -c '
set +e
CG=$(cut -d: -f3 /proc/self/cgroup)
echo "scope=$CG"
echo -n "controllers="
cat /sys/fs/cgroup$CG/cgroup.controllers
echo
echo -n "cpu.max_present="
if [[ -e /sys/fs/cgroup$CG/cpu.max ]]; then echo yes; cat /sys/fs/cgroup$CG/cpu.max; else echo no; fi
before=$(awk "/^usage_usec /{print \$2}" /sys/fs/cgroup$CG/cpu.stat)
python3 - << "PY"
import os, time
def burn(seconds):
    end = time.perf_counter() + seconds
    x = 0
    while time.perf_counter() < end:
        x += 1
    return x
# Parent burns 0.4s and four children burn 0.4s. A stat that ignores
# children moves by about 0.4s; one that counts them moves by about 2.0s.
kids = []
for _ in range(4):
    pid = os.fork()
    if pid == 0:
        burn(0.4)
        os._exit(0)
    kids.append(pid)
burn(0.4)
for pid in kids:
    os.waitpid(pid, 0)
PY
after=$(awk "/^usage_usec /{print \$2}" /sys/fs/cgroup$CG/cpu.stat)
echo "usage_before=$before"
echo "usage_after=$after"
echo "usage_delta=$((after - before))"
echo "+cpu_in_scope=$(echo +cpu > /sys/fs/cgroup$CG/cgroup.subtree_control 2>&1 || true)"
' 2>&1)"
echo "$stat_out"
delta="$(echo "$stat_out" | awk -F= '/^usage_delta=/{print $2}' | tail -1)"
cpu_max_line="$(echo "$stat_out" | awk -F= '/^cpu.max_present=/{print $2}' | tail -1)"
if [[ "$cpu_max_line" == yes* ]]; then
  echo "RESULT cgroup_cpu_max=YES"
else
  echo "RESULT cgroup_cpu_max=NO"
fi
if [[ -n "${delta:-}" && "$delta" -ge 1400000 ]]; then
  echo "RESULT cgroup_cpu_stat_counts_children=YES delta_usec=$delta"
elif [[ -n "${delta:-}" ]]; then
  echo "RESULT cgroup_cpu_stat_counts_children=NO delta_usec=$delta"
else
  echo "RESULT cgroup_cpu_stat_counts_children=UNKNOWN"
fi

echo "=== memory.max kills an over-cap allocation ==="
set +e
systemd-run --user --scope -p MemoryMax=64M -p MemorySwapMax=0 --collect python3 - << 'PY'
buf = []
for i in range(16):
    buf.append(bytearray(16 * 1024 * 1024))
    print("alloc_mb", (i + 1) * 16, flush=True)
print("survived", len(buf) * 16)
PY
mem_rc=$?
set -e
echo "memory_exit=$mem_rc"
if [[ "$mem_rc" -eq 137 ]]; then
  echo "RESULT cgroup_memory_max=YES exit=137"
else
  echo "RESULT cgroup_memory_max=NO exit=$mem_rc"
fi

echo "=== same-user migration out of a scope ==="
mig_out="$(systemd-run --user --scope --unit=l0l1scopea --collect bash -c '
set +e
A=$(cut -d: -f3 /proc/self/cgroup)
systemd-run --user --scope --unit=l0l1scopeb sleep 30 >/dev/null 2>&1 &
sleep 0.4
B=$(systemctl --user show -p ControlGroup --value l0l1scopeb.scope 2>/dev/null || true)
echo "A=$A"
echo "B=$B"
if [[ -n "$B" ]]; then
  if echo $$ > /sys/fs/cgroup$B/cgroup.procs 2>"'"$OUT"'/migrate_err"; then
    echo "migrate_write=ok"
  else
    echo "migrate_write=fail"
    cat "'"$OUT"'/migrate_err"
  fi
  echo "now=$(cut -d: -f3 /proc/self/cgroup)"
fi
systemctl --user stop l0l1scopeb.scope >/dev/null 2>&1 || true
' 2>&1)" || true
echo "$mig_out"
if echo "$mig_out" | grep -q "now=.*/l0l1scopeb.scope"; then
  echo "RESULT same_user_can_leave_cgroup=YES"
else
  echo "RESULT same_user_can_leave_cgroup=NO"
fi
systemctl --user stop l0l1scopea.scope l0l1scopeb.scope >/dev/null 2>&1 || true

echo "=== cgroup.kill versus setpgrp ==="
rm -f "$OUT/setpgrp_pid"
systemd-run --user --scope --unit=l0l1killtest --collect python3 - << PY &
import os, time
pid = os.fork()
if pid == 0:
    os.setpgrp()
    open("$OUT/setpgrp_pid", "w").write(str(os.getpid()))
    time.sleep(60)
    os._exit(0)
time.sleep(60)
PY
for _ in 1 2 3 4 5 6 7 8 9 10; do
  [[ -s "$OUT/setpgrp_pid" ]] && break
  sleep 0.1
done
spid="$(cat "$OUT/setpgrp_pid" 2>/dev/null || true)"
cg="$(systemctl --user show -p ControlGroup --value l0l1killtest.scope 2>/dev/null || true)"
echo "setpgrp_pid=$spid cgroup=$cg"
kill_result="UNKNOWN"
if [[ -n "$cg" && -n "$spid" ]]; then
  echo 1 > "/sys/fs/cgroup${cg}/cgroup.kill" 2>"$OUT/cgroup_kill_err" || true
  sleep 0.2
  if kill -0 "$spid" 2>/dev/null; then
    kill_result="NO"
    echo "setpgrp child still alive"
  else
    kill_result="YES"
    echo "setpgrp child was killed with the cgroup"
  fi
else
  echo "kill setup failed"
  cat "$OUT/cgroup_kill_err" 2>/dev/null || true
fi
echo "RESULT cgroup_kill_includes_setpgrp=$kill_result"
systemctl --user stop l0l1killtest.scope >/dev/null 2>&1 || true
echo "CGROUP_PROBE_DONE"
