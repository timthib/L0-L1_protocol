# 006: keep running straight through (Tim, 25 Dec 07:31 Paris: "keep the running straight through")
> Superseded by 012 for fold 3: do not fence, drop or skip fold 3.

This is the "Extended" switch in 005 step 9. Server access past 18:00 CST is NOT confirmed; run as if it may end at any time.

1. **No planned stop.** Do not stop the search runner or the fold test runs at 17:30 CST, 18:00 CST or any later time.
   005 step 9 "Not extended" does not apply. Keep following 005 steps 5-7 and 002 steps 1-3 for as long as you can connect.
2. **Stops that stay in force** (one `kill -INT`, then post and wait): a G3 ALERT from the validity watch; spend since T0 above
   1.32 B tokens; MISSING or CHANGED above 0 in a proof. If api.py stops printing 200, post "WAITING FOR ALIBABA".
3. **Live copies, nothing stopped for them** (same commands as 004 step 4, under `nice -n 10`, each part's sha256 posted, then scp):
   - Copy B by 17:15 CST (10:15 Paris).
   - Copy C at about 17:45 CST (10:45 Paris), files newer than the first B part, output `export/C_final.tgz.part_`.
     scp B and C off the server before 18:00 CST.
   - Then every hour while access lasts: copy D1, D2, ... of files newer than the previous copy's first part,
     output `export/D<n>_final.tgz.part_`, and scp it.
   Files written while a tar runs are caught by the next copy.
4. **Log the end date.** At the first status after 18:00 CST, add to SERVER_LOG.md this fact, and nothing else about it:
   "Work continues past the planned end (25 Dec 2026, 18:00 CST, D-10). Deviation D-12 is drafted and awaits Tim's approval."
   Do not write or commit D-12 itself.
5. **D0 stays closed** until a new go from Tim. 002 step 4 does not run.
6. **When the search runner exits on its own** (both folds done), restore fold 3's modes (002 step 2) and move the test runs
   to W=35/S=49 (one fold) or 17/24 and 18/25 (two folds).

Report as in 005 (loop/results/006.md, push grok/m9c-gate, comment "loop 006: …" on PR 43) after each copy and each freeze.
