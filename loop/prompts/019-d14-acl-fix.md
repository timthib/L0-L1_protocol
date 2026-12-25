# 019: D-14 permission fix for the last 3 fold-3 units. APPROVED by Tim, 25 Dec 22:17 Paris ("1) ok yes, go.").

Why: 3 fold-3 units (no_feedback-r8, framework sigma_damped_trend: FLUNET s3801, FLUNET s3803, IRCEL s3801) failed
twice with PermissionError (exits 1 and 2). Their L1 sandbox is killed every time (hang guard or cap). The runner then
cannot read the sandbox's progress.json (uid 999, mode 0660; the default ACL of m11c/work has no entry for the runner's
user), so the unit fails instead of being recorded the way the locked code means: experiment/server.py run_l1 falls back to
progress.json when the killed sandbox printed no JSON. s014 allows
one more restart after exit 3 and gives up at exit 4. Then fold 3 never gets done.json and D0 cannot start.

The fix changes no code, no plan, no lock and no data. It gives the runner's own user read access to files the sandbox
creates in m11c/work (the same kind of setfacl fix as on 19 Dec for the snapshot). l0l1agent's access is unchanged, and
the launch gate's read_denied checks are not affected. It is safe while fold 3 runs: the sandbox only writes
progress.json, and its next write creates a new file that inherits the new default ACL.

## One connection, after the status reads. Change nothing else. Delete nothing.
```
R=/share/timotheethibault-local/l0l1; W=$R/m11c/work; Q=$R/m12/d14_moved; ME=$(id -un); mkdir -p $Q
getfacl -p $W | head -12                                      # before
setfacl -m d:u:$ME:rwx $W
for d in m9-f3-no_feedback-r8-sigma_damped_trend-FLUNET-s3801 m9-f3-no_feedback-r8-sigma_damped_trend-FLUNET-s3803 m9-f3-no_feedback-r8-sigma_damped_trend-IRCEL-s3801; do
  [ -d $W/$d ] || { echo "MISSING $d"; continue; }
  setfacl -m d:u:$ME:rwx $W/$d
  if [ -f $W/$d/progress.json ]; then mkdir -p $Q/$d; mv $W/$d/progress.json $Q/$d/progress.json.$(date +%H%M%S); echo "MOVED $d"; fi
  getfacl -p $W/$d | grep -E "default:user:$ME|default:mask"
done
getfacl -p $W | grep -E "default:user|default:mask"           # after
```
`mv` keeps the old files (never `rm`). Post the output (names and permission bits only), then go on with 014/018 as
before. s014 restarts fold 3 by itself. The next exit of these units should leave unit docs, and then s014 prints
ALL THREE FOLDS COMPLETE.

What gets recorded (code at cc999c2): the L1 result is read from progress.json, which smoke/agent_entry.py rewrites
after every finished iteration. So the unit keeps its PARTIAL run: the iterations finished before the kill, status
"pass" if a model passed the check by then (else "fail"), returned false, stop "hang_guard" (or the cap's reason).
Models that passed in those iterations are selected and scored as usual. If the kill comes before the first
iteration finishes, there is no progress.json and the unit is recorded as a failed run (error "hang_guard").
It is not automatically a failed run.

If s014 has already logged "FOLD 3 TEST EXITED 4 TIMES": post that, and wait. Do not restart fold 3 without Tim's word.
After Tim's word, the restart is the same `testphase run --fold 3` command s014 uses (W=35 S=49), and it resumes.
