#!/usr/bin/env bash
# Finish in-progress preserved pilot ONLY if archive incomplete; then incremental seeds.
# Does not wipe state or run dirs. Never starts a fresh S=3 from scratch.
set -euo pipefail

ROOT="${ROOT:-/share/timotheethibault-local/l0l1}"
WT="${WT:-$ROOT/wt-m7}"
PY="${PY:-/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python}"
M7="${M7:-$ROOT/m7-runs}"
SUMMARY="${SUMMARY:-$M7/pilot_summary.json}"
ARCHIVE="${ARCHIVE:-$M7/archive/manifest.json}"
LOG="${LOG:-$M7/seed_chain.log}"
# Comma-free seed list: default 404 only (M7_INCREMENTAL_SEEDS=404 or 404,505)
INCR_SEEDS="${M7_INCREMENTAL_SEEDS:-404}"

exec >>"$LOG" 2>&1
echo "[finish_incr] start $(TZ=Asia/Shanghai date) incremental_seeds=${INCR_SEEDS}"

set -a
# shellcheck source=/dev/null
source "$ROOT/.env"
set +a
cd "$WT"

"$PY" -c "from pilot.credits_schedule import maybe_wait_off_peak; maybe_wait_off_peak(lambda m: print(m, flush=True))"

n_jobs() {
  if [[ ! -f "$ARCHIVE" ]]; then
    echo 0
    return
  fi
  "$PY" -c "import json; print(int(json.load(open('$ARCHIVE')).get('n_jobs') or 0))"
}

expected_jobs() {
  if [[ ! -f "$SUMMARY" ]]; then
    echo 0
    return
  fi
  "$PY" -c "
import json
d=json.load(open('$SUMMARY'))
print(sum(len(r.get('frameworks') or []) for k in ('l0_runs','independent_runs') for r in d.get(k) or []))
"
}

until "$PY" -c "from pilot.m7_preflight import _check_api; _check_api(); print('SINGAPORE_OK')"; do
  echo "[finish_incr] waiting for Singapore API $(TZ=Asia/Shanghai date)"
  sleep 120
done

EXP="$(expected_jobs)"
if [[ "$EXP" -lt 1 ]]; then
  echo "[finish_incr] FATAL: summary has no frameworks: $SUMMARY"
  exit 1
fi

if ! "$PY" -m pilot.m7_preflight --summary "$SUMMARY" --archive "$ARCHIVE" 2>/dev/null; then
  echo "[finish_incr] archive not ready (need n_jobs=$EXP, have $(n_jobs))"
  "$PY" -m pilot.rebuild_archive "$M7" || true
  if [[ "$(n_jobs)" -lt "$EXP" ]]; then
    if compgen -G "$M7/state/*.json" >/dev/null || compgen -G "$M7/l0-r*/frameworks/*/framework.py" >/dev/null; then
      echo "[finish_incr] resuming pilot.runner (preserve state, no wipe)"
      "$PY" -u -m pilot.runner --output "$SUMMARY" --preserve-runs
      "$PY" -m pilot.rebuild_archive "$M7" || true
    else
      echo "[finish_incr] FATAL: cannot seed_extend without $EXP archived frameworks"
      exit 1
    fi
  fi
fi

"$PY" -m pilot.m7_preflight --summary "$SUMMARY" --archive "$ARCHIVE" --require-api
# shellcheck disable=SC2086
exec bash "$WT/pilot/m7_incremental_seeds.sh" ${INCR_SEEDS//,/ }