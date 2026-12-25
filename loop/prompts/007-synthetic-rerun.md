# 007: rerun the synthetic rehearsal (G3) so the lock can be written

G3 did not stall: the 16:18 CST files and the stack dumps show it was still scoring the GBM and HW-1 references,
which run one scoring job at a time. Under `nice -n 10`, beside a search that holds every core, it was too slow for the
90 min limit. G4 (teval) passed and stays valid: do not rerun it.

Same shell setup as 001 G. Guard: `mkdir $R/m12/loop/007.G3`.
0. **First, in another window (read-only, about a minute; start G3 in step 1 at the same time, do not wait):**
   copy loop/bin/docs_audit.py to $R/m12/loop/, then
   `$P -I $R/m12/loop/docs_audit.py $M "2026-12-25 14:34" | tee $R/m12/loop/docs_audit_1.txt`
   Post the whole output (run ids and counts only) and the last line of the spend watch. REPEAT_SUSPECT must be 0.
   If it is above 0, post it and keep everything running; Claude decides the next step.
1. Run G3 again with the same wrapper and the same arguments, with three changes only:
   no `nice`, `timeout 14400` instead of 5400, and `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1`
   for this window only (synthetic data; the thread count is not part of the lock and the real test runs keep 2).
   Off the server with every core loaded, 1, 2 and 8 threads all took about 100 s; 1 avoids any thread-pool contention.
   If you already started it with 8 threads and no new file appears within 10 min, restart it with 1.
   Same `--r 1 --s 1 --outer-i 2 --parallel 4`, all tasks (never `--tasks-per-bank`), no change to testphase/.
   The rehearsal starts from scratch by design (it clears its own work folder).
2. Watch it as in 005 step 6b, but a stall now means NO new file under $R/m11c/rehearsal for 30 min
   (10 min right after the start). Off the server the whole rehearsal takes about 2 min.
   Slow progress is not a stall. Post a one-line progress note every 30 min (newest file time, top frame).
3. When it prints "status": "pass", do 001 G5 (lock) at once, then G6, then G7 (gate handover). Post lock_sha256,
   tree_sha256 and test_plan_hash. Then 005 step 7 (freeze on fold_F.done; test runs once the lock exists).
4. If it prints "status": "fail", post the whole report and STOP G.

Meanwhile keep everything else in 005 and 006 going (search, freezes, copies). D0 stays closed.

**007 update (25 Dec 17:15 CST): restart G3 now with 1 thread.** At 17:11 CST no new rehearsal file had appeared for 11 min
and the top frame was LightGBM `update`: that is the 8-thread OpenMP pool spinning against a loaded machine. One Ctrl-C (or
`kill -TERM` on its python) in the G3 window, then start step 1 again exactly, with
`OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1` and no nice. Then follow step 2 and step 3.
