# 001: resume the search on folds 1 and 2, and prepare the test phase (T1b)
> Superseded by 012 for fold 3: do not fence, drop or skip fold 3.

Run once, at the first SSH connection after the jump host is fixed.
Shell setup on the server: R=/share/timotheethibault-local/l0l1; P=/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python; M=$R/m9c-runs
Copy loop/bin/*.py from branch claude/project-thread-ew1bee to $R/m12/loop/ (mkdir -p -m 700 $R/m12/loop).
The server has no curl or rsync in a non-login shell. Use $P for checks.

**A. Guard and status (read-only)**
1. `mkdir $R/m12/loop/001.started` (if it exists: run only A2 and post "001 already started").
2. `cd $R/repo && git rev-parse HEAD && git status --porcelain` (must be cc999c2..., nothing), `$P $R/m12/loop/status.py`,
   `pgrep -af "experiment.runner|monitor.validity|auto.sh|resume|relaunch"`, `tail -n 3 $R/m12/spend_watch.log`, `$P -I $R/m12/loop/api.py`.

**B. Old helpers.** If `/dev/shm/auto.sh`, `$R/m12/relaunch.sh` (R2) or a `resume*.sh` loop is running, kill only those bash loops and their sleep, so nothing else relaunches the runner (never kill the runner here). If one of them already relaunched it, say so and give its start time.

**C. Fold 3 is dropped (D-7, D-10).** The cut-off was 25 Dec 06:00 CST (24 Dec 23:00 Paris).
If `$M/fold_3.done` does not exist (expected), add to SERVER_LOG: "fold 3 dropped under D-7/D-10 at the 25 Dec 06:00 CST cut-off".
Never freeze or test fold 3.
- If a runner is still up: `kill -INT <its python pid>`, ONE signal, and wait up to 30 min for it to exit.
  If it is still up after 30 min, send a second `kill -INT` and wait up to 5 min. Then post the exit and status.py.

**D. Fence fold 3 so the resume spends nothing on it.** No code change. Every fold-3 run then fails at once,
before any API call, with PermissionError. Do not count those as failures. Everything is restored in 002.
```
cd $M/runs && for d in m9-f3-*; do stat -c '%a %n' "$d"; done > $R/m12/loop/fold3_modes.txt && cat $R/m12/loop/fold3_modes.txt
for d in m9-f3-*; do chmod 000 "$d"; done; ls -ld m9-f3-* | head -3
```

**E. Launch gate (Tim approved on 24 Dec: the agent that holds the sudo secret runs this command, and no other sudo).**
If launch_gate.log is over 20 h old or does not end in PASS:
```
cd $R/repo && sudo L0L1_GATEWAY_PORT=8787 L0L1_DENY_READ=$R/m11:$R/m11c setup/launch_gate.sh 2>&1 | tee /dev/shm/gate_new.log
tail -1 /dev/shm/gate_new.log | grep -q LAUNCH_GATE=PASS && cp /dev/shm/gate_new.log $R/m12/launch_gate.log && echo RENEWED
```
If it prints FAIL, post the full log and STOP the search part (go on with G).

**F. Resume (only if api.py prints 200 and the gate passed).**
1. `$P -I $R/m12/loop/proof.py snap $M $R/m12/loop/l1_snapshot.json` (must exit 0).
2. Relaunch, without changing the umask:
```
tmux new-window -d -t m9c -n resume "cd $R/repo && export PYTHONPATH=. TEST_PLAN_HASH=705fe16d900f823020d9cf64b8c00241d493c3983978cec24dc9c0914959c432 && $P -m m8.hash_plan verify --plan m8/test_plan.v3.md --lock m8/test_plan.v3.lock.json && $P -m experiment.runner --execute --root $M --plan m8/test_plan.v3.md --lock m8/test_plan.v3.lock.json --launch-gate $R/m12/launch_gate.log --score-parallel 49 2>&1 | tee -a $R/m9c-runs.launch.log; exec bash"
```
3. If the validity watch (monitor.validity) or the spend watch are not running, restart them as in G2 steps 2-3.
4. 15 min later: `$P -I $R/m12/loop/proof.py prove $M $R/m12/loop/l1_snapshot.json` must print MISSING 0 CHANGED 0.
   Also post status.py. If MISSING or CHANGED is above 0, stop the runner (one `kill -INT`) and STOP.
- If api.py is not 200: post "WAITING FOR ALIBABA", retry api.py every 15 min, and resume (F) when it prints 200.

**G. T1b, in parallel with F (no sealed data).** T1b steps 2-6:
In every shell: `cd $R/repo && umask 077 && export PYTHONPATH=. OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2`
`TP="--root $R/m11c --search-root $M"; PLAN="--plan m8/test_plan.v3.md --plan-lock m8/test_plan.v3.lock.json"`
- G2 fast tests: `timeout 900 nice -n 10 $P -m pytest -q -p faulthandler -o faulthandler_timeout=300 testphase -k "not rehearse_teval and not rehearse_synthetic_end_to_end and not run_fold_list_and_done and not section_10_list and not d0_batch_refuses_until and not d0_batch_fallback and not d0_batch_cli_refuses_before" 2>&1 | tail -60`
  It must show 44 passed. A failure: STOP G. A stall only: post the dump and go on.
- G3 and G4 in two tmux windows, at the same time. The wrapper dumps the stack every 10 min:
  `timeout 5400 nice -n 10 $P -c "import faulthandler,runpy,sys; f=open(sys.argv[1],'w'); faulthandler.dump_traceback_later(600, repeat=True, file=f); sys.argv=['testphase']+sys.argv[2:]; runpy.run_module('testphase', run_name='__main__', alter_sys=True)" $R/m11c/synthetic.stacks rehearse-synthetic $TP --r 1 --s 1 --outer-i 2 --parallel 4`
  The same wrapper with `$R/m11c/teval.stacks rehearse-teval $TP --frameworks $M/runs/m9-f1-l0-r1/frameworks --parallel-gate 4 --score-parallel 8` (only once api.py prints 200).
  Both must print "status": "pass". On a failure, post the last 80 lines of the .stacks file and STOP G.
- G5 lock: `git status --short testphase/` must print nothing, then `$P -m testphase lock $TP $PLAN`.
  Post lock_sha256, tree_sha256 and test_plan_hash. Copy lock_sha256 into the result file; that result file is the off-server copy.
- G6: `$P -m testphase status $TP`.
- G7: the launch gate once more, as in E but with `L0L1_DENY_READ=$R/m11:$R/m11c:$R/m11c/testphase.lock.json`. It must show
  read_denied PASS for m11c and for the lock file; this replaces S2. Copy it to launch_gate.log only if it passes.

**H. Report.** Write loop/results/001.md (all outputs above, no score values), push grok/m9c-gate, comment on PR 43.
Post an interim result after F4 and again after G7. Then start 002.
