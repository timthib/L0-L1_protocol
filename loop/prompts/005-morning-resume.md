# 005: morning resume, 25 Dec (replaces 003 and 004 where they differ)

Context: api.py prints 200 since about 14:20 CST. The runner (pid 1445103) exited after the one `kill -INT` at 06:10 CST.
Nothing was fenced, copied or tested overnight. Access to the server ends today at 18:00 CST (11:00 Paris).
Same shell setup and variables as 001 (`R`, `M=$R/m9c-runs`, `P`). Per-step guards: `mkdir $R/m12/loop/005.<STEP>`.
The repository is PUBLIC: never push data, records or archives to GitHub.

**No D0 today.** 002 step 4 does not run, whatever the state. The sealed data stays closed.

Run these steps in this order:

1. **No second kill.** Check that no runner is up: `pgrep -af experiment.runner` must print nothing. If one is up, STOP and post.
2. **Copy A, before the fence** (tar cannot read the fold-3 folders once they are chmod 000):
   `cd $R && mkdir -p -m 700 export && tar czf - m9c-runs m12 m9c-runs.launch.log | split -b 400M - export/A_m9c.tgz.part_ && sha256sum export/A_m9c.tgz.part_*`
   tar must exit 0. Post the part names, sizes and sha256 (no contents). scp the parts off the server as in 004 step 4.
   Start the scp in the background and go on: it must not hold up step 5.
3. **Fence fold 3**, exactly as 001 D (record the modes first, then chmod 000).
4. **api.py** must print 200. If not, post "WAITING FOR ALIBABA" and retry every 15 min.
5. **Resume, as 001 F**: proof snapshot AFTER the fence, relaunch in tmux window m9c:resume with the same command,
   restart the validity and spend watches if they are down, then the proof 15 min later (MISSING 0, CHANGED 0).
   The gate log from 06:22 CST is under 24 h old, so no new gate is needed for this launch.
   Expected on relaunch: runs that are `aborted`, `failed_infra` or `planned` in fold 1 and fold 2 are started again and
   resume from their saved files. Every fold-3 run turns `failed` at once with PermissionError and spends nothing; that is
   expected, not a failure to report. Fold-3 independent runs end `blocked`.
6. **T1b in parallel** (001 G2 to G7; G7 is the gate handover from 004 step 1, after the lock).
7. **002 step 1** for each fold whose `fold_F.done` appears (F = 1, then 2; never 3), with W=8, S=16 while the runner is up.
   002 steps 2 and 3 stay in force.
8. **Copy B at 17:15 CST (10:15 Paris) at the latest**, as in 004 step 4. Then scp it.
9. **Stop at 17:30 CST (10:30 Paris)** if the runner is still up: ONE `kill -INT` to its python pid. Also one Ctrl-C in each
   test-phase window (tp1, tp2). Wait up to 15 min. If the runner is still up at 17:45 CST, a second `kill -INT`
   (it then exits at once; only in-flight L1 work is lost, every saved file stays). Then restore fold 3's modes (002 step 2).
10. **Copy C right after the stop, before 17:55 CST**: the same as Copy B, but with `-newer` set from the first B part
    (`touch -d "$(stat -c %y $R/export/B_final.tgz.part_aa)" /dev/shm/B.ref`) and the output `export/C_final.tgz.part_`.
    Post names, sizes, sha256, and scp it. Post status.py and `$P -m testphase status $TP` as the last report.

Report after steps 2, 5 (with the proof), 7 (each freeze) and 10: write loop/results/005.md, push grok/m9c-gate, and
comment "loop 005: …" on PR 43.
