# 004: overnight rules (Tim is asleep from 23:14 Paris; nothing below waits for him)

Runs alongside 003 and 002, with per-step guards `mkdir $R/m12/loop/004.<STEP>`. Where this prompt differs from 001 or 002, it wins.

**1. Launch gate handover (001 G7 and any renewal).** You do not hold the sudo secret. As on 23 Dec, start the agent in this
environment that has NICS_SUDO_PASSWORD2 and give it exactly the command below, nothing else. Never pass, print, log or store
the password yourself. Tim's yes (24 Dec 22:21 Paris) covers this command only.
```
R=/share/timotheethibault-local/l0l1; cd $R/repo && sudo L0L1_GATEWAY_PORT=8787 L0L1_DENY_READ=$R/m11:$R/m11c:$R/m11c/testphase.lock.json setup/launch_gate.sh 2>&1 | tee /dev/shm/gate_new.log
tail -1 /dev/shm/gate_new.log | grep -q LAUNCH_GATE=PASS && cp /dev/shm/gate_new.log $R/m12/launch_gate.log && echo RENEWED
```
(Before the lock exists, drop `:$R/m11c/testphase.lock.json`.) Renew when the log is over 20 h old, and once after the lock (G7).
If the handover fails, comment on PR 43 and carry on with everything that does not need the gate.

**2. Alibaba.** Run api.py every 15 min all night, with no end time. Resume (001 F) as soon as it prints 200, whatever the hour.

**3. Late resume.** Whatever the hour, continue folds 1 and 2, and test each fold as soon as it completes (002 step 1).
[Superseded by 012: fold 3 is back.] No deviation: fold 3 stays dropped, fold 2 is never dropped, and nothing is cut short.
D0 (002 step 4) may START only before 09:00 Paris (16:00 CST), and only if every check passes. If it cannot start by then,
leave the sealed data closed. Keep the search and the test runs going, do the copy below, and post "D0 NOT STARTED: <reason>"
with status.py and testphase status, for Tim's morning.

**4. Copies off the server, whatever happens.** The repository is PUBLIC: never push data, records or archives to GitHub.
Stage the archives in `$R/export` (mkdir -m 700), then copy each one to your own machine with scp through the jump host,
and to any durable private storage you have. Post the name, size and sha256 of each part (the names and hashes only).
- **Copy A, now** (once the runner has stopped in 003 step 1, so the files are still). This is the saved search work needed to
  resume elsewhere without paying again. m9c-runs was 2.0 GB on 24 Dec.
  `cd $R && tar czf - m9c-runs m12 m9c-runs.launch.log | split -b 400M - export/A_m9c.tgz.part_ && sha256sum export/A_m9c.tgz.part_*`
- **Copy B, at 10:15 Paris (17:15 CST) at the latest**, or right after the D0 batch if that is earlier:
  ```
  touch -d "$(stat -c %y $R/export/A_m9c.tgz.part_aa)" /dev/shm/A.ref
  cd $R && find m9c-runs m12 m9c-runs.launch.log -newer /dev/shm/A.ref -type f > /dev/shm/B.list
  tar czf - -T /dev/shm/B.list m11c/freeze m11c/testphase.lock.json m11c/rehearsal m11c/fold1 m11c/fold2 m11c/analysis_registry m11c/hw1_registry m11c/d0_batch.done.json m11c/d0_batch.log 2>/dev/null | split -b 400M - export/B_final.tgz.part_
  sha256sum export/B_final.tgz.part_*
  ```
  (Missing m11c paths are skipped.) Then scp the B parts as well.
- If the link is unstable, copy one part per SSH session, and check each one with sha256sum on both ends.
- Also post this one line for Tim, so he can pull from his Mac if your copies fail: `scp -r nics:/share/timotheethibault-local/l0l1/export ~/l0l1_export`

**5. If you go quiet for over an hour, or see no new prompt, keep following 001-004.** Claude checks the PR every hour.
