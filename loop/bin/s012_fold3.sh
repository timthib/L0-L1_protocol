#!/bin/bash
# 012: relaunch the search for fold 3 with all checks inside. Does not wait for G3. NEVER D0.
# Run detached:  nohup bash $R/m12/loop/s012_fold3.sh > $R/m12/loop/s012.out 2>&1 &
set -u
R=/share/timotheethibault-local/l0l1; M=$R/m9c-runs; P=/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python
H=705fe16d900f823020d9cf64b8c00241d493c3983978cec24dc9c0914959c432
TP="--root $R/m11c --search-root $M"
log(){ echo "$(date -u +%FT%TZ) $*"; }
umask 077; cd $R/repo || exit 1
mkdir $R/m12/loop/012.started || { log "012 already started once; exiting"; exit 1; }

log "--- step 1: no test-phase output may exist"
ls -la $R/m11c; ls $R/m11c/fold* 2>&1 | head
[ -e $R/m11c/testphase.lock.json ] && log "NOTE: lock exists (written by 013); test outputs:" && ls $R/m11c/fold*/ 2>&1 | head
log "D-13 sha256: $(sha256sum $R/m12/loop/D-13.md 2>/dev/null | cut -c1-64)"

log "--- step 2: fold-3 modes"
stat -c '%a' $M/runs/m9*-f3-* | sort | uniq -c
if stat -c '%a' $M/runs/m9*-f3-* | grep -qx 0; then
  [ -f $R/m12/loop/fold3_modes.txt ] || { log "mode 000 left and no fold3_modes.txt: STOP"; exit 2; }
  while read m d; do chmod "$m" "$M/runs/$d"; done < $R/m12/loop/fold3_modes.txt
  stat -c '%a' $M/runs/m9*-f3-* | grep -qx 0 && { log "mode 000 still present: STOP"; exit 2; }
fi
pgrep -f "^$P -m experiment.runner --execute" && { log "a runner is already up: STOP"; exit 2; }
tail -1 $R/m12/launch_gate.log | grep -q LAUNCH_GATE=PASS || { log "launch gate not PASS: STOP"; exit 2; }
log "gate file age h: $(( ($(date +%s) - $(stat -c %Y $R/m12/launch_gate.log)) / 3600 ))"

sha256sum $M/fold_1.done $M/fold_2.done $R/m11c/freeze/* > $R/m12/loop/pre012.sha; cat $R/m12/loop/pre012.sha
env PYTHONPATH=. $P -m testphase status $TP 2>&1 | tail -15
$P -I $R/m12/loop/proof.py snap $M $R/m12/loop/l1_snapshot_012.json || { log "proof snap failed: STOP"; exit 3; }
N0=$(find $M/runs/m9*-f3-*/l1 -name '*.json' 2>/dev/null | wc -l); log "fold-3 L1 docs before: $N0"

tmux new-window -d -t m9c -n fold3 "cd $R/repo && export PYTHONPATH=. TEST_PLAN_HASH=$H LOKY_MAX_CPU_COUNT=4 && $P -m m8.hash_plan verify --plan m8/test_plan.v3.md --lock m8/test_plan.v3.lock.json && $P -m experiment.runner --execute --root $M --plan m8/test_plan.v3.md --lock m8/test_plan.v3.lock.json --launch-gate $R/m12/launch_gate.log --score-parallel 49 2>&1 | tee -a $R/m9c-runs.launch.log; exec bash"
log "fold-3 relaunch started"
sleep 900
RP=$(pgrep -f "^$P -m experiment.runner --execute" | head -1); log "runner pid=$RP args=$(ps -o args= -p $RP | cut -c1-80)"
OUT=$($P -I $R/m12/loop/proof.py prove $M $R/m12/loop/l1_snapshot_012.json 2>&1 | tail -3); echo "$OUT"
SHA=$(sha256sum -c $R/m12/loop/pre012.sha 2>&1); echo "$SHA"
if ! echo "$OUT" | grep -q "MISSING 0 CHANGED 0" || echo "$SHA" | grep -vq ': OK$'; then
  [ -n "$RP" ] && kill -INT $RP; log "PROOF OR FREEZE CHECK FAILED: runner $RP sent one kill -INT."
  for i in $(seq 1 60); do ps -p "$RP" >/dev/null 2>&1 || break; sleep 10; done
  ps -p "$RP" >/dev/null 2>&1 && log "RUNNER $RP STILL UP after 10 min: needs a hand. STOP." || log "runner gone. STOP."; exit 4
fi
env PYTHONPATH=. $P -m testphase status $TP 2>&1 | tail -15
$P $R/m12/loop/status.py 2>&1 | tail -15
N1=$(find $M/runs/m9*-f3-*/l1 -name '*.json' | wc -l); sleep 900; N2=$(find $M/runs/m9*-f3-*/l1 -name '*.json' | wc -l)
log "fold-3 L1 docs: $N0 -> $N1 (15 min) -> $N2 (30 min); per hour ~$(( (N2-N1)*4 ))"
log "012 script done: fold 3 search running, folds 1-2 untouched."
