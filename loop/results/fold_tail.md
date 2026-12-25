# fold_tail read-only diagnosis

Times are Paris.

## Run 19:46 Paris
Local fetch of claude/project-thread-ew1bee: 434805eab2cdacd6fd3b66abe761feb8065e924f. Highest prompt 017. No prompt above 017.
fold_tail.py sha256 19b3f10f8abbe88f213e139d918aaf0e31c78a44ccdcdd1726e0c27a44f980fd. Hash matched.
One SSH attempt at 19:46:49 Paris. Succeeded. SSH exit 0 at 19:47:13 Paris.
No git fetch on the server. Nothing written on the server. Status reads ran first on the same connection. Archive streamed after fold_tail.py.
FOLD=2. Full fold_tail.py output:
```
fold 2: live testphase run pids none
fold 2: 1392 unit docs
fold 2: 3 work dirs without a unit doc
   m9-f2-no_feedback-r5-beta-2-GIOS-s2501: newest file 61.1 min ago, 1 files
   m9-f2-l0-r5-alpha-ENERGINET-s2503: newest file 61.0 min ago, 1 files
   m9-f2-independent-r8-beta-ENERGINET-s2802: newest file 58.3 min ago, 1 files
py-spy not installed or no run pid
loadavg ['73.42', '72.23', '73.30']
```
s014.out at the same check: 2026-12-25T18:39:58Z fold 2 test exited without done.json (exit 1 of 3 allowed); waiting 450s for in-flight L1 jobs to end before resuming: 2.
Nothing restarted. w_cap not written. w_set not written. No sudo. D0 not started. G7 not run.
