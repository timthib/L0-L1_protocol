#!/bin/bash
# 014: keeps the test phase moving with no idle gaps. Every 60 s it:
#  - freezes fold 3 as soon as fold_3.done exists (stops managing fold 3 if the freeze does not pass);
#  - starts each frozen, unfinished fold's test run once the lock exists (folds 1-2 after s013 has ended);
#  - sets the worker counts by phase, restarting a running test (kill -TERM, wait for exit, same command: it
#    resumes) only when the phase changes: search busy -> W=4; search tail (<=8 fold-3 runs) -> W=8;
#    search ended -> 35 API slots and 49 scoring jobs split across the folds still testing.
# It NEVER runs D0 and never touches the search. Run detached:
#   nohup bash $R/m12/loop/s014_tests.sh > $R/m12/loop/s014.out 2>&1 < /dev/null &
set -u
R=/share/timotheethibault-local/l0l1; M=$R/m9c-runs; P=/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python
H=705fe16d900f823020d9cf64b8c00241d493c3983978cec24dc9c0914959c432
TP="--root $R/m11c --search-root $M"; PLAN="--plan m8/test_plan.v3.md --plan-lock m8/test_plan.v3.lock.json"
TENV="env PYTHONPATH=. OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 LOKY_MAX_CPU_COUNT=4 TEST_PLAN_HASH=$H"
log(){ echo "$(date -u +%FT%TZ) $*"; }
umask 077; cd $R/repo || exit 1
mkdir $R/m12/loop/014.started || { log "014 already started once; exiting"; exit 1; }
FOLD3_OFF=0; LAST_PHASE=""

runner_pid(){ pgrep -f "^$P -m experiment.runner --execute" | head -1; }
test_pid(){ pgrep -f "^$P -m testphase run --fold $1 " | head -1; }
cur_w(){ ps -o args= -p "$1" | sed -n 's/.*--parallel-gate \([0-9]*\).*/\1/p'; }
f3_running(){ $P -c "import json;s=json.load(open('$M/status.json'));print(sum(1 for k,v in s.items() if '-f3-' in k and v.get('state')=='running'))" 2>/dev/null || echo 99; }
frozen(){ [ -f $R/m11c/freeze/fold$1.json ] && grep -q '"status": "pass"' $R/m11c/freeze/fold$1.json; }
complete(){ [ -f $R/m11c/fold$1/done.json ]; }
start_test(){ # fold W S
  tmux new-window -d -t m9c -n tp$1 "cd $R/repo && $TENV $P -m testphase run --fold $1 $TP $PLAN --parallel-gate $2 --score-parallel $3 2>&1 | tee -a $R/m11c/run$1.log; exec bash"
  log "fold $1 test started W=$2 S=$3"; }
stop_test(){ # pid
  kill -TERM "$1"; for i in $(seq 1 60); do ps -p "$1" >/dev/null 2>&1 || break; sleep 10; done
  ps -p "$1" >/dev/null 2>&1 && { log "test pid $1 did not stop in 10 min; leaving it"; return 1; }; sleep 30; return 0; }

for loop in $(seq 1 1440); do   # up to 24 h
  # fold 3 freeze, once
  if [ $FOLD3_OFF = 0 ] && [ -f $M/fold_3.done ] && ! frozen 3 && [ -z "$(runner_pid)" ]; then
    log "fold_3.done present, runner exited: freezing fold 3"
    env PYTHONPATH=. $P -m testphase freeze --fold 3 $TP 2>&1 | tail -5
    frozen 3 && log "fold 3 freeze PASS" || { log "FOLD 3 FREEZE NOT PASS: fold 3 left alone"; FOLD3_OFF=1; }
  fi
  [ -f $R/m11c/testphase.lock.json ] || { sleep 60; continue; }
  pgrep -f "s013_g3_chain.sh" >/dev/null && { sleep 60; continue; }   # s013 starts folds 1-2 itself

  ACTIVE=""; for F in 1 2 3; do [ $F = 3 ] && [ $FOLD3_OFF = 1 ] && continue
    frozen $F && ! complete $F && ACTIVE="$ACTIVE $F"; done
  ACTIVE=$(echo $ACTIVE); N=$(echo $ACTIVE | wc -w)
  if [ -z "$ACTIVE" ]; then
    if complete 1 && complete 2 && complete 3; then log "ALL THREE FOLDS COMPLETE. D0 is manual: run d0_checks.sh first."; break; fi
    sleep 60; continue
  fi
  RP=$(runner_pid)
  if [ -n "$RP" ]; then
    [ "$(f3_running)" -gt 8 ] && { PHASE=busy; W=4; S=16; } || { PHASE=tail; W=8; S=16; }
  else PHASE="free$N"; W=$((35 / N)); S=$((49 / N)); fi
  for F in $ACTIVE; do
    TPID=$(test_pid $F)
    if [ -z "$TPID" ]; then start_test $F $W $S
    elif [ "$PHASE" != "$LAST_PHASE" ] && [ "$(cur_w $TPID)" != "$W" ]; then
      log "phase $LAST_PHASE -> $PHASE: fold $F W $(cur_w $TPID) -> $W"
      stop_test $TPID && start_test $F $W $S
    fi
  done
  [ "$PHASE" != "$LAST_PHASE" ] && log "phase=$PHASE active=[$ACTIVE] W=$W S=$S"
  LAST_PHASE=$PHASE
  for F in 1 2 3; do complete $F && [ ! -f $R/m12/loop/fold$F.logged ] && touch $R/m12/loop/fold$F.logged && log "fold $F test COMPLETE"; done
  sleep 60
done
log "014 done. D0 not started (manual only)."
