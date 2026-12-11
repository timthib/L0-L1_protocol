#!/usr/bin/env bash
# Seed gate step 1 only: extend seed 404, remeasure gates, stop (no 505, no full pilot).
set -euo pipefail
export ROOT="${ROOT:-/share/timotheethibault-local/l0l1}"
export WT="${WT:-$ROOT/wt-m7}"
export PY="${PY:-/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python}"
export M7="${M7:-$ROOT/m7-runs}"
export SUMMARY="${SUMMARY:-$M7/pilot_summary.json}"
export ARCHIVE="${ARCHIVE:-$M7/archive/manifest.json}"
export LOG="${LOG:-$M7/seed_chain.log}"
cd "$WT"
export M7_INCREMENTAL_SEEDS=404
exec bash "$WT/pilot/m7_finish_then_incremental.sh"