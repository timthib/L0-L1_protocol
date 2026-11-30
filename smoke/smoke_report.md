# M6 smoke test

Two rows stop the milestone. A child under taskset can widen its affinity to every CPU, so the 2-core allotment does not hold and that row fails. The L0 framework file cannot be loaded as uid 999: both stored frameworks import scipy, scikit-learn, and lightgbm at module level, and executing the file raises ImportError before run returns. Those libraries were not installed. The tiny run stopped on the first framework, so e and Tok_L1 were not measured and the largest R is not established. S stays 3, I stays 10, and the end date stays 19 Dec 2026. The planning values are not replaced.

e and Tok_L1 were not measured. The tiny run stopped before a saved L1 model. A zero is not a measured cost and is not used to decide R. M1 already revised parallelism from about 50 to 35. That ramp was not run again.

## 14 rows

| Row | Result | Measured | What it changes in the plan |
| --- | --- | --- | --- |
| Seasonal naive and the MASE scale | fail | max |s|=0.6931; scale_ok on 15 tasks; drop list empty; failure tasks=['FLUNET', 'GIOS', 'IRCEL', 'RIVM', 'TOR', 'XVPCA'] | No series dropped. The drop list stays empty. A missing lag makes the forecast non-finite, and the harness returns the failure value. |
| Windows and origins | pass | 15 tasks recomputed; mismatches=[]; D1_sel below 10=[]; disruption scored hits=[] | Origin counts are the recomputed ones. FluNet stays kept. |
| Determinism | pass | max |Δs|=0 on every kept task, tolerance 0.01 | The 0.01 rule stays. |
| Seed noise | open | SD_seed=0.001888 on ['ARXIV', 'ZENODO'] with S=3 | Not compared with MDE. S is not raised. The pilot sets that. |
| Tiny end-to-end | fail | framework.run calls=0; arms=1; candidate_executed=None; stop=missing_library:scipy | A stored framework has to execute. The scripted L1 does not count. The missing libraries were not installed. |
| Sandbox | pass | protected checks failed=[]; raw cache readable=True | Snapshot, network, and the granted work directory hold. data/raw was not relocked. |
| LLM endpoint | pass | model=deepseek-v4-flash-0731; latency_s=1.259; status=200 | Parallelism stays 35. The ramp was not rerun. |
| Over budget | fail | tokens stop=tokens; gpu stop=gpu, gpu-seconds=0.06654, burn finished=True; cpu child_widened=True; parent affinity=2; allotted=[0, 3] | Caps stay separate. The 2-core allotment is not weakened. cpu.stat is not treated as the allotment. |
| Reproducibility | pass | failures=1 ['unseeded_stochastic'] | The 5% rule is unchanged. Exact GPU equality is recorded and is not a pass rule. |
| Broken model | pass | s = -log 2 | The failure value stays -log 2. |
| Reports | fail | not written; the tiny run stopped before a report | A no-feedback report keeps no numeric score. The prose word is not enough to fail. |
| Registry retrieval | fail | lookups=0 | Identity is still written at save time. The hash has to match. No model was saved after the stop. |
| Outer iterations | fail | L0 writes completed=[1]; fewer than 5=None; L1 checkpoints saved=0; token cap=45000 | The cap was not raised to draw a longer curve. I stays 10 for the plan and was not run. |
| Costs | fail | not measured; no saved L1 model | These would replace Tok_L1 = 50k and e = 3 GPU-minutes. They do not, because the short run stopped. Tim decides whether B.6 is rewritten before the hash. |

Origins whose seasonal lag is missing. These are counts of origins, not series values. On each of these the harness returns the failure value instead of 0.

| Task | D1_eval | D1_sel | D1_score |
| --- | --- | --- | --- |
| FLUNET | 18 | 17 | 0 |
| GIOS | 3 | 3 | 1 |
| IRCEL | 20 | 12 | 9 |
| RIVM | 6 | 0 | 2 |
| TOR | 0 | 4 | 2 |
| XVPCA | 1 | 2 | 0 |

## Recomputed B.6

S = 3 and I = 10 stay fixed. n = 4, three arms, three folds, five training tasks and five election tasks. Search GPU cap is 8 days × 24 h × 4 GPUs × 0.70. Test cap is 2 days at the same use. Wall-clock uses 35-wide parallelism. API price is $0.15 per million tokens, blended. The methodology table was not edited.

The table at R = 8, R = 5, and R = 3 is not filled. e and Tok_L1 were not measured, so a fit against 19 Dec cannot be computed. The largest R is not established. S was not lowered below 3 and I was not lowered below 10.

## Counts

Scored origins, recomputed from the raw files and checked against the hashed snapshot. No series values.

| Task | D1_eval | D1_sel | D1_score | D0 |
| --- | --- | --- | --- | --- |
| ENERGINET | 37 | 27 | 27 | 12 |
| IRCEL | 37 | 27 | 27 | 12 |
| RIVM | 37 | 27 | 27 | 12 |
| GIOS | 37 | 27 | 27 | 12 |
| XVPCA | 37 | 27 | 27 | 12 |
| STACKEX | 35 | 26 | 26 | 12 |
| ARXIV | 35 | 26 | 26 | 12 |
| ZENODO | 35 | 26 | 26 | 12 |
| TOR | 35 | 26 | 26 | 12 |
| LYFT | 35 | 26 | 26 | 12 |
| MUENCHEN_RAD | 35 | 26 | 26 | 12 |
| WATERINFO_VL | 35 | 26 | 26 | 12 |
| TREASURY | 22 | 16 | 17 | 12 |
| BFE | 26 | 19 | 19 | 12 |
| FLUNET | 30 | 21 | 29 | 12 |

## Notes

- Manifest SHA-256 315573808b08713be8f8bf92593f9a76f4ddf8d617ec05b949a5e854bd736594. Drop list tasks: [].
- GPU index 7. Occupied at selection: [0, 1, 2, 5].
- Sandbox work directory is the existing grant `work/m1probe`. A new grant was not created.
- data/raw remains readable by uid 999. `apply_permissions.sh` does not modify `$ROOT/data`, and this run did not change ownership.
- Reproducibility bit-identical flags: [{"model": "seeded_torch_zero_noise", "within_5_percent": true, "bit_identical": true}, {"model": "seeded_torch_noise", "within_5_percent": true, "bit_identical": true}, {"model": "unseeded_stochastic", "within_5_percent": false, "bit_identical": false}].
- The L0 file's run function only calls api.run_l1. The imports of scipy, scikit-learn, and lightgbm run when the file is loaded. statsmodels was not imported. LightGBM stays uninstalled.
- A separate one-line framework, whose file does not import those libraries, did execute as uid 999 and the gateway returned deepseek-v4-flash-0731. That path check is not the tiny run and is not a cost.
- The GPU cap set the stop flag and refused the later save. The burn still printed completion. Killing the uid 999 process raised EPERM. The row stays a fail.
- The CPU grid was started on 2 cores. A child called sched_setaffinity and reached every CPU. The row stays a fail.
- I = 10 was not run. The outer-iteration cap was not raised.
- Three resources on a J_sel tie stay separate. Equal costs elect the earlier framework.

