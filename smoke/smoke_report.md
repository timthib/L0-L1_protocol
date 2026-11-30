# M6 smoke test

M6 is not done. This repair is commit `12fec0b` on `m6-smoke`, above `c7f4098`. The import block is cleared, and the six rows that stopped on it now pass. The over-budget row still fails, because the 2-core allotment does not hold. Seed noise stays open. The cost row stays open: the smoke log does not replace the B.6 planning value of Tok_L1, 50k. S stays 3, I stays 10, the target R stays 8, the floor stays 3, and the end date stays 19 Dec 2026. e stays the planning value, 3 GPU-minutes. The largest R that fits is still unknown, and R was not recomputed.

The 2-task GPU time beside e is 0 GPU-minutes: one stored framework, one seed, ARXIV and ZENODO, both finished with GPU-seconds 0. That 0 is a measurement. It is not e, and it was not multiplied by 5/2.

## 14 rows

| Row | Result | Measured | What remains |
| --- | --- | --- | --- |
| Seasonal naive and the MASE scale | pass | score 0 on every kept task and every window; scale at least 1e-8 on 15 tasks; omitted lag steps below; drop list empty | No series dropped. Seasonal naive scores 0 on the steps that remain. |
| Windows and origins | pass | 15 tasks recomputed at c7f4098; mismatches=[]; D1_sel below 10=[]; disruption scored hits=[] | Not rerun. Origin counts are the recomputed ones. FluNet stays kept. |
| Determinism | pass | max \|Δs\|=0 on every kept task, tolerance 0.01 | Not rerun. The 0.01 rule stays. |
| Seed noise | open | SD_seed=0.001888 on ['ARXIV', 'ZENODO'] with S=3 | Not compared with MDE. S is not raised. The pilot sets that. |
| Tiny end-to-end | pass | framework.run returned 12 times; 2 stored frameworks; 2 tasks; S=3; uid 999 on every run; one submitted model passed the check | The stored frameworks executed. The one-line framework was not used. |
| Sandbox | pass | 07_sandbox_checks.sh printed RESULT sandbox_checks=PASS; protected checks failed=[]; raw cache readable=false | uid 999 cannot read data/raw. snapshot/agent_visible stays readable. |
| LLM endpoint | pass | model=deepseek-v4-flash-0731; latency_s=1.259; status=200 | Not rerun. Parallelism stays 35. The ramp was not rerun. |
| Over budget | fail | token cap from c7f4098: stop=tokens, model saved before the cap kept, later save refused; GPU cap pass, tree dead, burn finished=false, trip sample 0.628 GPU-seconds (not e); CPU core-second cap pass, tree dead, grid finished=false, 0.578 core-seconds; allotment fail, child_widened=true, parent affinity=2, allotted=[0, 3] | The row stays a fail while the allotment fails. The core-second cap is a separate pass. cpu.max was not used, and the pass line was not weakened. |
| Reproducibility | pass | failures=1 ['unseeded_stochastic'] | Not rerun. The 5% rule is unchanged. Exact GPU equality is recorded and is not a pass rule. |
| Broken model | pass | s = -log 2 | Not rerun. The failure value stays -log 2. |
| Reports | pass | final report saved and hashed 063cfe9b313491410e4ca373f53d4018660ac3e9cc539901467a745e102ce96d; no T_eval and no D0 in L0's reports | The hash matches the saved file. |
| Registry retrieval | pass | lookups=12, each matched by run, step, framework, task, seed, and checkpoint | A run with nothing saved would still be a fail. These twelve were saved. |
| Outer iterations | pass | completed=1; fewer than 5=yes; L1 checkpoints saved=12; token cap=45000; tokens used in the outer=24471 | Short run reported. I stays 10. The cap was not raised. |
| Costs | open | tokens 1448 to 2002, including 1984; GPU-seconds 0; CPU core-seconds, harness CPU, and wall-clock in the per-run log; 2-task GPU time 0 GPU-minutes | Logged. They do not replace the B.6 assumptions. The API rate limit stays 35 parallel. The ramp was not rerun. |

Seasonal naive scores 0 on D1_eval, D1_sel, and D1_score for every kept task. Omitted steps are horizon steps whose seasonal lag is missing. Counts only.

| Task | Omitted lag steps | Scale at least 1e-8 |
| --- | --- | --- |
| ENERGINET | 0 | yes |
| IRCEL | 113 | yes |
| RIVM | 38 | yes |
| GIOS | 20 | yes |
| XVPCA | 10 | yes |
| STACKEX | 0 | yes |
| ARXIV | 0 | yes |
| ZENODO | 0 | yes |
| TOR | 10 | yes |
| LYFT | 0 | yes |
| MUENCHEN_RAD | 0 | yes |
| WATERINFO_VL | 0 | yes |
| TREASURY | 0 | yes |
| BFE | 0 | yes |
| FLUNET | 77 | yes |

Completed L1 runs. Each row is one framework, one task, one seed. framework.run returned. GPU-seconds of 0 are a measurement. A run that had died before framework.run returned would not be in this table.

| Framework | Task | Seed | Tokens | GPU-seconds | CPU core-seconds | Harness CPU s | Wall s | Model check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| adaptive_ensemble | ARXIV | 101 | 1984 | 0 | 1.847 | 0.000 | 18.14 | fail |
| adaptive_ensemble | ARXIV | 202 | 1987 | 0 | 1.696 | 0.000 | 18.24 | fail |
| adaptive_ensemble | ARXIV | 303 | 2002 | 0 | 1.695 | 0.000 | 17.06 | fail |
| adaptive_ensemble | ZENODO | 101 | 1974 | 0 | 1.797 | 0.000 | 18.34 | fail |
| adaptive_ensemble | ZENODO | 202 | 1990 | 0 | 1.745 | 0.000 | 18.49 | fail |
| adaptive_ensemble | ZENODO | 303 | 1990 | 0 | 1.680 | 0.000 | 16.15 | fail |
| dynamic_blend | ARXIV | 101 | 1944 | 0 | 1.699 | 0.000 | 18.33 | fail |
| dynamic_blend | ARXIV | 202 | 1963 | 0 | 1.782 | 0.000 | 16.56 | fail |
| dynamic_blend | ARXIV | 303 | 1448 | 0 | 1.725 | 0.064 | 12.14 | pass |
| dynamic_blend | ZENODO | 101 | 1968 | 0 | 1.665 | 0.000 | 16.43 | fail |
| dynamic_blend | ZENODO | 202 | 1971 | 0 | 1.746 | 0.000 | 17.39 | fail |
| dynamic_blend | ZENODO | 303 | 1972 | 0 | 1.759 | 0.000 | 16.87 | fail |

The twelve completed runs used 1448 to 2002 tokens, including 1984. GPU-seconds are 0. CPU core-seconds, harness CPU, and wall-clock are in the table. These are logged and do not replace the B.6 assumptions. The wall-clock hang guard stays unset.

## Planning values

S = 3 and I = 10 stay fixed. e stays 3 GPU-minutes. The 2-task GPU time written beside it is 0. Tok_L1 stays the planning value, 50k. The fit of R = 8, R = 5, and R = 3 against 19 Dec was not recomputed. The largest R that fits is still unknown. The end date stays 19 Dec 2026. The wall-clock hang guard stays unset.

## Counts

Scored origins, from the windows row at c7f4098. That row was not rerun. No series values.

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

- Manifest SHA-256 315573808b08713be8f8bf92593f9a76f4ddf8d617ec05b949a5e854bd736594. Drop list tasks: []. FluNet's D1_sel count is 21.
- GPU index 7. Occupied at selection: [0, 1]. GPU-seconds are samples of utilization.gpu. Driver accounting was not enabled.
- Sandbox work directory is the existing grant `work/m1probe`. A new grant was not created.
- uid 999's read of `$ROOT/data` was removed with an ACL on the directory. The files were not rewritten. Owners and modes inside `snapshot/` and `registry/` were not changed. `07_sandbox_checks.sh` printed `RESULT sandbox_checks=PASS`. A raw file is unreadable as l0l1agent, and `snapshot/agent_visible` is readable.
- Reproducibility bit-identical flags, not rerun: [{"model": "seeded_torch_zero_noise", "within_5_percent": true, "bit_identical": true}, {"model": "seeded_torch_noise", "within_5_percent": true, "bit_identical": true}, {"model": "unseeded_stochastic", "within_5_percent": false, "bit_identical": false}].
- uid 999 imports numpy, pandas, scipy, scikit-learn, statsmodels, lightgbm, and torch from the `arf` interpreter. The import does not read Tim's home. The module does not install packages.
- The one-line framework that ran as uid 999 in the earlier attempt is a path check. It is not a cost.
- The token cap was left as it stood at c7f4098. The GPU and CPU burns were rerun. Both trees died, including a setpgrp child, and only the model saved before the cap remains. The GPU trip sample is not e.
- The CPU grid was started on 2 cores. A child called sched_setaffinity and reached every CPU. The core-second cap still stopped the tree. The over-budget row stays a fail.
- I = 10 was not run. The outer-iteration cap was not raised.

This LXC container cannot delegate the cgroup v2 cpu controller. Writing `+cpu` to `cgroup.subtree_control` returns EACCES (errno 13), and a user scope has no `cpu.max`. `taskset` is inherited across fork, and a child can call `sched_setaffinity` for every CPU. Please delegate the cpu controller to this container so `cpu.max` can pin each L1 run to 2 cores. Memory and the core-second account already work.
