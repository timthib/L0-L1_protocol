# 020: final drift check, then analysis, D-14 sensitivity, final copy (approved by Timothee 25 Dec 22:49 Paris)

All earlier rules hold. That means one SSH attempt every 10 min, no git fetch on the server, no sudo, and nothing deleted.
D0 is NOT started again. No study data goes in a PR comment. Scripts go by ssh stdin with a sha256 check, at commit 73dddb4.

R=/share/timotheethibault-local/l0l1; P=/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python

## A. Next connection, while D0 runs: final drift check (D-15)
loop/bin/drift_check.py sha256 7767f0f7f4787e2f9a548f79706d869341d874fbc16b2e017db91efe7b9511c4. On the server:
    mkdir -p $R/m12/drift_final $R/m12/bin; cat > $R/m12/bin/drift_check.py   (stdin), then sha256sum must match
    cd $R/repo && $P $R/m12/bin/drift_check.py --out $R/m12/drift_final/drift_$(date -u +%Y%m%dT%H%M%SZ).json \
      --compare $R/drift_after_search/drift_20261221T091643Z.json 2>&1 | tee $R/m12/drift_final/drift.out
Run it once and do not rerun it. Post drift.out in full: it holds model ids and EM/NED only, with no study data.
If the gateway is not up, post the error and stop A. Do not start a gateway.

## B. Only once $R/m11c/d0_batch.done.json exists, and pid 332401 is gone
Post the d0-batch exit and done.json size/sha only. Then run the pinned analysis. Its stdout holds results, so it goes to a file:
    cd $R/repo && $P -m analysis --registry $R/m11c/analysis_registry --out $R/m11c/analysis_report.json \
      > $R/m11c/analysis_summary.json 2> $R/m11c/analysis.err; echo exit $?
Then the D-14 sensitivity. loop/bin/d14_sensitivity.py sha256 ae3c3b6f556bac9073cb4307909cd9d25a34d41557028321edea9c2765322628,
sent by stdin to $R/m12/bin/d14_sensitivity.py, with the sha checked:
    cd $R/repo && $P $R/m12/bin/d14_sensitivity.py --registry $R/m11c/analysis_registry \
      --out $R/m11c/analysis_d14_sensitivity.json --summary-out $R/m11c/analysis_d14_sensitivity_summary.json \
      > $R/m12/d14_sens.out 2>&1; echo exit $?
Post only: exit codes; size and sha256 of the 4 analysis json files; `wc -l` of analysis.err; `tail -1 $R/m12/d14_sens.out`
(row counts only). Never cat, head, grep or open analysis_*.json, analysis.err, d0_batch.log or the registry.
If either exits non-zero, post `tail -5 analysis.err` with any number masked as #, or the last d14_sens.out line, and stop.

## C. Final copy off the server (002 step 5)
Tar m11c/d0_batch.log, m11c/d0_batch.done.json, m11c/analysis_registry/, the 4 analysis_*.json, analysis.err and
m12/drift_final/ into $R/export/F_final.tgz. Record its sha256, then scp it off the server as in 002. Match the sha on the far side.
Keep it off GitHub, and never extract or read it. Post: file size, both sha256s, match yes/no.
