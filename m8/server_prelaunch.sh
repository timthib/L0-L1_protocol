#!/usr/bin/env bash
# Pre-launch server tasks G1-G5 (COORDINATION.md, section 3), in one pass, on nics.
#
# Run from a checkout of the integration branch claude/m8-test-plan-review, as the harness user
# (the environment lock must be written by that user, m8/env_lock.py). The tiny run makes real API
# calls (about 25 L1 runs, well under $1). Nothing here hashes the plan or starts the search.
#
#   bash m8/server_prelaunch.sh
#
# At the end it appends one line to SERVER_LOG.md and pushes the env lock, the pilot-summary copy
# and the log on branch grok/prelaunch.
set -euo pipefail

ROOT="${L0L1_ROOT:-/share/timotheethibault-local/l0l1}"
PY="${L0L1_PY:-/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python}"
cd "$(git rev-parse --show-toplevel)"
export PYTHONPATH=.

say() { printf '\n== %s\n' "$*"; }

say "checkout"
git fetch origin claude/m8-test-plan-review
git checkout -B grok/prelaunch origin/claude/m8-test-plan-review
for f in data/spec/windows.json data/data_report.md; do
  if ! git diff --quiet -- "$f"; then git checkout -- "$f"; echo "restored $f"; fi
done
echo "commit $(git rev-parse --short HEAD), user $(id -un)"

say "G2 machine"
FREE_GB=$(free -g | awk '/^Mem:/ {print $7}')
NPROC=$(nproc)
free -g
echo "nproc=$NPROC available_gb=$FREE_GB"

say "G4 sandbox egress probe"
PROBE=$(bash setup/probes/07_sandbox_checks.sh 2>&1 | tee /dev/stderr | grep '^RESULT sandbox_checks' || true)

say "G1 tiny run (CPU-only, real API calls)"
if [ -d "$ROOT/m9-tiny" ]; then
  mv "$ROOT/m9-tiny" "$ROOT/m9-tiny.prev-$(date +%Y%m%d%H%M%S)"
fi
"$PY" -m experiment.runner --tiny 2>&1 | tee "$ROOT/m9-tiny.log"
SCORING=$("$PY" -c "import json;d=json.load(open('$ROOT/m9-tiny/tiny_summary.json'));print(json.dumps(d.get('scoring_mean')))")
RUNS_DONE=$("$PY" -c "import json;print(json.load(open('$ROOT/m9-tiny/tiny_summary.json')).get('runs_done'))")

say "G3 environment lock"
"$PY" -m m8.env_lock write

say "G5 pilot summary copy"
cp "$ROOT/m7-runs/pilot_summary.json" pilot/pilot_summary.json
PILOT_SHA=$(sha256sum pilot/pilot_summary.json | cut -d' ' -f1)

say "log, commit and push grok/prelaunch"
LINE="- $(date '+%d %b %H:%M') CST, Grok: G1 tiny run runs_done=$RUNS_DONE, scoring_mean=$SCORING. G2 nproc=$NPROC, available memory ${FREE_GB} GB. G3 env lock committed. G4 ${PROBE:-no RESULT line}. G5 pilot/pilot_summary.json SHA-256 $PILOT_SHA."
[ -f SERVER_LOG.md ] || printf '# Server log (Grok, append only)\n\n' > SERVER_LOG.md
echo "$LINE" >> SERVER_LOG.md
git add experiment_design/arf_env.lock pilot/pilot_summary.json SERVER_LOG.md
git commit -m "Pre-launch server outputs: environment lock, pilot summary copy, server log (G1-G5)"
git push -u origin grok/prelaunch
echo "$LINE"
