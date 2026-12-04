<!-- DRAFT: not for hashing. Rendered 2026-12-04T15:40Z. Unfilled: ENV_LOCK_PATH, ENV_LOCK_SHA256, L_SEARCH, N_RUNS, R, RUN_GATE, SD_RUN_OVER_SQRT_R, S_CONFIRMED_AT, S_CONFIRMED_BY -->

# Test plan (M8), version 1

This file is rendered from `m8/test_plan.template.md` by `python -m m8.render`, then hashed by
`python -m m8.hash_plan`. After the hash, nothing in it changes. A change is a new version and a
line in `experiment_design/deviations_log_910b.md`. `methodology.md` is the reference. Where this
file is shorter, the methodology wins. Where they disagree, this file is wrong and must be
re-rendered before the hash.

Every double-brace slot must be filled before hashing. `m8.hash_plan` refuses a file that still holds
one. Lines that start with `> OPEN` are open questions that block the hash. They are listed in
`m8/OPEN_QUESTIONS.md`, and the renderer refuses to write the plan while one is still here.

## 0. Sign-off

| Item | Value |
| --- | --- |
| S confirmed by Tim | {{S_CONFIRMED_BY}} at {{S_CONFIRMED_AT}} |
| Methodology commit | `566796db890e57a0325b061e36fad1bc81a7b3ea` (tag `methodology-v1`: missing) |
| Search start (planned) | 2026-12-05T12:00:00+08:00 |
| Study end | 19 Dec 2026 (unchanged) |

## 1. Arms, runs, seeds, iterations

| Quantity | Value | Source |
| --- | --- | --- |
| Arms | L0 with feedback; no-feedback; independent sampling. ADAS is out. | B.1 |
| Folds | 3 (table in section 2) | B.2 |
| R, runs per arm per fold | **{{R}}** | M7 gates + wall fit, section 6 |
| S, seeds per evaluation | **3**, seeds 101, 202, 303 | M7 seed gate, section 6 |
| I, provisioned outer iterations | 10 | B.6 |
| n, frameworks per iteration | chosen by L0, 2 to 6 (planning value 4) | agents' interface |
| T_1, L1 inner iterations | chosen by L0, 6 to 20 | agents' interface |
| n_E, hand-over size | 4 | B.6 |
| Search runs N = 3 · 3 · R | {{N_RUNS}} | B.6 |
| Search L1 runs L = 1980 · S · R | {{L_SEARCH}} | B.6 |

Runs are paired by shared seeds: in run r of a fold, the three arms use the same seed list.
Independent sampling spends what the paired L0 run spent, on each of the three resources.

> OPEN Q-M8-SEEDS: do all R runs reuse the same seed list (101, 202, 303), as the pilot did, or does run r get its own seeds? The pilot and `pilot/stats.py` assume one shared list.

## 2. Folds, groups, tasks

Clusters and groups: `clusters_assigment/cluster_assignment.json`, SHA-256 `ab2ac6b46270027ca00dceb9b0f21f595114ac8294b950e1f8627629722b6654`
(methodology B.2a records `ab2ac6b46270027ca00dceb9b0f21f595114ac8294b950e1f8627629722b6654`).

- A = ARXIV, ENERGINET, GIOS, TREASURY, ZENODO
- B = BFE, MUENCHEN_RAD, STACKEX, WATERINFO_VL, XVPCA
- C = FLUNET, IRCEL, LYFT, RIVM, TOR

| Fold | T_train | T_eval | T_test |
| --- | --- | --- | --- |
| 1 | A | B | C |
| 2 | B | C | A |
| 3 | C | A | B |

Each fold is a separate copy of the experiment. No framework, log or memory passes between folds.
One series per cluster, so |g| = 1.

Drop list: empty. All 15 tasks kept (M2, `54b297d`). Declared disruption periods: FLUNET
2020-W10 to 2021-W26, not scored, kept as history.

## 3. Windows, origins, season lengths

D1 = D1_train / D1_eval / D1_sel / D1_score at 50 / 20 / 15 / 15 %, gap H between windows. D0 is
2025-07-01 to 2026-06-30, 12 origins, every task. Windows and origin counts:
`data/spec/windows.json`, SHA-256 `58d8e3b7fab97de7a0eebdfb6f740a8de7309ba799aaaf0a337a312538d3f14a`.

| Frequency | H | Stride | m (MASE) |
| --- | --- | --- | --- |
| Hourly (ENERGINET, IRCEL, RIVM, GIOS, XVPCA) | 24 | 120 h, origins at 00:00 | 24 |
| Daily (STACKEX, ARXIV, TOR, ZENODO, LYFT, MUENCHEN_RAD, WATERINFO_VL) | 7 | 7 days | 7 |
| Business-daily (TREASURY) | 5 | 5 business days | 5 |
| Weekly (BFE, FLUNET) | 4 | 4 weeks | 52, or 1 if history < 3 · 52 |

MASE scale: in-sample MAE of seasonal naive on D1_train. Below 1e-8: m = 1. Still below: drop.

Data snapshot manifest SHA-256: `315573808b08713be8f8bf92593f9a76f4ddf8d617ec05b949a5e854bd736594` (M2 records
`315573808b08713be8f8bf92593f9a76f4ddf8d617ec05b949a5e854bd736594`).

## 4. Budget and limits

| Per L1 run | Cap |
| --- | --- |
| LLM tokens | 62000 |
| GPU-seconds | 72 |
| CPU core-seconds | 1306 |
| Wall-clock hang guard (not a cost) | 380.218 s |
| CPU allotment, memory | 2 cores, 4 GB |
| Tool calls per L1 iteration | 30 |
| Model fit | 10 min |

B_run, all arms: 41020000 tokens, 47520 GPU-seconds, 861960 CPU core-seconds (660 L1 runs at
n = n_E = 4 plus 100000 L0 tokens). L0's cost cap guarantees at least 5 outer iterations.

> OPEN Q-M8-BRUN-S: B_run was sized at S = 3 (660 L1 runs = 10·4·3·5 + 4·3·5). At S = 3 one run needs 220 · S L1 runs = 660. Does B_run scale with S (41020000 tokens), or stay fixed? Methodology 4 Dec says L1 load "multiplies by S/3", which suggests it scales.

## 5. LLM, environment, references

- Pinned model: `deepseek-v4-flash-0731`, Alibaba Model Studio, **Singapore** endpoint
  `https://dashscope-intl.aliyuncs.com/compatible-mode/v1` only, via the loopback gateway.
- Training cutoff, official wording: "some data collected approximately no later than May 2025".
  Source: https://cdn.deepseek.com/policies/DeepSeek_Template_for_the_Public_Summary_of_Training_Content_for_GeneralPurpose_AI_model.pdf
  Cutoff strictly before D0 start (2025-07-01): yes.
- Temperature 0.7 for L0 and L1, every arm. Each call carries a seed, best effort.
- Shared starting context: `agents/context.py`, SHA-256 `8cc1dd24b53ef7edad53edf3e8a082463afdad1db8e0494c21bd634750f7860f`.
- Environment lock file: `{{ENV_LOCK_PATH}}`, SHA-256 `{{ENV_LOCK_SHA256}}`.

> OPEN Q-M8-ENVLOCK: methodology requires a hashed conda lock file for the pinned environment (`arf` on nics). None is in the repository. Who exports it (`conda list --explicit --md5` as the harness user) and where is it stored?

## 6. Sizing from M7 (pilot, Fold 1 T_train, discarded afterwards)

| Quantity | Value |
| --- | --- |
| S measured | 3 (seeds 101, 202, 303) |
| σ_Δ | 0.2210 |
| MDE = 0.65 · σ_Δ | 0.1440 |
| MDE / 2 | 0.0720 |
| SD_seed | 0.3200 → seed gate **FAIL** |
| SD_run | 0.2000 |
| SD_run / √R at R = {{R}} | {{SD_RUN_OVER_SQRT_R}} → run gate **{{RUN_GATE}}** |
| Smallest R that passes the run gate | 8 |
| Largest R that fits the wall at S = 3 | 8 (start 2026-12-05T12:00:00+08:00, per-L1 wall 595.157 s, 35 parallel) |
| Signal reading | null_rq1_expected_b7_2_leads (between-framework / across-seed J_sel spread ratio 0.740) |

R rule: target R = 8. If 8 does not fit the wall, the largest R that fits, floor 3, and never below
the smallest R that passes the run gate. Neither gate is waived. R is not lowered to pay for S.

The run gate is evaluated **at the hashed R**, not at the pilot's planned R = 8.

If the signal reading is `null_rq1_expected_b7_2_leads`, the plan is hashed as written, a null
RQ1 is expected, and B.7 (2) leads the paper. This line is fixed before D0.

## 7. Scoring and checks

- s(m; w) = −log(MASE(m; w) / MASE(seasonal naive; w)).
- Failure value −log 2. Sensitivities in the appendix: −log 1.5 and −log 4.
- Selection best so far on D1_sel at each checkpoint; scoring on D1_score (protocol), D0 (test
  phase). Checkpoints: first, last and 3 evenly spaced L1 iterations, t_j = 1 + round(j(K−1)/4),
  halves up; every iteration when K < 5.
- J_sel: mean over tasks of the median over seeds of the mean over checkpoints.
- Ties within 1e-6: lower evaluation cost, then earlier framework (iteration, position).
- Harness checks before D1_score: validity, 5% reproducibility on D1_sel, leakage.
- Harness code: `harness/` tree SHA-256 `90e3b7f2591e5f39cfd45334c09588c1218913e5bf16eb29549dd60a073f35d1`.

> OPEN Q-M8-SCORING: the pilot scored every checkpoint with the L1 run's final passing model (`pilot/runner.py::score_l1_checkpoints`), not best so far per checkpoint. M7's σ_Δ, SD_seed and SD_run were measured under that shortcut. The search must use the protocol rule. Does Tim accept pilot sizing under the shortcut, or want a rescore of the archive?

## 8. References

- Gradient boosting: LightGBM, direct per step, L1 loss, seed 0. Lags 1, 2, 3, m, 2m (+168
  hourly). Calendar and Fourier terms as in B.1. Grid: num_leaves {15, 31}, learning_rate
  {0.05, 0.1}, n_estimators {200, 500}; min_child_samples 20, subsample 0.8, colsample 0.8.
  Pick on D1_eval; ties to fewer trees, lower rate, fewer leaves. Log-gap ratio only where
  e(GBM) ≤ 0.95 e(base). `harness/gbm.py` SHA-256 `48c46767eddf359737c9247b410b3d5cbbd7f052ed77d5fd407b8966cd78916e`.
- HW-1: `harness/hw1.py` SHA-256 `35839c6a52a3632060670dbaf9c409c7e9cc1d46e3b2684012e679d054c7c8cf` (M3 records
  `35839c6a52a3632060670dbaf9c409c7e9cc1d46e3b2684012e679d054c7c8cf`). Test phase only, S seeds.

## 9. Metrics and statistics (RQ1 primary)

- Primary metric J_0: J_sel with D0 as the scoring window. Task value, cluster mean, unweighted
  mean over the 15 clusters.
- Secondary metric P: last checkpoint only, same aggregation. Beside J_0 in the main table. Not a
  test.
- **One primary comparison: L0 against independent sampling on J_0, one-sided, L0 higher.**
  d(r, g) per run and cluster, D(g) = mean over runs.
- Sign-flip over 2^15 = 32768 flips, one-sided; a zero D(g) stays in and contributes 0.
- Cluster bootstrap, 10000 draws, seed 20261130, 95% interval.
- Pre-registered check: two-level bootstrap (runs within fold, then clusters). If the sign-flip
  passes and this interval includes 0, both are reported and RQ1 is not called settled.
- Fold check: a pooled result whose folds disagree in sign is not a result.
- Holm family: l0_vs_no_feedback (secondary, same one-sided direction). The primary test is not in it.
- B.7 (1): δ = log 1.05 ≈ 0.0488; read the one-sided 95% upper bound against δ.
- B.7 (2): overstatement from tasks, of the arm gap, and from the period (Δ_time), with cluster
  bootstrap intervals.
- RQ4: J_0 of L1*(r, T(c)) at the 5 outer-iteration points, L0 and no-feedback. A plot, not tests.
- RQ2, RQ3: diagnostics as in B.5. Not claims.
- Diversity: framework token-Jaccard distance; model families from the fixed 9-family list.

> OPEN Q-M8-FAMILIES: the 9-family list for the diversity measure is "to confirm before M8" (milestones). `analysis/diagnostics.py` FAMILIES is what gets hashed. Confirm it.

Analysis code: `analysis/` tree SHA-256 `5c0b0ad3ef6896d5842cf1b21c2c24d02c205605c086d0f0044ae7f00ec2e742`. The hashed code is the analysis.

## 10. Test phase (after the freeze, once)

Elected L1*(r) and L1*(r, T(c)) of every arm, fold and run, fresh on their T_test tasks with S
seeds and full budget; GBM and HW-1 on the same tasks; RQ3 re-runs on T_train and T_eval. D0 in
one batch. Only Tim sees D0. No design change follows.
