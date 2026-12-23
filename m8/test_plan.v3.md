# Test plan (M8), version 3

**What this file is.** The list of every choice that can touch the final test, written down before the
search starts and then hashed. After the hash nobody can change a metric, a test, an arm, R, S or I
because of what the results look like. A reviewer checks the hash against this text. `methodology.md`
explains every rule, including the deviations D-1 to D-11 recorded before this hash. This file fixes
the values. If the two disagree, this file is wrong and is re-rendered before the hash; a disagreement
found after the hash is logged as a deviation and resolved by the methodology text as hashed.

**How it is produced.** `python -m m8.render` fills the double-brace slots from the M7 pilot summary
and Tim's confirmation. `python -m m8.hash_plan lock` hashes it. A line that starts with `> OPEN` is a
decision or a record still missing; the renderer refuses to produce the final plan while one is left.

## 0. Sign-off

| Item | Value |
| --- | --- |
| Confirmed by Tim (R = 8, S = 3, I = 5, temperature 0.7, waiver D-2, deviations D-3 to D-11) | Tim, 23 Dec 2026 (D-10, D-11), 2026-12-24T01:12+08:00 |
| Methodology | `methodology.md` at commit `ff1a4f744a49b098c01e3e94c090ccd44900a177`, SHA-256 `278207e6014fcf50302574ed8117cf0032a8b192c7b269e08fd27dd72e3a1ae3` |
| Planned search start | 2026-12-24T01:12:00+08:00 |
| All work ends | 25 Dec 2026, 18:00 CST: search, freeze, test phase, the one D0 batch, and the copy off the server. Access to the machine lasts through 25 Dec 2026 (D-7, D-8, D-10). |
| Deviations declared before this hash | D-1 (seed gate is SD_seed/√S); D-2 (S = 3 with the seed gate failed, a waiver); D-3 (pilot measured with a scoring shortcut); D-4 (n = 4, I = 5); D-5 (stricter B.7 (1) readings); D-6 (CPU only); D-7 (deadline, fold-by-fold schedule, fold-3 fallback); D-8 (full rerun on the corrected L1 harness v2, design choices C1 to C5, new end date); D-9 (gate pilot: run 0 of each arm in fold 1, its thresholds, and its runs count); D-10 (end date 25 Dec 2026, 18:00 CST, fold-3 fallback 25 Dec 2026, 06:00 CST); D-11 (first gate pilot failed on two intake faults, fixed; gate pilot repeated on a new root). Methodology, "Deviations recorded before the hash". |

## 1. Arms, runs and seeds

The experiment compares ways of producing forecasting frameworks under the same budget. Each way is
an arm. Each arm is repeated R times in each of 3 folds, because one search run is noisy (B.6).

| Quantity | Value |
| --- | --- |
| Arms | **L0 with feedback** (the method); **no-feedback** (same agent, scores removed: the mechanism control); **independent sampling** (fresh frameworks from the same prompt until L0's spend is reached: the primary comparator). ADAS is not run. |
| Folds | 3 (section 2) |
| R, runs per arm per fold | **8** |
| S, seeds per evaluation | **3** |
| I, outer iterations | **5**, all run, for L0 and no-feedback (D-4). Five is the minimum that gives RQ4 its five points. |
| n, frameworks per iteration | 4 in every iteration, every arm (D-4) |
| T_1, L1 inner iterations | chosen by L0, between 6 and 20 |
| n_E, frameworks handed over to election | 4 |
| Search runs, 3 arms × 3 folds × R | 72 |
| Search L1 runs, 9R × S × 5 × (n·I + n_E) | 25920 |
| RQ4 runs on T_eval during the search, planning value (4 extra frameworks per L0 or no-feedback run, × S × 5 tasks) | 2880 |

**Seeds.** Each run has its own seeds. The three arms of the same run share them, so the comparison
inside a run is paired. Seed number k of run r in fold f is

    seed = 1000 · fold + 100 · run + k,  k = 1 … S

For example, fold 2, run 3, seed 2 is 2302. L0's own calls, the election runs on T_eval and the
test-phase re-runs of a run use that run's seeds. HW-1, which has no runs, uses seeds 9001 … 9000 + S.
GBM uses seed 0. The pilot's seeds (101 … 606) are not reused. The LLM accepts a seed only on a
best-effort basis, so a seed fixes the order of calls, not identical text.

**Budget matching.** Every arm has the same caps and the same B_run. Independent sampling stops when
its spend reaches its paired L0 run's spend on any one of the three resources, or B_run. That is the
equal-cost comparison, so it has no framework cap; the runner's 60-batch stop (240 frameworks) is a
runaway guard that B_run reaches first, and if it ever binds the event is logged as a deviation.
Independent sampling run r starts only after L0 run r has finished, so L0 runs are scheduled first.
L0 and no-feedback share the iteration cap I.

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
| Weekly: BFE, FLUNET | 4 | 4 weeks | 52 (the 3 × 52 history rule leaves both at 52; `windows.json`, `m_used`) |

- Window code: `data/lib/`, SHA-256 `e591eeda27d8c1cbdb1fa0d99e29c6b45f81f89a3c0000c96ccfb0aa8c2239c6`.
- Window spec and origin counts: `data/spec/windows.json`, SHA-256 `58d8e3b7fab97de7a0eebdfb6f740a8de7309ba799aaaf0a337a312538d3f14a`.
- Data snapshot manifest: SHA-256 `315573808b08713be8f8bf92593f9a76f4ddf8d617ec05b949a5e854bd736594`.

## 4. Budget, hardware, and B_run

Why: every score is conditional on the budget, and the arms are compared at equal cost.

| Per L1 run (one framework, one task, one seed) | Cap |
| --- | --- |
| LLM tokens | 62000 |
| GPU-seconds | 72 (no GPU is visible under D-6, so GPU spend is 0 and this cap never binds) |
| CPU core-seconds | 1306 |
| Hang guard, wall-clock (catches hangs; not a cost) | 380.218 s |
| CPU cores and memory | 2 cores, 4 GB |
| Tool calls per L1 iteration; time per model fit | 30; 10 min |

**Hardware (D-6).** One LXC container, CPU only, for the search and the test phase. No GPU is visible
to any L1 run, model or scoring job (`CUDA_VISIBLE_DEVICES` empty; the runner's default). The
reproducibility re-run therefore happens on the same CPU hardware that built the model.

**B_run, the cap for one whole search run**, is the per-L1 caps times the L1 runs one search run
needs, plus 100000 L0 tokens. One run needs (I × 4 + 4) × S × 5 L1 runs: I iterations × 4 frameworks
× S seeds × 5 tasks for the search, plus 4 handed-over frameworks × S × 5 tasks for the election. At
I = 5 and S = 3 that is 360 L1 runs, so B_run = 22420000 tokens,
25920 GPU-seconds and 470160 CPU core-seconds.

## 5. The LLM, the time seal, and what is pinned

- Model: `deepseek-v4-flash-0731`, on Alibaba Model Studio, through the Singapore endpoint
  `https://dashscope-intl.aliyuncs.com/compatible-mode/v1` only. L0 and L1, every arm. Temperature 0.7.
- Training cutoff, in DeepSeek's words: "some data collected approximately no later than May 2025"
  (https://cdn.deepseek.com/policies/DeepSeek_Template_for_the_Public_Summary_of_Training_Content_for_GeneralPurpose_AI_model.pdf).
  That is before D0 starts on 2025-07-01, as the seal requires. The statement is the vendor's and is
  approximate. The snapshot id ends in `0731`; if that is a release date (31 Jul 2025), the release
  postdates D0's start, so the seal rests on the stated training cutoff, checked by the probe below.

Cutoff probe, run on 17 Dec 2026 (`m8/cutoff_probe_result.json`, questions `m8/cutoff_probe_questions.json`, SHA-256 `38983ae5833c14e84bb246ef4ac904c3b928f68d5d406ba7b43ef42903b585a9`): the model answered 3 of 4 controls, 0 of 2 boundary events (May 2025) and 0 of 11 non-binary events from June to September 2025 correctly; consistent with the stated cutoff. Four answers graded "incorrect" by the automatic key-term match (P2, P3, P8, P12) said the event had not happened yet; on review they are counted as "unknown", which changes none of the counts above. Memorisation of the series was probed separately on 14 Nov 2026 (`experiment_design/contamination_rule_v4_ee79.md`, §5).

- **Drift checks (pre-registered in `experiment_design/contamination_rule_v4_ee79.md`, §4).** The 10
  fixed prompts × 3 repeats are run against the 14 Nov baseline before the launch, at least once during
  the search, and after the test phase's last L1 run, before the D0 batch. Drift is flagged under that
  rule's thresholds, or if any call returns a model other than `deepseek-v4-flash-0731`. If drift is
  flagged, results after the last passing check are a separate model condition and are not pooled.
- No browsing and no search tools. The agent user's only network route is the Model Studio endpoint
  (M1: `firewall_apply_ok uid=999`, `sandbox_checks=PASS`). The M1 sandbox probe is re-run on the
  launch machine before the search, and its output is kept with the launch lock.
- Shared starting context, the same text for all three arms: `agents/context.py`, SHA-256 `5f0a273ca19fcbf2c90af842525f4bc0389bdf2c3e907d2a60e742f866038f34`.
- Python environment: lock file `experiment_design/arf_env.lock`, SHA-256 `e9d279f98f158ea1b4a9ecf80883c7bcfd1a0e82d073acebfa85c1b859c08019` (conda explicit + pip).

**Three hashes, three moments.**
1. *This plan's hash (M8)* pins what defines the test: this file, `methodology.md`, the analysis code,
   the harness (scoring, selection, checks, budget, HW-1, GBM), the starting context, the cluster
   assignment, the window code and spec, the data manifest and the environment lock.
2. *The launch lock (M9, written when the search starts)* pins the code that runs the search: the
   agents, the arm drivers, the experiment runner, the L1 entry point, the LLM gateway and the data
   loaders. The search stops if any of it changes. A fix during the search is a deviation, logged
   with its hash.
3. *The test-phase lock (M11, written before the first test-phase L1 run)* pins the test-phase runner
   (section 10). It lives in its own directory, outside the launch-locked paths, and its hash is
   copied off the server before any D0 score exists.

Not pinned: the status monitor (read-only) and the M8 tooling.

## 6. Sizing, gates, schedule, and what to expect

Why: the pilot measured how noisy the study is, and the schedule is fixed by the end of access.

The pilot ran on fold 1 T_train only, at I = 10, with GPUs visible, was scored on T_train only, and
is discarded. Its checkpoints were scored with each L1 run's final model, not the best model so far
(D-3). It also ran on the old L1 harness, where about half of all L1 runs produced no valid model
(D-8). Every number below carries both caveats.

| Quantity | Value |
| --- | --- |
| Seeds measured | 101, 202, 303 (S = 3) |
| σ_Δ, spread of the paired cluster differences | 0.2210 (95% interval about [0.13, 0.64] from 5 clusters) |
| MDE = 0.65 × σ_Δ, smallest effect 15 clusters can detect | 0.1440 (about 0.09 to 0.41 over that interval) |
| Gate threshold, MDE / 2 | 0.0720 |
| SD_seed, one framework across seeds | 0.3200 |
| SD_seed / √S, the seed gate as corrected by D-1 | 0.1848, so the seed gate **FAIL, waived as deviation D-2 (methodology), not a pass** |
| SD_run | 0.2000 |
| SD_run / √R at R = 8 | 0.0707, so the run gate **pass** (measured at I = 10) |
| Smallest R that passes the run gate | 8 |
| Largest R that finishes by 25 Dec 2026, 18:00 CST at S = 3 | 8 |
| Signal reading | null_rq1_expected_b7_2_leads (spread between frameworks / spread across seeds = 0.740) |

**R, S, I.** R = 8, S = 3 and the temperature are fixed by D-2; I = 5 by D-4. The waiver covers the
seed gate only, so the run gate must still pass at R = 8. None of them changes after this hash. What
D-2 fixes: the paper states that the seed gate failed, with the numbers above; the signal reading
stands; RQ1 is still tested and reported as declared, and no reading of it may claim the design was
powered for seed noise.

**Signal.** The reading is that a null RQ1 is expected and B.7 leads the paper. This is recorded here,
before D0.

**Which pilot numbers are used.** The sizing above (σ_Δ, MDE, SD_seed, SD_run, the gates and the
signal reading) is the 4 Dec pilot run, as in the M7 debrief and D-1, D-2 and D-4 (`m8/sizing_4dec.json`).
The 5 Dec `pilot/pilot_summary.json` is used only for the per-run power simulation below. Power at δ
and at the MDE is read against the sizing σ_Δ = 0.2210 (Tim, 18 Dec 2026).

**Expected outcomes, stated before the search.** All columns are simulated on the per-run pilot data
(`python -m m8.power_sim --summary pilot/pilot_summary.json --draws 10000`, seed 20261218, 10,000
bootstrap draws; Monte Carlo standard error at most 0.5 points). The noise is resampled from the
5 Dec pilot's d(r, c) at S = 3 (σ_Δ = 0.133 in that file; within-cluster run SD 0.270; between-cluster
SD 0.055 after removing the pilot's run noise). Runs are shared within a fold, as in the search. Each
column applies the full rule of section 9 and the D-5 readings. R = 8, S = 3, 3 folds × 5 clusters:

| True mean D | Sign-flip passes | Settled | No gain ≥ δ | Unresolved |
| --- | --- | --- | --- | --- |
| 0 | 13% | 1% | 23% | 76% |
| δ = 0.049 | 54% | 12% | 3% | 85% |
| 0.144 (the MDE) | 98% | 85% | < 1% | 15% |
| 0.170 | 99% | 93% | 0% | 7% |

Under the fallback (2 folds × 5 clusters, G = 10): settled 1%, 11%, 71% and 83% at the same four
effects; sign-flip 14%, 46%, 94% and 97%.

At a true mean of 0 the sign-flip alone passes 13% of the time, not 5%: the runs are shared across a
fold's clusters, so those clusters are correlated. The full "settled" rule (sign-flip, two-level
interval and all fold means positive) passes 1% of the time at 0. The test itself is unchanged.

The one-sided 95% upper bound U is expected to sit about 0.094 above the observed mean. With a mean
near 0, the design rules out gains above about 10% in MASE, not 5%. Raising R from 8 to 12 would add
about 5 points of power: the limit is the 15 clusters.

**Schedule (D-7).**
- **Order.** The search runs fold by fold: fold 1's L0 and no-feedback runs first, each independent
  sampling run as soon as its paired L0 run ends, fold 2's L0 runs while fold 1's IS runs finish,
  then fold 3.
- **Freeze per fold.** Each fold is frozen (M10 retrieval check) when its runs end. Its test-phase L1
  runs, which use only D1_train and D1_eval, start then.
- **D0 stays one batch.** All D0 scoring happens in one batch after the last fold. No D0 number
  exists earlier.
- **Fallback.** If fold 3's search cannot finish by **25 Dec 2026, 06:00 CST** (D-10), fold 3 is dropped
  whole and RQ1 is computed on the 10 clusters of folds 1 and 2 (2¹⁰ = 1,024 sign patterns). The
  paper reports the cut. A cut inside a fold is not allowed: it would fall on independent sampling,
  which runs last.
- **Gate pilot (D-9).** The search opens with run 0 of each arm in fold 1 and stops. It continues
  on the same root only if the D-9 thresholds hold; those three runs are then the first runs of fold 1.
- **Throughput.** 35 L1 inner loops at once (the API limit measured in M1). Scoring runs in its own
  pool, outside those 35 (49 at once), sized from the machine's memory at 4 GB per
  job. Per-run times: 22 Dec 2026: inner loop 128.6 s (v1/v2 replay), scoring job 11.1 s wall and 13.3 CPU-s, 3 jobs per L1 run.

## 7. How a framework is scored

- Score of model m on window w: s = −log(MASE(m) / MASE(seasonal naive)). 0 = seasonal naive,
  positive = better.
- A failed model scores −log 2. The appendix repeats the analysis with −log 1.5 and −log 4,
  substituted wherever a failure score enters a checkpoint or a test-phase score; selection on
  D1_sel is kept as it was run.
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
- Harness code: `harness/`, SHA-256 `723696a78caee8c2294764d12c47ea5569f0c027f684bcdef1598ef49d4a64d5`.
- Agent code (L0 and L1 loops, model loader, sandbox): `agents/`, SHA-256 `70bacd58a802ca27131acc87b5e42a8b16bb41ca4fba8c7632b4df74c80f4562`.
- L1 entry point and its helpers: `smoke/`, SHA-256 `8981e0de76d3f8784885addb165f56a3fc324e97b0cc70673dfdd5e14cac6775`.

## 8. Reference points (descriptive, not tests)

- **Gradient boosting (GBM).** LightGBM, one model per horizon step, L1 loss, seed 0.
  - Lags 1, 2, 3, m, 2m, plus 168 for hourly series. The B.1 calendar and Fourier features.
  - An 8-point grid (num_leaves 15 / 31, learning_rate 0.05 / 0.1, n_estimators 200 / 500;
    min_child_samples 20, subsample 0.8, colsample_bytree 0.8), chosen on D1_eval. A tie within 1e-6
    goes to fewer trees, then the lower learning rate, then fewer leaves.
  - Reported beside J_0. The share of the gap closed, s(framework) / s(GBM), only on tasks where the
    tree beats seasonal naive by at least 5% in MASE on D0.
  - `harness/gbm.py`, SHA-256 `48c46767eddf359737c9247b410b3d5cbbd7f052ed77d5fd407b8966cd78916e`.
- **HW-1, no-search reference.** A hand-written framework a careful practitioner would write. Test
  phase only. `harness/hw1.py`, SHA-256 `35839c6a52a3632060670dbaf9c409c7e9cc1d46e3b2684012e679d054c7c8cf`.

## 9. The test and the statistics

- **Primary metric J_0:** J_sel with D0 as the scoring window. One value per cluster; the unweighted
  mean over the clusters.
- **Secondary metric P:** the last checkpoint only, same aggregation. Shown beside J_0 in the main
  table, not a test. Failure rates and the count of runs with fewer than 5 iterations are reported
  beside J_0.
- **The one primary comparison (RQ1): L0 against independent sampling on J_0, one-sided, L0 higher.**
  - For each run r and test cluster g: d(r, g) = J_0(L0's elected framework) − J_0(independent's
    elected framework). D(g) = the mean over runs. D̄ = the mean of D(g) over the clusters.
  - Test: exact sign-flip over all 2^G sign patterns (G = 15; 10 under the fallback), one-sided,
    α = 0.05. A cluster with D(g) = 0 counts as 0. The flip stays at the cluster level.
  - Interval: cluster bootstrap, 10000 draws (seed 20261130), 95%; U = the
    95th percentile.
  - Two-level bootstrap: runs resampled within each fold, then clusters; same draws and seed; its
    95th percentile is U_2L.
  - **Settled** only if the sign-flip passes, the two-level 95% interval excludes 0, and the three fold
    means of D(g) are all positive. If the sign-flip passes but a check fails, both are reported and
    RQ1 is not called settled.
- **Secondary comparison:** L0 against no-feedback, same direction and the same rules, Holm-adjusted as
  the family l0_vs_no_feedback. That family has one member, so the adjustment changes nothing, and no
  comparison may be added to it after this hash. The primary test is not in that family.
- **B.7 (1), reported whatever RQ1 shows (D-5).** Read in this order: **"L0 is more efficient"** if RQ1
  is settled; else **"no gain of δ or more"** if U < δ and U_2L < δ, with δ = log 1.05; else
  **"unresolved"**. In every case the paper reports U as the smallest gain the design rules out
  (e^U − 1 in MASE). The same readings are given for L0 against no-feedback.
- **B.7 (2), reported whatever RQ1 shows.** Measurements with cluster-bootstrap 95% intervals, not
  tests. Per arm a and run r, with L1*_a(r) the framework arm a elected:
  1. Overstatement from the tasks: J_sel(L1*_a(r); T_eval) − J_0(L1*_a(r); g), and the same with
     T_train, for each test cluster g; averaged over runs per cluster; intervals over clusters.
  2. Overstatement of the arm gap: the naive gap N(g) = J_sel of L0's elected framework minus J_sel of
     IS's, on cluster g in its T_eval role, averaged over runs; reported next to D(g) from g's T_test
     role, and as the difference N(g) − D(g) with its interval. The same for L0 against no-feedback.
  3. Overstatement from the period: on test clusters, [J_score − J_0] of the elected framework minus
     [s(GBM; score) − s(GBM; 0)], per cluster, averaged over runs.
- **Mechanism (RQ4):** J_0 of the framework that would have been elected after iterations 1..t, at
  t = 1 … 5, for L0 and no-feedback. A plot, not tests. One pre-registered contrast, described with a
  cluster-bootstrap 95% interval: [curve_L0(5) − curve_L0(1)] − [curve_NF(5) − curve_NF(1)]. The
  election at each point (top n_E of iterations 1..t by J_sel on T_train, then J_sel on T_eval) is
  made by the harness during the search and never shown to the agent; a framework shared between
  points is run on T_eval once.
- **Diagnostics (RQ2, RQ3).** Means, spreads and cluster-bootstrap 95% intervals, no p-values; a bias
  is declared only if the interval excludes 0.
  - RQ2 (a) model election π on the window "after"; (b) optimism O; (c) the election gap G(r) and the
    distribution of G(IS) − G(L0).
  - RQ3: overfit to training and to election tasks by the fold rotation; the feedback gap at the RQ4
    points, read only as L0 minus no-feedback, because each arm's gap alone mixes overfit with the
    change from T_train to T_eval tasks.
  - The RQ2 percentile of L1* among all handed-over frameworks re-run on T_test is not run (B.5: the
    first thing cut).
- **Hand-over, described per arm:** the outer iteration each handed-over framework came from; the drop
  of the four from J_sel on T_train to J_sel on T_eval. The drop mixes winner's bias and the change of
  tasks, so it is read only as a comparison between arms.
- **Diversity of what each arm tried** (descriptions, not tests; they never affect any choice):
  1. Framework distance: 1 − Jaccard similarity of the code tokens of `framework.py` plus prompts.
  2. Model families: each selected model is labelled after the run, from the estimator classes its
     code uses, into one of 9 fixed families: naive / seasonal naive, exponential smoothing, ARIMA,
     Theta, linear / ridge, tree boosting, neural network, ensemble, other.
     *The list does not restrict L1.* L1 builds whatever it wants. The list only names the bins
     used to count afterwards, so it is fixed now and cannot be tuned to make an arm look more
     diverse. Hand-written models fall into "other".
- **Method cards (exploratory).** After the search, each framework gets a card: a summary of its
  context, its search over models, its training method and what changed from its parent, written by
  the pinned LLM at temperature 0 from a fixed prompt; plus counts from the registry (models per seed,
  families, T_1 reached, failed submits, tokens). Never shown to an agent, never used in a choice, and
  labelled exploratory in the paper.
- Analysis code: `analysis/`, SHA-256 `93bd65f71a183345bea080287f861311aa6e39bd4e5b17789949b34fa0625870`. Running this code is the analysis.

## 10. Test phase (M11)

**What runs.** For each frozen fold, fresh, with the run's S seeds and the full budget:
- every run's elected framework L1*(r), for all three arms, on the fold's T_test clusters;
- the frameworks elected at the RQ4 points, L1*(r, t) for t = 1 … 5, for L0 and no-feedback, on T_test;
- the RQ3 re-runs of L1*(r), for all three arms, on the fold's T_train and T_eval clusters;
- HW-1 with seeds 9001 … 9000 + S, and GBM, on every task.

**What is scored.** D1_sel for selection at the checkpoints, D1_score for the diagnostics and B.7 (2),
and D0. **All D0 scores are computed in one batch, after the last fold's test-phase runs end.** Only Tim
sees them, and no design change follows.

**The runner's contract.**
- Inputs: the frozen registry and this plan's lock file.
- It refuses to start unless the M10 retrieval check for the fold has passed and
  `python -m m8.hash_plan verify` passes.
- It writes the records that `analysis/` reads.
- It never prints a D0 value.

**Before its first run.** Two rehearsals, end to end:
1. On T_eval tasks, with D1_score standing in for D0, using the pilot's fold-1 frameworks. Never on
   T_test.
2. On synthetic series with a fake D0 window, to exercise the D0 refit: D0 is fit on all of D1 minus
   the gap, which no D1_score run exercises.

Then its directory is hashed into the test-phase lock (section 5).

**Copies off the server.**
- The registry index, the hashes and the logs, daily.
- The full registry at each fold's freeze.
- The D0 batch results and the analysis output as soon as they exist, and before 25 Dec 2026, 18:00 CST.
