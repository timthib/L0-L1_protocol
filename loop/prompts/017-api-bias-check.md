# 017: are API failures hidden in saved results? (read-only, one connection, ~2-5 min)

Run after 015 (refreshed) and the 016 start. Restart nothing. Log this line in SERVER_LOG.md as well:
"2 % w_cap rule set aside by Claude at 14:35 Paris (see 014): non-200 rows are mostly from the search; failed calls are retried, never cached."

```
R=/share/timotheethibault-local/l0l1; P=/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python
cd $R/repo && git fetch -q origin claude/project-thread-ew1bee
git show FETCH_HEAD:loop/bin/api_bias_check.py > $R/m12/loop/api_bias_check.py
timeout 900 nice -n 10 $P -I $R/m12/loop/api_bias_check.py $R
```
Paste the whole output on PR 43 (counts only). Expected: 0 docs with an API failure inside, in every line.
