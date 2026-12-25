# 015: why are test units slow? (read-only, ~1 min, on the next connection)

The rate fell to about 17 units/h per worker. Find out what limits a unit. Read-only: restart nothing,
write nothing on the server except the copied script.

```
R=/share/timotheethibault-local/l0l1; P=/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python
cd $R/repo && git fetch -q origin claude/project-thread-ew1bee
git show FETCH_HEAD:loop/bin/diag_rate.py > $R/m12/loop/diag_rate.py
git show FETCH_HEAD:loop/bin/d0_checks.sh > $R/m12/loop/d0_checks.sh   # refresh, do not run
timeout 120 $P -I $R/m12/loop/diag_rate.py $R          # add the gateway usage.jsonl path as 2nd arg if the one it finds is not the live one
stat -c '%y %n' $R/m12/spend_watch.log; pgrep -af spend | cut -c1-120
tail -3 $R/m12/loop/s014.out
```

Paste the whole output on PR 43, plus the gateway log path that spend_watch reads, if it differs from the one printed.
The script prints only counts, timings, token totals, load and process names: no scores, no task values, no D0.
If anything else shows up, cut it before posting.
