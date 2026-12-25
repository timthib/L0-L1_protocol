#!/bin/bash
# 013: restart G3 with LOKY_MAX_CPU_COUNT=2, then by itself: lock, then fold 1 and 2 test runs. NEVER D0.
# Run detached:  nohup bash $R/m12/loop/s013_g3_chain.sh <old_g3_pid> > $R/m12/loop/s013.out 2>&1 &
set -u
R=/share/timotheethibault-local/l0l1; M=$R/m9c-runs; P=/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python
H=705fe16d900f823020d9cf64b8c00241d493c3983978cec24dc9c0914959c432
TP="--root $R/m11c --search-root $M"; PLAN="--plan m8/test_plan.v3.md --plan-lock m8/test_plan.v3.lock.json"
ENV="env PYTHONPATH=. OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 TEST_PLAN_HASH=$H"
log(){ echo "$(date -u +%FT%TZ) $*"; }
umask 077; cd $R/repo || exit 1
mkdir $R/m12/loop/013.started || { log "013 already started once; exiting"; exit 1; }

OLD=${1:-}
if [ -n "$OLD" ] && ps -o args= -p "$OLD" | grep -q rehearse-synthetic; then
  kill -TERM "$OLD"; sleep 20; ps -p "$OLD" >/dev/null && kill -KILL "$OLD"; log "old G3 $OLD stopped"
fi
tmux new-window -d -t m9c -n g3c "cd $R/repo && $ENV LOKY_MAX_CPU_COUNT=2 timeout 7200 $P -m testphase rehearse-synthetic $TP --r 1 --s 1 --outer-i 2 --parallel 4 2>&1 | tee $R/m11c/g3c.log; exec bash"
sleep 60
PID=$(pgrep -f "^$P -m testphase rehearse-synthetic" | head -1); log "G3 pid=$PID args=$(ps -o args= -p $PID | cut -c1-80)"
tr '\0' '\n' < /proc/$PID/environ | grep -E 'LOKY|OMP_NUM'; ps -o nlwp,pcpu -p $PID
c0=$(find $R/m11c/rehearsal/synthetic -type f | wc -l); sleep 120; c1=$(find $R/m11c/rehearsal/synthetic -type f | wc -l)
log "G3 files_per_min=$(( (c1-c0)/2 ))"

# wait for G3 to finish (max 2 h)
for i in $(seq 1 240); do
  grep -qE 'rehearse-synthetic: (pass|fail)|"status": "(pass|fail)"' $R/m11c/g3c.log && break
  pgrep -f "^$P -m testphase rehearse-synthetic" >/dev/null || break
  sleep 30
done
tail -5 $R/m11c/g3c.log
if ! grep -qE 'rehearse-synthetic: pass|"status": "pass"' $R/m11c/g3c.log; then log "G3 NOT PASS: chain stops"; exit 2; fi
log "G3 PASS"

# lock (G5)
[ -z "$(git status --short testphase/)" ] || { log "testphase/ not clean: no lock"; exit 3; }
[ "$(git rev-parse HEAD | cut -c1-7)" = cc999c2 ] || { log "HEAD is not cc999c2: no lock"; exit 3; }
$ENV $P -m testphase lock $TP $PLAN 2>&1 | tail -20
[ -f $R/m11c/testphase.lock.json ] || { log "lock not written: chain stops"; exit 4; }
log "LOCK written sha256=$(sha256sum $R/m11c/testphase.lock.json | cut -c1-64)"

# fold 1 and 2 test runs (freezes exist; verify first). Small W while the search runner is up.
for F in 1 2; do
  $ENV $P -m testphase status $TP 2>&1 | tail -15
  if pgrep -f "^$P -m experiment.runner --execute" >/dev/null; then W=4; S=16; else W=17; S=24; [ $F = 2 ] && W=18 && S=25; fi
  tmux new-window -d -t m9c -n tp$F "cd $R/repo && env PYTHONPATH=. OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 LOKY_MAX_CPU_COUNT=4 TEST_PLAN_HASH=$H $P -m testphase run --fold $F $TP $PLAN --parallel-gate $W --score-parallel $S 2>&1 | tee -a $R/m11c/run$F.log; exec bash"
  log "fold $F test run started W=$W S=$S"
done
sleep 90; tail -3 $R/m11c/run1.log $R/m11c/run2.log
log "013 chain done. G7 (sudo gate) and D0 are NOT part of this script."
