# 005: morning resume, 25 Dec (replaces 003 and 004 where they differ)
> Superseded by 012 for fold 3: do not fence, drop or skip fold 3.

Context: api.py prints 200 since about 14:20 CST. The runner (pid 1445103) exited after the one `kill -INT` at 06:10 CST.
Nothing was fenced, copied or tested overnight. Access to the server ends today at 18:00 CST (11:00 Paris).
Same shell setup and variables as 001 (`R`, `M=$R/m9c-runs`, `P`). Per-step guards: `mkdir $R/m12/loop/005.<STEP>`.
The repository is PUBLIC: never push data, records or archives to GitHub.

**No D0 without a new go from Tim.** 002 step 4 does not run under this prompt, whatever the state. The sealed data stays closed.

**Speed first (Tim, 25 Dec 07:29 Paris): finish as fast as possible.** Overlap everything below that can overlap.
Do not wait on an scp, a report or a push before the next step. Steps 2b, 6 and 7 run in parallel with the search.

1. **No second kill.** `pgrep -af experiment.runner` must print nothing. If a runner is up, STOP and post.
2. **Copy A, split so the resume is not held up.**
   a. First the fold-3 folders only (they are unreadable once fenced; this takes a minute or two):
      `cd $R && mkdir -p -m 700 export && tar czf export/A3_fold3.tgz m9c-runs/runs/m9-f3-* && sha256sum export/A3_fold3.tgz`
   b. Right after step 5 starts the runner, in its own tmux window and under `nice -n 10`, the rest:
      `cd $R && tar czf - --exclude='m9c-runs/runs/m9-f3-*' m9c-runs m12 m9c-runs.launch.log | split -b 400M - export/A_m9c.tgz.part_ && sha256sum export/A_m9c.tgz.part_*`
      The runner writes atomically, so a file that changes during the tar is caught by copy B or C. "file changed as we
      read it" warnings are fine; any other tar error: post it and run 2b once more.
   Post the names, sizes and sha256 (no contents), then scp them off in the background as in 004 step 4.
3. **Fence fold 3**, exactly as 001 D, right after 2a.
4. **api.py** must print 200. If not, post "WAITING FOR ALIBABA" and retry every 15 min.
5. **Resume, as 001 F**: proof snapshot (after the fence), relaunch in tmux window m9c:resume with the same command,
   restart the validity and spend watches if they are down. The gate log from 06:22 CST is under 24 h old, so no new
   gate is needed for this launch. Proof 15 min later: MISSING 0, CHANGED 0 (this check stays).
   On relaunch, fold 1 and fold 2 runs that are `aborted`, `failed_infra` or `planned` start again and resume from their
   saved files. Every fold-3 run turns `failed` at once with PermissionError and spends nothing; that is expected.
   Fold-3 independent runs end `blocked`.
6. **T1b now, in parallel** (001 G2 to G6): G2, then G3 and G4 at the same time, then the lock (G5).
   G7 (the gate handover after the lock, 004 step 1) runs in parallel with step 7 and does not hold it up: m11c, which
   holds the lock, is already read-denied in the 06:22 gate. G7 must pass before any D0, which stays closed until Tim says go.
6b. **Watch the rehearsals (the lock is now the bottleneck).** Every 10 min, for each of G3 and G4: the newest lines of its
   .stacks file and the newest file time under $R/m11c/rehearsal. A stall is two dumps in a row with the same top frames and
   no new file in 20 min. On a stall: post the last 80 stack lines, one Ctrl-C in that window, then start the same command
   again with `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1` and half the parallelism
   (synthetic `--parallel 2`; teval `--parallel-gate 2 --score-parallel 4`). Same tasks, same frameworks, same code:
   never cut the task list, skip a rehearsal or touch testphase/. A second stall: post it and wait for a new prompt.
   Post at once when the lock is written (lock_sha256, tree_sha256, test_plan_hash).
7. **Test each fold as soon as it is done** (002 step 1; F = 1, then 2; never 3). Freeze fold F as soon as `fold_F.done` exists, without waiting for the lock
   (freeze does not need it; the plan asks only that the lock exist before the first test-phase L1 run). Start the
   fold's test run once the lock also exists.
   While the search runner is up, use W=16 and S=16 (not 8/16). Once the runner has exited, W=35/S=49 for one fold,
   or 17/24 and 18/25 for two. The 2 % non-200 rule in 002 step 1 stays: if it trips, halve W and post it.
   002 steps 2 and 3 (validity alert, 1.32 B token stop, proof) stay in force.
   **Changing W (overrides 002 step 1): Ctrl-C does NOT stop `testphase run`.** It has no interrupt handler, so one
   Ctrl-C makes it finish every queued unit before exiting. Instead:
   `kill -TERM <pid of that testphase python>`; it exits at once. Each unit's doc is written atomically, so saved units
   are kept and only in-flight ones are lost. Then wait 7 min (the 380 s hang guard) so the orphaned uid-999 L1 jobs end,
   and start the same command with the new W and S. It resumes: only units with no doc run. Post the units_done count from
   `testphase status` before the kill and after the restart (it must not drop).
   Switch only if more than 40 min of test work is left; otherwise let it finish at the width it has.
8. **Copy B at 17:15 CST (10:15 Paris) at the latest**, as in 004 step 4, under `nice -n 10`. Then scp it.
9. **At 17:30 CST (10:30 Paris), check for an extension first.**
   - **Extended:** if loop/prompts has a file 006-extended.md, or Tim has told you directly that access goes past
     18:00 CST, do NOT stop anything. Make copy C (step 10) at 17:45 CST without stopping, and keep following 002
     (folds, test runs) until the new end time.
   - **Not extended (the default):** ONE `kill -INT` to the runner's python pid, and `kill -TERM` to each test-phase python
     (tp1, tp2; see step 7: Ctrl-C does not stop them). Wait up to 15 min. If the runner is still up at 17:45 CST, a second `kill -INT` (it exits at once; only
     in-flight L1 work is lost, every saved file stays). Then restore fold 3's modes (002 step 2).
10. **Copy C before 17:55 CST**: the same as copy B, but with `-newer` set from the first B part
    (`touch -d "$(stat -c %y $R/export/B_final.tgz.part_aa)" /dev/shm/B.ref`) and the output `export/C_final.tgz.part_`.
    Post names, sizes, sha256, and scp it. Post status.py and `$P -m testphase status $TP` as the last report.

Report after steps 2, 5 (with the proof), 7 (each freeze) and 10: write loop/results/005.md, push grok/m9c-gate, and
comment "loop 005: …" on PR 43.
