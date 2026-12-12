<!-- DRAFT: not for hashing. Rendered 2026-12-12T12:51Z. Unfilled: ENV_LOCK_PATH, ENV_LOCK_SHA256, S_CONFIRMED_AT, S_CONFIRMED_BY, TIMING_SOURCE -->

# Test plan (M8), version 1

**What this file is.** The list of every choice that can touch the final test, written down before the
search starts and then hashed. After the hash nobody can change a metric, a test, an arm, R or S
because of what the results look like. A reviewer checks the hash against this text. `methodology.md`
explains every rule. This file only fixes the values. If they disagree, this file is wrong and is
re-rendered before the hash.

**How it is produced.** `python -m m8.render` fills the double-brace slots from the final M7 pilot summary and
from Tim's confirmation of S. `python -m m8.hash_plan lock` hashes it. A line that starts with
`> OPEN` is a decision still to make. The renderer refuses to produce the final plan while one is left.

## 0. Sign-off

| Item | Value |
| --- | --- |
| Final S confirmed by Tim | {{S_CONFIRMED_BY}}, {{S_CONFIRMED_AT}} |
| Methodology | `methodology.md` at commit `8ebfe4b98c98b0d1a5f1e927d593262da54a4c97`, SHA-256 `8058001cda17b32b2dd6e5cba74c3189034c29051737387ebf8181e45fd82621` |
| Planned search start | 2026-12-13T12:00:00+08:00 |
| Study end | 25 Dec 2026 (moved from 19 Dec on 10 Dec 2026, methodology B.6) |
| Deviations declared before this hash | D-1 (seed gate is SD_seed / √S) and D-2 (search at S = 3 with the seed gate failed), methodology "Deviations recorded before the hash" |

## 1. Arms, runs and seeds

The experiment compares ways of producing forecasting frameworks under the same budget. Each way is
an arm. Each arm is repeated R times in each of 3 folds, because one search run is noisy (B.6).

| Quantity | Value |
| --- | --- |
| Arms | **L0 with feedback** (the method); **no-feedback** (same agent, scores removed: the mechanism control); **independent sampling** (fresh frameworks from the same prompt until L0's spend is reached: the primary comparator). ADAS is not run. |
| Folds | 3 (section 2) |
| R, runs per arm per fold | **8** |
| S, seeds per evaluation | **3** |
| I, outer iterations provisioned | 10; L0 and no-feedback run all 10 (see Q-M8-N) |
| n, frameworks per iteration | 4 in every iteration, every arm (see Q-M8-N) |
| T_1, L1 inner iterations | chosen by L0, between 6 and 20 |
| n_E, frameworks handed over to election | 4 |
| Search runs, 3 arms × 3 folds × R | 72 |
| Search L1 runs, 1980 × S × R | 47520 |
| RQ4 runs on T_eval during the search, planning value (4 extra frameworks per L0 or no-feedback run, × S × 5 tasks) | 2880 |

> OPEN Q-M8-N (Tim): the methodology lets L0 choose n (2 to 6) and stop before I. The M9 runner, like the M7 pilot, uses n = 4 in every iteration and runs all I = 10 iterations: L0's prompt has no way to choose n, and B_run, the pilot's sizing and the run gate were all measured at n = 4. Recommendation: fix n = 4 and I = 10 for every arm and record this as a deviation before the hash. The alternative is a change to the starting context (`agents/context.py`, pinned here) and to the runner before 13 Dec, with nothing measured at variable n.

**Seeds.** Each run has its own seeds. The three arms of the same run share them, so the
comparison inside a run is paired. Seed number k of run r in fold f is

    seed = 1000 · fold + 100 · run + k,  k = 1 … S

For example, fold 2, run 3, seed 4 is 2304. The test phase re-runs a run's elected frameworks with
that run's seeds. HW-1, which has no runs, uses seeds 9001 … 9000 + S. GBM uses seed 0. The pilot's
seeds (101 … 606) are not reused. The LLM accepts a seed only on a best-effort basis, so a seed fixes
the order of calls, not identical text.

**Budget matching.** Every arm has the same caps. Independent sampling stops when it has spent what
its paired L0 run spent, on each of the three resources separately. L0 and no-feedback share the
iteration cap I.

## 2. Folds and clusters

Why: the claim is about data sources the search never saw, so a whole source (a cluster) sits in
one role per fold, and every cluster is a test cluster exactly once.

Assignment: `clusters_assigment/cluster_assignment.json`, SHA-256 `ab2ac6b46270027ca00dceb9b0f21f595114ac8294b950e1f8627629722b6654`.

- A = ARXIV, ENERGINET, GIOS, TREASURY, ZENODO
- B = BFE, MUENCHEN_RAD, STACKEX, WATERINFO_VL, XVPCA
- C = FLUNET, IRCEL, LYFT, RIVM, TOR

| Fold | Search (T_train) | Election (T_eval) | Test (T_test) |
| --- | --- | --- | --- |
| 1 | A | B | C |
| 2 | B | C | A |
| 3 | C | A | B |

Each fold is a separate experiment. No framework, log or memory passes between folds. Each cluster
holds one series. The drop list is empty: all 15 tasks are kept (M2). There is one declared
disruption period: FLUNET 2020-W10 to 2021-W26. It is history only and never scored.

## 3. Data windows and season lengths

Each series' D1 is cut in time order into D1_train / D1_eval / D1_sel / D1_score (50 / 20 / 15 / 15 %),
with a gap of one horizon H between windows. D1_train and D1_eval are for L1. D1_sel and D1_score
are for the harness only. D0 (1 Jul 2025 – 30 Jun 2026, 12 monthly origins) is for the test phase
only. Nobody sees a D0 number before then, and only Tim sees D0.

| Frequency | H | Origin stride | m, MASE season |
| --- | --- | --- | --- |
| Hourly: ENERGINET, IRCEL, RIVM, GIOS, XVPCA | 24 | 120 h, at 00:00 | 24 |
| Daily: STACKEX, ARXIV, TOR, ZENODO, LYFT, MUENCHEN_RAD, WATERINFO_VL | 7 | 7 days | 7 |
| Business-daily: TREASURY | 5 | 5 business days | 5 |
| Weekly: BFE, FLUNET | 4 | 4 weeks | 52, or 1 if history < 3 × 52 |

- Window code: `data/lib/`, SHA-256 `e591eeda27d8c1cbdb1fa0d99e29c6b45f81f89a3c0000c96ccfb0aa8c2239c6`.
- Window spec and origin counts: `data/spec/windows.json`, SHA-256 `58d8e3b7fab97de7a0eebdfb6f740a8de7309ba799aaaf0a337a312538d3f14a`.
- Data snapshot manifest: SHA-256 `315573808b08713be8f8bf92593f9a76f4ddf8d617ec05b949a5e854bd736594`.

## 4. Budget per L1 run and per search run

Why: every score is conditional on the budget, and the arms are compared at equal cost.

| Per L1 run (one framework, one task, one seed) | Cap |
| --- | --- |
| LLM tokens | 62000 |
| GPU-seconds | 72 |
| CPU core-seconds | 1306 |
| Hang guard, wall-clock (catches hangs; not a cost) | 380.218 s |
| CPU cores and memory | 2 cores, 4 GB |
| Tool calls per L1 iteration; time per model fit | 30; 10 min |

**B_run, the cap for one whole search run**, is the per-L1 caps times the L1 runs one search run
needs, plus 100000 L0 tokens. One run needs 220 × S L1 runs: 10 iterations × 4 frameworks × S × 5
tasks for the search, plus 4 handed-over frameworks × S × 5 tasks for the election. At S = 3
that is 660 L1 runs, so B_run = 41020000 tokens, 47520 GPU-seconds and
861960 CPU core-seconds. The M6 value (41020000 tokens) is the same formula at S = 3.
B_run scales with S because every framework is evaluated on S seeds.

## 5. The LLM, the environment, and what is pinned

- Model: `deepseek-v4-flash-0731`, on Alibaba Model Studio, through the Singapore endpoint
  `https://dashscope-intl.aliyuncs.com/compatible-mode/v1` only. L0 and L1, every arm. Temperature 0.7.
- Training cutoff, in DeepSeek's words: "some data collected approximately no later than May 2025"
  (https://cdn.deepseek.com/policies/DeepSeek_Template_for_the_Public_Summary_of_Training_Content_for_GeneralPurpose_AI_model.pdf).
  That is before D0 starts on 2025-07-01, as the seal requires.
- Shared starting context, the same text for all three arms: `agents/context.py`, SHA-256 `8cc1dd24b53ef7edad53edf3e8a082463afdad1db8e0494c21bd634750f7860f`.
- Python environment: lock file `{{ENV_LOCK_PATH}}`, SHA-256 `{{ENV_LOCK_SHA256}}`.

**Two hashes, two moments.**
1. *This plan's hash (M8)* pins what defines the test: this file, `methodology.md`, the analysis
   code, the harness (scoring, selection, checks, budget, HW-1, GBM), the starting context, the
   cluster assignment, the window code and spec, the data manifest and the environment lock.
2. *The launch lock (M9, written when the search starts)* pins the code that runs the search: the
   agents, the arm drivers, the experiment runner, the L1 entry point, the LLM gateway and the data
   loaders. The search stops if any of it changes. A fix during the search is a deviation, logged
   with its hash.

Not pinned: the status monitor (read-only) and the M8 tooling.

## 6. Sizing, from the M7 pilot

Why: the pilot measured how noisy the study is. The plan may start only when both noise gates pass
at the S and R written here, or when a failed gate is waived by a deviation declared in the
methodology before this hash. One is: D-2 runs the search at S = 3 and R = 8 with the seed gate
failed. It is a waiver, not a pass. R is not lowered to pay for S. No gate, S, R or temperature
changes after this hash.

The pilot ran on Fold 1 T_train only, was scored on T_train only, and is discarded.

| Quantity | Value |
| --- | --- |
| Seeds measured | 101, 202, 303 (S = 3) |
| σ_Δ, spread of the paired cluster differences | 0.2210 |
| MDE = 0.65 × σ_Δ, smallest effect 15 clusters can detect | 0.1440 |
| Gate threshold, MDE / 2 | 0.0720 |
| SD_seed, one framework across seeds | 0.3200 |
| SD_seed / √S, the seed gate as corrected by D-1 | 0.1848, so the seed gate **FAIL, waived as deviation D-2 (methodology), not a pass** |
| SD_run | 0.2000 |
| SD_run / √R at R = 8 | 0.0707, so the run gate **pass** |
| Smallest R that passes the run gate | 8 |
| Largest R that finishes by 25 Dec 2026 at S = 3 | 8 |
| Signal reading | null_rq1_expected_b7_2_leads (spread between frameworks / spread across seeds = 0.740) |

**How R is chosen.** The target is R = 8. If 8 cannot finish by 25 Dec 2026, R is the largest that can,
floor 3. R is never below the smallest R that passes the run gate. The run gate is checked at the R
written here, not at the pilot's planning value. If no R satisfies both, the plan is not hashed and
Tim decides. Under D-2, R is 8: the waiver covers the seed gate only, so the run gate and the
schedule must still pass at R = 8.

**What D-2 fixes now** (methodology): the paper states that the seed gate failed, with the numbers
above; the signal reading below stands; RQ1 is still tested and reported as declared, and no reading
of it may claim the design was powered for seed noise.

**How "finishes by 25 Dec 2026" is computed.** The search (including the RQ4 runs on T_eval) and the
test phase must both end by then. 35 L1 inner loops at once (the API limit measured in M1).
Scoring runs in its own CPU slots, outside those 35 (32 at once). Per-run times
come from the pilot: {{TIMING_SOURCE}}.

**Signal.** If the reading is `null_rq1_expected_b7_2_leads`, the plan proceeds as written. A null
RQ1 is expected, and the measured overstatement of a naive evaluation (B.7 (2)) leads the paper.
This is recorded here, before D0.

> OPEN Q-M8-SCORING (Tim): the pilot scored each L1 run's checkpoints with its final model, not with the best model so far on D1_sel at each checkpoint. The numbers above were measured that way. Recommendation: accept them for sizing and log this as a deviation. Rescoring would need new L1 runs, because the pilot did not keep each iteration's model. The search itself uses the protocol rule (section 7).

## 7. How a framework is scored

- Score of model m on window w: s = −log(MASE(m) / MASE(seasonal naive)). 0 = seasonal naive,
  positive = better.
- A failed model scores −log 2. The appendix repeats the analysis with −log 1.5 and −log 4.
- Checkpoints: the first, the last and 3 evenly spaced L1 iterations (every iteration if fewer than 5).
- At each checkpoint, the harness takes every model built so far, picks the best on D1_sel, and
  scores that model on D1_score (best so far). With no valid model yet, the checkpoint scores −log 2.
- J_sel of a framework: mean over tasks of (median over seeds of (mean over checkpoints)).
- Ties within 1e-6 go to the lower evaluation cost, then the earlier framework. The three resources
  are never folded into one cost (`agents/costs.py`), so in practice a tie goes to the earlier
  framework (iteration, then position).
- Before a model's D1_score counts, the harness checks: valid output; re-run error within 5% on D1_sel;
  no leakage.
- Hand-over: each run sends its 4 best frameworks by J_sel on T_train, over all iterations. The same
  rule applies to every arm. Election: the best of those 4 by J_sel on T_eval, after full L1 runs on
  T_eval with S seeds.
- Harness code: `harness/`, SHA-256 `90e3b7f2591e5f39cfd45334c09588c1218913e5bf16eb29549dd60a073f35d1`.

## 8. Reference points (descriptive, not tests)

- **Gradient boosting (GBM).** LightGBM, one model per horizon step, L1 loss, seed 0.
  - Lags 1, 2, 3, m, 2m, plus 168 for hourly series. The B.1 calendar and Fourier features.
  - An 8-point grid (num_leaves 15 / 31, learning_rate 0.05 / 0.1, n_estimators 200 / 500), chosen on
    D1_eval.
  - Reported beside J_0. The share of the gap closed, s(framework) / s(GBM), only where the tree beats
    seasonal naive by at least 5%.
  - `harness/gbm.py`, SHA-256 `48c46767eddf359737c9247b410b3d5cbbd7f052ed77d5fd407b8966cd78916e`.
- **HW-1, no-search reference.** A hand-written framework a careful practitioner would write. Test
  phase only. `harness/hw1.py`, SHA-256 `35839c6a52a3632060670dbaf9c409c7e9cc1d46e3b2684012e679d054c7c8cf`.

## 9. The test and the statistics

- **Primary metric J_0:** J_sel with D0 as the scoring window. One value per cluster; the unweighted
  mean over the 15 clusters.
- **Secondary metric P:** the last checkpoint only, same aggregation. Shown beside J_0, not a test.
- **The one primary comparison: L0 against independent sampling on J_0, one-sided, L0 higher.**
  - For each run r and test cluster g: d(r, g) = J_0(L0's elected framework) − J_0(independent's
    elected framework). Then D(g) = the mean over runs.
  - Test: sign-flip over all 2^15 = 32768 sign patterns, one-sided. A cluster with D(g) = 0 counts as 0.
  - Interval: cluster bootstrap, 10000 draws (seed 20261130), 95%.
- **Checks beside the primary test** (fixed now, read later):
  - A two-level bootstrap (runs within folds, then clusters). If the sign-flip passes but this interval
    contains 0, both are reported and RQ1 is not called settled.
  - If the three folds disagree in sign, the pooled result is not a result.
- **Secondary comparison:** L0 against no-feedback, same direction, Holm-adjusted as the family
  l0_vs_no_feedback. The primary test is not in that family.
- **Reported whatever RQ1 shows (B.7):**
  1. The one-sided 95% upper bound of D against δ = log 1.05 (a 5% MASE gain): either "L0 wins",
     "no gain of δ or more", or "unresolved".
  2. How much a naive evaluation (on tasks or periods the search could reach) overstates each arm and
     the gap between arms.
- **Mechanism (RQ4):** J_0 of the framework that would have been elected after iterations 1..t, at 5
  points, for L0 and no-feedback. A plot, not tests. The election at each point (top n_E of
  iterations 1..t by J_sel on T_train, then J_sel on T_eval) is made by the harness during the
  search, never shown to the agent; a framework shared between points is run on T_eval once.
- **Diagnostics (RQ2, RQ3):** election quality, optimism, overfit to training or election tasks. Not
  claims.
- **Diversity of what each arm tried** (descriptions, not tests; they never affect any choice):
  1. Framework distance: 1 − Jaccard similarity of the code tokens of `framework.py` plus prompts.
  2. Model families: each selected model is labelled after the run, from the estimator classes its
     code uses, into one of 9 fixed families: naive / seasonal naive, exponential smoothing, ARIMA,
     Theta, linear / ridge, tree boosting, neural network, ensemble, other.
     *The list does not restrict L1.* L1 builds whatever it wants. The list only names the bins
     used to count afterwards, so it is fixed now and cannot be tuned to make an arm look more
     diverse. Hand-written models fall into "other".
- Analysis code: `analysis/`, SHA-256 `5c0b0ad3ef6896d5842cf1b21c2c24d02c205605c086d0f0044ae7f00ec2e742`. Running this code is the analysis.

## 10. Test phase (once, after the search is frozen)

Every run's elected framework, and the frameworks needed for the RQ4 points, are run fresh on that
fold's test clusters with the run's S seeds and the full budget. GBM and HW-1 are run on the same
tasks. The RQ3 re-runs on T_train and T_eval follow. All D0 scores are computed in one batch. Only
Tim sees them, and no design change follows.
