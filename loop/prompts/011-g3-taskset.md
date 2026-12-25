# 011: cap LightGBM threads by CPU affinity (supersedes 010; no code change)

Root cause: harness/gbm.py builds LGBMRegressor without n_jobs. LightGBM 4.7 then sets num_threads to the number of
cores it can see (joblib cpu_count: physical cores, capped by the process CPU affinity and LOKY_MAX_CPU_COUNT). This
overrides OMP_NUM_THREADS, hence ~64 OpenMP threads per fit, times 4 parallel fits = thrash. It is read again at every
fit, so a live affinity change works. Tested off the server: predictions are identical for 1, 2, 4, 8 threads.

1. Live fix on G3, do not stop it:
```
PID=3879145
taskset -acp 96-103 $PID          # 8 cores; if top shows 96-103 busy, pick 8 idle cores instead and log which
C0=$(find $R/m11c/rehearsal/synthetic -type f | wc -l); sleep 120; C1=$(find $R/m11c/rehearsal/synthetic -type f | wc -l)
echo files_per_min=$(( (C1-C0)/2 )); ps -o nlwp,pcpu -p $PID
```
2. If files_per_min >= 100: leave it, wait for pass, then lock as in 009.
   If < 100 after a second 2-min window: `kill -TERM $PID`, wait for exit, rerun the exact same G3 command from 009
   prefixed with `taskset -c 96-103`, and report files/min after 2 min.
3. Test runs and D0: put `LOKY_MAX_CPU_COUNT=4` inline in the same `env ...` prefix as the thread variables for every
   `testphase run` and later `d0-batch` command (same value for both folds and D0). Do not taskset those commands
   (L1 runs set their own 2-core affinity). Log in SERVER_LOG: "LightGBM threads capped: G3 by affinity <cores>,
   test runs and D0 by LOKY_MAX_CPU_COUNT=4".
4. Read-only: `grep -ci timeout` on the search runner log in $M and on score logs, report the counts. Change nothing.

D0 stays closed.
