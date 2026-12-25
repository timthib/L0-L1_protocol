# 002: test each fold as its search ends, then D0 and the copy off the server

Start after 001 H. Same shell setup as 001, plus in every test-phase shell:
`cd $R/repo && umask 077 && export PYTHONPATH=. TEST_PLAN_HASH=705fe16d900f823020d9cf64b8c00241d493c3983978cec24dc9c0914959c432`
`TP="--root $R/m11c --search-root $M"; PLAN="--plan m8/test_plan.v3.md --plan-lock m8/test_plan.v3.lock.json"`
Guard: `mkdir $R/m12/loop/002.started` once. Then repeat the cycle below every 15 min while you can connect.
Each cycle: `$P $R/m12/loop/status.py` and `$P -m testphase status $TP`. Post a short result line every hour, and at once on any trigger below.

**1. Fold F test (F = 1, 2, then 3 per 012).** Trigger: `$M/fold_F.done` exists AND the 001 lock exists AND 001 G7 passed.
- Freeze: `nice -n 10 $P -m testphase freeze --fold F $TP` must print "status": "pass". On a refusal, post freeze/foldF.failed.json and STOP.
- Run it in tmux window tpF, in the fold's own shell setup:
  `$P -m testphase run --fold F $TP $PLAN --parallel-gate W --score-parallel S 2>&1 | tee -a $R/m11c/runF.log`
  - While the search runner is up: W=8, S=16.
  - Once the search has ended: W=35 and S=49 if only one fold is running; fold 1 at W=17, S=24 and fold 2 at W=18, S=25 if both are.
  - To change W: one Ctrl-C in that window, wait for it to stop, then start the same command again. It resumes.
  - Done when it prints "complete": true.
  - If non-200 gateway rows rise above 2 % in 15 min, lower W by half and post it.

**2. Search end.** Trigger: the runner process has exited.
- Post the tail of the launch log (the summary JSON).
- Restore fold 3's modes: `while read m d; do chmod "$m" "$M/runs/$d"; done < $R/m12/loop/fold3_modes.txt`
- Expected: fold_1.done and fold_2.done exist, and only fold-3 runs are not done.
- If a fold 1 or 2 run is not done, resume as in 001 F (snapshot, relaunch, proof after 15 min), at most 3 times,
  and only with a launch gate under 24 h old (renew it as in 001 E). Fence fold 3 again first (001 D).
- Stall: if the runner is up, api.py prints 200, and no L1 doc was written for 30 min, send one `kill -INT`, then
  resume the same way.

**3. G2 stops stay in force.** These stop the runner (one `kill -INT`); then post and wait:
- a G3 ALERT from the validity watch;
- spend since T0 above 1.32 B tokens;
- MISSING or CHANGED above 0 in a proof.
If api.py stops printing 200, post "WAITING FOR ALIBABA" and keep checking.

**4. D0 batch (Tim approved on 24 Dec: only if EVERY check below passes; if any fails, is skipped or is unclear, STOP and ask Tim).**
Trigger: test-phase folds 1 and 2 are both "complete": true. Check, and post each result:
  a. `$P -m testphase status $TP`: lock true; folds 1 and 2 frozen true and complete true; folds 1-3 per 012 step 5; d0_batch_done false.
  b. `git rev-parse HEAD` is cc999c2..., `git status --porcelain` prints nothing.
  c. `$P -m m8.hash_plan verify --plan m8/test_plan.v3.md --lock m8/test_plan.v3.lock.json` prints 705fe16d...
  d. `sha256sum $R/m11c/testphase.lock.json` matches the lock_sha256 in loop/results/001.md.
  e. launch_gate.log ends in LAUNCH_GATE=PASS, is under 24 h old, and shows read_denied PASS for m11c and its lock.
  f. `$M/fold_1.done` and `$M/fold_2.done` exist; and `$M/fold_3.done` (012).
  g. No G3 ALERT in g3_watch.log since T0; spend since T0 under 1.32 B tokens.
  h. Every proof posted after a resume said MISSING 0 CHANGED 0.
If all pass: push "002: D0 checks all pass, starting D0", then
  `$P -m testphase d0-batch $TP $PLAN --folds 1,2,3 --score-parallel 49 2>&1 | tee $R/m11c/d0_batch.log`
It prints masked numbers only. Never print, cat or summarise a D0 value or any file under $R/m11c/analysis_registry.
Post only the masked summary and the exit code.

**5. Copy off the server** (right after 4, or at 10:15 Paris on 25 Dec with whatever exists, whichever comes first):
`tar czf /dev/shm/l0l1_final.tgz -C $R m11c/analysis_registry m11c/hw1_registry m11c/freeze m11c/testphase.lock.json m11c/d0_batch.done.json m11c/rehearsal m9c-runs/status.json m9c-runs/fold_1.done m9c-runs/fold_2.done m12 m9c-runs.launch.log 2>&1 | tail -3; sha256sum /dev/shm/l0l1_final.tgz`
(tar skips missing paths with a warning.) Copy it to your own machine with scp through the jump host, and post its sha256 and size.
Do not push it to GitHub; tell Tim where it is. STOP: only Tim runs analysis on D0.

**Deadline.** Access ends 25 Dec 18:00 CST (11:00 Paris). If the D0 batch has not started by 09:00 Paris, post "D0 AT RISK" with
status.py and testphase status, and wait for prompt 003. Start step 5 by 10:15 Paris whatever happens.
