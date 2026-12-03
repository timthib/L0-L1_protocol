# M6 smoke test

M6 is closed on branch `cursor/m6-close-b47b` at `2971f07`. Seed noise stays open. S stays 3, I stays 10, the target R stays 8, the floor stays 3, and the end date stays 19 Dec 2026. The plan was not re-hashed.

Caps for one L1 run: 62000 tokens, 72 GPU-seconds, 1306 CPU core-seconds, wall-clock hang guard 380.218 s. B_run at n = n_E = 4 is 41020000 tokens, 47520 GPU-seconds, and 861960 CPU core-seconds. Tok_L1 is 30904. e is 0 GPU-minutes. GIOS does not score. The largest R that fits is 6, on 128 cores and 8 GPUs.

The 3 Dec inner loop, `adaptive_ensemble`, ARXIV, seed 101, T_1 = 6, uid 999, returned 12 LLM calls and 30 tool calls. Tokens 30904. GPU-seconds 0. CPU core-seconds 28.539. Wall-clock 193.80 s. No model was saved. The 1 Dec loop (19480 tokens, wall 67.81 s) was cut off at 700 completion tokens. This rerun is Tok_L1.

The instrumented 5-task score the same day used 0 GPU-seconds over 2706 samples, max utilization 0. CPU core-seconds 3222.03. Parent CPU 3.06 s. Wall-clock 2009.10 s. ARXIV, ENERGINET, TREASURY, and ZENODO scored. GIOS raised ValueError. The stored framework's Ridge fit rejects NaN. The harness passes missing values through, so the failure stays in the framework.

| Task | Scored | Wall s | CPU core-seconds | GPU-seconds | Error |
| --- | --- | --- | --- | --- | --- |
| ARXIV | yes | 131.669 | 230.710 | 0 | |
| ENERGINET | yes | 1730.496 | 2744.087 | 0 | |
| GIOS | no | 3.176 | 3.174 | 0 | ValueError |
| TREASURY | yes | 14.688 | 22.398 | 0 | |
| ZENODO | yes | 126.739 | 221.660 | 0 | |

The median per-task wall is 126.739 s. The hang guard is 3 × 126.739 = 380.218 s. The mean per-task wall is 401.354 s.

Failure counts. The tiny run's 12 checks: 1 pass (`dynamic_blend`, ARXIV, seed 303, 162 completion tokens) and 11 failures. Both completions of each failure were exactly 700 tokens, the harness cap on that run, and the check stored only fail. Those 11 are not a reproducibility re-run and not a leakage check. The 3 Dec inner loop names the class. Six iterations, all fail, no model saved: import 1 (ImportError), a raise in fit or predict 5 (TypeError 4, ValueError 1), invalid output 0, reproducibility re-run 0, leakage 0.

The container, read on the closeout: `nvidia-smi -L` lists 8 RTX 3090. GPU 5 was occupied; the other seven were free. `nproc` is 128. `cpu.max` is `max 100000`. `cpuset.cpus.effective` grants 128 cores. Search L1 runs are 5940 × R over 9–16 Dec (192 hours). Test-phase L1 runs are 7000 × R / 8 over 17–18 Dec (48 hours). CPU over 9–18 Dec is 110592000 core-seconds. One L1 run's LLM wall is 193.803 s plus the mean per-task scoring wall 401.354 s. At 35 in parallel, R = 6 uses 168.3 search hours and 24.8 test hours. R = 7 uses 196.4 search hours and misses the search window. CPU at R = 8 is 36.7 million core-seconds. GPU-hours at e = 0 are 0 on 8 GPUs. The tightest limit is the LLM wall. The largest R that fits is 6.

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
| Over budget | pass | token cap from c7f4098: stop=tokens, model saved before the cap kept, later save refused; GPU cap pass, tree dead, burn finished=false, trip sample 0.628 GPU-seconds (not e); CPU core-second cap pass, tree dead, grid finished=false, 0.578 core-seconds; allotment pass, measured_cores=1.989 over 3.12 s with 8 processes after sched_setaffinity, cpu.max=200000 100000, child_widened=true, parent affinity=2 | The mask can still name more than 2 CPUs. The scope consumed 1.989 cores. Token and GPU were not rerun. |
| Reproducibility | pass | failures=1 ['unseeded_stochastic'] | Not rerun. The 5% rule is unchanged. Exact GPU equality is recorded and is not a pass rule. |
| Broken model | pass | s = -log 2 | Not rerun. The failure value stays -log 2. |
| Reports | pass | final report saved and hashed 063cfe9b313491410e4ca373f53d4018660ac3e9cc539901467a745e102ce96d; no T_eval and no D0 in L0's reports | The hash matches the saved file. |
| Registry retrieval | pass | lookups=12, each matched by run, step, framework, task, seed, and checkpoint | A run with nothing saved would still be a fail. These twelve were saved. |
| Outer iterations | pass | completed=1; fewer than 5=yes; L1 checkpoints saved=12; token cap=45000; tokens used in the outer=24471 | Short run reported. I stays 10. The cap was not raised. |
| Costs | pass | Tok_L1=30904; e=0 GPU-minutes; hang guard 380.218 s; largest R that fits is 6 | The 1 Dec inner loop is not Tok_L1. The 3 Dec rerun is. e was not rescaled. The API rate limit stays 35. |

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

The twelve completed runs used 1448 to 2002 tokens, including 1984. GPU-seconds are 0. CPU core-seconds, harness CPU, and wall-clock are in the table. These twelve are not Tok_L1. The hang guard is 380.218 s, from the 3 Dec per-task walls.

## Inner loop

One framework, one task, one seed, run on 1 Dec 2026 until `framework.run` returned. Framework `adaptive_ensemble`, task ARXIV, seed 101, T_1 = 6. uid 999. GPU index 6. Twelve LLM calls, 30 tool calls, six iterations, every check fail, no model saved. Tokens 19480. GPU-seconds 0. CPU core-seconds 7.121. Harness CPU 0.00002 s, because there was no saved model to refit. Wall-clock 67.81 s. This run is not Tok_L1. The harness cut completions at 700 tokens. The 3 Dec rerun replaced it.

## Planning values

S = 3 and I = 10 stay fixed. e is 0 GPU-minutes. Tok_L1 is 30904. The hang guard is 380.218 s. The container has 8 GPUs and 128 cores. The largest R that fits is 6. R = 7 misses the 9–16 Dec search window on LLM wall-clock. The end date stays 19 Dec 2026. The plan was not re-hashed.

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
- The CPU grid starts on 2 cores and a child can still widen the affinity mask. Under CPUQuota=200% the same 8-process burn used 1.989 cores. The core-second cap still stopped its own tree. The over-budget row passes.
- I = 10 was not run. The outer-iteration cap was not raised.

The cpu controller is delegated inside this container. `user.slice` has `cpu` in `cgroup.subtree_control`, and each L1 scope is started with `CPUQuota=200%`, which is `cpu.max` of `200000 100000`. A child can still widen its affinity mask. Eight processes that did so used 1.989 cores. No host request is outstanding.
