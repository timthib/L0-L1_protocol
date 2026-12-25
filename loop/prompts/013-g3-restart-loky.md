# 013 (with 012): one short SSH connection is enough. Fold 3's search is the critical path and does NOT wait for G3.

On the next working connection, in this order (about 2 minutes in all):
```
R=/share/timotheethibault-local/l0l1
cd $R/repo && git fetch -q origin claude/project-thread-ew1bee     # .git only; the checkout stays cc999c2
git show FETCH_HEAD:loop/deviations/D-13.md > $R/m12/loop/D-13.md
git rev-parse HEAD; git status --porcelain | head                  # must be cc999c2..., and empty
# fetch a script ONLY if it has not started (never overwrite a running script)
[ -d $R/m12/loop/013.started ] && echo "013 already started" || { git show FETCH_HEAD:loop/bin/s013_g3_chain.sh > $R/m12/loop/s013_g3_chain.sh && nohup bash $R/m12/loop/s013_g3_chain.sh 3879145 > $R/m12/loop/s013.out 2>&1 < /dev/null & }
sleep 30
[ -d $R/m12/loop/012.started ] && echo "012 already started" || { git show FETCH_HEAD:loop/bin/s012_fold3.sh > $R/m12/loop/s012_fold3.sh && nohup bash $R/m12/loop/s012_fold3.sh > $R/m12/loop/s012.out 2>&1 < /dev/null & }
```
(If git fetch cannot reach GitHub, paste the three files with a heredoc from your machine.)

- s013_g3_chain.sh: stops the old G3 (checks it is rehearse-synthetic), restarts it in tmux `g3c` with
  LOKY_MAX_CPU_COUNT=2, logs environ and files/min, waits for pass, writes the lock (only on a clean testphase/ at
  cc999c2), then starts the fold 1 and 2 test runs (W=4 S=16 while the runner is up) with LOKY_MAX_CPU_COUNT=4.
  It stops at the first failed check. It never runs G7 or D0.
- s012_fold3.sh: lists m11c (no test output may exist yet), logs the D-13 sha256, restores any fold-3 mode 000,
  checks the gate, takes the pre-sha of fold_1.done, fold_2.done and the freezes, proof snapshot, relaunches the runner
  (same command, LOKY_MAX_CPU_COUNT=4) in tmux `fold3`, and after 15 min checks proof MISSING 0 CHANGED 0 and
  pre-sha all OK (one kill -INT and stop otherwise), then reports fold-3 L1 docs per hour.

On every later connection: `tail -40 $R/m12/loop/s013.out $R/m12/loop/s012.out` and post it. Also append D-13.md and
its sha256 to SERVER_LOG.md and push (012 step 1), with your line on what you have read.
Then G7 (sudo agent, gate only) after the lock. D0 only by 012 step 5 (by hand, never in a script).

**Connection (Tim, 25 Dec 11:58 Paris):** if `ssh nics` keeps timing out, switch once to a different VM, stop retries on
the old one, then try once every 10 min from the new VM only. No further rotation. Both scripts are safe to start
twice: each exits at once if its `$R/m12/loop/01x.started` folder exists, so check `s013.out` / `s012.out` first.
