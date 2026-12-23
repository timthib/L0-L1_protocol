# Guided LLM search for forecasting frameworks

**Question.** Does LLM-driven search over agent frameworks, guided by feedback, find forecasting frameworks that are more efficient under a fixed budget than equal-budget search without feedback or independent sampling, when tested on data sources it never saw?

**Claim.** Guided LLM search finds frameworks that are more efficient under a fixed budget than equal-budget independent sampling, on data sources the search never saw. Efficient means good throughout the budget, not only at the last iteration: $J_0$ averages the five checkpoint scores. Where the guided search wins, the same search with the feedback removed does not improve across iterations, so the gain is the feedback and not the number of tries. The L0-L1 protocol is not the contribution. It is the instrument that makes the comparison believable: one budget, a harness the agents do not grade themselves on, election on sources the search never used, and a test score on sources nobody used.

**Scope of the claim.** The claim is made on this testbed and no wider: one task type (univariate point forecasting), 15 series from 15 independent sources (one series per cluster), and one pinned LLM. The question is general; the evidence is not, and the paper says so in the abstract, not only in the limitations.

**Why forecasting.** The question is about automated agent design, not about forecasting. Forecasting is the testbed because it is the one setting where the test set can be sealed in time. Every other benchmark used to evaluate design search (math, code, QA, agent tasks) may sit in the LLM's pretraining data, and no held-out split fixes that. A time series continues after the model's training cutoff. Scoring on a window that starts after that cutoff, on series with no competition, benchmark or published forecasting work, gives a test that neither the search nor the model can have seen. Forecasting also has a cheap, honest scale (relative MASE against seasonal naive) and a strong non-LLM reference (gradient boosting).

**Why one, older LLM.** A sealed test needs an LLM whose training cutoff is before the test window. Current frontier models have cutoffs that overlap any test window long enough to score, so they cannot be used without breaking the seal. This is a constraint of sealed evaluation of design search, not only of this study, and the paper states it as such: the price of an honest test is an older model. Results with frontier models are out of scope.

**What is tested.**

- **Primary, RQ1.** L0 against independent sampling, on $J_0$, on clusters that were not in the search. This is the claim.
- **Mechanism, RQ4.** L0 against the no-feedback arm, over iterations. This is why L0 wins RQ1, if it does.
- **Diagnostics, RQ2 and RQ3.** Whether the election picks well, how optimistic it is, and whether the winner overfits the tasks it searched or elected on. One analysis section and the appendix. They are not further claims. Fifteen clusters cannot carry them as peer tests.
- **Measured and interpreted whatever RQ1 shows (B.7).** Two results the paper reports in every outcome. (1) How large a gain the RQ1 interval rules out, against a smallest effect of interest fixed in the test plan, so that a null result reads as "no gain larger than δ" when the interval allows it. (2) How much a naive evaluation, without the task and time seals, overstates each arm's score and the gap between arms. These are measurements with intervals, not further tests.

**Two headline results, planned for a null.** With 15 clusters, a minimum detectable effect of 0.65 standard deviations, feedback computed on 5 training series, and earlier work in which independent sampling matched meta-search (Gideoni, Risi and Gal 2026), an unresolved or null RQ1 is a likely outcome, and the design plans for it. The paper therefore has two headline results from the start: the sealed comparison (RQ1, read with B.7 (1)), and the measured overstatement of a naive evaluation (B.7 (2)). B.7 (2) is a contribution in its own right, not a fallback: it is reported with the same prominence whatever RQ1 shows. The protocol itself remains the instrument, not a contribution.

The page states the protocol first, because the claim is only as strong as that instrument. It then states the experiment: three arms, the test, and the budget. The score is a log relative MASE against seasonal naive. A gradient-boosting pipeline with a fixed grid is the absolute reference. Pretrained forecasters are left out.

**Sources**
- Tim's messages of 28 Nov 2026: claim scoped to the testbed; null RQ1 planned for, B.7 (2) a headline result; sign-flip kept as primary with its checks; CPU budget; checkpoints counted in iterations; P beside $J_0$ in the main table; frameworks handed over as the top n_E of all iterations, by the same rule for every arm; "random search" renamed independent sampling, with a diversity measure; official cutoff wording
- Tim's messages of 27 Nov 2026: the claim is the method; RQ1 primary against independent sampling; RQ4 the mechanism against no-feedback; RQ2 and RQ3 diagnostics; three arms, ADAS only if the budget fits; gradient boosting as the absolute reference; foundation models out; pretraining leakage; budget with target R = 8, S = 5
- Tim's messages of 26 Nov 2026: independent seeds, checkpoints, test-phase metrics $J_0$ and P, test plan, resolved questions Q1, Q3, Q8 and Q-T, cluster assignment
- Tim's messages of 23 Nov 2026: D1_sel and D1_score, $J_{\mathrm{sel}}$ over checkpoints, the test phase, the four research questions, clusters and folds
- Tim's messages of 22 Nov 2026: the seven-step L0-L1 protocol, baseline, L1 rounds, harness checks and smoke test
- Tim's messages of 20 Nov 2026 (big picture, three task banks, research questions)
- methodology_v2.tex and experiment_design/ (task bank v8_v4, fold feasibility), timthib/Report_Tsinghua; LaTeX section: https://github.com/timthib/Report_Tsinghua/pull/15
- Yonatan Gideoni, Sebastian Risi and Yarin Gal, Simple Baselines are Competitive with Code Evolution, arXiv preprint arXiv:2602.16805, 2026, https://arxiv.org/abs/2602.16805
- Shengran Hu, Cong Lu and Jeff Clune, Automated Design of Agentic Systems, ICLR 2025, https://arxiv.org/abs/2408.08435

- [The L0-L1 protocol](#p)
  - [Objects, notation, task sets and data windows](#po)
  - [Steps 1 to 3: context, L0, L1 loop](#p13)
  - [The agents' interface](#pi)
  - [Step 4: select models and score frameworks](#p4)
  - [The framework score $J_{\mathrm{sel}}$](#pj)
  - [Harness checks before scoring](#ph)
  - [Steps 5 to 7: report, eval, elect $L1^{*}$](#p57)
  - [The test plan, written once before any run](#tp)
- [Smoke test](#st)
- [Part B. The experiment](#b)
  - [B.1 Claim, arms, and the test phase](#b1)
  - [B.2 Clusters and folds](#b2)
  - [B.2a The 15 clusters and the A/B/C assignment](#b2a)
  - [B.3 Primary, RQ1: L0 against independent sampling](#b3)
  - [B.4 Mechanism, RQ4: feedback against no feedback](#b4)
  - [B.5 Diagnostics, RQ2 and RQ3](#b5)
  - [B.6 Budget, compute and schedule](#b6)
  - [B.7 What we report whatever RQ1 shows](#b7)
- [Model registry](#reg)
- [Our recommendations and open questions](#q)
- [Glossary](#g)

<a id="p"></a>

## The L0-L1 protocol

This is the instrument, not the contribution. It is how each search is run so that the claim compares search procedures under one budget, scored on sources the search did not use. The experiment (Part B) uses it. Normal text is validated. On this page, a box that starts with "Not settled:" is a proposal still open.

1. **Context.** Output: the objective, the constraints (a cap per L1 run, and a cap B_run for the whole run), a description of the task type, and the budget.
2. **L0 agent.** Output: frameworks L1_i, i = 1 to n, as code and prompts, hashed. L0 chooses n, the number of frameworks per iteration, and T_1, the number of L1 inner iterations, within its budget. L0 edits three things in a framework: the shape of L1's context, L1's search method over models, and L1's training method.
3. **L1 loop.** Output, for each (i, $\tau$, k): the list of models $M(i, \tau, k)$; the registry stores $M(i, \tau, k, c)$ = all models built up to and including iteration $t(c)$, for the 5 checkpoints c (cumulative, best so far); plus L1's inner report. Seeds are independent. S is fixed in the test plan; the experiment targets S = 3.
4. **Select, score, $J_{\mathrm{sel}}$.** (a) Selection: $\hat{m}(i, \tau, k, c)$ = the best model on D1_sel among $M(i, \tau, k, c)$; exactly one model per (i, $\tau$, k, c), comparing every model built so far (best so far). (b) Scoring of $\hat{m}$ on D1_score: $s(\hat{m}; \mathrm{score})$. (c) $J_{\mathrm{sel}}(i)$: one number per framework, plus diagnostics.
5. **Report.** Output: T_train results to L0. Back to step 2 until the provisioned iteration cap (the protocol's T, the budget's I). L0 may stop early. It does not continue past the cap, and every arm gets the same cap. After the last iteration: the hand-over, the $n_E$ frameworks with the highest $J_{\mathrm{sel}}(i; T_{\mathrm{train}})$ among all frameworks of all iterations of the run ($n_E$ fixed in the test plan, planning value 4), and L0's final report (T_train only, hashed).
6. **Eval L1.** The $n_E$ handed-over frameworks, frozen, no L0 update (one pass of the outer loop). Each L1 runs its full inner loop of T_1 iterations on T_eval with the S independent seeds, then the same step 4. Output: $J_{\mathrm{sel}}(i; T_{\mathrm{eval}})$.
7. **Elect $L1^{*}$.** Output of L0: $L1^{*}$ = the framework with the highest $J_{\mathrm{sel}}(i; T_{\mathrm{eval}})$. Also: L0's final report, saved and hashed (T_train only; for analysis, never to change the protocol). Scores within $10^{-6}$ are ties. Tie-break: lower evaluation cost, then the earlier framework in the run's fixed order (iteration, then position in the iteration).

```mermaid
flowchart TD
    ctx["1. Context: output: objective, constraints (cap per L1 run, B_run), task-type description, budget"]
    l0["2. L0 builds or updates frameworks: output: L1_i, i = 1 to n (code + prompts, hashed); T_1 chosen by L0"]
    l1["3. L1 loop on T_train: output: M(i, τ, k) and M(i, τ, k, c) at 5 harness snapshots (all models up to iteration t(c)). Separate run per seed k, S fixed in the test plan (target 3), T_1 rounds"]
    sel["4a. Select models: output: m̂(i, τ, k, c) = best on D1_sel among M(i, τ, k, c); one model per (i, τ, k, c), best so far"]
    sc["4b. Score on D1_score: output: s(m̂(i, τ, k, c); score)"]
    js["4c. Framework score: output: Jₛₑₗ(i), one number per framework; diagnostics"]
    rep["5. Report to L0: output: T_train results only; after T, L0's final report (hashed)"]
    ev["6. Eval on T_eval: top n_E frameworks of the run, frozen, no L0 update; full T_1 × S seeds; then 4a to 4c. Output: Jₛₑₗ(i; T_eval)"]
    el["7. Elect L1*: output of L0: L1* = highest Jₛₑₗ(i; T_eval); also L0's final report, hashed, T_train only. Tie within 1e-6: lower evaluation cost, then earlier framework"]
    ctx -->|objective, constraints, task type, budget| l0
    l0 -->|L1_i, i = 1 to n, hashed| l1
    l1 -->|M(i, τ, k) and M(i, τ, k, c)| sel
    sel -->|m̂(i, τ, k, c)| sc
    sc -->|s(m̂; score)| js
    js -->|Jₛₑₗ(i); diagnostics| rep
    rep -.->|T_train report; next L0 iteration until T| l0
    js -->|after T: top n_E L1_i of all iterations by Jₛₑₗ on T_train, frozen| ev
    ev -->|Jₛₑₗ(i; T_eval)| el
```

<a id="po"></a>

### Objects, notation, task sets and data windows

Why we need this first: the protocol has only a few objects, and every later sentence and formula uses them. Each word and symbol is defined here once.

| Word | Meaning |
| --- | --- |
| Task $\tau$ | One time series to forecast, with a fixed horizon, the error measure of its task type, and its baseline and reference models. |
| Model m | A program that forecasts one task. |
| Framework L1_i | Written instructions, context and a search method that tell an AI agent how to build models for a task. L0 writes frameworks; running a framework on a task gives an L1 agent that builds models. i is the framework index, i = 1 to n; L0 chooses n at each iteration. L0 edits the shape of L1's context, L1's search method over models, and L1's training method. |
| L0 | The AI agent that writes and revises frameworks. It never forecasts. |
| L1 | The AI agent that runs one framework on one task and seed, and builds models. |
| Harness | Plain code, no AI. It holds the data windows, enforces the budget, runs the checks, selects models and does all the scoring, so no agent grades itself on data it should not see. |
| Budget | Hard caps on three resources, LLM tokens, GPU-seconds and CPU core-seconds: one per L1 run, and B_run for a whole run of the protocol (all L0 iterations, all L1 runs and the election). Every score is conditional on them. GPU and CPU time are counted per process tree (seconds used), never as elapsed time, so other jobs on the shared machine do not change an arm's budget. |
| Iteration t = 1..T | One round of L0: it writes n frameworks, they run on T_train, and they are scored. T is the provisioned cap, the same for every arm. L0 may stop early and does not continue past it. |
| Seed k = 1..S | S independent L1 runs for one framework, each with its own context. S is fixed in the test plan before any run; the experiment targets S = 3. Seeds never share information. In the protocol, the seeds are used where a decision depends on them (selection and election). |
| Checkpoint c | A harness snapshot, taken outside L1, of all models built up to and including iteration $t(c)$. Nothing in L1's loop changes at a checkpoint. The checkpoints are chosen by counting iterations: the first, the last and 3 evenly spaced between them, or every iteration if there are fewer than 5. |
| $t(c)$ | The L1 iteration of checkpoint c. With K completed iterations and K at least 5: $t_j = 1 + \operatorname{round}(j (K - 1) / 4)$, j = 0 to 4. With K below 5: every iteration. |
| $M(i, \tau, k)$ | The list of all models of framework i on task $\tau$ and seed k, over the whole L1 loop. |
| $M(i, \tau, k, c)$ | All models of that run built up to and including iteration $t(c)$: cumulative, best so far. Stored in the registry. Selection compares these. |
| L1 inner rounds, T_1 | Rounds in which L1 improves its own models. T_1 is chosen by L0 as part of its search strategy, within the budget cap. Checkpoints are counted in iterations, so they stay defined whatever T_1 is. |
| Meta-run r = 1..R | Used only in the experiment. One repetition of the protocol from an empty start, ending in one elected framework $L1^{*}(r)$. R measures how much a single real run would vary. |
| L0's final report | At the end of each run, L0 writes its conclusion: its initial strategy, how it adapted, what L1 designs it tested, what worked and what failed. Saved and hashed per run, written before the test phase, T_train information only. Used for analysis (a qualitative section), never to change the protocol. |

Three task sets. Why: L0 improves its frameworks on the training tasks, so the best framework there looks better than it is. The final choice must be made on tasks the search never used, and the score of that choice is itself optimistic, because it is the best of several. So we need a third set that nobody uses to search or to elect. We write $\mathcal{T}$ for any task set.

| Task set | Role | What L0 sees |
| --- | --- | --- |
| T_train | Search. L1 runs here at every iteration; models are selected on D1_sel and scored on D1_score; $J_{\mathrm{sel}}$ goes into L0's report. Frameworks are not elected here. | Its own report: T_train results only |
| T_eval | Election. The $n_E$ handed-over frameworks (the top $n_E$ of all iterations by $J_{\mathrm{sel}}$ on T_train), frozen, each run a full T_1 inner loop with the S independent seeds; models selected on D1_sel, scored on D1_score; $L1^{*}$ is elected by $J_{\mathrm{sel}}$. | Nothing |
| T_test | Experiment only (Part B). Never used to search or to elect. D0 here gives the honest score. | Nothing |

The data windows of each task. Why: every decision uses up the data it looks at. L1 tunes on D1_eval, so scores there are optimistic. Selecting a model on D1_sel makes its score there optimistic too, so the score is taken on D1_score, which played no part in any choice. D0 is used by nobody in the protocol, so it stays an honest test for the experiment.

| Window | Period | Who uses it | For what |
| --- | --- | --- | --- |
| D1_train | First 50% of D1 | L1 | L1 trains its models on it. |
| D1_eval | Next 20% of D1 | L1 | L1 scores and improves its models. Not used for selection. |
| D1_sel | Next 15% of D1; at least 10 origins (target 20) | Harness only. L1 never sees it. | Model selection only: the harness picks $\hat{m}$ here. Frameworks are elected later by $J_{\mathrm{sel}}$, which is computed on D1_score. |
| D1_score | Last 15% of D1, ending before 2025-07-01 | Harness only. L1 never sees it. | Scoring: the selected model's s here is the score. On T_train it goes into L0's report; on T_eval it elects $L1^{*}$, and L0 never sees it. |
| D0 | 2025-07-01 to 2026-06-30 for every task; 12 origins for every task | Nobody in the protocol | Final test, used only by the experiment (Part B). Only Tim sees it. Never used inside the protocol, even on other tasks or clusters. |

Where the windows sit. D0 starts at one fixed date for all tasks, 2025-07-01. Why: what matters is that no D1 window of any task overlaps any D0 window of any task. A single fixed D0 start guarantees this, so the D1 windows do not need common dates across tasks. How: inside each task, D1 runs from the task's start date (table below) to 2025-06-30 and is split chronologically into four windows in time order: 50% D1_train, 20% D1_eval, 15% D1_sel and 15% D1_score. There is no shuffling. Between consecutive windows there is a gap of one forecast horizon H. Then comes D0. In the experiment only, we also use the window "after": D1_score followed by D0.

**Horizons and forecast origins.** An origin is a time from which the next H steps are forecast. A window's score averages the errors over all its origins.

| Frequency | H | Origin stride | D1 start | Origins in D1_eval / D1_sel / D1_score |
| --- | --- | --- | --- | --- |
| Hourly (5 clusters) | 24 | 120 hours (5 days), origins at 00:00 | 2023-01-01 | about 37 / 27 / 27 |
| Daily (7 clusters) | 7 | 7 days | 2022-01-01 | 35 / 26 / 26 |
| Business-daily (TREASURY) | 5 | 5 business days | 2023-02-14 | 22 / 16–17 / 16–17 |
| Weekly (BFE) | 4 | 4 weeks | 2015-01-01 | 26 / 19 / 19 |
| Weekly (FLUNET) | 4 | 4 weeks | 2010-01-01 | about 30 / 29 / 29, after the series rules below |

D0 has 12 origins for every task, spread evenly from 2025-07-01 to 2026-06-30, about one a month. The counts are confirmed when the task bank is built, and written into the test plan.

Why these choices.

- **H.** These are the horizons under which the v4 headroom gate admitted the 15 clusters. Another H would drop that guarantee. A longer weekly horizon (13) would leave about 3 origins in D1_sel.
- **Stride H, non-overlapping.** Forecast windows do not overlap, so errors at different origins are close to independent, and no target value is counted twice.
- **Hourly stride of 5 days, not 1.** With a daily stride an hourly task has about 135 origins in D1_sel. Origins one day apart in an hourly series are strongly correlated, so most of them add cost, not information. Every submitted model is scored on D1_sel, so the origin count multiplies the harness cost of the whole search. 5 days keeps about 27 origins, above the target of 20, and moves the origin across the days of the week.
- **D1 start dates.** Each start gives D1_sel at least the target of 20 origins, except TREASURY, whose series begins on 2023-02-14 (the withheld-tax line moved to Table II then). Histories are kept no longer than that, so a model fit stays within the per-fit cap. FLUNET starts in 2010 for the reason in the series rules.
- **Gap of H.** The model is refit once at the start of each window on data before the gap (next paragraph). The gap keeps the first forecast window of the next window from starting right at the end of the fit data, which would turn its first steps into an in-sample check.
- **Floor and target.** A task needs at least 10 origins in D1_sel (the floor, as in v4), and 20 is the target. A task below the floor is dropped and logged as a deviation. TREASURY passes the floor and misses the target; it is kept because it is the only economics cluster.
- **D0 spread over a year.** 12 origins, one a month, cover every season once, with the same count for every task. Contiguous origins would give an hourly series 12 summer days.

**How a model is fit and scored.** A submitted model is an object with two methods, `fit(history)` and `predict(history, origin)`, which returns the next H values. L1 fits its own models on D1_train and checks them on D1_eval. For every scoring window, the harness refits the model once, then rolls forward without refitting:

| Window scored | The harness fits on | Then, at each origin |
| --- | --- | --- |
| D1_sel | All data before D1_sel, minus the gap (D1_train and D1_eval) | `predict` with values truncated at the origin, plus the timestamp of that origin |
| D1_score | All data before D1_score, minus the gap | Same |
| D0 | All of D1, minus the gap | Same |
| after | D1_score part: the D1_score fit; D0 part: the D0 fit | Same |

Why this design. Refitting once per window is what a practitioner does: refit on everything available before deploying, then forecast forward. It costs about three fits per model instead of one fit per origin, which is what makes the search fit the compute budget. The harness, not the model, controls what data a fit receives, so leakage is prevented by construction. `fit` receives only data before the window. `predict` receives values strictly before the origin, and the timestamp of the origin. That timestamp is the clock of the forecast being issued. It is known when the forecast is made, and it carries no series value. The value at the origin is not included. Data from D1_sel can enter a fit for D1_score; that is after selection, and L1 never sees it.

**Series rules, fixed before any run.**

- **Structural gaps.** Values a publisher does not report (for example FluNet France outside the flu season before 2021, about 20 weeks a year) are passed to the model as missing values and are never scored. They are not filled with zeros.
- **Declared disruption periods.** An origin whose forecast window falls inside a declared disruption period is not scored. Those weeks still count as history for fitting. The list is fixed in the test plan, with its source. It has one entry: FLUNET, 2020-W10 to 2021-W26, when influenza barely circulated during the COVID-19 pandemic and reporting changed. Why: with any start that leaves 10 origins in D1_sel, this period falls inside FluNet's D1, and L1 would tune on a collapsed series. Starting in 2010 and not scoring the period keeps the only health cluster rather than dropping to 14. No other series needs an entry: the hourly and daily series start in 2022 or 2023, and BFE's reservoir series was not affected.

A rule of the protocol: D0 is never used inside the protocol, even on other tasks or clusters. Anything from the test period would teach frameworks that period's shocks and regime. That is temporal contamination, whether or not the task or the cluster is the same.

<a id="p13"></a>

### Steps 1 to 3: context, L0, L1 loop

Step 1, context. Why: L0 needs to know what it is aiming for. How: the context states the objective, which is to output the most efficient L1 framework for a task type under constraints. It holds the constraints, a description of the task type, and past performance if available. The constraints are a compute budget per L1 run, and a budget B_run for the whole run, both in LLM tokens, GPU-seconds and CPU core-seconds. The harness enforces them as hard caps and logs the actual use. Output: the objective, the constraints, a description of the task type, and the budget. Why this design: every framework works under the same caps, so every performance number in this protocol is conditional on these constraints. That is what "efficient" means here.

Step 2, L0 agent. Why: how L1 is instructed decides how good its models are, and we let an AI search for the best instructions. How: L0 reasons from the context to define or update its research strategy over the space of L1 frameworks. It then builds or updates the frameworks. It edits three things: the shape of L1's context, L1's search method over models, and L1's training method. L0 also chooses n, the number of frameworks per iteration, and T_1, the number of L1 inner iterations, as part of its search strategy, taking its budget into account. Output: frameworks L1_i, i = 1 to n, as code and prompts, hashed.

Step 3, L1 loop. Why: a framework is only instructions; to judge it we need the models it produces. How: for each framework i and each seed k in S, with S fixed in the test plan (target 3), there is a separate L1 run with its own context. In that run, for each training task $\tau$, L1 builds models, trains them on D1_train, evaluates them on D1_eval with a score u that L0 chooses for the framework (u may differ between frameworks), does its own checks, and updates its own context. That repeats for T_1 inner iterations, a number L0 chooses within the budget. Seeds never share information. The number of models depends on L1_i, the task and the seed, and there is no cap on it. Output, for each (i, $\tau$, k): the list of models $M(i, \tau, k)$, the checkpoint sets $M(i, \tau, k, c)$ (all models built up to iteration $t(c)$), and L1's inner report.

How the context is updated. L1 updates its context only from its own D1_eval scores, its own checks and its own inner report. It never sees D1_sel or D1_score, and there is no harness selection or scoring inside the loop. This is like a practitioner who uses a validation set at each iteration and looks at a held-out set only at the end. Selection and scoring happen later, in step 4, on the harness snapshots.

Checkpoints. Nothing changes inside L1's loop at a checkpoint. A checkpoint is a harness snapshot, taken outside L1, of all models built up to and including iteration $t(c)$. The harness records the iteration in which each model was built, so it can take the snapshots after the run. After the run, the harness counts K, the L1 iterations completed (an iteration cut by the cap counts, with the models it saved). If K is at least 5, the checkpoints are 5 iterations: the first, the last, and 3 evenly spaced between them, $t_j = 1 + \operatorname{round}(j (K - 1) / 4)$ for j = 0 to 4, halves rounded up; for K of at least 5 they are always distinct. If K is below 5, every iteration is a checkpoint. C is the set of checkpoints, so |C| = min(K, 5). Why count iterations: the rule is simple, every run gets the same number of points (five), the points never coincide, and it needs no accounting of when the budget crossed a threshold. The snapshot is the set $M(i, \tau, k, c)$: every model built so far, so the checkpoint asks what a practitioner would have at that point of the run. If that set has no valid model, the scoring rule in step 4 applies (the failure value), and the registry records it.

Why seeds stay independent. A real single run never has the other seeds' results. If L1 could see all S seeds at once, it would update its models from a pooled view, and the across-seed spread that the median in $J_{\mathrm{sel}}$ is meant to capture would collapse.

Seeds in practice, and in this protocol. Researchers mostly use one seed while they are developing a method, and several seeds at decision and reporting time. The protocol itself is a single real run, the kind a practitioner would do to elect one L1 framework. The S seeds are used where a decision depends on them: selection and election, in steps 3 to 4 and 6. R, the number of repeated meta-runs, exists only in the experiment, to measure the variability of that single run. S and R are not interchangeable: S is noise inside one search, R is noise across searches.

Inside an L1 round. Why: L1 must be able to improve its models. How: it trains on D1_train and evaluates on D1_eval. The framework itself handles the training process, the eval scoring, its own checks and the content of its own inner report, and comparing training and eval performance is up to it. Designing this well is L0's job. There are no harness checks inside L1 rounds. Why this design: any abuse of D1_eval produces models that overfit it, their D1_score scores drop, and $J_{\mathrm{sel}}$ penalises the framework. The incentives are aligned without policing each round.

<a id="pi"></a>

### The agents' interface

Why we need it. The arms are compared at equal cost, and the comparison is fair only if every arm acts through the same interface, with the same tools, data and limits. The only differences between arms are the ones B.1 declares.

**L1's tools.** A sandboxed Python with a pinned library set: numpy, pandas, scipy, scikit-learn, statsmodels, lightgbm and torch. No internet and no pretrained weights. Data comes only through three calls: `get_train()`, `get_eval()` and `task_spec()`, which gives the frequency, H, m and the calendar. `submit_model` takes an object with `fit(history)` and `predict(history, origin)`. The harness checks that it is valid (it fits, and returns H finite values, on D1_eval data) and returns pass or fail, never a score. Why: L1 can build any model a practitioner could with standard libraries, and no channel carries information from D1_sel, D1_score or D0. No pretrained weights for the same reason foundation models are out (B.1).

**Limits.** 30 tool calls per L1 iteration and 10 minutes per model fit. Each L1 run gets a fixed CPU allotment (planning value 2 cores) and a memory cap (planning value 4 GB). The token, GPU-second, CPU core-second and turn caps per L1 run are set from the smoke test's measurements and written into the test plan. The CPU budget is in B.6.

**Bounds on L0's choices.** T_1 between 6 and 20, so every L1 run that completes has five distinct checkpoints. n between 2 and 6. L0's cost cap is set so that it always completes at least 5 outer iterations, the minimum for the five RQ4 points.

**The LLM.** The pinned model, at temperature 0.7, for every arm and for L0 and L1. Each call carries a seed. Model Studio accepts a seed only on a best-effort basis, so reruns are not assumed identical. Why 0.7: at temperature 0 the S seeds would be near-copies, and seed noise would be measured as zero.

**Shared starting context.** L0, no-feedback and independent sampling start from the same text: the objective, the task type with frequency, H and m, how s, $J_{\mathrm{sel}}$ and the checkpoints are defined, the API, the budget, the libraries, the framework format and the rules. It contains no forecasting hints and no model suggestions. It is hashed with the test plan. Why: the arms differ only in what B.1 declares (scores, history), not in what they were told at the start.

**Framework format.** One hashed directory: `framework.py`, which defines `run(api, budget, seed)`, the prompts, and a `config.yaml`. This is the object saved for the test phase.

**Record, 30 Nov.** The agents and the three arm drivers are built, on branch `m4-agents` at `89e0a30`. The rules in this section are unchanged. The tiny run called the four tools and wrote a registry; its L1 was scripted and did not execute `framework.run`. uid 999 imports numpy, pandas, scipy, scikit-learn, statsmodels, LightGBM, and torch from the `arf` environment. The module does not install packages at import time. The counts, the hashes, and the open limits are in the M4 record in `milestones.md`.

<a id="p4"></a>

### Step 4: select models and score frameworks

Why we need it. L0 needs feedback on how well each framework did. We judge a framework on two things at once: does it produce strong models, and can a good one be found among them without being fooled by luck.

How it works, in chronological order. First we need a score. On a window w, $e(m; w)$ is the MASE of model m, and $e(\mathrm{base}; w)$ is the MASE of seasonal naive. w is one of sel (D1_sel), score (D1_score), 0 (D0) or after (D1_score then D0). The primary score is the log relative MASE:

$$
s(m; w) = -\log\frac{e(m; w)}{e(\mathrm{base}; w)}
$$

s = 0 means no better than seasonal naive. A positive value means better. An improvement of ×2 and a worsening of ×2 are $+\log 2$ and $-\log 2$, the same distance. There is no second model in the denominator. The mean of s over tasks is the log of the geometric mean of the MASE ratios, which is the usual way to average relative errors. The cluster mean of those task scores is the unit of analysis. The protocol still computes a task score first (median over seeds, mean over the five checkpoints). Statistics are then on clusters, as in B.2.

A failed model is not a missing score. Its MASE is set to $2 \times e(\mathrm{base})$, so $s = -\log 2 \approx -0.69$. A real forecast that is worse than that keeps its real value; the assignment applies only to failures. The appendix repeats the analysis with $\times 1.5$ and $\times 4$ ($s = -\log 1.5$ and $s = -\log 4$). Failure rates are reported next to $J_0$, separately from the score.

(a) Selection. For each framework, task, seed and checkpoint, the harness takes every model built up to that checkpoint's iteration, the set $M(i, \tau, k, c)$, and picks the model with the best s on D1_sel (best so far). There is no cap on the number of models. The output is exactly one selected model per (i, $\tau$, k, c):

$$
\hat{m}(i, \tau, k, c) = \operatorname{argmax}_{m \in M(i, \tau, k, c)} s(m; \mathrm{sel})
$$

(b) Scoring. That selected model is then scored on D1_score. The output is $s(\hat{m}(i, \tau, k, c); \mathrm{score})$.

(c) The framework score. Those scores are aggregated into one number per framework, $J_{\mathrm{sel}}(i)$, plus the diagnostics (next section). Models are selected on D1_sel; frameworks are elected later by $J_{\mathrm{sel}}$, which is computed from scores on D1_score.

Why this design. Having more models does not inflate the score. The lucky draw happens on D1_sel, but the score is measured on D1_score, which played no part in the choice. So a framework that returns many models gains only if choosing from many really finds a better model; its winner's bias stays on D1_sel and does not reach the score. There is no overfitting to D1_eval either: D1_eval plays no part in selection, and L1 never sees D1_sel or D1_score. And it is faithful to practice: one hidden set to select, a final hidden set to check. The cost is that each window is shorter, so scores are noisier; the smoke test checks that noise against the two numbers in the smoke-test section. Selection is best so far: a later iteration that produces worse models does not erase an earlier good one, exactly as a practitioner keeps the best model found on validation. A framework that explores is not penalised for its failed experiments; it is penalised only if its best-so-far model scores badly on D1_score.

Two alternatives we rejected. Taking the framework's first pick on D1_eval: it rewards models that overfit D1_eval, and it is not how a researcher would select. Capping the candidates at the top k: with k fixed, it still advantages frameworks that return many models, because the score is measured on the same data used for selection.

Why this measure. MASE divides the absolute forecast error by the in-sample error of seasonal naive, so it is scale-free and uses absolute error rather than squared error. The log ratio then makes a factor-of-two gain and a factor-of-two loss the same size, and it has no second term that can approach zero and blow the score up. MAPE is not used: it blows up when values are near zero.

- **a — Comparable across tasks.** s has no unit. The mean of s is a geometric mean of relative MASE, so tasks can be averaged inside a cluster.
- **b — No cherry-picking.** The recipe is fixed before any run and neither L0 nor L1 can tune it.
- **c — One scale per task.** The seasonal period differs by frequency, so the same rule is applied to each task with the m in the table below.

**MASE, fixed before any run.**

The scale is the in-sample MAE of seasonal naive on that task's D1_train only. Seasonal naive repeats the value from m steps earlier. One MASE per task: absolute errors are averaged over every horizon step and every forecast origin in the window, then divided by the scale. Horizon steps are not weighted differently. Missing target values, structural gaps and origins in a declared disruption period are left out of both the numerator and the scale, and the counts are logged. A horizon step whose seasonal lag is missing is left out of both the model error and the seasonal-naive error, and the count is logged. The lag is the value seasonal naive would repeat at that step, including a later step in the same horizon that would repeat an earlier missing lag. Seasonal naive scores 0 on the steps that remain. A submitted model that returns a non-finite value on a step where the target and the lag are both present gets the failure value −log 2. The scale is the same for a model and for seasonal naive on a task, so it cancels in s. It matters only for the MASE values reported and for the difficulty check.

Season length m by frequency: hourly 24, daily 7, business-daily 5, weekly 52 (or 1 if the training history is shorter than $3 \times 52$), monthly 12, quarterly 4, yearly 1. All 15 clusters have a frequency and one m. The five hourly series all use m = 24, including ENERGINET. Lag 168 is an alternative baseline and a gradient-boosting lag. It is the same rule for every hourly series, and it is not the MASE period. TREASURY is business-daily, so m = 5. These periods are hashed with the test plan. If a series file later shows a different sampling rate, the plan is re-hashed before any run.

| Cluster | Frequency | m | Basis |
| --- | --- | --- | --- |
| ENERGINET | hourly | 24 | DK1 gross electricity consumption (MWh). Same m as the other hourly series. |
| BFE | weekly | 52, or 1 if the history is shorter than $3 \times 52$ | Swiss hydro reservoir energy content (GWh, Sunday 24:00). |
| IRCEL, RIVM, GIOS, XVPCA | hourly | 24 | NO2 or PM10, one site each. Lag 168 is not the MASE period. |
| TREASURY | business-daily | 5 | Daily Treasury Statement, withheld individual/FICA taxes. Business days, so m = 5. |
| STACKEX, ARXIV | daily (UTC day, counted from events) | 7 | New questions on gis.stackexchange.com; eess.SP submissions including cross-lists, by submission date. |
| TOR | daily | 7 | Directly connecting relay users, all countries. |
| ZENODO, LYFT, MUENCHEN_RAD, WATERINFO_VL | daily | 7 | Stated in the bank. |
| FLUNET | weekly | 52, or 1 if the history is shorter than $3 \times 52$ | Stated in the bank. |

If the scale is below $10^{-8}$, including a constant series, recompute it with m = 1. If it is still below $10^{-8}$, drop the task. The dropped list is written and hashed before any run.

**Checkpoints with nothing to score.** Selection is best so far, so a checkpoint has something to score as soon as any valid model exists up to $t(c)$. If no valid model exists yet, the checkpoint gets the failure value $-\log 2$. A run with no completed iteration has one checkpoint, scored $-\log 2$. The registry records how often a checkpoint took the failure value, and how often a run had fewer than 5 iterations.

What we deliberately do not monitor: every inner round. Scoring every model at each of the T_1 inner rounds is too expensive, and rewarding the best D1_eval score along the way would encourage overfitting. Instead, the harness takes five snapshots (the first L1 iteration, the last, and 3 evenly spaced between them), each of all models built so far, and $J_{\mathrm{sel}}$ looks at those, which rewards speed to performance at a small fixed cost.

Luck at the model level. A framework builds many models, and one may look good on D1_sel by chance. Because the selected model is scored on D1_score, a window it was not picked on, its score is noisy but not biased upward: a model that was lucky on D1_sel is not lucky again on D1_score on average.

<a id="pj"></a>

### The framework score $J_{\mathrm{sel}}$

Why we need it. L0 needs one number per framework, and that number should reward efficiency under the budget, not one lucky final state. $J_{\mathrm{sel}}$ averages the five checkpoints, so it measures performance throughout the run. It is not a measure of the model a user would deploy at the end; that number is P, and it is secondary. At each checkpoint the harness selects on D1_sel and scores the selected model on D1_score. A failure at that checkpoint scores $-\log 2$. $J_{\mathrm{sel}}$ of framework i on a task set $\mathcal{T}$ is the mean over tasks of the median over seeds of the mean over the 5 checkpoints.

$$
J_{\mathrm{sel}}(i; \mathcal{T}) = \frac{1}{|\mathcal{T}|} \sum_{\tau \in \mathcal{T}} \operatorname{median}_{k}\left[ \frac{1}{|C|} \sum_{c \in C} s(\hat{m}(i, \tau, k, c); \mathrm{score}) \right]
$$

C is the set of checkpoints (five, or every iteration if the run completed fewer than five). Why this design. Averaging the checkpoints, from the first L1 iteration to the last, rewards a framework that is good early and stays good, and stops one lucky last iteration from deciding the score. Each checkpoint scores the best-so-far model, which is what the run had produced at that point. The checkpoints are counted in iterations, not in budget: a framework is judged on how good it is along its own run, and the budget is the hard cap that bounds that run. The trade-off is intended: a framework that becomes good only at the end is penalised. Selecting on D1_sel and scoring on D1_score keeps winner's bias out of each value. The median over seeds resists one lucky or broken seed. The cluster mean of the task scores is what later tests use.

Diagnostics shown next to $J_{\mathrm{sel}}$ in the report, for the selected model at the last L1 iteration. They help interpret $J_{\mathrm{sel}}$ but are not part of the election.

- **a — Overfit gap.** $s(\hat{m}; \mathrm{eval}) - s(\hat{m}; \mathrm{score})$: how much L1's own view of its model is too optimistic. It comes from luck (noise) plus overfit; see below how we separate them.
- **b — Selection gap.** $s(\hat{m}; \mathrm{sel}) - s(\hat{m}; \mathrm{score})$: the winner's bias of selecting on D1_sel, plus noise, read with the same separation.
- **c — Rank agreement.** Kendall agreement between the D1_eval and D1_sel rankings of a framework's models, computed within each checkpoint set (all models built up to $t(c)$), then averaged over checkpoints and over (task, seed) pairs with at least 3 models in that set. Averaging removes noise but not attenuation bias: the value is lower for frameworks whose models are similar, and that stays in the average.

Luck or overfit in a gap. Any score gap, such as the two gaps here or the gaps in the experiment, is luck (noise) plus a systematic part (overfit or selection bias). We separate the two like this:

- **1. The mean gap estimates the systematic part.** Overfit is a systematic bias, while noise averages to zero, so the mean gap over (task, seed) pairs estimates overfit.
- **2. The spread estimates noise.** The spread of the gap, seed to seed and across clusters (cluster bootstrap), estimates the noise.
- **3. Overfit is declared only when clear.** Only if the cluster-bootstrap 95% interval of the mean gap excludes 0.

<a id="ph"></a>

### Harness checks before scoring

Why we need it. A score only counts if the model is usable, can be rebuilt, and did not use data it should not have. How it works: before a selected model is scored on D1_score, the harness runs three checks on it. Any failure gives $s = -\log 2$.

- **1. Output validity.** Correct horizon, no NaN or infinite values.
- **2. Reproducibility.** The harness re-runs the saved model with the seed stored in the registry and compares its error with the logged error, under the rule below.
- **3. Temporal leakage.** The model receives data only through `fit` and `predict`. `fit` is called with data before the window. `predict` is called with values before the origin and with the timestamp of the origin, which is the clock of the issued forecast and not a series value. The model's process has no file or network access. The check confirms that the model read nothing else.

The budget is a guarantee, not a check. The harness enforces the hard cap so that going beyond it is impossible: the run is stopped at the cap, and only models already saved in the registry count.

Why a seed is not enough. A seed makes runs identical in theory, but in practice results can still differ, for four reasons:

- **a — Unseeded generators.** Python, NumPy, PyTorch, CUDA and data-loader workers each have their own random generator.
- **b — Non-deterministic GPU operations.** Parallel sums run in a varying order, and floating-point addition is not associative.
- **c — Environment differences.** Library versions, GPU type, thread count.
- **d — External API calls at prediction time.** For example an LLM, which is not reproducible even at temperature 0.

The rule:

- **a — Seed everything, deterministic mode on.** The LLM's seed is best effort (agents' interface), so this rule covers the models' own computation, not the agents' text. Seed every generator and turn on deterministic mode (`torch.use_deterministic_algorithms(True)` and the related settings).
- **b — Fixed environment.** Run in one pinned environment (a conda lock file, hashed with the test plan) on the same GPU type, RTX 3090, in one LXC container.
- **c — Stable performance, for all models.** A model fails ($s = -\log 2$) if its re-run error on D1_sel differs from the logged error by more than 5% (relative).
- **d — Exact equality is only recorded.** Whether predictions are bit-identical is written to the registry, but it is not a pass condition.

Why this design. What matters is that performance is stable, not that predictions are bit-identical. It follows the 15 Nov rule: models are scored exactly as L1 outputs them, and randomness that belongs to the model is allowed. One rule for every model avoids deciding case by case which models are allowed to vary. A failure value of $-\log 2$ makes a broken model count as a bad result, never as a missing one. It is the score of a model twice as bad as seasonal naive, in the same units as every other score.

<a id="p57"></a>

### Steps 5 to 7: report, eval, elect $L1^{*}$

Step 5, report. Why: L0 must learn which frameworks worked. How: $J_{\mathrm{sel}}(i; T_{\mathrm{train}})$, its diagnostics and the key interpretation mechanisms go into a report that becomes the context of the next L0 iteration. Output: T_train results only, fed back to step 2, until T iterations. After T iterations the output is the hand-over and L0's final report (below). The hand-over is the $n_E$ frameworks with the highest $J_{\mathrm{sel}}(i; T_{\mathrm{train}})$ among all frameworks the run evaluated, across all iterations; $n_E$ is fixed in the test plan (planning value 4) and is the same for every arm. Ties use the step 7 tie-break. Why the best of all iterations and not the last iteration: a researcher hands over the best framework they found, not the most recent one, and a later iteration can be worse than an earlier one. It also puts every arm under one hand-over rule (B.1). The ranking uses T_train scores L0 already received, so no held-out information enters it. Why this design: the report holds T_train results only. L0 never sees anything from T_eval, otherwise T_eval would stop being held out. The outer cap T is provisioned, and it is the same for every arm. L0 may stop early. It does not continue past the cap.

A risk: L0 can overfit D1_sel through the T_train feedback, by tuning frameworks until they look good on the D1_sel windows of the training tasks. The report holds $J_{\mathrm{sel}}$ and the two gaps (overfit and selection) on T_train. Safeguards: L0 only gets T_train results; the election happens on T_eval, tasks L0 never sees; we report the gap between $J_{\mathrm{sel}}$ on T_train and on T_eval across the outer iterations (RQ3); and D1_score is never used for selection.

Step 6, eval L1. Why: the final choice must be made on tasks the search never used. L0 adapts its frameworks to T_train over the iterations, so a framework can look good there by luck on those particular tasks; that is why frameworks are elected on T_eval, by $J_{\mathrm{sel}}$, not by a selection on D1_sel. How: the $n_E$ handed-over frameworks are frozen. There is no L0 update: this is one pass of the outer loop, not T more L0 iterations. Each of those frameworks then runs its full inner loop of T_1 iterations on T_eval, with the S independent seeds, exactly as in step 3. Then the same step 4 follows: models are selected on D1_sel among all models built up to each checkpoint (best so far), scored on D1_score, and aggregated into $J_{\mathrm{sel}}(i; T_{\mathrm{eval}})$. Output: $J_{\mathrm{sel}}(i; T_{\mathrm{eval}})$ for each handed-over framework. Why the full T_1, not one inner iteration: one iteration would rank frameworks on early output, would favour fast starters, and would drop 4 of the 5 checkpoints, so $J_{\mathrm{sel}}$ on T_eval would not measure the same thing as $J_{\mathrm{sel}}$ on T_train.

Step 7, elect $L1^{*}$. How: the rule is deterministic. Models have already been selected; now frameworks are elected. The protocol is a single real run: $L1^{*}$ is the handed-over framework with the highest $J_{\mathrm{sel}}$ on T_eval. This $L1^{*}$ is the output of L0. At the end of the run, L0 also writes a final report: its initial strategy, how it adapted, what L1 designs it tested, and what worked and what failed. That report is saved and hashed per run. It is written before the test phase, so it contains only T_train information. It is used for analysis only, in a qualitative section of the experiment; it never changes the protocol. In the experiment we repeat the protocol R times, and write $L1^{*}(r)$ for the elected framework of run r.

$$
L1^{*} = \operatorname{argmax}_{\text{handed-over frameworks } i} J_{\mathrm{sel}}(i; T_{\mathrm{eval}})
$$

Scores that differ by less than $10^{-6}$ are equal. The framework with the lower evaluation cost wins; if those costs are also equal, the earlier framework in the run's fixed order (iteration, then position in the iteration) wins. When frameworks are ranked rather than elected, ties use average ranks: two frameworks tied for 2nd both get 2.5. Why this design: no judgement call is left, and the same scores produce the same winner every time. $L1^{*}$'s eval score is optimistic because it is the best of several; the unbiased number comes later, from T_test with D0, in the experiment. This is the winner's bias of the argmax: picking the highest of several noisy $J_{\mathrm{sel}}$ scores also picks the luckiest.

<a id="tp"></a>

### The test plan, written once before any run

Why we need it. The experiment will produce many numbers. If we could choose a metric, a statistical test or an arm after seeing D0, we could pick whatever looks best (multiple testing, or tuning to the test period). So everything that touches D0 is decided first. This is methodology, not a step of the experiment's run order.

How it works. Once the smoke test has measured cost, and before the experiment, we write the test plan and hash it. It fixes every run, task, seed and measure: the arms, R, S, the provisioned iteration cap I, the hand-over size $n_E$, the caps on the three budget resources and the CPU allotment, the folds and the cluster groups, the season lengths, the pinned LLM and its training cutoff, the failure multiplier, the gradient-boosting grid, the test-phase runs, the primary metric $J_0$ and the secondary metric P (both defined in B.1), and the statistics (cluster bootstrap and one-sided sign-flip, B.2 and B.3). One primary comparison is declared in advance, and its direction with it: L0 higher than independent sampling on $J_0$, out of cluster. The sign-flip for that comparison is one-sided. Secondary arm comparisons, L0 against no-feedback and L0 against ADAS if ADAS is run, are one-sided in the same direction and Holm-corrected as a family. The primary test is not in that family. RQ4 is the mechanism plot, not a pointwise test. RQ2 and RQ3 are diagnostics. Why this design: after the hash no choice is made after seeing D0. The smoke test and the pilot may raise S or R, and may leave ADAS out. They may not change the comparison or its direction.

<a id="st"></a>

## Smoke test

Why we need it. A full experiment is expensive, and a broken pipe found late wastes all of it. So before launching, we run a small version of everything and test each guarantee the protocol relies on. How it works: each row is one thing we run, what it tests, and what counts as a pass. The smoke test checks that everything works end to end, and measures the two numbers the budget depends on: e, the GPU minutes to evaluate one candidate on one seed across the training tasks, and the LLM tokens per L1 run. Why this design: every row targets one rule of the protocol. The smoke test does not choose the claim. It tells us whether R = 8, S = 3 and I = 10 still fit.

| What we run | What we test | Pass criterion |
| --- | --- | --- |
| Seasonal naive fitted on all tasks | The MASE scale, and the drop rule | Scale at least $10^{-8}$ after the m = 1 fallback, or the task is on the hashed drop list. Seasonal naive scores 0 on every kept task |
| Window split and origins | Origin counts per window, structural gaps and disruption periods | At least 10 origins in D1_sel on every kept task; counts match the origins table; no scored origin inside a declared disruption period |
| Same configuration, same seed, twice | Determinism of s | $|\Delta s| < 0.01$ on every task |
| S seeds on the smoke-test tasks | Seed noise against the effect the plan can detect | $\mathrm{SD_{seed}}/\sqrt{S} \le \mathrm{MDE}/2$ (corrected 10 Dec, [D-1](#dev)). If it fails, raise S before the plan is hashed |
| Tiny end-to-end run (R = 1, a tiny B_run, 2 frameworks, 2 tasks, S = 3) | The whole pipeline, including checkpoint saves | Registry entries at every checkpoint, scores, $J_{\mathrm{sel}}$ and a report are produced |
| Sandbox probe | L1's access to data and network | Run as the agent user: L1 cannot read D1_sel, D1_score or D0; no network except the LLM endpoint |
| LLM endpoint from the container | Latency, error rate and the parallel-request limit of Model Studio (Singapore) from the lab network | About 50 calls in parallel succeed at a usable latency; otherwise the parallelism and the schedule in B.6 are revised before the plan is hashed |
| A deliberately over-budget framework, once per resource (tokens, GPU, a CPU-heavy grid on many cores) | The budget cap on each of the three resources, and the CPU allotment | Stopped at each cap; only models already saved count; the CPU-heavy grid never uses more than its allotted cores |
| Re-run a sample of selected models, including known stochastic ones, under the reproducibility rule | How many models fail the 5% rule, and whether exact equality holds on our GPUs (recorded only) | Failures counted and listed; the rule itself is unchanged |
| A deliberately broken model | The failure path | It gets $s = -\log 2$ |
| Report generation | Report content, including L0's final report | No T_eval or D0 information in L0's reports; the final report is saved and hashed |
| Registry retrieval | Every model and framework retrievable by run, step, framework, task, seed and checkpoint | Lookup succeeds and the hash matches |
| Outer iterations under the cap | How many outer iterations fit in the provisioned cap, and how often a run completes fewer than 5 | Cap recorded; short runs reported. The cap is not raised or rewritten to manufacture a curve |
| Cost measurement | e, the LLM tokens per L1 run, the CPU core-seconds per L1 run, the harness's own CPU time for refitting and scoring, wall-clock per L1 run, and the API rate limit | Logged; they replace the assumptions in the B.6 table |

The sizing sequence, in this order. The smoke test cannot be skipped. It does not set the claim, the arms, or the metric. The plan is hashed only after the determinism check passes and both power checks pass.

1. **Smoke test.** The tiny end-to-end run: everything works. Measure e and the LLM tokens per L1 run, and replace the assumptions in B.6. T in the rest of this page stays the outer-iteration cap. Determinism: the same configuration with the same seed, run twice, passes if $|\Delta s| < 0.01$ on every task. GPU nondeterminism can move a score by a little; that tolerance is the allowance. Also compute $\mathrm{SD_{seed}}$, the standard deviation across seeds of the cluster-level score.
2. **Pilot, the power check for R.** One fold, about 5 runs of L0 and about 5 of independent sampling, scored only on T_train with $J_{\mathrm{sel}}$. It never uses T_eval or D0, and it is discarded. It estimates $\sigma_{\Delta}$, the standard deviation of the cluster-level paired differences, and $\mathrm{SD_{run}}$, the standard deviation of a cluster-level score across runs. It also measures whether the feedback carries a signal: the spread of $J_{\mathrm{sel}}$ on T_train between the frameworks of one iteration, against the spread of the same framework across seeds. If the first is not clearly larger than the second, L0 is learning from noise; the plan is still hashed as written, a null RQ1 is expected, and B.7 is the paper's lead result. This is recorded before the hash, so the reading cannot be chosen after D0. $\mathrm{MDE} = 0.65 \times \sigma_{\Delta}$, the planning effect from B.6, in the pilot's units. The pilot may not change the metric, the space, the direction, or the arms.
3. **Raise S or R until both gates pass.** Seeds pass if $\mathrm{SD_{seed}}/\sqrt{S} \le \mathrm{MDE}/2$ (corrected 10 Dec, [D-1](#dev): L0 and the election see the result of S seeds, not of one); otherwise raise S, using the budget formula, and remeasure $\mathrm{SD_{seed}}$. Runs pass if $\mathrm{SD_{run}} / \sqrt{R} \le \mathrm{MDE}/2$ at the planned R; otherwise raise R the same way. The target remains R = 8, S = 3, I = 10, and the floor remains R = 3, S = 3. Neither gate may be waived to fit the budget. After each change to S, recompute $\sigma_{\Delta}$, MDE, $\mathrm{SD_{seed}}$, and $\mathrm{SD_{run}}/\sqrt{R}$ on the pilot summary; do not judge the seed gate on $\mathrm{SD_{seed}}$ alone if election or $D(g)$ moves. Keep a hashed framework archive so new seeds need only new L1 runs on the same frameworks, not a new L0 search.
4. **Hash the test plan** with that R and S, the pinned model, and its cutoff.
5. **Experiment.** The full runs and the test phase, only after the plan is hashed.

<a id="dev"></a>

**Deviations recorded before the hash.** Written 10 Dec 2026, after the M7 pilot and before the test plan is hashed or the search starts. Nothing from T_eval, T_test or D0 had been seen.

- **D-1. Seed gate corrected to $\mathrm{SD_{seed}}/\sqrt{S}$.** The gate was first written (27 Nov) as $\mathrm{SD_{seed}} \le \mathrm{MDE}/2$, the spread of one seed. Its stated purpose is that L0 must not learn from noise (M7), and what L0 and the election see is $J_{\mathrm{sel}}$, a median over S seeds. Its own remedy, "raise S and remeasure", only works for a quantity that falls with S, as does the 4 Dec plan to add seeds one at a time. No document gives a reason for the single-seed form; it is treated as a specification error. The correction uses the standard error of the mean over S seeds; the median J_sel actually uses is noisier (about 0.67 × SD_seed at S = 3, against 0.58), so the corrected gate is, if anything, lenient. **Effect on the pilot: none on the verdict.** SD_seed/√3 = 0.185 against MDE/2 = 0.072: the seed gate still fails, by about 2.6×.
- **D-2. The search runs at S = 3 with the seed gate failed.** Decision by Tim, 10 Dec 2026. This waives a gate, which step 3 forbids; it is recorded here as a deviation, not as a pass. Reason: the project must produce results by its end date, and S large enough to pass (about 20 at the corrected gate) does not fit the budget or the schedule. Consequences fixed now, before the hash: (1) the paper states that the seed gate failed, with the numbers above; (2) the pilot's signal reading stands (ratio 0.74 < 2): L0's feedback is not clearly above seed noise, a null RQ1 is expected, and B.7 is the lead result; (3) RQ1 is still tested and reported as declared, and no reading of it may claim the design was powered for seed noise; (4) no gate, S, R or temperature is changed after this point.

Written 17 Dec 2026, decisions by Tim, still before the test plan is hashed or the search starts. Nothing from T_eval, T_test or D0 had been seen.

- **D-3. The pilot's sizing numbers were measured with a scoring shortcut.** The M7 pilot scored each checkpoint with the L1 run's final model, not with the best model so far on D1_sel. Every pilot number above (σ_Δ, SD_seed, SD_run, the signal ratio) and in D-1 and D-2 was measured that way, at I = 10 and with GPUs visible. The search and the test phase use the protocol rule (step 4). This is a disclosure; it changes nothing in the experiment. The paper states it beside the failed seed gate.
- **D-4. n = 4 and I = 5, the same for every arm.** The runner, like the pilot, writes n = 4 frameworks in every outer iteration and runs every provisioned iteration; L0 cannot choose n or stop early. I is 5, down from the target of 10, so that all work ends before access to the machine ends (D-7). Five is the minimum that gives RQ4 its five points (one per iteration). n_E stays 4. The pilot ran at I = 10 and was not re-run: its run-to-run spread is almost all seed noise (the median of 3 seeds alone gives about 0.21 of SD_run's 0.20), so I should barely move it, but the run gate passes by only 0.001 and that margin was measured at I = 10. B_run follows the B.6 formula at I = 5: 360 L1 runs, 22,420,000 tokens, 470,160 CPU core-seconds.
- **D-5. Stricter readings for B.7 (1).** "L0 is more efficient" is read only when RQ1 is settled (B.3: the sign-flip passes, the two-level interval excludes 0, and the three fold means are positive). "No gain of δ or more" is read only when both the one-level and the two-level one-sided 95% upper bounds are below δ. δ stays log 1.05. Reason: with 15 clusters the one-level bootstrap is too narrow (B.2), and under the expected null the "rules out" reading is the one most likely to be claimed. The plan states in advance the expected upper bound (about 0.094 above the mean on the pilot's scale) and the outcome probabilities.
- **D-6. CPU only.** The search and the test phase run with no GPU visible to any L1 run or model. The pinned "RTX 3090" environment of the harness checks becomes "CPU only, same container". Reason: access to the GPUs ends on 25 Dec, and a change of hardware part-way would fall unevenly on the arms (independent sampling runs after its paired L0 run) and on the reproducibility re-run. Measured GPU use was about 8.5 GPU-seconds per L1 run. The GPU cap stays at its B.6 value; with no GPU visible, GPU spend is 0 and the cap never binds.
- **D-7. Schedule and fallback.** All work (search, freeze, test phase, the one D0 batch, the copy off the server) ends by 24 Dec 2026, 00:00 CST; access ends on 25 Dec. This supersedes the 25 Dec end date of the 10 Dec note. The search runs fold by fold; each fold is frozen when its runs end, and its test-phase L1 runs (D1_train and D1_eval only) start then. D0 is still scored once, in one batch, after the last fold. If fold 3's search cannot finish by 22 Dec, 12:00 CST, fold 3 is dropped whole and RQ1 is computed on the 10 clusters of folds 1 and 2 (2¹⁰ sign patterns); the paper reports the cut. A cut inside a fold is not allowed, because it would fall on independent sampling, which runs last.


Written 22 Dec 2026, decisions by Tim (design choices C1 to C5, budget and timing approved that day), before test plan v2 is hashed or the rerun starts. What had been seen: the M9 search's results on D1 of T_train and T_eval (the search ran 19 to 20 Dec), and nothing of the test phase. No test-phase L1 run was made, no fold was frozen, and D0 was never opened. The rerun uses the same tasks, windows, folds, arms, R, S, I, n, n_E, model and temperature.

- **D-8. The search is rerun in full on a corrected L1 harness ("v2").** The M9 search ran on an L1 harness whose interface hid basic facts from L1: missing values arrived as None without notice, an undisclosed import allowlist blocked the standard library, common builtins were missing so every class statement failed, feedback gave only the exception class, and L1 saw only 500 characters of its own previous answer. As a result, 63.5 % of 27,105 L1 runs produced no valid model: about 50 % failed even on gap-free tasks and 83 to 91 % on tasks with missing values. A whole-path audit (22 Dec) found further faults that would have made any rerun invalid too, in particular that model code could reach the full series through the interpreter's call stack. The M9 search is kept as a record and is not analysed. The rerun changes only the harness, the prompts' description of it, and the records kept: (1) one harness for the check, selection and scoring, with the standard library modules, builtins, module or name in import and name errors, and the latest answer kept whole; (2) L1's system prompt states the real history interface, the 60 s limit for one fit plus its predictions, the 2 cores and 4 GB, and that scoring refits twice; (3) fit and predict are seeded; (4) L1 receives a short summary of its fit data: length, share missing, minimum, mean and maximum, with no values (C1); (5) L0's report adds, per framework, the share of runs with a valid model, the three most frequent error labels and the stop reasons, for the L0 arm only; the no-feedback arm stays score-free (C2); (6) each fit and predict runs on its own thread with a sliced copy, so no frame it can reach holds later values, and a static scan refuses frame, memory, file and interpreter handles; a launch gate checks the firewall, the agent user and the file permissions before every launch (C3). This isolation is inside one process and is not a proof: the paper states that submitted code ran on an isolated thread with sliced copies, after a static scan for frame, memory, file and interpreter handles, and that every submitted model passed that scan (checkable from the recorded code). The no-leakage statements of B.1 and the sandbox section are read with this qualification; (7) L0's context states the real framework interface (`run_l1` only, called once), that n is fixed, and the real limits; (8) failed code and short error details are recorded per iteration, and failure rates are reported beside J_0 per arm, cluster and window, as section 9 of the test plan already promised. The test phase uses the same harness (C4), so the earlier proposal to keep the search on v1 is withdrawn. **Effect on the sizing:** the pilot that fixed σ_Δ, SD_seed, the gates and the power table ran on the old harness, where half of all runs failed. These numbers are kept as hashed, with this caveat. They are not re-estimated, because the gate pilot (D-9) has one run per arm and cannot estimate them. The realised spreads are reported after the search as descriptive figures only. **Effect on the schedule:** D-7's end date becomes 25 Dec 2026, 00:00 CST (the day access ends), and the fold-3 fallback is decided on 24 Dec 2026, 12:00 CST.
- **D-9. A gate pilot opens the search, and its runs count.** Before any further spend, the rerun starts with only run 0 of each arm in fold 1 (about 1,080 L1 runs), on the real run root under the launch lock, and then stops (C5). The search continues only if, on that pilot: at least 70 % of L1 runs end with a valid model on every gap-free task and at least 50 % on every task with missing values; seasonal naive and HW-1, written as L1 code, pass the check, selection and scoring on the D1 data of all 15 tasks; ScoreTimeout stays under 2 % of scored models; no single harness error label (an import, name, refusal or invalid-output label) exceeds 10 % of failed iterations; the median L1 run uses at most 45k tokens; and the sandbox probe passes. If it passes and the code is unchanged, the same launch continues on the same root, and the three pilot runs are the first runs of fold 1. They are not repeated, because nothing in them depends on the gate's outcome. If it fails, the runs are discarded, the root is set aside, and any code change is a new deviation before a new lock. During the search, the search is stopped and Tim is told if any task's valid-model rate falls 15 points under its pilot rate over its last 100 runs.
- **D-10. The end date moves to 25 Dec 2026, 18:00 CST, and the fold-3 fallback to 25 Dec 2026, 06:00 CST.** On 23 Dec the plan v2 render refused R = 8: with the inner loop measured at 128.6 s in the v1/v2 replay (D-8), the search (25,920 L1 runs plus about 2,880 RQ4 runs on T_eval) and the test phase (about 7,000 L1 runs) need about 36.5 hours at 35 in parallel, and only about 30 hours were left before D-8's end date. Tim confirmed on 23 Dec that access to the machine lasts through 25 Dec, so the end date moves to 25 Dec 2026, 18:00 CST (search, freezes, test phase, the one D0 batch and the copy off the server). The fold-3 fallback keeps D-8's 12 hours before the end and is decided on 25 Dec 2026, 06:00 CST. Nothing else changes: R = 8, S = 3, I = 5 and all three folds are kept, R is not lowered after the hash, and no run had started on the v2 root. This supersedes the schedule sentence of D-8.
- **D-11. The first gate pilot failed; two intake faults are fixed and the gate pilot is repeated on a new root.** The D-9 gate pilot of 23 Dec (root `m9b-runs`, plan v2, TEST_PLAN_HASH 15be7db8…) failed: 7 of 10 tasks were under their valid-model floor. The diagnostic found two faults of ours, not effects of the arms. (1) 2,442 of 2,830 failed L1 iterations were code that defined fit and predict as methods of a class but not as top-level functions; the harness refused it with a bare ValueError, so L1 was told only "ValueError" and could not correct it, and the gate did not count it as a harness error. It now has its own label (`no_fit_predict`) with a hint, and L1's system prompt says that a class alone is not enough. The gate reports it on its own line (failed iterations, and runs that never recovered from it) but does not gate on it: D-9's list of harness labels is unchanged, because a first attempt with a class is common and would fail the 10 % share by construction, while a run that never recovers is already caught by the valid-rate floors. (2) From its second outer iteration on, the no-feedback L0 closed each prompt with the line "config.yaml:", the label under which the earlier frameworks were shown to it, instead of the `<<<CONFIG>>>` marker; the parser then accepted each framework with an empty prompt and an empty config, so all 16 frameworks of iterations 2 to 5 were the same empty framework. Earlier frameworks are now shown in the same block markers L0 must write, the line "config.yaml:" is read as the marker, a block with a missing marker or an empty prompt and a framework identical to another of the same iteration are turned back with the reason (the existing retry note), for every arm, and the gate fails on an empty prompt or a duplicate inside an iteration. L1's system prompt also notes that pandas 3 has no fillna(method=...). Nothing else changes. The failed pilot's runs are discarded as D-9 requires: they are not analysed and do not count; root `m9b-runs` is kept as a record. The gate pilot is repeated with the same thresholds on root `m9c-runs` under plan v3. The same parser and history format were used in the M7 pilot that fixed the sizing; whether any M7 framework had an empty prompt is checked and reported with the D-8 sizing caveat.

Fixed at the same time, as additions rather than deviations: RQ4 is summarised by one pre-registered contrast, (last point − first point) for L0 minus the same for no-feedback, with a cluster-bootstrap interval, described and not tested; the hand-over is described per arm by the outer iteration each handed-over framework came from and by the drop of the four from T_train to T_eval (which mixes winner's bias and the change of tasks, so it is read only between arms); a method card per framework (a post-hoc summary of its model search, written by the pinned LLM at temperature 0 from a fixed prompt, plus counts from the registry) is exploratory; the test-phase runner (M11) is specified in the plan, rehearsed, and hashed into its own lock before D0 is opened. Independent sampling stops on the paired L0 run's spend on any one resource, or on B_run; it has no framework cap. Superseded by these entries: the 19 Dec and 25 Dec end dates, "the largest R that fits is 6", the 4 Dec seed-remeasure note, and I = 10 as the provisioned cap.

<a id="b"></a>

## Part B. The experiment

<a id="b1"></a>

### B.1 Claim, arms, and the test phase

The experiment tests the claim. It runs each arm R times, elects one framework per run with the protocol, and scores that framework on clusters the search never used. Part B does not change how a single search elects. It adds the other arms, the sealed test, and the three roles above (primary, mechanism, diagnostics).

The question is about data sources the search never saw. A whole cluster goes to one bank, so no test task shares a publisher, system, or inputs with a training task. Within-cluster transfer is a different question, and this experiment does not ask it.

Three arms. Each one elects with steps 1 to 7, with the same S and the same pinned LLM, and runs are paired by shared seeds. Budgets are matched in cost, not in iterations: the cost cap B_run (LLM tokens of L0 and L1, GPU-seconds and CPU core-seconds) is the same for every arm, and L0's own reasoning tokens count against L0's cap. L0 and no-feedback also share the provisioned iteration cap I. Independent sampling spends the cost the paired L0 run actually spent, on all three resources. Each arm's spent cost and its number of evaluated candidates are reported.

| Arm | How its frameworks are produced | Role |
| --- | --- | --- |
| L0 with feedback | The protocol as written. | The method. |
| No-feedback | The same agent, the same interface, the same caps. It sees the frameworks it wrote at earlier iterations, but never a score or a report. The scores are the only thing removed. | Mechanism (RQ4). Holds the action space and the iteration fixed. |
| Independent sampling | The same LLM writes each framework independently from the same initial context, with no history and no scores, until the cost of the paired L0 run is spent. Called "random search" in earlier drafts and in related work; it is repeated independent sampling from one prompt, not a random draw from a declared space. | Primary comparator (RQ1). |

What each arm sends to election. The output of a method is what a real researcher using it would hand over. A researcher hands over the best frameworks they found, so every arm uses one rule (step 5): it sends the $n_E$ frameworks with the highest $J_{\mathrm{sel}}$ on T_train among everything it evaluated, across all its iterations, with $n_E$ fixed in the test plan (planning value 4). The harness computes $J_{\mathrm{sel}}$ on T_train for the no-feedback arm too; it uses it for this ranking and never shows it to the agent. The election on T_eval (steps 6 and 7) is then the same for every arm. Why one rule: a hand-over that differs between arms (for example the last iteration for L0, the best of all for independent sampling) would be a confound in the primary comparison.

Equal cost is that contract. The three arms form a ladder on one LLM. Independent sampling is the LLM's prior alone, with selection by the harness: independent samples, best picked on T_train. This is the baseline that matched meta-search in earlier work (Gideoni, Risi and Gal 2026). No-feedback adds iteration with memory but no scores. L0 adds the scores. L0 against independent sampling asks whether guided search beats independent sampling at the same cost. L0 against no-feedback asks whether the feedback, rather than iterating or the number of tries, is what moves the score.

ADAS (Hu, Lu and Clune, ICLR 2025), evolutionary top-k search, AIDE and BOHB are not in the experiment. The budget carries three arms, and the comparison of ADAS with random sampling has been made before (Gideoni, Risi and Gal 2026).

**Absolute reference.** Seasonal naive is the denominator of s. s = 0 is that baseline, not a result. The absolute reference is one pipeline, gradient boosting, fit separately on each task. Its grid point is chosen by fitting on D1_train and scoring on D1_eval only; no choice looks at D1_sel, D1_score or D0. The chosen pipeline is then fit and scored by the harness exactly like a submitted model (refit once per window). The harness reports its s on D0 beside $J_0$. It is not an arm and it enters no test. We use a tree rather than an N-BEATS or PatchTST pipeline because a tree fit on this task has no pretraining corpus. It is the denominator of the log-gap ratio below and the control in B.7's period gap.

**Zero-search reference, HW-1.** One hand-written framework, the pipeline a careful practitioner would write without any search. It is pure code with no LLM calls, T_1 = 6, and each iteration resubmits the current top 3:

1. Naive, seasonal naive and drift.
2. ETS (damped trend chosen by AICc) and Theta, plus MSTL with periods 24 and 168 on hourly series.
3. Direct ridge on lags and calendar features, over 13 values of alpha.
4. LightGBM on the same lags and calendar features, over a grid of 8 configurations.
5. Rank everything on D1_eval and build a median ensemble of the top 3.
6. Submit that same ensemble, built again from the same D1_eval ranking. The harness refits it once per window, like any model. The ranking is not recomputed on any other window.

It is run in the test phase only, on every test task with S seeds, and scored with $J_0$ and P like the elected frameworks. Its checkpoints follow the same iteration rule: with T_1 = 6, iterations 1, 2, 4, 5 and 6. It needs no R, because no search produces it. It is hashed before the pilot; any change becomes a new version in the deviations log. It is a descriptive reference, not an arm, and it enters no test, so $J_0$ against independent sampling stays the single primary comparison. It answers the first reviewer question: does any search beat not searching? It costs test-phase runs only. The gradient-boosting reference stays beside it: it is one fixed model, which the log-gap ratio and B.7 need, while HW-1 is a whole framework.

The gradient-boosting pipeline is fixed, so a reviewer can see it was not tuned more loosely than the frameworks.

- **Model.** LightGBM, one direct model per horizon step, L1 loss, seed 0.
- **Lags.** 1, 2, 3, m, and 2m. Hourly series (m = 24) also use lag 168. That lag is an alternative baseline. MASE still uses m = 24 on all five hourly series.
- **Calendar.** A linear time index. Hour of day when the series is finer than daily, day of week when it is finer than weekly, month of year when it is finer than yearly. These three are the clock time of the forecast origin, the first step being predicted, read from that origin's datetime. They are known when the forecast is issued. Each direct model is for one horizon step and sees this same origin clock: the hour of step h is the origin hour plus h, so the feature does not need the value being predicted. Two Fourier harmonics of the seasonal period m, and two of the year, taken from the integer time index. If the origin has no datetime, hour, day of week and month are the constants 0, 0 and 1. That fallback is fixed, not tuned. This list, lags plus calendar, is the whole feature set for the gradient-boosting reference and for HW-1's ridge and LightGBM. There is no rolling-mean column.
- **Grid, eight points.** num_leaves in {15, 31}, learning_rate in {0.05, 0.1}, n_estimators in {200, 500}. min_child_samples = 20, subsample = 0.8, colsample_bytree = 0.8. For each task the harness keeps the point with the best mean s on D1_eval. A tie within $10^{-6}$ goes to fewer trees, then the lower learning rate, then fewer leaves.

Beside $J_0$ we also report, as a description and not as a test, the share of the log-gap to this reference that the framework closes: $s(\mathrm{framework}) / s(\mathrm{GBM})$. The naive score is 0, so that ratio is the fraction of the way from seasonal naive to the tree. It is computed only on tasks where the tree beats seasonal naive by at least 5% in MASE, $e(\mathrm{GBM}) \le 0.95 \, e(\mathrm{base})$. That cutoff is pre-registered. Tasks that miss it are counted and left out of the ratio.

**Why foundation models are out.** Pretrained forecasters (Chronos, TimesFM, Moirai, and models of that kind) are excluded. Their pretraining corpora overlap these public sources. The D0 seal does not touch weights that already saw the series. A win or a loss against them would mix search quality with memorization. Leaving them out limits external validity: the result does not say whether the elected framework beats a foundation model. That is a deliberate trade-off.

**What the seal does not cover.** D0 stops the protocol from fitting on the test period. It does not stop the LLM from having learned these sources in pretraining. The series are public and old: ENTSO-E-style energy data, arXiv counts, FluNet, bike counts, and the others. Two leaks, kept separate:

1. **The history before D0.** The model can know the publisher, the seasonal shape, and past shocks, and that knowledge can enter the frameworks L0 writes. This inflates absolute skill. It does not by itself favor one arm over another, because all three arms call the same pinned model, for L0 and for L1. It does favor every arm over the gradient-boosting reference, which is fit only on D1_train. B.7 measures part of it (the period gap). We say so when we read the absolute level. We do not claim that level is what a model ignorant of these publishers would score.
2. **D0 itself.** If the pinned model's training cutoff is on or after 2025-07-01, the test window can sit inside the training data, and $J_0$ is not a prospective score. The gate: the published training cutoff must be strictly before 2025-07-01. It applies to every LLM that touches the data, L0 and L1 alike. We record the model id, the cutoff, and the vendor URL in the registry. A missing cutoff fails the gate. Browsing and web search stay off.

**The pinned model.** `deepseek-v4-flash-0731`, served by Alibaba Model Studio (Singapore). DeepSeek's own API only offers a moving alias, which had already switched to V4.1, so it cannot pin a version; the dated snapshot on Model Studio can. Its training cutoff, in DeepSeek's official wording in its EU public summary of training content (https://cdn.deepseek.com/policies/DeepSeek_Template_for_the_Public_Summary_of_Training_Content_for_GeneralPurpose_AI_model.pdf), is "some data collected approximately no later than May 2025": about one month before D0 starts on 2025-07-01. That quote and URL are what the registry records. The same snapshot is used for L0 and L1 in every LLM arm.

Contamination is prevented at three levels.

1. **The model's knowledge.** Its cutoff is earlier than D0's start. The version, temperature and prompts are pinned and hashed, and the test phase runs soon after the search, before the provider retires the snapshot.
2. **Access.** The agents run as a separate sandboxed user. Their only network access is the LLM endpoint, with no web or search tools, and the only data they can read is a hashed, read-only snapshot from before the cutoff. L1 can never read D1_sel, D1_score or D0.
3. **The tasks.** The contamination rule of the task bank excludes any series that has a competition, a benchmark or published forecasting work. That limits what the model can have memorised about these series before its cutoff.

The statistical unit is the cluster, and there are 15. More seeds or repeats do not add clusters. They only make each cluster's estimate less noisy. The budget and the minimum detectable effect are in B.6.

The test phase. How: after all R runs of every arm and fold finish (the freeze), the elected frameworks $L1^{*}(r)$ and the frameworks $L1^{*}(r, t)$ needed for the mechanism plot are saved as fully re-runnable objects: code, prompts, pinned LLM version, temperature, budget and environment lock file, all hashed. The test plan, hashed after the smoke test and before the experiment, fixes every run, task, seed and measure. Then the test phase runs once, soon after the search, before the provider changes the pinned model.

1. **Finish all R runs.** For every arm and fold; each run ends with its elected framework $L1^{*}(r)$.
2. **Save frameworks as re-runnable objects.** Code, prompts, pinned LLM version and its training cutoff, temperature, budget, environment lock file; all hashed.
3. **Run each arm fresh on each test task.** Full budget, S independent seeds, as in step 3 of the protocol: D1_train and D1_eval only for L1. Score the gradient-boosting reference on the same tasks.
4. **Select and score.** Selection on D1_sel at the checkpoints, exactly as in the protocol; scoring on D0. D1_score is scored only for the diagnostics. The harness computes D0 scores in one batch; only Tim sees them.
5. **Read the results in order.** RQ1, then the RQ4 curves, then the diagnostics. The formulas are below.

The test-phase metrics. Why: in the test phase we no longer elect a framework. We measure the framework an arm delivered. How: in each run r, each arm is run fresh on each test task $\tau$ with the full budget and S independent seeds. For every seed k and each of the 5 budget-fraction checkpoints c, selection on D1_sel gives one model $\hat{m}(i, \tau, k, c)$, exactly as in the protocol. Here i is the framework the arm elected in run r.

Primary metric (RQ1): framework performance $J_0$. It is the protocol's $J_{\mathrm{sel}}$ formula with D0 replacing D1_score as the scoring window, so it measures a framework the way the protocol does: the average of the five checkpoint scores, which is efficiency under the budget, not final quality. It is the same formula for every arm. First one value per task, then the mean over the tasks of a cluster. A failed checkpoint scores $-\log 2$.

$$
J_{0}(i; \tau) = \operatorname{median}_{k}\left[ \frac{1}{|C|} \sum_{c \in C} s(\hat{m}(i, \tau, k, c); 0) \right]
$$

$$
J_{0}(i; g) = \frac{1}{|g|} \sum_{\tau \in g} J_{0}(i; \tau)
$$

The number that enters the test is the unweighted mean of $J_0(i; g)$ over the test clusters. A cluster with more tasks does not count more than a cluster with one. One primary comparison is declared in advance, in the hashed test plan: L0 against independent sampling on $J_0$, one-sided, L0 higher. Why $J_0$: the arms are compared on the same scale the protocol elects on, with the seeds kept independent through the median, and with no model picked after the fact.

Secondary metric: model performance P. For each seed k, $m^{*}(i, \tau, k)$ is the best model on D1_sel among all models that seed built, which is the model $\hat{m}(i, \tau, k, \mathrm{last})$ at the last checkpoint. The task value is the median over seeds of its score on D0. The reported P is then the mean inside each cluster and the unweighted mean over clusters, the same aggregation as $J_0$.

$$
P(i; \tau) = \operatorname{median}_{k} s(m^{*}(i, \tau, k); 0)
$$

Why P: the last models are what a user would deploy. P is $J_0$ restricted to the last checkpoint. A failed last model still scores $-\log 2$. P is reported next to $J_0$ and is not a second test. D1_score is still scored in the test phase, but only for the diagnostics.

How $J_0$ and P are read together. $J_0$ evaluates the framework: the method a search delivers, which turns a budget into models. It reaches the framework only through the models it produces along its run, so it measures the framework's output from first iteration to last, not its design. P evaluates the last model only, the one a user would deploy. P sits beside $J_0$ in the main results table of the paper, not in the appendix. If they disagree, the disagreement is reported and read: L0 ahead on $J_0$ but not on P means L0's frameworks get to good models sooner, not to better ones; the reverse means they end better but start slower.

Why this design. Saving frameworks rather than piles of models keeps storage small and makes the test a true re-run of what a user would get. A hashed plan means no choice is made after seeing D0. Running soon after the search keeps the LLM the same. Previously built models are never scored on D0: every D0 score comes from a fresh run in the test phase.

> **The seal rule.** D0 scores are computed only in the test phase, in one batch, by the harness. Nobody, L0 and L1 included, sees any D0 number before that, and we make no design change after Tim opens them. Only Tim sees D0.

Luck in the experiment. With many models, frameworks and tasks, some results will look good by chance. The experiment handles this as follows.

- **1. Honest score.** D0 of T_test is the score of $L1^{*}$: nobody used those tasks or that period to search or to elect. The pretraining paragraph above is the remaining leak.
- **2. The comparator is independent sampling.** Same election rule, same evaluation budget, no LLM. Beating it is RQ1.
- **3. Diagnostics, not extra tests.** The election gap against independent sampling, and the train/eval/test gaps, are reported so a reader can see whether RQ1 is an artifact. They are not further claims (B.5).
- **4. Stability.** The three folds are three replications. A result that changes sign across folds is not a result.
- **5. The sample is 15 clusters.** Anything smaller than the minimum detectable effect in B.6 is unresolved.

<a id="b2"></a>

### B.2 Clusters and folds

The problem. Tasks from the same publisher or physical system share structure: the same sensors, the same seasonality, the same economic shocks. This causes two errors. First, if a sibling of a test task is in training, the "new" task is not really new, and generalisation is overstated. Second, results on sibling tasks are correlated, so counting tasks overstates the sample size and makes intervals too narrow.

The solution, part 1: clusters. We group related tasks into clusters (rule v4(i): same publisher or instrument network, same physical system, or one task built from the other's inputs). We write g for a cluster and G for the number of clusters. Whole clusters are assigned to T_train, T_eval and T_test, never split. A test task shares no cluster with a training task. That is what "data sources it never saw" means in the claim.

The solution, part 2: folds. With only a few clusters per bank, one split wastes data and depends on the luck of which clusters land in T_test. So we rotate. Only the 15 primary clusters of the locked task bank are used (listed in B.2a). Clusters with higher contamination risk are excluded. There are 3 folds and these 15 clusters in three groups of 5 (A, B, C). In each fold one group is T_train, one is T_eval and one is T_test, rotating so that every cluster is a test cluster exactly once. Each fold is a completely separate copy of the experiment, with its own R runs: no framework, log or memory passes between folds.

| Fold | Group A | Group B | Group C |
| --- | --- | --- | --- |
| 1 | T_train | T_eval | T_test |
| 2 | T_test | T_train | T_eval |
| 3 | T_eval | T_test | T_train |

How this solves the problem. No test cluster has a sibling in training, so generalisation is measured honestly. And the unit of inference is the cluster, not the task: we compute one value per cluster and do statistics over clusters. Pooled over the 3 folds, every RQ that uses T_test has G = 15 cluster-level values, not 5. The cluster is not a new performance level. The protocol still measures at the model, framework and task level. Per-cluster values (the mean over the cluster's tasks of the task-level differences) exist only for the statistics (bootstrap, sign-flip), because tasks in a cluster are not independent.

> **What a bootstrap interval is.** Resample the G clusters with replacement, for example 10,000 times; recompute the mean each time; the 2.5th and 97.5th percentiles of those means give the 95% interval. It needs no assumption about the distribution, but with few clusters it is too narrow. That is why we add a sign-flip test: flip the sign of each cluster's difference in all $2^G$ possible ways; the p-value is the share of flipped means at least as large as the observed one. With G = 15 there are 32,768 flips. The test is one-sided, so the direction is pre-registered: a positive difference means L0 is better than the other arm. A cluster whose difference is 0 stays in and contributes 0. It is not dropped.

The limits. Fifteen clusters, one collection of public series. In the locked bank each cluster holds one series, so $|g| = 1$: a cluster's value is its task's value, and each bank has 5 tasks. The cluster notation is kept because the rule that defines independence is the cluster rule, and a bank with siblings would use the same formulas. The claim is the comparison on these clusters, not a law about a task type. $L1^{*}$ differs between folds, because each fold is a separate search; the three folds are three replications, and the pooled number is a summary. The coverage rule still applies: economics, health and hydrology represented in training when possible; if a domain has no training cluster, make it training-only and add a with/without sensitivity. The old four-fold lock with "election-once" clusters is gone; any black text in the report's Definitions section that still mentions election-once is superseded.

<a id="b2a"></a>

### B.2a The 15 clusters and the A/B/C assignment

Why we need it. The experiment rotates three groups of five clusters over T_train, T_eval and T_test (fold table above). Which cluster sits in which group decides what each fold tests. The domain and the contamination grade come from the locked task bank. Frequency and m are locked for every cluster (season-length table above). There is no difficulty measure. Groups are not balanced on difficulty, and contamination grade is not used as a substitute.

| Cluster | Domain | Series | Frequency | Grade | Group |
| --- | --- | --- | --- | --- | --- |
| ENERGINET | energy | DK1 gross electricity consumption (MWh) | hourly | borderline | A |
| BFE | energy | Swiss hydro reservoir energy content (GWh, Sunday 24:00) | weekly | clean-low | B |
| IRCEL | air | NO2, Brussels Arts-Loi (41B001) | hourly | clean-medium | C |
| RIVM | air | NO2, Wekerom-Riemterdijk (NL10738) | hourly | clean-medium | C |
| GIOS | air | PM10, Dzierżoniów ul. Piłsudskiego | hourly | clean-medium | A |
| XVPCA | air | NO2, Manlleu, Osona (08112003) | hourly | borderline | B |
| TREASURY | economics | Daily Treasury Statement, withheld individual/FICA taxes ($M) | business-daily | borderline | A |
| STACKEX | web | New questions on gis.stackexchange.com | daily (UTC day, counted from events) | clean-medium | B |
| ARXIV | web | eess.SP submissions including cross-lists, by submission date | daily (UTC day, counted from events) | clean-low | A |
| ZENODO | web | daily new records | daily | clean-medium | A |
| TOR | web | Directly connecting relay users, all countries | daily | borderline | C |
| LYFT | mobility | Divvy trips (T24) | daily | borderline | C |
| MUENCHEN_RAD | mobility | Hirschgarten bike counts | daily | borderline | B |
| WATERINFO_VL | hydrology | Gete at Budingen discharge | daily | clean-low | B |
| FLUNET | health | FluNet France (T28) | weekly | clean-low | C |

Recommendations. Why: each test fold should differ from its training clusters, yet still be covered by the training domains. How: four rules.

- **1. Keep sizes 5, 5, 5.** This is what the fold table and G = 15 assume.
- **2. Balance domains and frequencies across the groups.** Air (4 clusters) and web (4) split as evenly as the same-group pairs allow, energy (2) and mobility (2) one to each of two groups, so that when a group is the test group, the other two groups still cover most of its domains. Frequencies are 5 hourly, 7 daily, 1 business-daily and 2 weekly. The split is hourly 2/1/2, daily 2/3/2 and weekly 0/1/1 across A/B/C. A has no weekly cluster. TREASURY, the business-daily series, is in A.
- **3. Put the three single-cluster domains in three different groups.** Economics (TREASURY), health (FLUNET) and hydrology (WATERINFO_VL) have no second cluster. In the fold where their group is the test group, their domain is missing from training. Separate groups mean at most one such domain per test fold, which the coverage rule and its with/without sensitivity can handle.
- **4. Put strongly related clusters in the same group.** By rule v4 no two clusters share a publisher, system or inputs, but some are close: IRCEL and RIVM (neighbouring countries, shared weather-driven pollution episodes), and ZENODO and ARXIV (scholarly infrastructure with similar usage cycles). Keeping each close pair in one group stops a test cluster from having a near sibling in training.

Settled, 27 Nov. The first assignment is void: ten frequencies were blank, so the frequency balance ignored them, and contamination grade was in the score even though no difficulty measure exists. The re-run fills every frequency and every m. The score is the sum of squared deviations from an equal share, on domain and on frequency. Grade is reported and is not in the score.

Hard constraints, checked on the chosen groups: five clusters each; IRCEL with RIVM; ZENODO with ARXIV; TREASURY, FLUNET and WATERINFO_VL in three different groups. Of 16,380 assignments that meet those constraints, 672 reach the minimum score (7.333), and 56 of those have the frequency split above. The recorded groups are a uniform draw from those 56 with `random.Random(20261127)`, after sorting by the member lists of A, B and C. A = ARXIV, ENERGINET, GIOS, TREASURY, ZENODO. B = BFE, MUENCHEN_RAD, STACKEX, WATERINFO_VL, XVPCA. C = FLUNET, IRCEL, LYFT, RIVM, TOR.

The script reads no series file and makes no network call. It writes the files only after the locked periods, the hard constraints and the frequency split all pass. SHA-256 of `clusters_assigment/cluster_assignment.json` is `ab2ac6b46270027ca00dceb9b0f21f595114ac8294b950e1f8627629722b6654`.

<a id="b3"></a>

### B.3 Primary, RQ1: L0 against independent sampling

Question. On clusters the search never used, is $J_0$ of the framework L0 elects higher than $J_0$ of the framework independent sampling elects, at the same budget?

This is the claim. $A(r)$ is the framework independent sampling elects in the paired run $r$. The direction is pre-registered: $D(g) > 0$ means L0 is more efficient under the budget than independent sampling. The sign-flip is one-sided in that direction. L0 against no-feedback, and L0 against ADAS if ADAS is run, are secondary arm comparisons. They use the same one-sided direction, and their p-values are Holm-adjusted as one family. The primary test is not in the family. The gradient-boosting s, and the log-gap ratio on tasks where the tree beats naive by at least 5% in MASE, sit beside the means. Neither is a term in $D(g)$.

How. For each run $r$ and each test cluster $g$, take the mean over its tasks of the difference of the task-level $J_0$; then average over runs; then report over clusters.

$$
d(r, g) = \frac{1}{|g|} \sum_{\tau \in g} \bigl[ J_{0}(L1^{*}(r); \tau) - J_{0}(A(r); \tau) \bigr]
$$

$$
D(g) = \frac{1}{R} \sum_{r=1}^{R} d(r, g)
$$

We report the mean of $D(g)$ over the G clusters, its cluster-bootstrap 95% interval, the count of clusters with $D(g)$ above 0, and the one-sided sign-flip p-value. A cluster with $D(g) = 0$ stays in the flips and contributes 0. The sign-flip treats the 15 cluster differences as independent, and they are not quite: inside a fold, the five test clusters share the same elected frameworks $L1^{*}(r)$ and $A(r)$. The sign-flip stays the pre-registered test. A pre-registered check sits beside it: a two-level bootstrap that resamples the R runs inside each fold, then the clusters, and gives a 95% interval for the mean of $D(g)$. If the sign-flip passes and that interval includes 0, the paper reports both and does not call RQ1 settled. The three folds are a second check: a pooled p-value whose folds disagree in sign is not a result. P, the last-checkpoint score, is reported next to $J_0$ and is not a second test. Secondary arm p-values, if reported, carry the Holm adjustment.

With 15 paired clusters, a one-sided test at $\alpha = 0.05$ with 80% power can detect an effect of about 0.65 times the standard deviation of the per-cluster differences (normal approximation; 0.68 using the t critical value on 14 degrees of freedom). Smaller effects are unresolved. B.6 records this as the minimum detectable effect.

Why this way. Pairing by task removes task difficulty. Averaging over runs takes search noise out before the cluster statistics. Independent sampling uses the same LLM, the same election and the same cost, so the difference is guided search against independent sampling.

<a id="b4"></a>

### B.4 Mechanism, RQ4: feedback against no feedback

Question. If L0 beats independent sampling, is that because of the feedback, or because a search that runs for many iterations gets more tries?

This is the mechanism, not a second claim. The no-feedback arm is the same agent with the report removed. Both arms are provisioned the same iteration cap. The protocol calls that cap $T$; the budget calls it $I$.

What we plot. The points follow the checkpoint rule, on outer iterations: with K outer iterations completed, the first, the last and 3 evenly spaced between them, or every iteration if K is below 5. $T(c)$ is the outer iteration of point c. The x-axis is the point's position, first to last. At each point, the framework that would be elected if the run stopped after that iteration, with the same hand-over rule as step 5: the top $n_E$ by $J_{\mathrm{sel}}$ on T_train among the frameworks of iterations 1 to t, then the election on T_eval. It is scored later on T_test. Frameworks shared between points are evaluated on T_eval once.

$$
L1^{*}(r, t) = \operatorname{argmax}_{i \,\in\, \text{top } n_E \text{ of iterations } 1..t \text{ by } J_{\mathrm{sel}}(\cdot;\, T_{\mathrm{train}})} J_{\mathrm{sel}}(i; T_{\mathrm{eval}})
$$

The election at intermediate $c$ is harness-side. It is not written into L0's report, and the no-feedback arm never receives it either. Plot $J_0$ of $L1^{*}(r, T(c))$ on T_test against $c$, averaged over runs, for L0 and for no-feedback. A run with fewer than 5 outer iterations contributes its points at their positions; the count of such runs is reported.

How to read it. If the two curves rise together, the RQ1 gap is more tries. If L0 pulls away as $c$ grows and no-feedback does not, the RQ1 gap is the feedback. If L0 does not beat independent sampling, the curves still say whether feedback did anything. Five points, two arms. We do not test each point as its own comparison.

<a id="b5"></a>

### B.5 Diagnostics, RQ2 and RQ3

These checks go in one analysis section and the appendix. They are how a reader sees whether the RQ1 result is an artifact of the election or of the tasks. They are not further claims. The sample is 15 clusters. Treating election quality, optimism, and two overfit gaps as peer tests would spend that sample many times. We compute them. We do not power the study for them, and a sharp diagnostic is not a finding the paper adds to the claim.

D1_score is used in the test phase only here. $J_0$ does not use it. The expensive picture, the percentile of $L1^{*}$ among all handed-over frameworks re-run on T_test, is the first thing cut if the test phase is not small beside the search budget. The optimism comparison that answers the question, $G(\text{independent sampling}) - G(\text{L0})$, uses the T_eval score the protocol already computed and the T_test score RQ1 already computes.

#### RQ2. Does the election pick well?

When the protocol picks a model, and then a framework, does it pick a good one? Three parts: model election, optimism, and framework election.

**(a) Model election.** Whether the model selected on D1_sel for a seed is among the best of its set afterwards. For $i = L1^{*}(r)$, on the window after (D1_score then D0, pooled into one MASE), the percentile of $\hat{m}(i, \tau, k, \mathrm{last})$ among $M(i, \tau, k, \mathrm{last})$, all models the same seed built over its whole loop (the best-so-far set at the last checkpoint), defined when that set has at least 2 models.

$$
\pi(i, \tau, k) = \frac{\#\{ m \in M(i, \tau, k, \mathrm{last}) : e(m; \mathrm{after}) > e(\hat{m}(i, \tau, k, \mathrm{last}); \mathrm{after}) \}}{|M(i, \tau, k, \mathrm{last})| - 1}
$$

Chance is 0.5 and 1 is a perfect pick. We average $\pi$ over tasks, seeds and runs. Why after: a longer window gives a less noisy ranking of which model was actually better. Why per seed: seeds never share information, so each seed's set is what its own run chose from.

**(b) Optimism.** How much better the selected model looks on D1_score than on D0, beyond the plain change of period. With $\hat{m} = \hat{m}(i, \tau, k, \mathrm{last})$ and $M = M(i, \tau, k, \mathrm{last})$:

$$
O(i, \tau, k) = \bigl[s(\hat{m}; \mathrm{score}) - s(\hat{m}; 0)\bigr] - \frac{1}{|M| - 1} \sum_{m \in M,\, m \neq \hat{m}} \bigl[s(m; \mathrm{score}) - s(m; 0)\bigr]
$$

D0 is later than D1_score, so every model's score can move. The second term measures that change of period. Subtracting it leaves the selection bias. Read with the mean, the spread, and a cluster-bootstrap interval.

**(c) Framework election.** Whether $L1^{*}(r)$ is more optimistic than the argmax alone. The gap compares the election score with the test score:

$$
G(r) = J_{\mathrm{sel}}(L1^{*}(r); T_{\mathrm{eval}}) - J_{0}(L1^{*}(r); T_{\mathrm{test}})
$$

We report the distribution over $r$ of $G(\text{independent sampling}) - G(\text{L0})$. Centred on 0 means L0's optimism is the optimism of the argmax, not an extra optimism from feedback.

#### RQ3. Overfitting to tasks

Does the elected framework score as well on tasks it never saw as on the tasks used to search or to elect? We re-run $L1^{*}(r)$ fresh on T_train, T_eval and T_test and measure each with $J_0$.

$$
\text{overfit to training tasks} = J_{0}(L1^{*}; T_{\mathrm{train}}) - J_{0}(L1^{*}; T_{\mathrm{test}})
$$

$$
\text{overfit to election tasks} = J_{0}(L1^{*}; T_{\mathrm{eval}}) - J_{0}(L1^{*}; T_{\mathrm{test}})
$$

Both are computed per cluster using the fold rotation: each cluster is in T_train in one fold, in T_eval in another, and in T_test in the third. $J_0$ uses D0, so the only thing that changes is the role of the task. $L1^{*}$ is a different object in each fold. That caveat is the limit of the diagnostic.

A third plot, overfitting through the feedback. L0 sees $J_{\mathrm{sel}}$ on T_train, so it can chase the training windows. The harness already computes $J_{\mathrm{sel}}$ on T_eval at the five mechanism points (B.4), and that computation stays out of L0's report. No D0 is required.

$$
\text{feedback gap}(r, c) = J_{\mathrm{sel}}(L1^{*}(r, T(c)); T_{\mathrm{train}}) - J_{\mathrm{sel}}(L1^{*}(r, T(c)); T_{\mathrm{eval}})
$$

A gap that grows with $c$ for L0 and not for the no-feedback arm is overfitting through the feedback. It is read off the plot. It is not a family of tests.

#### Diversity of the frameworks each arm evaluated

Why: independent sampling from one prompt can collapse to near-copies, which would make it a weak baseline and a win against it easy. A reader must be able to see that it was not a strawman, and whether L0's feedback narrows or widens what it tries. How: two descriptive measures per run, for every arm, over all frameworks the run evaluated, fixed in the test plan and computed by the harness with no LLM.

- **1. Framework distance.** The mean pairwise distance between the run's frameworks: 1 minus the Jaccard similarity of the sets of code tokens of `framework.py` plus the prompts, after removing comments and whitespace. 0 means identical frameworks.
- **2. Model families.** The number of distinct model families among the selected models $\hat{m}(i, \tau, k, \mathrm{last})$ of the run, each model assigned to one family of a fixed list (naive and seasonal naive, exponential smoothing, ARIMA, Theta, linear and ridge, tree boosting, neural network, ensemble, other) from the estimator classes it imports and calls.

Both are reported per arm with their spread over runs, and the first also over iterations for L0 and no-feedback. They are descriptions, not tests, and they never enter the election.

<a id="b6"></a>

### B.6 Budget, compute and schedule

The statistical unit is the cluster, and there are 15. More seeds or more repeats do not add clusters. They only make each cluster's estimate less noisy. Power for RQ1 comes from the 15 paired cluster differences.

With 15 paired clusters, a one-sided test at $\alpha = 0.05$ with 80% power can detect an effect of about $0.65$ times the standard deviation of the per-cluster differences. That is the normal approximation, $(z_{0.95} + z_{0.80}) / \sqrt{15}$. Using the t critical value on 14 degrees of freedom, the minimum detectable effect is $0.68$. We write $0.65$ standard deviations in the paper as the planning number. An effect smaller than that is unresolved, and the paper says so.

$R$ and $S$ are not interchangeable. $R$ is noise from the search itself, which is the larger source. $S$ is noise from training seeds. Increase $R$ before $S$. Raising $S$ mostly buys GPU time. The target is $R = 8$, $S = 3$, $I = 10$. The minimum valid setting is $R = 3$, $S = 3$.

The cost unit is the L1 run: one framework, one task, one seed, a full inner loop. L1 is an LLM agent in every arm, so L1 runs carry almost all of the tokens and all of the GPU and CPU time; L0's own tokens are small beside them.

| Symbol | Meaning |
| --- | --- |
| $A$ | Arms. 3, all calling the LLM. |
| $F$ | Folds. 3. |
| $R$ | Independent search runs per arm per fold. Target 8. |
| $S$ | Seeds per evaluation. Target 3. |
| $I$ | Provisioned outer iterations per search run. This is the protocol's cap $T$. Target 10. |
| $n$ | Frameworks per outer iteration, chosen by L0. Planning value 4. |
| $n_E$ | Frameworks each run hands over to T_eval: the top $n_E$ of all iterations by $J_{\mathrm{sel}}$ on T_train. Fixed in the test plan, planning value 4. |
| $\lvert T_{\mathrm{train}} \rvert$, $\lvert T_{\mathrm{eval}} \rvert$ | Tasks per bank. 5 each. |
| $\mathrm{Tok_{L1}}$ | LLM tokens per L1 run. 30904, measured on 3 Dec 2026: one framework (`adaptive_ensemble`), one task (ARXIV), one seed (101), T_1 = 6, 12 LLM calls, 30 tool calls. The run returned as uid 999. 0 GPU-seconds, 28.539 CPU core-seconds, wall-clock 193.80 s. No model was saved. The 1 Dec count of 19480 was taken while the harness cut each completion at 700 tokens. The smoke range 1448 to 2002 is not this count. |
| $e$ | GPU minutes to evaluate one framework on one seed across the 5 training tasks. Planning value 3. The inner loop saved no model, so that evaluation was not run. The loop's GPU-seconds are 0. That 0 is not $e$. |

$$
N = A \cdot F \cdot R
$$

$$
L = N \cdot n \cdot S \cdot \bigl( I \cdot \lvert T_{\mathrm{train}} \rvert + \lvert T_{\mathrm{eval}} \rvert \bigr)
$$

$$
H \approx N \cdot n \cdot S \cdot (I + 1) \cdot e / 60
$$

$$
\mathrm{Tok} \approx L \cdot \mathrm{Tok_{L1}}
$$

$L$ is the number of L1 runs in the search, $H$ the GPU hours, $\mathrm{Tok}$ the tokens.

**Singapore pay-as-you-go (`deepseek-v4-flash-0731`, Model Studio intl).** Peak hours **08:00–22:00 UTC+8**: about \$0.44/M input, \$1.32/M output. Off-peak **22:00–08:00 UTC+8**: about \$0.22/M input, \$0.66/M output. **Implicit context caching** (shared prefix ≥ 1024 tokens) bills cached input at **10%** of the active input rate; the harness keeps the fixed `starting_context` in the **system** message and variable material in **user** messages (`pilot/SINGAPORE_CREDITS.md`). **Batch inference** (JSONL, async) is **50%** of real-time and does not combine with cache discounts — reserved for deferrable post-hoc work, not the live search loop. An **AI general-purpose savings plan** (monthly commit, up to ~47% off) applies to the same API key for sustained months. For planning tables below we still use a single blended **\$0.15/M** token equivalent, then record **measured** cache hits and off-peak scheduling in milestone logs.

Worked example. GPU-hours use the measured $e$ of 0 GPU-minutes. Tokens and API cost use the measured $\mathrm{Tok_{L1}}$. Days on one 3090 is $H / 24$, one GPU kept fully busy.

| Setting | R | S | I | Runs N | L1 runs L | GPU-h | Days on 1×3090 | Tokens | API cost |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Minimum valid | 3 | 3 | 10 | 27 | ~18k | ~0 | ~0 | ~551M | ~\$83 |
| Comfortable | 5 | 3 | 10 | 45 | ~30k | ~0 | ~0 | ~918M | ~\$138 |
| **The target** | 8 | 3 | 10 | 72 | ~48k | ~0 | ~0 | ~1469M | ~\$220 |

Beside the search: the pilot (about 5 L0 and 5 independent-sampling runs on one fold, about 0 GPU-h), and the test phase (elected frameworks on the test tasks, the RQ3 re-runs on the training and election tasks, the RQ4 points and the zero-search reference: about 7k L1 runs, about 0 GPU-h). The whole study is about 0 GPU-hours at the measured $e$.

$\mathrm{Tok_{L1}}$ is 30904, from the 3 Dec inner loop. $e$ is 0 GPU-minutes. The instrumented 5-task score the same day, `adaptive_ensemble`, seed 101, uid 999, used 0 GPU-seconds over 2706 samples and max utilization was 0. CPU core-seconds were 3222.03, parent CPU was 3.06 s, and wall-clock was 2009.10 s. ARXIV, ENERGINET, TREASURY, and ZENODO scored. GIOS raised ValueError and did not score: the stored framework's Ridge fit rejects a feature matrix that contains NaN, and the harness passes missing values through. Per-task wall-clock was 131.669 s, 1730.496 s, 3.176 s, 14.688 s, and 126.739 s. The median is 126.739 s, so the hang guard is 380.218 s. The mean per-task wall is 401.354 s.

The container reports 8 RTX 3090 GPUs. `nproc` is 128, and the cgroup grants 128 cores (`cpu.max` is `max 100000`; `cpuset.cpus.effective` lists 128 CPUs). Search is 9–16 Dec (192 hours). The test phase is 17–18 Dec (48 hours). CPU is counted over 9–18 Dec, 110592000 core-seconds. Search L1 runs are $5940 \times R$. Test-phase L1 runs are $7000 \times R / 8$. One L1 run's wall in the LLM limit is the inner-loop wall, 193.803 s, plus the mean per-task scoring wall, 401.354 s. At 35 in parallel that is 168.3 search hours and 24.8 test hours at R = 6, and 196.4 search hours at R = 7. One L1 run's CPU is 28.539 core-seconds plus the mean per-task 644.406, which is 672.945. At R = 8 that is 36.7 million core-seconds. GPU-hours at the measured $e$ are 0, on 8 GPUs. CPU allows 8, the LLM wall allows 6, and the GPUs allow 8. The largest R that fits is 6. The end date does not move, and the plan is not re-hashed.

> **Budget.** Target $R = 8$, $S = 3$, $I = 10$, three arms. About 0 GPU-hours at the measured $e$. ~~The largest R that fits on this container is 6. The end date stays 19 Dec 2026.~~ Superseded 10 Dec 2026: the end date is 25 Dec 2026 and R = 8 is kept (see the settled note of 10 Dec below).

Caps for one L1 run. A cap is twice the measured cost of one L1 run (one framework, one task, one seed). The GPU cap is twice the planning value, because the measured GPU time is 0 and a cap of 0 forbids every torch model. The wall-clock hang guard is three times the median per-task wall-clock from the instrumented 5-task score; it catches hangs and is not a cost.

| Per L1 run | Cap |
| --- | --- |
| LLM tokens | 62000 (2 × 30904 = 61808, rounded up to the next 1000) |
| GPU-seconds | 72 (2 × 36; planning e = 3 GPU-minutes across 5 tasks) |
| CPU core-seconds | 1306 (2 × 3263.82 / 5) |
| Wall-clock hang guard | 380.218 s (3 × the median per-task wall, 126.739 s) |

B_run is those per-L1 caps times 660 L1 runs, at n = n_E = 4: 10 · 4 · 3 · 5 + 4 · 3 · 5. Add 100000 L0 tokens. B_run is 41020000 tokens, 47520 GPU-seconds, and 861960 CPU core-seconds. n_E stays 4.

**Compute and schedule.** Everything runs in one LXC container with RTX 3090 GPUs on the NICS-EFC cluster (10.1.3.43): one GPU until 6 December 2026, four GPUs from 7 to 19 December 2026, requested dedicated. All runs and the test phase end on 19 December 2026 (moved to 25 December 2026 on 10 Dec; the container allocation past 19 Dec must be confirmed). Writing continues afterwards, from results already frozen.

| Dates | Phase | GPU-h | GPUs |
| --- | --- | --- | --- |
| 28 Nov – 6 Dec | Harness, data snapshot, smoke test | small | 1 |
| 7 – 8 Dec | Pilot (about 5 L0 and 5 independent-sampling runs, one fold) | ~65 | 4 |
| 9 Dec | Test plan hashed | – | – |
| 9 – 16 Dec | Search, 72 runs | ~475 | 4 |
| 17 – 18 Dec | Test phase | ~70 | 4 |
| 19 Dec | Buffer; registry frozen and copied off the server | – | – |

Measured $e$ is 0 GPU-minutes, so the search, the pilot, and the test phase are about 0 GPU-hours. This container has 8 GPUs and 128 cores. An L1 run spends most of its time waiting for the LLM, so the real limit is parallelism: 35 L1 runs at once, and an API limit that allows about 35 requests at once. The fallback is fixed now, not after seeing results: the measurements fit at R = 6 and miss at R = 7, so the largest R that fits is 6, down from the target 8 and above the floor R = 3. The end date does not move.

> **Settled, 3 Dec 2026 (Tim).** The search may start **before 9 Dec 2026** once M7 noise gates and M8 are satisfied. The **planned R stays 8** until the pilot gates say otherwise. The table above still lists 9–16 Dec for the search wall-hours arithmetic ($5940 \times R$ L1 runs over 192 hours at 35-wide parallelism); that table is a measurement of fit on this container, not a hard start date after 3 Dec.

> **Settled, 4 Dec 2026 (Tim).** Initial M7 pilot at **S = 3** failed the seed gate; run gate passed. **S** may increase in steps of **one seed**, remeasuring after each step, up to **S = 6**, without re-running L0 or earlier seeds. New L1 runs use the same archived frameworks; seeds after the starting three are **404**, **505**, **606** (after **101**, **202**, **303**). Do not raise **S** and **R** in one batch to save API cost; do not lower **R** to pay for **S**. The test plan is hashed only with the final **S** that passes $\mathrm{SD_{seed}} \le \mathrm{MDE}/2$. L1 load scales about linearly in **S**; full-study token budget multiplies by $S/3$ on the L1 side relative to the S = 3 plan.

> **Settled, 10 Dec 2026 (Tim).** The end date moves from 19 Dec to **25 Dec 2026**. **R = 8, S = 3** (seed gate: deviations D-1 and D-2). The 4 Dec seed-remeasure plan is withdrawn. Fit, with the same arithmetic as above (595.157 s per L1 run, 35 in parallel): the search is $5940 \times 8 = 47520$ L1 runs, 224.5 hours (9.35 days); the test phase is about 7000 L1 runs, 33.1 hours. Together 10.7 days, so the search must start by **13 Dec 2026** to leave about a day for the freeze and a day of buffer. CPU needs 36.7 million core-seconds against about 155 million available from 11 to 24 Dec. API cost at the observed ~\$0.38 per million tokens: about \$560 for the search and \$80 for the test phase. A slower API (as on 4 Dec) eats the buffer first; R is not lowered after the hash.

**CPU budget.** Why: the machine has GPUs, but many forecasting models (ETS, ARIMA, Theta, ridge, LightGBM) run on CPU. With caps on tokens and GPU-seconds only, a framework could run a large statistical grid on every core at no cost to its budget. That would break the equal-cost comparison, and it would favour exactly the frameworks the search is likely to find. How, four rules:

- **1. A third capped resource.** CPU core-seconds (user plus system time of the L1 run's whole process tree) are capped per L1 run and per B_run, like tokens and GPU-seconds. Independent sampling matches the paired L0 run on all three.
- **2. A fixed allotment.** Each L1 run gets a fixed number of cores (planning value 2) and a memory cap, so one run cannot slow the others and its wall-clock stays predictable. About 50 runs at 2 cores oversubscribe the 32 cores; that is acceptable because an L1 run mostly waits for the LLM, and the smoke test checks it.
- **3. Enforcement.** One cgroup v2 group per L1 run, if the container delegates cgroups: `cpu.max` sets the allotment, `memory.max` the memory cap, and `cpu.stat` gives the core-seconds the harness reads to stop the run at its cap. If cgroups are not delegated in the LXC container, the fallback is `prlimit` on CPU time per process, accounting of the process tree with `psutil`, and `taskset` for the allotment. GPU-seconds come from NVML per-process accounting. The smoke test checks whichever is used.
- **4. A wall-clock guard, not a budget.** Each L1 run also has a wall-clock limit, three times the smoke test's median, only to catch hangs. It is not part of the cost, because elapsed time depends on other jobs and on the API.

The harness's own refitting and scoring (three refits per selected model, and the reproducibility re-run) is not charged to any arm. The smoke test measures it, because it uses the same cores.

**Sandbox.** The container is LXC, where Docker with GPUs needs extra setup, so the sandbox uses the operating system directly. The agents (L0 and L1) run as a separate Linux user. That user can read only the hashed, read-only snapshot of D1_train and D1_eval, and can write only to its own work directory. A firewall rule on that user allows outbound HTTPS to the Model Studio endpoint and nothing else. The harness runs as a different user, holds D1_sel, D1_score and D0 in a directory the agent user cannot read, and does all selection and scoring. The smoke test's sandbox probe checks all three from the agent user's side.

**Storage.** The registry, the models and the data snapshot live on the container's private local disk (`/share/<username>-local`), never on network storage, which does not take many small files, and never on `/share/public-local`, which is wiped weekly. The cluster has no backups: the hashes, the hashed test plan, the data snapshot and the registry index are copied off the server daily, and the full registry once at the freeze.

<a id="b7"></a>

### B.7 What we report whatever RQ1 shows

Why we need it. With 15 clusters, RQ1 can end unresolved, and a paper whose only claim is unresolved has nothing to say. Two measurements give the paper a result in every outcome. Both are fixed in the test plan, computed from numbers the experiment already produces, and interpreted in the paper. They are measurements with cluster-bootstrap intervals, not further tests, and they do not touch the primary comparison.

**1. What the RQ1 interval rules out.** The test plan fixes a smallest effect of interest δ, in units of s, before any run. We report the mean of $D(g)$ with its one-sided 95% cluster-bootstrap upper bound, and read it in one of three ways:

- the sign-flip passes: L0 is more efficient than independent sampling (the claim);
- the upper bound is below δ: guided search does not beat independent sampling by δ or more, at this budget, on these clusters. That is a finding, in the line of earlier results that random sampling matches meta-search, now under a sealed test;
- otherwise: unresolved, and the paper says so with the interval.

The same reading is given for L0 against no-feedback.

δ is fixed at $\log(1.05) \approx 0.049$: a 5% reduction in MASE, the smallest gain a practitioner would act on. If the pilot shows that the interval cannot reach δ at the hashed R, the paper states the smallest gain the design could rule out, next to δ.

**2. How much a naive evaluation overstates.** Most studies of design search report the score of the elected design on tasks and periods the search could reach. We measure, for each arm, how far that number is from the sealed one, and whether the gap between arms survives the seal. Three quantities, per run r and arm a, with $L1^{*}_a(r)$ the framework arm a elected:

- **Overstatement from the tasks.** The election score against the sealed score: $J_{\mathrm{sel}}(L1^{*}_a(r); T_{\mathrm{eval}}) - J_0(L1^{*}_a(r); T_{\mathrm{test}})$, and the same with the search score $J_{\mathrm{sel}}(L1^{*}_a(r); T_{\mathrm{train}})$ in place of the election score. This is $G(r)$ of RQ2 (c), reported for every arm.
- **Overstatement of the arm gap.** The gap between L0 and independent sampling as a naive study would report it, $J_{\mathrm{sel}}(L1^{*}_{\mathrm{L0}}(r); T_{\mathrm{eval}}) - J_{\mathrm{sel}}(L1^{*}_{\mathrm{IS}}(r); T_{\mathrm{eval}})$, next to the sealed gap $D$ of RQ1. If the naive gap is positive and the sealed gap is not, the seal is what changes the conclusion.
- **Overstatement from the period.** On the test tasks, the same framework scored before the cutoff (D1_score) and after it (D0), net of the plain change of period measured by the gradient-boosting reference, which never saw an LLM:

$$
\Delta_{\mathrm{time}}(a, r, \tau) = \bigl[ J_{\mathrm{score}}(L1^{*}_a(r); \tau) - J_0(L1^{*}_a(r); \tau) \bigr] - \bigl[ s(\mathrm{GBM}; \mathrm{score}) - s(\mathrm{GBM}; 0) \bigr]
$$

$J_{\mathrm{score}}$ is $J_0$ with D1_score as the scoring window; D1_score is already scored in the test phase. A positive value means LLM-built frameworks do relatively better on the period the model could have seen than on the period it could not. It mixes possible memorisation with any regime change that affects LLM-built models and the tree differently, and the paper says so.

These are read together. If RQ1 holds and the overstatements are small, the claim stands and the seal costs nothing. If RQ1 holds only under the naive numbers, the paper's result is that the seal changes the conclusion. If RQ1 is null, the paper reports what it rules out and how much a naive evaluation would have claimed.

<a id="reg"></a>

## Model registry

Why we need it. $J_{\mathrm{sel}}$ needs the models saved at each budget checkpoint, the reproducibility check re-runs saved models, and the test phase re-runs saved frameworks. So at every stage we must retrieve a model or framework knowing exactly where it came from: which meta-run, which iteration, which framework, which task, which seed, which checkpoint. Without that, we end the experiment with a pile of objects of unknown origin, and we cannot answer the research questions.

How it works. Every model is saved with an immutable identity written at save time, not afterwards: run / step / framework / task / seed / checkpoint / model, plus the parent framework hash and a content hash. Opening the registry again, including from a later process, returns that same identity and payload. Two models that share a run and a model id stay distinct, because the identity is the whole key and not the model id alone. Nothing changes inside L1's loop at a checkpoint. The harness, outside L1, snapshots all models built up to iteration $t(c)$ and stores them as the set $M(i, \tau, k, c)$. $t(c)$ follows the checkpoint rule: the first iteration, the last, and 3 evenly spaced between them, or every iteration if there are fewer than 5. Each model's record holds the iteration that built it, so the snapshots are taken after the run. Frameworks for the test phase are saved as re-runnable objects (code, prompts, pinned LLM version and its training cutoff, temperature, budget, container), all hashed. L0's final report is saved and hashed per run, before the test phase. All of that lives in a single registry, the only way to retrieve anything. Before the test phase, we freeze the registry and run a retrieval check: for example, fetch every saved model of framework i at step t of run r, and the saved $L1^{*}(r)$ of every run. If a lookup fails, we do not start the test phase.

Why this design. Identity written at save time cannot be guessed later. One registry means one source of truth. It lives on the container's private local disk and is copied off the server (B.6), because the cluster keeps no backups and a lost registry cannot prove the seal held. The retrieval check catches missing links while we can still refuse to open the seal. A control-center web app can sit on top of this registry later for visual navigation; the registry has to be right first.

| Field | What it records |
| --- | --- |
| run | Meta-run index r (and fold, arm) |
| step | L0 iteration t |
| framework | Framework id and content hash; for saved frameworks, the full re-runnable object |
| task | Task id and which bank (T_train / T_eval / T_test) |
| seed | Seed index k |
| checkpoint | c and $t(c)$: first, last, or one of 3 evenly spaced L1 iterations (every iteration if fewer than 5); the snapshot holds all models built up to iteration $t(c)$ |
| model | Model id and content hash; whether a re-run was bit-identical |
| parent | Hash of the parent framework that produced it |
| L0 report | L0's final report for the run, hashed; T_train information only |
| Pinned LLM | Model id, published training cutoff, and the vendor URL the cutoff was read from. The cutoff must be strictly before 2025-07-01, or the run does not start |

<a id="q"></a>

## Our recommendations and open questions

> **Settled, 27 Nov. This supersedes the six-arm list, the "reusable framework" sentence, the R = 20 rule, and the budget B = 3 · R · 6 · (B_run + B_test) + B_pilot.** The claim is the method: guided LLM search against equal-budget independent sampling, on data sources the search never saw. The protocol is the instrument. Primary test: RQ1, L0 against independent sampling on $J_0$, out of cluster. Mechanism: RQ4, feedback against no feedback over iterations. RQ2 and RQ3 are diagnostics, one analysis section and the appendix. Arms: L0, no-feedback, independent sampling. ADAS only if R = 8 and S = 5 still fit. Absolute reference: one gradient-boosting pipeline, reported, not tested. Foundation models are out because of pretraining overlap. The pinned LLM needs a published training cutoff strictly before 2025-07-01; no model is pinned yet. Budget target R = 8, S = 5, after the smoke test measures e and tokens per iteration. Minimum detectable effect about 0.65 standard deviations of the per-cluster differences. Later on 27 Nov: the score is $-\log(\mathrm{MASE}/\mathrm{MASE_{naive}})$; a failure scores $-\log 2$, with a $\times 1.5$ and $\times 4$ sensitivity; $J_0$ averages the five checkpoints (efficient under the budget); empty checkpoints carry forward; tied checkpoints share a score; the sign-flip is one-sided in a pre-registered direction and secondary arm p-values use Holm; the gradient-boosting grid is fixed; leaving out foundation models is stated as a limit on external validity. Same day, cluster groups: frequencies locked for all 15; MASE m is 24 for every hourly series, 7 for daily, 5 for TREASURY, 52 for weekly; lag 168 is an alternative baseline; no difficulty measure was used. Groups in B.2a.

> **Settled, later on 27 Nov.** The question and the claim both say "more efficient under a fixed budget". Why forecasting: it is the setting where the test can be sealed in time against the LLM's pretraining. Two results are reported whatever RQ1 shows (B.7): what the RQ1 interval rules out against δ, and how much a naive evaluation overstates. Pinned LLM: `deepseek-v4-flash-0731` on Alibaba Model Studio, cutoff about May 2025, for L0 and L1; contamination is handled at three levels (model cutoff, sandboxed access, series rule). Selection at a checkpoint is best so far (cumulative); the carry-forward rule is gone. L0 chooses n and edits L1's context shape, search method over models and training method. L0 and no-feedback send their last-iteration frameworks to election; independent sampling sends the top n of everything it evaluated, by $J_{\mathrm{sel}}$ on T_train. Then: independent sampling is the same LLM writing frameworks independently, best picked on T_train; no-feedback sees its own earlier frameworks but no scores; budgets are matched in cost (B_run, L0 tokens included), and independent sampling spends what the paired L0 run spent; a hand-written zero-search framework is reported beside the gradient-boosting reference; ADAS and evolutionary top-k are out. Budget target R = 8, S = 3, I = 10: about 600 GPU-hours and \$450 of API under planning values. δ = log 1.05; a two-level bootstrap (runs within fold, then clusters) is a pre-registered check beside the sign-flip; the pilot reports whether the T_train feedback carries signal above seed noise. Windows and origins: H = 24 / 7 / 5 / 4 by frequency; non-overlapping origins with stride H, except hourly at 5 days; gap H; D1 starts fixed per frequency (FLUNET 2010, TREASURY 2023-02-14); floor 10 and target 20 origins in D1_sel; D0 has 12 monthly origins from 2025-07-01 to 2026-06-30. Models expose fit and predict; the harness refits once per window and rolls forward. Structural gaps are never scored; one declared disruption period (FLUNET 2020-W10 to 2021-W26) is not scored. Agents' interface fixed (tools, data calls, limits, T_1 in 6–20, n in 2–6, temperature 0.7 with a best-effort seed, shared starting context, framework format). HW-1 specified, descriptive only. Compute: one LXC container of RTX 3090s, 1 GPU until 6 Dec, 4 GPUs from 7 to 19 Dec 2026; all runs end on 19 Dec; budget counted in GPU-seconds per process and tokens; sandbox by a separate Linux user, read-only snapshot and a firewall rule; environment pinned by a hashed conda lock file; registry on local disk, copied off the server daily.

> **Settled, 28 Nov. Supersedes the 27 Nov hand-over rule and the two-resource budget.** The claim is scoped to the testbed (one task type, 15 series from 15 sources, one pinned LLM); the use of one older LLM is stated as the price of a sealed test. A null RQ1 is planned for: the sealed comparison and the measured overstatement of a naive evaluation (B.7 (2)) are the two headline results. The sign-flip stays the primary test, knowingly liberal under the within-fold dependence, with the two-level bootstrap and the fold-sign check beside it. Budget on three resources: LLM tokens, GPU-seconds and CPU core-seconds, with a fixed CPU allotment and a memory cap per L1 run, a wall-clock guard that is not a cost, Checkpoints are counted in iterations, not budget fractions: the first, the last and 3 evenly spaced iterations between them, or every iteration if fewer than 5; the same rule gives the RQ4 points on outer iterations. P sits beside $J_0$ in the main results table, and a disagreement between them is reported and read. Hand-over: every arm sends the top $n_E$ (planning value 4) of all its iterations by $J_{\mathrm{sel}}$ on T_train; $L1^{*}(r, t)$ for RQ4 uses the same rule on iterations 1 to t. "Random search" is renamed independent sampling; a framework-distance and a model-family measure are reported per arm. Cutoff: DeepSeek's official wording, "some data collected approximately no later than May 2025", from its EU public summary of training content.

> **Earlier log, superseded where it conflicts with 27 Nov.** 20 Nov: three task banks; D0 never used to elect. 22 Nov: the seven-step protocol; seasonal naive, ridge reference, MASE; last-iteration frameworks to T_eval; ties to the lower budget; no harness checks inside L1 rounds; harness checks with $s = -1$ on failure and the 5% reproducibility rule; the budget as a hard cap; the smoke test. 23 Nov: select on D1_sel, score on D1_score, no cap on models; $J_{\mathrm{sel}}$ over checkpoints; the test phase on saved frameworks; RQ1 to RQ3 with their formulas; random search as the headline comparator; clusters and 3 rotating folds. 25 Nov: six searching arms (L0 with feedback, no-feedback, ADAS, AIDE, BOHB-style, random search); the rule for R (R = 20 is the planned upper bound; the pilot may lower it); the experiment measures only unseen tasks from clusters different from training, and assumes performance on unseen tasks from a training cluster; five $J_{\mathrm{sel}}$ checkpoints (first L1 iteration, 1/3, 1/2, 2/3 of budget, last L1 iteration). 26 Nov: step 6 settled (full T_1 on T_eval, one L0 pass, frameworks frozen); independent seeds, no sharing; a checkpoint is a harness snapshot of the models built in iteration $t(c)$, not cumulative; selection compares only models of the same iteration; $t(c)$ is the last L1 iteration completed when spent budget first reaches fraction c; the protocol is a single real run, and R exists only in the experiment; D0 is never used inside the protocol, even on other tasks or clusters (temporal contamination); L0 writes a final report per run, hashed, T_train only, for analysis; given 15 clusters and one task type, the paper mainly proposes a reusable experimental framework; only the 15 primary clusters are used, and clusters with higher contamination risk are excluded. Later on 26 Nov: the hand-built arm is removed; the test plan is written and hashed once, before any run, as part of the methodology; the primary metric is $J_0$ (the protocol's $J_{\mathrm{sel}}$ formula with D0 as the scoring window), declared in advance to avoid multiple testing; the secondary metric is P (mean over tasks of the median over seeds of the D0 score of each seed's best last-iteration model on D1_sel); D1_score in the test phase is only for RQ2; D1 is split 50/20/15/15 with a gap of about one forecast horizon, with one fixed D0 start (2025-07-01) and the same D0 length for every task; L0 may overfit D1_sel through the T_train feedback, so it only sees T_train results, the election is on T_eval, RQ3 reports the $J_{\mathrm{sel}}$ gap between T_train and T_eval over the outer iterations, and D1_score is never used for selection; L0 chooses T_1 and T within its budget caps, and the checkpoints and the RQ4 points are budget fractions, so there is no rule on T; the budget formula is B = 3 · R · 6 · (B_run + B_test) + B_pilot.

- **Q-folds — Cluster lists for groups A, B and C.** *(Settled, 27 Nov)* A = ARXIV, ENERGINET, GIOS, TREASURY, ZENODO. B = BFE, MUENCHEN_RAD, STACKEX, WATERINFO_VL, XVPCA. C = FLUNET, IRCEL, LYFT, RIVM, TOR. A has no weekly cluster. Details in B.2a.
- **Q-model — Pin the LLM.** *(Settled, 27 Nov)* `deepseek-v4-flash-0731` on Alibaba Model Studio (Singapore), for L0 and L1. Cutoff, official wording: "some data collected approximately no later than May 2025" (https://cdn.deepseek.com/policies/DeepSeek_Template_for_the_Public_Summary_of_Training_Content_for_GeneralPurpose_AI_model.pdf). Write the id, the cutoff and the vendor URL into the registry on the day of the first run.

<a id="g"></a>

## Glossary

Terms in the order they are first used.

| Term | Meaning | Symbol |
| --- | --- | --- |
| Task | One time series to forecast, with fixed horizon, metric and baselines | $\tau$ |
| Model | A program that forecasts one task | m |
| Framework | Instructions, context and search method that tell L1 how to build models | L1_i |
| L0 | AI agent that writes and revises frameworks |  |
| L1 | AI agent that runs one framework on one task and builds models |  |
| Harness | Plain code that holds the windows, selects models and does all scoring |  |
| Budget | Hard caps (LLM tokens, GPU-seconds, CPU core-seconds) enforced by the harness: one per L1 run, and B_run for a whole run of the protocol | B_run |
| Iteration | One round of L0. The test plan provisions a cap I, which the protocol calls T. L0 may stop early and does not continue past the cap | t, T, I |
| Seed | One independent L1 run for a framework, with its own context. S is fixed in the test plan; the target is 3. Seeds never share information | k, S |
| Checkpoint | Harness snapshot, outside L1, of all models built up to iteration $t(c)$; nothing in L1's loop changes there; the first, the last and 3 evenly spaced L1 iterations, or every iteration if fewer than 5 | c, C |
| Checkpoint iteration | With K completed iterations, K at least 5: $1 + \operatorname{round}(j (K-1)/4)$, j = 0 to 4; K below 5: every iteration | $t(c)$ |
| Model list | All models of framework i on task $\tau$ and seed k, over the whole L1 loop | $M(i, \tau, k)$ |
| Model set at checkpoint | All models of that run built up to iteration $t(c)$: cumulative, best so far; selection compares these | $M(i, \tau, k, c)$ |
| Meta-run | Used only in the experiment: one repetition of the protocol, ending in one elected framework. Target R = 8 per arm per fold. R is search noise; it does not add clusters | r, R |
| Test plan | Hashed after the smoke test and the pilot power check. Fixes the arms, R, S, the iteration cap, the season lengths, the score, the failure multiplier, the gradient-boosting grid, the one-sided direction, and the Holm family |  |
| Experiment budget | N = A · F · R search runs. L1 runs L = N · n · S · (I · |T_train| + |T_eval|). GPU hours H ≈ N · n · S · (I + 1) · e / 60. Tokens ≈ L · Tok_L1. Target R = 8, S = 3, I = 10 | H, Tok |
| T_train, T_eval, T_test | Search tasks; election tasks; experiment-only tasks | $\mathcal{T}$ |
| D1_sel | Third D1 window (15% of D1); models are selected here; frameworks are not elected here | sel |
| D1_score | Fourth D1 window (15% of D1), ending before 2025-07-01; in the protocol, the selected model is scored here for $J_{\mathrm{sel}}$; in the test phase, used only for RQ2 | score |
| Window after | D1_score followed by D0, pooled into one MASE; experiment only | after |
| Score | $-\log(e(m; w) / e(\mathrm{base}; w))$; 0 matches seasonal naive, positive is better. A failure is scored as $-\log 2$. e is MASE | $s(m; w)$ |
| Selected model | Best on D1_sel among all models built up to iteration $t(c)$ (best so far). No valid model yet: failure value | $\hat{m}(i, \tau, k, c)$ |
| Primary metric $J_0$ | $J_{\mathrm{sel}}$ with D0 as the scoring window: median over seeds of the mean over the 5 checkpoints, mean over tasks inside the cluster, then the unweighted mean over clusters. Averages the whole budget, not the final model | $J_0$(i; g) |
| Secondary metric P | Last-checkpoint score only, aggregated the same way. Not a test | P |
| $J_{\mathrm{sel}}$ | Same average as $J_0$, scored on D1_score. Elects the framework. Measures efficiency under the budget | $J_{\mathrm{sel}}(i; \mathcal{T})$ |
| Overfit gap | $s(\hat{m}; \mathrm{eval}) - s(\hat{m}; \mathrm{score})$; a diagnostic |  |
| Selection gap | $s(\hat{m}; \mathrm{sel}) - s(\hat{m}; \mathrm{score})$; winner's bias plus noise; a diagnostic |  |
| Hand-over | The $n_E$ frameworks with the highest $J_{\mathrm{sel}}$ on T_train among all frameworks of all iterations of a run; the same rule for every arm. $n_E$ fixed in the test plan, planning value 4 | $n_E$ |
| Elected framework | Highest $J_{\mathrm{sel}}$ on T_eval among the handed-over frameworks. Scores within $10^{-6}$ tie. Then lower evaluation cost, then the earlier framework in the run's order (iteration, then position) | $L1^{*}(r)$ |
| Arm | A way of producing a framework, measured on the test tasks. Three arms: L0 with feedback, no-feedback, independent sampling. ADAS only if the target budget still fits. Same election rule, same evaluation budget, shared seeds per run | a, A |
| Test phase | One pre-planned run of the saved frameworks after the freeze; the only place D0 is scored; only Tim sees D0 |  |
| Freeze | All runs finished, frameworks saved and hashed, plan hashed; then the test phase starts |  |
| L0's final report | L0's conclusion at the end of a run (strategy, adaptations, what was tested, what worked and failed); hashed, T_train only, for analysis, never to change the protocol |  |
| Cluster | Tasks sharing a publisher, physical system or inputs; never split across task sets; the unit of inference | g, G |
| Fold | One rotation of the three groups of clusters over T_train, T_eval and T_test; there are 3 |  |
| Bootstrap interval | 95% interval from resampling clusters with replacement and recomputing the mean |  |
| Sign-flip test | One-sided. Direction pre-registered: L0 higher than the other arm. Share of the $2^G$ sign flips whose mean is at least the observed one. A zero difference stays in and counts as 0. Secondary arm p-values are Holm-adjusted |  |
| RQ1 difference | Per-cluster mean of the task-level $J_0$ of L0's framework minus independent sampling's, averaged over runs | $d(r, g)$, $D(g)$ |
| Model percentile | Share of the other models of the same seed (all models it built) that the selected model beats on the window after; 0.5 is chance | $\pi(i, \tau, k)$ |
| Optimism | Score drop from D1_score to D0 of the model selected at the last checkpoint, minus that of the other models of the same seed | $O(i, \tau, k)$ |
| Election gap | $J_{\mathrm{sel}}(L1^{*}(r); T_{\mathrm{eval}})$ − $J_0(L1^{*}(r); T_{\mathrm{test}})$, as a distribution over runs | $G(r)$ |
| Framework at iteration t | The framework that would be elected if the run stopped after iteration t: top $n_E$ of iterations 1 to t by $J_{\mathrm{sel}}$ on T_train, then elected on T_eval; then measured by $J_0$ on T_test for RQ4 | $L1^{*}(r, t)$ |
