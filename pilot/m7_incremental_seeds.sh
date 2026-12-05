#!/usr/bin/env bash
# Incremental seed gate only: extend 404 → 505 → 606. NEVER runs pilot.runner.
set -euo pipefail

ROOT="${ROOT:-/share/timotheethibault-local/l0l1}"
WT="${WT:-$ROOT/wt-m7}"
PY="${PY:-/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python}"
M7="${M7:-$ROOT/m7-runs}"
SUMMARY="${SUMMARY:-$M7/pilot_summary.json}"
ARCHIVE="${ARCHIVE:-$M7/archive/manifest.json}"
LOG="${LOG:-$M7/seed_chain.log}"

exec >>"$LOG" 2>&1

echo "[incremental] start $(TZ=Asia/Shanghai date)"

set -a
# shellcheck source=/dev/null
source "$ROOT/.env"
set +a

cd "$WT"

"$PY" -m pilot.m7_preflight --summary "$SUMMARY" --archive "$ARCHIVE" --require-api

gate_pass() {
  "$PY" -c "
import json, sys
d=json.load(open(sys.argv[1]))
g=d.get('statistics',{}).get('gates',{})
print('1' if g.get('seed_gate_pass') else '0')
" "$SUMMARY"
}

for seed in "$@"; do
  present="$("$PY" -c "
import json, sys
s=int(sys.argv[1]); d=json.load(open(sys.argv[2]))
seen=set()
for k in ('l0_runs','independent_runs'):
  for run in d.get(k,[]):
    for fw in run.get('frameworks',[]):
      for tsc in fw.get('task_seed_checkpoints',{}).values():
        seen.update(int(x) for x in tsc)
print('skip' if s in seen else 'run')
" "$seed" "$SUMMARY")"
  if [[ "$present" == "skip" ]]; then
    echo "[incremental] seed $seed already in summary"
  else
    echo "[incremental] extending seed $seed $(TZ=Asia/Shanghai date)"
    "$PY" -u -m pilot.seed_extend --seed "$seed" --summary "$SUMMARY"
  fi
  if [[ "$(gate_pass)" == "1" ]]; then
    echo "[incremental] seed gate PASS at $(TZ=Asia/Shanghai date)"
    exit 0
  fi
done

echo "[incremental] seed gate still fail after requested seeds $(TZ=Asia/Shanghai date)"
exit 2