#!/bin/bash
# Read-only D0 pre-checks (002 step 4, updated for D-13: folds 1-3). Every check must print PASS; any FAIL, or any
# value that cannot be read, gives NOT READY. Usage: bash d0_checks.sh <lock_sha256 posted when the lock was written>
set -u
R=${R:-/share/timotheethibault-local/l0l1}; M=$R/m9c-runs; P=${P:-/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python}
TP="--root $R/m11c --search-root $M"; WANT_LOCK=${1:-}; BAD=0; CAP=1320000000
ok(){ echo "PASS $*"; }; no(){ echo "FAIL $*"; BAD=1; }
cd ${REPO:-$R/repo} || { echo "NOT READY: no repo"; exit 1; }

# a. status: lock, folds 1-3 frozen and complete, D0 not done
S=$(env PYTHONPATH=. $P -m testphase status $TP 2>/dev/null)
A=$(echo "$S" | python3 -c "
import json,sys
try:
    s=json.load(sys.stdin); f=s['folds']
    bad=[k for k in ('1','2','3') if not (f[k]['frozen'] is True and f[k]['complete'] is True)]
    print('OK' if s['lock'] is True and s['d0_batch_done'] is False and not bad else 'BAD lock=%s d0_done=%s not_ready=%s'%(s['lock'],s['d0_batch_done'],bad))
except Exception as e: print('BAD unreadable', type(e).__name__)" 2>&1)
[ "$A" = OK ] && ok "a status: lock, folds 1-3 frozen+complete, D0 not done" || no "a status: $A"

# b. code
[ "$(git rev-parse HEAD 2>/dev/null | cut -c1-7)" = cc999c2 ] && [ -z "$(git status --porcelain 2>/dev/null)" ] && ok "b HEAD cc999c2, clean" || no "b HEAD or porcelain"

# c. plan hash
env PYTHONPATH=. $P -m m8.hash_plan verify --plan m8/test_plan.v3.md --lock m8/test_plan.v3.lock.json 2>&1 | grep -q 705fe16d900f823020d9cf64b8c00241d493c3983978cec24dc9c0914959c432 && ok "c plan hash" || no "c plan hash"

# d. lock file unchanged since it was posted
L=$(sha256sum $R/m11c/testphase.lock.json 2>/dev/null | cut -c1-64)
[ -n "$WANT_LOCK" ] && [ -n "$L" ] && [ "$L" = "$WANT_LOCK" ] && ok "d lock sha256" || no "d lock sha256 '$L' vs posted '$WANT_LOCK'"

# e. gate: PASS, < 24 h, read_denied PASS for m11c AND for the lock file (G7)
G=$R/m12/launch_gate.log
if [ -f $G ]; then
  AGE=$(( ($(date +%s) - $(stat -c %Y $G)) / 3600 ))
  tail -1 $G | grep -q LAUNCH_GATE=PASS && [ $AGE -lt 24 ] \
    && grep -E 'read_denied' $G | grep -E 'PASS' | grep -q 'testphase\.lock\.json' \
    && grep -E 'read_denied' $G | grep -E 'PASS' | grep -v 'testphase\.lock\.json' | grep -q 'm11c' \
    && ok "e gate PASS, ${AGE} h old, read_denied PASS for m11c and the lock" || no "e gate (age ${AGE} h; needs LAUNCH_GATE=PASS and read_denied PASS lines for m11c and testphase.lock.json)"
  grep -E 'read_denied' $G | tail -4
else no "e no launch_gate.log"; fi

# f. search markers
[ -f $M/fold_1.done ] && [ -f $M/fold_2.done ] && [ -f $M/fold_3.done ] && ok "f fold_1/2/3.done" || no "f fold markers"

# g. validity alert and spend
W=$R/m12/g3_watch.log
if [ -f $W ]; then grep -q ALERT $W && no "g ALERT in g3_watch.log" || ok "g no ALERT in g3_watch.log"; else no "g no g3_watch.log"; fi
tail -2 $R/m12/spend_watch.log 2>/dev/null
# spend_watch.log prints every 1800 s: "<T0 iso> <tokens since T0, HTTP 200 only> <usd> USD"
SP=$(tail -5 $R/m12/spend_watch.log 2>/dev/null | grep -E '^[^ ]+ [0-9]{6,} [0-9.]+ USD$' | tail -1 | awk '{print $2}')
AGE=$(( $(date +%s) - $(stat -c %Y $R/m12/spend_watch.log 2>/dev/null || echo 0) ))
if [ -n "$SP" ] && [ "$SP" -lt $CAP ]; then ok "g spend since T0 $SP < $CAP"; else no "g spend '${SP:-unreadable}' (cap $CAP)"; fi
[ $AGE -le 2700 ] && ok "g spend_watch.log updated ${AGE}s ago" || no "g spend_watch.log stale (${AGE}s, writer stopped?)"

# h. proofs: the fold-3 relaunch proof must be there and clean, and no proof line anywhere may be unclean
CLEAN=$(grep -h "^CHECKED" $R/m12/loop/s012.out 2>/dev/null | grep -c "MISSING 0 CHANGED 0")
UNCLEAN=$(grep -h "^CHECKED" $R/m12/loop/*.out $R/m12/loop/*.log 2>/dev/null | grep -vc "MISSING 0 CHANGED 0")
[ "$CLEAN" -ge 1 ] && [ "$UNCLEAN" = 0 ] && ok "h proofs clean ($CLEAN in s012.out; the 07:49 proof is in SERVER_LOG)" || no "h proofs: clean in s012.out=$CLEAN, unclean anywhere=$UNCLEAN"

[ $BAD = 0 ] && echo "ALL CHECKS PASS. D0 may be started by hand, once, --folds 1,2,3." || echo "NOT READY: do not start D0."
exit $BAD
