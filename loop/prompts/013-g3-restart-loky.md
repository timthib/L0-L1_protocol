# 013: restart G3 now with LOKY_MAX_CPU_COUNT (replaces 011 steps 1-2; do this before 012)

The live taskset left the fits already running with ~64 OpenMP threads squeezed onto 5 cores (affinity came out as
96,98-100,103, so part of that range is not allowed here), hence 0 files/min. Do not wait for another window:
```
kill -TERM 3879145; sleep 20; ps -p 3879145 && kill -KILL 3879145
```
Restart the exact 009 G3 command in tmux window `m9c:g3c`, with `LOKY_MAX_CPU_COUNT=2` added to the same inline `env`
prefix (no taskset). With --parallel 4 that is at most 8 LightGBM threads. After 2 min post: environ (grep LOKY),
`ps -o nlwp,pcpu -p <pid>`, files/min. Expect roughly 100-300 files/min and about 15-25 min to pass.
If files/min is still 0 after 4 min, post `py-spy dump --pid <pid>` if py-spy exists, else
`cat /proc/<pid>/task/*/wchan | sort | uniq -c`, and continue with 012 anyway (the lock waits for G3).

Then 012 from step 1. Test runs and D0 keep LOKY_MAX_CPU_COUNT=4 as written in 012.
