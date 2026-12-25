# 003: continue 001 step by step (replaces the "only run A2" guard)
> Superseded by 012 for fold 3: do not fence, drop or skip fold 3.

The 001.started guard stopped a second session from continuing. From now on, guards are per step:
before a step, `mkdir $R/m12/loop/001.<STEP>` (STEP = C, D, E, F, G2, G3, G4, G5, G7). If that mkdir fails, the step
has started before: check its result in SERVER_LOG / loop/results and move on; never run it twice.
The same applies to 002: `mkdir $R/m12/loop/002.<STEP>` with STEP = freeze1, run1, freeze2, run2, end, d0, copy.

Do now, in this order (the cut-off has passed, the gate is fresh, the API still returns 400):
1. 001 C: fold 3 is dropped. Log the line, then send ONE `kill -INT` to the runner (pid 1445103) and wait up to 30 min for it
   to exit. It is only retrying 400s, so nothing is lost.
2. 001 D: fence fold 3 (record the modes, then chmod 000).
3. 001 G2 (fast tests) and G3 (synthetic rehearsal, no API) now. G4 (rehearse-teval) waits for api.py to print 200.
4. Keep running api.py every 15 min. When it prints 200: 001 F (snapshot, relaunch, proof after 15 min), then G4, G5, G7, then 002.
Post a result after each of steps 1-3.
