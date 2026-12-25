# 012: bring fold 3 back (Tim decided 25 Dec 11:42 Paris). Supersedes every "fold 3 dropped / never 3 / fence fold 3"
# line in 001-008, and 011 step 3's worker counts. Everything else in 009-011 stays.

Do the steps in order; steps 3 and 4 then run side by side. Same shells as 001/002. Post on PR 43 after each step.

**1. Log D-13 first (before the relaunch and before any test-phase run output exists).**
- Check: `ls $R/m11c/testphase.lock.json $R/m11c/fold*/ 2>&1; ls $R/m11c` and confirm no test-phase run output exists.
- Append to SERVER_LOG.md the full text of `loop/deviations/D-13.md` (branch claude/project-thread-ew1bee, commit of
  this prompt) and its `sha256sum`, plus one line stating exactly which outputs you have read in this study (counts,
  pass/fail, spend, validity rates; say if you ever printed a score value from the search or a rehearsal). Push it.

**2. Relaunch the search for fold 3 (no fence).**
- Fold 3's modes must be restored already (002 step 2). Check: `stat -c '%a %n' $M/runs/m9*-f3-* | sort | uniq -c -w4`;
  no mode 000 may remain. If any does, restore from $R/m12/loop/fold3_modes.txt.
- Before: `sha256sum $M/fold_1.done $M/fold_2.done $R/m11c/freeze/* > $R/m12/loop/pre012.sha` and `$P -m testphase status $TP`.
- Launch gate: the last PASS (06:22 CST 25 Dec) is valid until 06:22 CST 26 Dec. Use it. Any later resume needs a
  fresh gate (the sudo agent, gate command only, as approved).
- 001 F exactly: proof snapshot, then the same relaunch command, with `LOKY_MAX_CPU_COUNT=4` added after
  `export PYTHONPATH=.` (env only; it changes no result). Done runs return early without writing their files, and the
  existing fold markers are kept (experiment/search.py execute, runner _mark_fold_if_done).
- After 15 min: proof must print MISSING 0 CHANGED 0; `sha256sum -c $R/m12/loop/pre012.sha` must print all OK;
  `$P -m testphase status $TP` must show folds 1 and 2 frozen as before. Any failure: one `kill -INT`, post, STOP.
- Post: fold-3 runs by state (status.py), fold-3 T_train L1 docs saved (`loop/bin/docs_audit.py`), L1 docs/h over
  the first 30 min.

**3. Folds 1 and 2 continue beside the search:** G3, lock, G7 (011 and 009), then freeze check and test runs with
  `env OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 LOKY_MAX_CPU_COUNT=4` inline.
  The search runner's LLM gate is fixed at 35 in code. While it runs: fold 1 W=4 S=16, fold 2 W=4 S=16 (both at once).
  If gateway non-200 rows exceed 2 % in 15 min, halve W. Change W with kill -TERM, wait 7 min, same command.

**4. Fold 3:** when `$M/fold_3.done` exists and the runner has exited: `testphase freeze --fold 3` (must pass), then
  `testphase run --fold 3` with W=35 S=49 if folds 1-2 tests are done, else W=17 S=24 and raise folds 1-2 to W=18 S=25.

**5. D0 (Tim approved 25 Dec 11:41 Paris, one batch, only if every check passes).** 002 step 4 with:
  a. folds 1, 2 AND 3 frozen true and complete true; d0_batch_done false.
  f. `$M/fold_1.done`, `fold_2.done` AND `fold_3.done` exist.
  Command: `--folds 1,2,3` (with LOKY_MAX_CPU_COUNT=4 inline). Never print a D0 value.
  If it is 26 Dec 03:00 Paris and fold 3 is not complete, or access is about to end: post "D0 FALLBACK?" and wait for
  Tim. Do not run D0 on folds 1-2 without Tim's word.

**6. Always on:** hourly copies (now with m11c/freeze, m11c/fold*, the run logs, status.json; never D0 values,
  never data); G3 validity alert, 1.32 B tokens, and proof failures stop the runner. Post spend since T0 every hour;
  if the forecast total passes $400, post "BUDGET" and wait for Tim.
