#!/usr/bin/env bash
# Incremental M7 seed gate: one new seed per pass (404, 505, 606), max S=6.
# Requires $ROOT/m7-runs/archive/manifest.json (from pilot --preserve-runs).
set -euo pipefail

ROOT="${ROOT:-/share/timotheethibault-local/l0l1}"
WT="${WT:-$ROOT/wt-m7}"
PY="${PY:-/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python}"
M7="$ROOT/m7-runs"
SUMMARY="$M7/pilot_summary.json"
ARCHIVE="$M7/archive/manifest.json"
LOG="$M7/seed_chain.log"

exec >>"$LOG" 2>&1

echo "[seed_chain] start $(TZ=Asia/Shanghai date)"

set -a
# shellcheck source=/dev/null
source "$ROOT/.env"
set +a

health() {
  "$PY" -c "
import json, os, urllib.request
b={'model':'deepseek-v4-flash-0731','messages':[{'role':'user','content':'ping'}],'max_tokens':8,'enable_thinking':False}
req=urllib.request.Request('https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions',
  data=json.dumps(b).encode(), headers={'Authorization':'Bearer '+os.environ['DASHSCOPE_API_KEY'],'Content-Type':'application/json'}, method='POST')
urllib.request.urlopen(req, timeout=60)
print('SINGAPORE_OK')
"
}

until health; do
  echo "[seed_chain] waiting for Singapore API $(TZ=Asia/Shanghai date)"
  sleep 120
done

cd "$WT"

if [[ -f "$ARCHIVE" ]]; then
  NJOBS="$("$PY" -c "import json; print(json.load(open('$ARCHIVE')).get('n_jobs',0))")"
  if [[ "${NJOBS:-0}" -lt 1 ]]; then
    echo "[seed_chain] empty archive manifest — rebuilding archive from run dirs"
    (cd "$WT" && "$PY" -c "import json; from pathlib import Path; from pilot.archive import archive_m7_runs; p=archive_m7_runs(Path('$M7')); print('n_jobs', json.load(open(p/'manifest.json')).get('n_jobs'))" 2>&1 | tee -a "$LOG") || true
  fi
fi

if [[ ! -f "$ARCHIVE" ]] || [[ "$("$PY" -c "import json; print(json.load(open('$ARCHIVE')).get('n_jobs',0))" 2>/dev/null)" -lt 1 ]]; then
  if [[ "${M7_ALLOW_FULL_REBUILD:-0}" != "1" ]]; then
    echo "[seed_chain] FATAL: archive missing or empty — refusing full pilot (set M7_ALLOW_FULL_REBUILD=1 to override)"
    echo "[seed_chain] Use pilot/m7_finish_then_incremental.sh or pilot.rebuild_archive after preserve-runs"
    exit 1
  fi
  echo "[seed_chain] M7_ALLOW_FULL_REBUILD=1 — rebuilding pilot (S=3) with --preserve-runs"
  if [[ -f "$SUMMARY" ]]; then
    cp -a "$SUMMARY" "$M7/pilot_summary_s3_backup_$(date +%Y%m%dT%H%M%S).json"
  fi
  rm -f "$M7/state"/*.json 2>/dev/null || true
  rm -rf "$M7"/l0-r* "$M7"/independent-r* "$M7/archive" 2>/dev/null || true
  "$PY" -u -m pilot.runner --output "$SUMMARY" --preserve-runs
fi

gate_pass() {
  "$PY" -c "
import json, sys
p=sys.argv[1]
d=json.load(open(p))
g=d.get('statistics',{}).get('gates',{})
print('1' if g.get('seed_gate_pass') else '0')
" "$SUMMARY"
}

NEW_SEEDS=(404 505 606)
for seed in "${NEW_SEEDS[@]}"; do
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
    echo "[seed_chain] seed $seed already in summary"
  else
    echo "[seed_chain] extending seed $seed $(TZ=Asia/Shanghai date)"
    "$PY" -u -m pilot.seed_extend --seed "$seed" --summary "$SUMMARY"
  fi
  if [[ "$(gate_pass)" == "1" ]]; then
    echo "[seed_chain] seed gate PASS at $(TZ=Asia/Shanghai date)"
    exit 0
  fi
  nseeds="$("$PY" -c "import json;d=json.load(open('$SUMMARY'));print(d.get('config',{}).get('s',3))")"
  if [[ "$nseeds" -ge 6 ]]; then
    echo "[seed_chain] reached S=6, seed gate still fail — stop for Tim"
    exit 2
  fi
done

echo "[seed_chain] exhausted new seeds without pass"
exit 2