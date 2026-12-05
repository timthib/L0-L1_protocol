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

exec >>"$LOG" 2>&1
echo "[finish_incr] start $(TZ=Asia/Shanghai date)"

"$PY" -c "from pilot.credits_schedule import maybe_wait_off_peak; maybe_wait_off_peak(lambda m: print(m, flush=True))" 2>/dev/null || true

set -a
# shellcheck source=/dev/null
source "$ROOT/.env"
set +a
cd "$WT"

until "$PY" -c "from pilot.m7_preflight import _check_api; _check_api(); print('SINGAPORE_OK')"; do
  echo "[finish_incr] waiting for Singapore API $(TZ=Asia/Shanghai date)"
  sleep 120
done

if ! "$PY" -m pilot.m7_preflight --summary "$SUMMARY" --archive "$ARCHIVE" 2>/dev/null; then
  echo "[finish_incr] archive not ready; trying rebuild_archive from preserved dirs"
  if "$PY" -m pilot.rebuild_archive "$M7"; then
    echo "[finish_incr] rebuild_archive ok"
  else
    if compgen -G "$M7/state/*.json" >/dev/null || compgen -G "$M7/l0-r*/frameworks/*/framework.py" >/dev/null; then
      echo "[finish_incr] resuming pilot.runner (preserve state, no wipe)"
      "$PY" -u -m pilot.runner --output "$SUMMARY" --preserve-runs
    else
      echo "[finish_incr] FATAL: no archive, no resumable state — restore from backup + framework trees manually"
      exit 1
    fi
    "$PY" -m pilot.rebuild_archive "$M7" || true
  fi
fi

"$PY" -m pilot.m7_preflight --summary "$SUMMARY" --archive "$ARCHIVE" --require-api
exec bash "$WT/pilot/m7_incremental_seeds.sh" 404 505