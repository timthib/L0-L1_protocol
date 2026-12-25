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
R=${R:-/share/timotheethibault-local/l0l1}; M=$R/m9c-runs; P=${P:-/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python}
H=705fe16d900f823020d9cf64b8c00241d493c3983978cec24dc9c0914959c432
TP="--root $R/m11c --search-root $M"; PLAN="--plan m8/test_plan.v3.md --plan-lock m8/test_plan.v3.lock.json"
TENV="env PYTHONPATH=. OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 LOKY_MAX_CPU_COUNT=4 TEST_PLAN_HASH=$H"
log(){ echo "$(date -u +%FT%TZ) $*"; }
umask 077; cd ${REPO:-$R/repo} || exit 1
mkdir $R/m12/loop/014.started || { log "014 already started once; exiting"; exit 1; }
FOLD3_OFF=0; LAST_PHASE=""; ORPHAN_WAIT=${ORPHAN_WAIT:-450}; declare -A CRASH=([1]=0 [2]=0 [3]=0) GIVEUP=([1]=0 [2]=0 [3]=0) SEEN=([1]=0 [2]=0 [3]=0)

runner_pid(){ pgrep -f "^$P -m experiment.runner --execute" | head -1; }
test_pid(){ pgrep -f "^$P -m testphase run --fold $1 " | head -1; }
cur_w(){ ps -o args= -p "$1" | sed -n 's/.*--parallel-gate \([0-9]*\).*/\1/p'; }
f3_running(){ $P -c "import json;s=json.load(open('$M/status.json'));print(sum(1 for k,v in s.items() if '-f3-' in k and v.get('state')=='running'))" 2>/dev/null || echo 99; }
frozen(){ [ -f $R/m11c/freeze/fold$1.json ] && grep -q '"status": "pass"' $R/m11c/freeze/fold$1.json; }
complete(){ [ -f $R/m11c/fold$1/done.json ]; }
left(){ $P -c "import json,pathlib;d=pathlib.Path('$R/m11c/fold$1');print(len(json.load(open(d/'units.json'))['units'])-sum(1 for _ in (d/'units').rglob('*.json')))" 2>/dev/null || echo 0; }
start_test(){ # fold W S
  local C="cd ${REPO:-$R/repo} && $TENV $P -m testphase run --fold $1 $TP $PLAN --parallel-gate $2 --score-parallel $3 2>&1 | tee -a $R/m11c/run$1.log"
  if [ -n "${TESTMODE:-}" ]; then bash -c "$C" >/dev/null 2>&1 & else tmux new-window -d -t m9c -n tp$1 "$C; exec bash"; fi
  log "fold $1 test started W=$2 S=$3"; }

for loop in $(seq 1 1440); do   # up to 24 h
  # fold 3 freeze, once
  if [ $FOLD3_OFF = 0 ] && [ -f $M/fold_3.done ] && ! frozen 3 && [ -z "$(runner_pid)" ]; then
    log "fold_3.done present, runner exited: freezing fold 3"
    env PYTHONPATH=. $P -m testphase freeze --fold 3 $TP 2>&1 | tail -5
    frozen 3 && log "fold 3 freeze PASS" || { log "FOLD 3 FREEZE NOT PASS: fold 3 left alone"; FOLD3_OFF=1; }
  fi
  [ -f $R/m11c/testphase.lock.json ] || { sleep ${TICK:-60}; continue; }
  pgrep -f "s013_g3_chain.sh" >/dev/null && { sleep ${TICK:-60}; continue; }   # s013 starts folds 1-2 itself

  ACTIVE=""; for F in 1 2 3; do [ $F = 3 ] && [ $FOLD3_OFF = 1 ] && continue
    frozen $F && ! complete $F && ACTIVE="$ACTIVE $F"; done
  ACTIVE=$(echo $ACTIVE); N=$(echo $ACTIVE | wc -w)
  if [ -z "$ACTIVE" ]; then
    if complete 1 && complete 2 && complete 3; then log "ALL THREE FOLDS COMPLETE. D0 is manual: run d0_checks.sh first."; break; fi
    sleep ${TICK:-60}; continue
  fi
  RP=$(runner_pid)
  # phases only move forward: busy -> tail -> end. In "end", the 35 API slots are split over the folds testing.
  if [ -n "$RP" ]; then
    if [ "$LAST_PHASE" = tail ] || [ "$(f3_running)" -le 8 ]; then PHASE=tail; W=8; else PHASE=busy; W=4; fi; S=16
  else PHASE=end; W=$((35 / N)); S=$((49 / N)); fi
  # w_set (015): a fixed W per fold while the search runs (busy/tail), set only on Claude's PR 43 request after the rate diagnostic
  WSET=$(cat $R/m12/loop/w_set 2>/dev/null | grep -oE '^[0-9]+$'); [ "$PHASE" != end ] && [ -n "$WSET" ] && [ "$WSET" -ge 2 ] && [ "$WSET" -le 16 ] && W=$WSET || WSET=""
  CAPW=$(cat $R/m12/loop/w_cap 2>/dev/null | grep -oE '^[0-9]+$'); [ -n "$CAPW" ] && [ $W -gt $CAPW ] && W=$CAPW
  # 1. running tests whose W must change (phase change or a w_cap below their W): stop them all at once
  RESTART=""; KILLED=""
  for F in $ACTIVE; do TPID=$(test_pid $F); [ -z "$TPID" ] && continue; SEEN[$F]=1; CW=$(cur_w $TPID)
    # in "end", a fold that finished frees slots: raise the others once if they still have more than 300 units
    RAISE=0
    if [ "$PHASE" = end ] && [ "$PHASE" = "$LAST_PHASE" ] && [ "$CW" -lt "$W" ]; then OTH=0
      for G in $ACTIVE; do [ $G = $F ] && continue; GP=$(test_pid $G); [ -n "$GP" ] && OTH=$((OTH + $(cur_w $GP))); done
      [ $((35 - OTH)) -gt $((CW + 2)) ] && [ "$(left $F)" -gt 300 ] && RAISE=1; fi
    if { [ "$PHASE" != "$LAST_PHASE" ] && [ "$CW" != "$W" ]; } || { [ -n "$CAPW" ] && [ "$CW" -gt "$CAPW" ]; } || [ $RAISE = 1 ] \
       || { [ -n "$WSET" ] && [ "$CW" != "$W" ]; }; then
      log "phase ${LAST_PHASE:-start} -> $PHASE (w_cap ${CAPW:-none}): fold $F W $CW -> $W"; kill -TERM $TPID; KILLED="$KILLED $TPID"; RESTART="$RESTART $F"; fi
  done
  # 2. tests that stopped on their own (not complete): count them; give up on a fold after 3 such exits
  for F in $ACTIVE; do [ ${GIVEUP[$F]} = 1 ] && continue; [ -n "$(test_pid $F)" ] && continue
    case " $RESTART " in *" $F "*) continue;; esac
    if [ "${SEEN[$F]}" = 1 ]; then CRASH[$F]=$(( ${CRASH[$F]} + 1 ))
      if [ ${CRASH[$F]} -gt 3 ]; then log "FOLD $F TEST EXITED 4 TIMES WITHOUT done.json: left alone, see run$F.log"; GIVEUP[$F]=1; continue; fi
      log "fold $F test exited without done.json (exit ${CRASH[$F]} of 3 allowed)"; fi
    RESTART="$RESTART $F"
  done
  # 3. wait for stopped tests and their in-flight L1 jobs (once for all), then (re)start
  NEEDWAIT=0; [ -n "$KILLED" ] && NEEDWAIT=1; for F in $RESTART; do [ "${SEEN[$F]}" = 1 ] && NEEDWAIT=1; done
  if [ $NEEDWAIT = 1 ]; then ALIVE=0
    for i in $(seq 1 60); do ALIVE=0; for K in $KILLED; do ps -p $K >/dev/null 2>&1 && ALIVE=1; done; [ $ALIVE = 0 ] && break; sleep 10; done
    [ $ALIVE = 1 ] && log "a stopped test did not exit in 10 min: not restarting this round" && { sleep ${TICK:-60}; continue; }
    log "waiting ${ORPHAN_WAIT}s for in-flight L1 jobs to end before resuming:$RESTART"; sleep $ORPHAN_WAIT
  fi
  for F in $RESTART; do WF=$W
    if [ "$PHASE" = end ]; then USED=0; for G in $ACTIVE; do GP=$(test_pid $G); [ -n "$GP" ] && USED=$((USED + $(cur_w $GP))); done
      FREE=$((35 - USED)); [ $FREE -lt $WF ] && WF=$FREE; [ $WF -lt 4 ] && WF=4; fi
    start_test $F $WF $S; SEEN[$F]=1; done
  [ "$PHASE" != "$LAST_PHASE" ] && log "phase=$PHASE active=[$ACTIVE] W=$W S=$S"
  LAST_PHASE=$PHASE
  for F in 1 2 3; do complete $F && [ ! -f $R/m12/loop/fold$F.logged ] && touch $R/m12/loop/fold$F.logged && log "fold $F test COMPLETE"; done
  sleep ${TICK:-60}
done
log "014 done. D0 not started (manual only)."
