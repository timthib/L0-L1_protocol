# 009: G3 fix: the thread limits never reached the process

Diagnosis (008): the G3 python runs at 4341 % CPU on a 128-core machine, and wrote 0 files in 60 s. With
OMP_NUM_THREADS=1 it would use about 100-400 %. So the exports did not reach it: a `tmux new-window` command does not inherit
the variables of the shell that ran tmux, it gets the tmux server's environment. LightGBM then opens an OpenMP pool over
all 128 cores for each fit, and the pools thrash. Same code, same tasks, same arguments: only the environment changes.

Guard: `mkdir $R/m12/loop/009.G3`.
1. `kill -TERM 3878143` (the G3 python; check with `ps -o pid,args -p 3878143` first that it is the rehearse-synthetic python).
2. Start G3 again with the variables INSIDE the tmux command:
```
tmux new-window -d -t m9c -n g3b "cd $R/repo && env PYTHONPATH=. OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 TEST_PLAN_HASH=705fe16d900f823020d9cf64b8c00241d493c3983978cec24dc9c0914959c432 timeout 14400 $P -c \"import faulthandler,runpy,sys; f=open(sys.argv[1],'w'); faulthandler.dump_traceback_later(600, repeat=True, file=f); sys.argv=['testphase']+sys.argv[2:]; runpy.run_module('testphase', run_name='__main__', alter_sys=True)\" $R/m11c/synthetic.stacks rehearse-synthetic --root $R/m11c --search-root $M --r 1 --s 1 --outer-i 2 --parallel 4 2>&1 | tee $R/m11c/g3b.log; exec bash"
```
   (Expand $R, $M and $P before pasting if your shell does not; umask 077 as in 001 G.)
3. After 60 s, verify and post: the python pid (`pgrep -f 'runpy.*rehearse-synthetic'` or from top, not the bash wrapper),
   `tr '\0' '\n' < /proc/<pid>/environ | grep THREADS` (must show 1), `ps -o pcpu,etime -p <pid>` (should be under ~400 %),
   and the file count under $R/m11c/rehearsal/synthetic twice, 60 s apart (it must rise). Off the server it finishes in ~100 s.
4. On "status": "pass": 001 G5 lock at once, G6, then G7 (gate handover), then 005 step 7: both folds' test runs
   (search is over: W=17/S=24 for fold 1 and W=18/S=25 for fold 2).
   **Put the thread variables inside each tmux command for the test runs too** (`env OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
   OPENBLAS_NUM_THREADS=2 ...`), and check /proc/<pid>/environ the same way after start.
5. On "status": "fail": post the report and stop.

Also seen in 008: a uid-999 (l0l1agent) python at 100 % CPU with 532 h of CPU time (pid 388970). It is not ours to kill
(no sudo); post its `ps -o pid,ppid,etime,args -p 388970` (read-only) so Tim can decide.
