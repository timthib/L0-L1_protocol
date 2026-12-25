# 014: no idle gaps until D0 (Tim, 25 Dec 12:39 Paris: "everything in order but we don't lose time waiting")

From now on, at every check also read new comments on PR 43 from the Claude side and act on them like loop prompts.
Never put data, scores, hosts or credentials in GitHub comments or files (the repo is public).

**On the next connection (one command block, ~1 min):**
```
R=/share/timotheethibault-local/l0l1; cd $R/repo && git fetch -q origin claude/project-thread-ew1bee
if [ -d $R/m12/loop/014.started ]; then echo "014 already started"; else
  git show FETCH_HEAD:loop/bin/s014_tests.sh > $R/m12/loop/s014_tests.sh
  setsid nohup bash $R/m12/loop/s014_tests.sh > $R/m12/loop/s014.out 2>&1 < /dev/null &
  disown; sleep 3; head -5 $R/m12/loop/s014.out
fi
git show FETCH_HEAD:loop/bin/d0_checks.sh > $R/m12/loop/d0_checks.sh     # read-only, safe to refresh
git rev-parse --short HEAD; git status --porcelain | head -3
```
s014_tests.sh (every 60 s, never D0, never touches the search):
- freezes fold 3 as soon as fold_3.done exists and the runner has exited; stops managing fold 3 if that freeze fails;
- starts each frozen, unfinished fold's test once the lock exists (folds 1-2 only after s013 has ended);
- worker counts by phase, with one kill -TERM + resume per phase change only: search busy W=4 S=16; search tail
  (8 or fewer fold-3 runs running) W=8 S=16; search ended: 35 API slots and 49 scoring jobs split across the folds
  still testing (e.g. 17/18 for two folds, 11-12 each for three).

**2 % rule set aside (25 Dec 14:35 Paris, Claude, agreed with the coordinator):** loop 015 measured 16 % non-200 rows,
87 % of the calls coming from the search, not the tests. Halving the test W would remove under 7 % of the calls and cost a
7.5 min drain, and failed calls are retried in the L1 client (5 tries) and then as a whole unit (never cached as a model
outcome). So: 429 / 5xx / timeouts -> no w_cap, no change. Any 400/401/402/403 -> no w_cap, stop nothing, post at once.
The paragraph below applies only if Claude re-enables it on PR 43.

**API errors (you watch this at each check):** if non-200 gateway rows exceed 2 % over 15 min, write half the current
W into the cap file: `echo <W> > $R/m12/loop/w_cap`. s014 then restarts the tests at that W (with the in-flight wait).
`rm $R/m12/loop/w_cap` to lift it. s014 waits 450 s after stopping a test before resuming it (in-flight L1 jobs), and
gives up on a fold whose test exits 4 times without done.json (posts it in s014.out).

**If an older s014 is already running** (started before commit 014b): `pkill -f s014_tests.sh` (the bash loop only;
the test runs keep going in tmux), `rmdir $R/m12/loop/014.started`, then the start block again. The new copy adopts
the running tests and does not restart them unless their W is wrong for the phase.

**G7 as soon as the lock exists** (the sudo agent, gate command only, as approved): 001 G7 with
`L0L1_DENY_READ=$R/m11:$R/m11c:$R/m11c/testphase.lock.json`; copy to launch_gate.log only on PASS. This also renews the
gate's 24 h window for D0.

**Each check:** post `tail -n 15` of s013.out and s014.out, plus `testphase status` (units_done per fold).

**D0 (manual, once):** when s014.out says ALL THREE FOLDS COMPLETE, run
`bash $R/m12/loop/d0_checks.sh <lock_sha256 posted when the lock was written>` and post its output. Only if it ends
with ALL CHECKS PASS and the spend line is under 1.32 B tokens: 012 step 5 (d0-batch --folds 1,2,3, LOKY_MAX_CPU_COUNT=4
inline). Never print a D0 value.
