#!/bin/bash
# Read-only D0 pre-checks (002 step 4, updated for D-13: folds 1-3). Prints PASS/FAIL per check and a final line.
# Usage: bash $R/m12/loop/d0_checks.sh <lock_sha256 as posted off the server when the lock was written>
set -u
R=/share/timotheethibault-local/l0l1; M=$R/m9c-runs; P=/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python
TP="--root $R/m11c --search-root $M"; WANT_LOCK=${1:-}; BAD=0
ok(){ echo "PASS $*"; }; no(){ echo "FAIL $*"; BAD=1; }
cd $R/repo || exit 1
S=$(env PYTHONPATH=. $P -m testphase status $TP 2>/dev/null)
echo "$S" | $P -c "
import json,sys; s=json.load(sys.stdin); f=s['folds']
bad=[k for k in ('1','2','3') if not (f[k]['frozen'] and f[k]['complete'])]
print(('PASS' if s['lock'] and not s['d0_batch_done'] and not bad else 'FAIL'),
      'a status: lock', s['lock'], 'd0_batch_done', s['d0_batch_done'], 'folds not frozen+complete', bad)" || no "a status unreadable"
echo "$S" | grep -q . || no "a status empty"
[ "$(git rev-parse HEAD | cut -c1-7)" = cc999c2 ] && [ -z "$(git status --porcelain)" ] && ok "b HEAD cc999c2, clean" || no "b HEAD/porcelain"
env PYTHONPATH=. $P -m m8.hash_plan verify --plan m8/test_plan.v3.md --lock m8/test_plan.v3.lock.json 2>&1 | grep -q 705fe16d && ok "c plan hash 705fe16d" || no "c plan hash"
L=$(sha256sum $R/m11c/testphase.lock.json 2>/dev/null | cut -c1-64)
[ -n "$WANT_LOCK" ] && [ "$L" = "$WANT_LOCK" ] && ok "d lock sha256 $L" || no "d lock sha256 $L vs posted '$WANT_LOCK'"
G=$R/m12/launch_gate.log; AGE=$(( ($(date +%s) - $(stat -c %Y $G)) / 3600 ))
tail -1 $G | grep -q LAUNCH_GATE=PASS && [ $AGE -lt 24 ] && grep -q "testphase.lock.json" $G && ok "e gate PASS, ${AGE} h old, lock path covered" || no "e gate (age ${AGE} h; needs G7 with the lock in DENY_READ)"
grep -iE "read_denied" $G | tail -4
[ -f $M/fold_1.done ] && [ -f $M/fold_2.done ] && [ -f $M/fold_3.done ] && ok "f fold_1/2/3.done" || no "f fold markers"
A=$(ls $R/m12/*watch*.log 2>/dev/null | xargs grep -l ALERT 2>/dev/null)
[ -z "$A" ] && ok "g no ALERT in watch logs" || no "g ALERT in $A"
$P $R/m12/loop/status.py 2>/dev/null | grep -iE "spend|token" | tail -2
echo "   g spend: check by eye that spend since T0 is under 1.32 B tokens (line above)"
PR=$(grep -h "MISSING" $R/m12/loop/*.out $R/m12/loop/*.log 2>/dev/null | grep -v "MISSING 0 CHANGED 0" | grep -c CHECKED)
[ "$PR" = 0 ] && ok "h every proof MISSING 0 CHANGED 0" || no "h $PR proof lines not clean"
[ $BAD = 0 ] && echo "ALL CHECKS PASS (spend line to confirm by eye). D0 may be started by hand, once, --folds 1,2,3." || echo "NOT READY: do not start D0."
