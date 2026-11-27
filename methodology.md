# Guided LLM search for forecasting frameworks

**Question.** Does LLM-driven search over agent frameworks, guided by feedback, find better forecasting frameworks than equal-budget search without feedback or random search, when tested on data sources it never saw?

**Claim.** Guided LLM search finds frameworks that are more efficient under a fixed budget than equal-budget random search, on data sources the search never saw. Efficient means good throughout the budget, not only at the last iteration: $J_0$ averages the five checkpoint scores. Where the guided search wins, the same search with the feedback removed does not improve across iterations, so the gain is the feedback and not the number of tries. The L0-L1 protocol is not the contribution. It is the instrument that makes the comparison believable: one budget, a harness the agents do not grade themselves on, election on sources the search never used, and a test score on sources nobody used.

**What is tested.**

- **Primary, RQ1.** L0 against random search, on $J_0$, on clusters that were not in the search. This is the claim.
- **Mechanism, RQ4.** L0 against the no-feedback arm, over iterations. This is why L0 wins RQ1, if it does.
- **Diagnostics, RQ2 and RQ3.** Whether the election picks well, how optimistic it is, and whether the winner overfits the tasks it searched or elected on. One analysis section and the appendix. They are not further claims. Fifteen clusters cannot carry them as peer tests.

The page states the protocol first, because the claim is only as strong as that instrument. It then states the experiment: three arms, the test, and the budget. The score is a log relative MASE against seasonal naive. A gradient-boosting pipeline with a fixed grid is the absolute reference. Pretrained forecasters are left out.

**Sources**
- Tim's messages of 27 Nov 2026: the claim is the method; RQ1 primary against random search; RQ4 the mechanism against no-feedback; RQ2 and RQ3 diagnostics; three arms, ADAS only if the budget fits; gradient boosting as the absolute reference; foundation models out; pretraining leakage; budget with target R = 8, S = 5
- Tim's messages of 26 Nov 2026: independent seeds, checkpoints, test-phase metrics $J_0$ and P, test plan, resolved questions Q1, Q3, Q8 and Q-T, cluster assignment
- Tim's messages of 23 Nov 2026: D1_sel and D1_score, $J_{\mathrm{sel}}$ over checkpoints, the test phase, the four research questions, clusters and folds
- Tim's messages of 22 Nov 2026: the seven-step L0-L1 protocol, baseline, L1 rounds, harness checks and smoke test
- Tim's messages of 20 Nov 2026 (big picture, three task banks, research questions)
- methodology_v2.tex and experiment_design/ (task bank v8_v4, fold feasibility), timthib/Report_Tsinghua; LaTeX section: https://github.com/timthib/Report_Tsinghua/pull/15
- Shengran Hu, Cong Lu and Jeff Clune, Automated Design of Agentic Systems, ICLR 2025, https://arxiv.org/abs/2408.08435

- [The L0-L1 protocol](#p)
  - [Objects, notation, task sets and data windows](#po)
  - [Steps 1 to 3: context, L0, L1 loop](#p13)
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
  - [B.3 Primary, RQ1: L0 against random search](#b3)
  - [B.4 Mechanism, RQ4: feedback against no feedback](#b4)
  - [B.5 Diagnostics, RQ2 and RQ3](#b5)
  - [B.6 Budget](#b6)
- [Model registry](#reg)
- [Our recommendations and open questions](#q)
- [Glossary](#g)

<a id="p"></a>

## The L0-L1 protocol

This is the instrument, not the contribution. It is how each search is run so that the claim compares search procedures under one budget, scored on sources the search did not use. The experiment (Part B) uses it. Normal text is validated. On this page, a box that starts with "Not settled:" is a proposal still open.

1. **Context.** Output: the objective, the constraints (a cap per L1 run, and a cap B_run for the whole run), a description of the task type, and the budget.
2. **L0 agent.** Output: frameworks L1_i, i = 1 to n, as code and prompts, hashed. L0 chooses T_1, the number of L1 inner iterations, within its budget.
3. **L1 loop.** Output, for each (i, $\tau$, k): the list of models $M(i, \tau, k)$; the registry stores $M(i, \tau, k, c)$ = the models built in iteration $t(c)$, for the 5 checkpoints c (not cumulative); plus L1's inner report. Seeds are independent. S is fixed in the test plan; the experiment targets S = 5.
4. **Select, score, $J_{\mathrm{sel}}$.** (a) Selection: $\hat{m}(i, \tau, k, c)$ = the best model on D1_sel among $M(i, \tau, k, c)$; exactly one model per (i, $\tau$, k, c), comparing only models of the same iteration. (b) Scoring of $\hat{m}$ on D1_score: $s(\hat{m}; \mathrm{score})$. (c) $J_{\mathrm{sel}}(i)$: one number per framework, plus diagnostics.
5. **Report.** Output: T_train results to L0. Back to step 2 until the provisioned iteration cap (the protocol's T, the budget's I). L0 may stop early. It does not continue past the cap, and every arm gets the same cap. After the last iteration: the frameworks of that iteration, and L0's final report (T_train only, hashed).
6. **Eval L1.** Frameworks frozen, no L0 update (one pass of the outer loop). Each L1 runs its full inner loop of T_1 iterations on T_eval with the S independent seeds, then the same step 4. Output: $J_{\mathrm{sel}}(i; T_{\mathrm{eval}})$.
7. **Elect $L1^{*}$.** Output of L0: $L1^{*}$ = the framework with the highest $J_{\mathrm{sel}}(i; T_{\mathrm{eval}})$. Also: L0's final report, saved and hashed (T_train only; for analysis, never to change the protocol). Scores within $10^{-6}$ are ties. Tie-break: lower evaluation cost, then the earlier framework in the iteration's fixed order.

```mermaid
flowchart TD
    ctx["1. Context: output: objective, constraints (cap per L1 run, B_run), task-type description, budget"]
    l0["2. L0 builds or updates frameworks: output: L1_i, i = 1 to n (code + prompts, hashed); T_1 chosen by L0"]
    l1["3. L1 loop on T_train: output: M(i, τ, k) and M(i, τ, k, c) at 5 harness snapshots (models of iteration t(c) only). Separate run per seed k, S fixed in the test plan (target 5), T_1 rounds"]
    sel["4a. Select models: output: m̂(i, τ, k, c) = best on D1_sel among M(i, τ, k, c); one model per (i, τ, k, c), same iteration only"]
    sc["4b. Score on D1_score: output: s(m̂(i, τ, k, c); score)"]
    js["4c. Framework score: output: Jₛₑₗ(i), one number per framework; diagnostics"]
    rep["5. Report to L0: output: T_train results only; after T, L0's final report (hashed)"]
    ev["6. Eval on T_eval: frameworks frozen, no L0 update; full T_1 × S seeds; then 4a to 4c. Output: Jₛₑₗ(i; T_eval)"]
    el["7. Elect L1*: output of L0: L1* = highest Jₛₑₗ(i; T_eval); also L0's final report, hashed, T_train only. Tie within 1e-6: lower evaluation cost, then earlier framework"]
    ctx -->|objective, constraints, task type, budget| l0
    l0 -->|L1_i, i = 1 to n, hashed| l1
    l1 -->|M(i, τ, k) and M(i, τ, k, c)| sel
    sel -->|m̂(i, τ, k, c)| sc
    sc -->|s(m̂; score)| js
    js -->|Jₛₑₗ(i); diagnostics| rep
    rep -.->|T_train report; next L0 iteration until T| l0
    js -->|after T: last-iteration L1_i, frozen| ev
    ev -->|Jₛₑₗ(i; T_eval)| el
```

<a id="po"></a>

### Objects, notation, task sets and data windows

Why we need this first: the protocol has only a few objects, and every later sentence and formula uses them. Each word and symbol is defined here once.

| Word | Meaning |
| --- | --- |
| Task $\tau$ | One time series to forecast, with a fixed horizon, the error measure of its task type, and its baseline and reference models. |
| Model m | A program that forecasts one task. |
| Framework L1_i | Written instructions, context and a search method that tell an AI agent how to build models for a task. L0 writes frameworks; running a framework on a task gives an L1 agent that builds models. i is the framework index. |
| L0 | The AI agent that writes and revises frameworks. It never forecasts. |
| L1 | The AI agent that runs one framework on one task and seed, and builds models. |
| Harness | Plain code, no AI. It holds the data windows, enforces the budget, runs the checks, selects models and does all the scoring, so no agent grades itself on data it should not see. |
| Budget | Hard caps, in GPU-hours and LLM tokens: one per L1 run, and B_run for a whole run of the protocol (all L0 iterations, all L1 runs and the election). Every score is conditional on them. |
| Iteration t = 1..T | One round of L0: it writes n frameworks, they run on T_train, and they are scored. T is the provisioned cap, the same for every arm. L0 may stop early and does not continue past it. |
| Seed k = 1..S | S independent L1 runs for one framework, each with its own context. S is fixed in the test plan before any run; the experiment targets S = 5. Seeds never share information. In the protocol, the seeds are used where a decision depends on them (selection and election). |
| Checkpoint c | A harness snapshot, taken outside L1, of the models built in iteration $t(c)$. Nothing in L1's loop changes at a checkpoint. The five values of c are the first L1 iteration, 1/3, 1/2 and 2/3 of the budget, and the last L1 iteration. |
| $t(c)$ | The last L1 iteration completed when spent budget first reaches fraction c. The first and last L1 iterations are checkpoints by definition. |
| $M(i, \tau, k)$ | The list of all models of framework i on task $\tau$ and seed k, over the whole L1 loop. |
| $M(i, \tau, k, c)$ | The models of that run built in iteration $t(c)$ only, not cumulative. Stored in the registry. Selection compares only these. |
| L1 inner rounds, T_1 | Rounds in which L1 improves its own models. T_1 is chosen by L0 as part of its search strategy, within the budget cap. Checkpoints are budget fractions, so they stay defined whatever T_1 is. |
| Meta-run r = 1..R | Used only in the experiment. One repetition of the protocol from an empty start, ending in one elected framework $L1^{*}(r)$. R measures how much a single real run would vary. |
| L0's final report | At the end of each run, L0 writes its conclusion: its initial strategy, how it adapted, what L1 designs it tested, what worked and what failed. Saved and hashed per run, written before the test phase, T_train information only. Used for analysis (a qualitative section), never to change the protocol. |

Three task sets. Why: L0 improves its frameworks on the training tasks, so the best framework there looks better than it is. The final choice must be made on tasks the search never used, and the score of that choice is itself optimistic, because it is the best of several. So we need a third set that nobody uses to search or to elect. We write $\mathcal{T}$ for any task set.

| Task set | Role | What L0 sees |
| --- | --- | --- |
| T_train | Search. L1 runs here at every iteration; models are selected on D1_sel and scored on D1_score; $J_{\mathrm{sel}}$ goes into L0's report. Frameworks are not elected here. | Its own report: T_train results only |
| T_eval | Election. Last-iteration frameworks, frozen, each run a full T_1 inner loop with the S independent seeds; models selected on D1_sel, scored on D1_score; $L1^{*}$ is elected by $J_{\mathrm{sel}}$. | Nothing |
| T_test | Experiment only (Part B). Never used to search or to elect. D0 here gives the honest score. | Nothing |

The data windows of each task. Why: every decision uses up the data it looks at. L1 tunes on D1_eval, so scores there are optimistic. Selecting a model on D1_sel makes its score there optimistic too, so the score is taken on D1_score, which played no part in any choice. D0 is used by nobody in the protocol, so it stays an honest test for the experiment.

| Window | Period | Who uses it | For what |
| --- | --- | --- | --- |
| D1_train | Before 2025-07-01, first 50% of D1 | L1 | L1 trains its models on it. |
| D1_eval | Before 2025-07-01, next 20% of D1 | L1 | L1 scores and improves its models. Not used for selection. |
| D1_sel | Before 2025-07-01, next 15% of D1 | Harness only. L1 never sees it. | Model selection only: the harness picks $\hat{m}$ here. Frameworks are elected later by $J_{\mathrm{sel}}$, which is computed on D1_score. |
| D1_score | Before 2025-07-01, last 15% of D1; at least one forecast horizon long | Harness only. L1 never sees it. | Scoring: the selected model's s here is the score. On T_train it goes into L0's report; on T_eval it elects $L1^{*}$, and L0 never sees it. |
| D0 | From 2025-07-01 for every task; same length (number of horizons) for every task | Nobody in the protocol | Final test, used only by the experiment (Part B). Only Tim sees it. Never used inside the protocol, even on other tasks or clusters. |

Where the windows sit. D0 starts at one fixed date for all tasks, 2025-07-01, and has the same length, in number of forecast horizons, for every task. Why: what matters is that no D1 window of any task overlaps any D0 window of any task. A single fixed D0 start guarantees this, so the D1 windows do not need common dates across tasks. How: inside each task, D1 (everything before D0) is split chronologically into four windows in time order: 50% D1_train, 20% D1_eval, 15% D1_sel and 15% D1_score. There is no shuffling. Between consecutive windows there is a gap of about one forecast horizon, so lagged features do not leak across a boundary, and D1_score must be at least one full forecast horizon long (the smoke test checks it). Then comes D0. In the experiment only, we also use the window "after": D1_score followed by D0.

A rule of the protocol: D0 is never used inside the protocol, even on other tasks or clusters. Anything from the test period would teach frameworks that period's shocks and regime. That is temporal contamination, whether or not the task or the cluster is the same.

<a id="p13"></a>

### Steps 1 to 3: context, L0, L1 loop

Step 1, context. Why: L0 needs to know what it is aiming for. How: the context states the objective, which is to output the most efficient L1 framework for a task type under constraints. It holds the constraints, a description of the task type, and past performance if available. The constraints are a compute budget per L1 run, and a budget B_run for the whole run, both in GPU-hours and LLM tokens. The harness enforces them as hard caps and logs the actual use. Output: the objective, the constraints, a description of the task type, and the budget. Why this design: every framework works under the same caps, so every performance number in this protocol is conditional on these constraints. That is what "efficient" means here.

Step 2, L0 agent. Why: how L1 is instructed decides how good its models are, and we let an AI search for the best instructions. How: L0 reasons from the context to define or update its research strategy over the space of L1 frameworks. It then builds or updates the frameworks: their context, or the shape of their search over model architectures. L0 also chooses T_1, the number of L1 inner iterations, as part of its search strategy, taking its budget into account. Output: frameworks L1_i, i = 1 to n, as code and prompts, hashed.

Step 3, L1 loop. Why: a framework is only instructions; to judge it we need the models it produces. How: for each framework i and each seed k in S, with S fixed in the test plan (target 5), there is a separate L1 run with its own context. In that run, for each training task $\tau$, L1 builds models, trains them on D1_train, evaluates them on D1_eval with a score u that L0 chooses for the framework (u may differ between frameworks), does its own checks, and updates its own context. That repeats for T_1 inner iterations, a number L0 chooses within the budget. Seeds never share information. The number of models depends on L1_i, the task and the seed, and there is no cap on it. Output, for each (i, $\tau$, k): the list of models $M(i, \tau, k)$, the checkpoint sets $M(i, \tau, k, c)$ (models built in iteration $t(c)$ only), and L1's inner report.

How the context is updated. L1 updates its context only from its own D1_eval scores, its own checks and its own inner report. It never sees D1_sel or D1_score, and there is no harness selection or scoring inside the loop. This is like a practitioner who uses a validation set at each iteration and looks at a held-out set only at the end. Selection and scoring happen later, in step 4, on the harness snapshots.

Checkpoints. Nothing changes inside L1's loop at a checkpoint. A checkpoint is a harness snapshot, taken outside L1, of the models built in the iteration $t(c)$ that matches budget fraction c. $t(c)$ is the last L1 iteration completed when spent budget first reaches fraction c; the first and last L1 iterations are checkpoints by definition. The five values of c are the first L1 iteration, 1/3, 1/2 and 2/3 of the budget, and the last L1 iteration. The snapshot is the set $M(i, \tau, k, c)$: only the models built in that iteration, not all models so far. Because the checkpoints are budget fractions, they are defined whatever T_1 is. If that set is empty, or if two fractions land on the same iteration, the scoring rule in step 4 applies: carry forward the last valid model, or reuse the shared iteration's score, and record which of the two happened.

Why seeds stay independent. A real single run never has the other seeds' results. If L1 could see all S seeds at once, it would update its models from a pooled view, and the across-seed spread that the median in $J_{\mathrm{sel}}$ is meant to capture would collapse.

Seeds in practice, and in this protocol. Researchers mostly use one seed while they are developing a method, and several seeds at decision and reporting time. The protocol itself is a single real run, the kind a practitioner would do to elect one L1 framework. The S seeds are used where a decision depends on them: selection and election, in steps 3 to 4 and 6. R, the number of repeated meta-runs, exists only in the experiment, to measure the variability of that single run. S and R are not interchangeable: S is noise inside one search, R is noise across searches.

Inside an L1 round. Why: L1 must be able to improve its models. How: it trains on D1_train and evaluates on D1_eval. The framework itself handles the training process, the eval scoring, its own checks and the content of its own inner report, and comparing training and eval performance is up to it. Designing this well is L0's job. There are no harness checks inside L1 rounds. Why this design: any abuse of D1_eval produces models that overfit it, their D1_score scores drop, and $J_{\mathrm{sel}}$ penalises the framework. The incentives are aligned without policing each round.

<a id="p4"></a>

### Step 4: select models and score frameworks

Why we need it. L0 needs feedback on how well each framework did. We judge a framework on two things at once: does it produce strong models, and can a good one be found among them without being fooled by luck.

How it works, in chronological order. First we need a score. On a window w, $e(m; w)$ is the MASE of model m, and $e(\mathrm{base}; w)$ is the MASE of seasonal naive. w is one of sel (D1_sel), score (D1_score), 0 (D0) or after (D1_score then D0). The primary score is the log relative MASE:

$$
s(m; w) = -\log\frac{e(m; w)}{e(\mathrm{base}; w)}
$$

s = 0 means no better than seasonal naive. A positive value means better. An improvement of ×2 and a worsening of ×2 are $+\log 2$ and $-\log 2$, the same distance. There is no second model in the denominator. The mean of s over tasks is the log of the geometric mean of the MASE ratios, which is the usual way to average relative errors. The cluster mean of those task scores is the unit of analysis. The protocol still computes a task score first (median over seeds, mean over the five checkpoints). Statistics are then on clusters, as in B.2.

A failed model is not a missing score. Its MASE is set to $2 \times e(\mathrm{base})$, so $s = -\log 2 \approx -0.69$. A real forecast that is worse than that keeps its real value; the assignment applies only to failures. The appendix repeats the analysis with $\times 1.5$ and $\times 4$ ($s = -\log 1.5$ and $s = -\log 4$). Failure rates are reported next to $J_0$, separately from the score.

(a) Selection. For each framework, task, seed and checkpoint, the harness takes only the models built in that checkpoint's iteration, the set $M(i, \tau, k, c)$, and picks the model with the best s on D1_sel. Models from earlier iterations are not in the comparison. There is no cap on the number of models. The output is exactly one selected model per (i, $\tau$, k, c):

$$
\hat{m}(i, \tau, k, c) = \operatorname{argmax}_{m \in M(i, \tau, k, c)} s(m; \mathrm{sel})
$$

(b) Scoring. That selected model is then scored on D1_score. The output is $s(\hat{m}(i, \tau, k, c); \mathrm{score})$.

(c) The framework score. Those scores are aggregated into one number per framework, $J_{\mathrm{sel}}(i)$, plus the diagnostics (next section). Models are selected on D1_sel; frameworks are elected later by $J_{\mathrm{sel}}$, which is computed from scores on D1_score.

Why this design. Having more models does not inflate the score. The lucky draw happens on D1_sel, but the score is measured on D1_score, which played no part in the choice. So a framework that returns many models gains only if choosing from many really finds a better model; its winner's bias stays on D1_sel and does not reach the score. There is no overfitting to D1_eval either: D1_eval plays no part in selection, and L1 never sees D1_sel or D1_score. And it is faithful to practice: one hidden set to select, a final hidden set to check. The cost is that each window is shorter, so scores are noisier; the smoke test checks that noise against the two numbers in the smoke-test section. When a checkpoint's iteration saved models, selection uses only those models, so a later iteration that gets worse is scored as worse. An empty checkpoint is the exception in the next section.

Two alternatives we rejected. Taking the framework's first pick on D1_eval: it rewards models that overfit D1_eval, and it is not how a researcher would select. Capping the candidates at the top k: with k fixed, it still advantages frameworks that return many models, because the score is measured on the same data used for selection.

Why this measure. MASE divides the absolute forecast error by the in-sample error of seasonal naive, so it is scale-free and uses absolute error rather than squared error. The log ratio then makes a factor-of-two gain and a factor-of-two loss the same size, and it has no second term that can approach zero and blow the score up. MAPE is not used: it blows up when values are near zero.

- **a — Comparable across tasks.** s has no unit. The mean of s is a geometric mean of relative MASE, so tasks can be averaged inside a cluster.
- **b — No cherry-picking.** The recipe is fixed before any run and neither L0 nor L1 can tune it.
- **c — One scale per task.** The seasonal period differs by frequency, so the same rule is applied to each task with the m in the table below.

**MASE, fixed before any run.**

The scale is the in-sample MAE of seasonal naive on that task's D1_train only. Seasonal naive repeats the value from m steps earlier. One MASE per task: absolute errors are averaged over every horizon step and every forecast origin in the window, then divided by the scale. Horizon steps are not weighted differently. Missing target values are left out of both the numerator and the scale, and the count is logged.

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

**Checkpoints with nothing to score.** A checkpoint with saved models is scored from those models only. A checkpoint with no saved model carries forward the most recent valid model saved before it: the checkpoint asks what you would have at this budget. If no earlier model is valid, the checkpoint gets the failure value $-\log 2$. If two budget fractions land on the same iteration, both checkpoints get that iteration's score, and the mean of five counts it twice. The registry records how often a checkpoint was carried forward, how often it took the failure value, and how often two checkpoints shared an iteration.

What we deliberately do not monitor: every inner round. Scoring every model at each of the T_1 inner rounds is too expensive, and rewarding the best D1_eval score along the way would encourage overfitting. Instead, the harness takes five snapshots (the first L1 iteration, 1/3, 1/2 and 2/3 of the budget, and the last L1 iteration), each of the models built in that iteration only, and $J_{\mathrm{sel}}$ looks at those, which rewards speed to performance at a small fixed cost.

Luck at the model level. A framework builds many models, and one may look good on D1_sel by chance. Because the selected model is scored on D1_score, a window it was not picked on, its score is noisy but not biased upward: a model that was lucky on D1_sel is not lucky again on D1_score on average.

<a id="pj"></a>

### The framework score $J_{\mathrm{sel}}$

Why we need it. L0 needs one number per framework, and that number should reward efficiency under the budget, not one lucky final state. $J_{\mathrm{sel}}$ averages the five checkpoints, so it measures performance throughout the run. It is not a measure of the model a user would deploy at the end; that number is P, and it is secondary. At each checkpoint the harness selects on D1_sel and scores the selected model on D1_score. A failure at that checkpoint scores $-\log 2$. $J_{\mathrm{sel}}$ of framework i on a task set $\mathcal{T}$ is the mean over tasks of the median over seeds of the mean over the 5 checkpoints.

$$
J_{\mathrm{sel}}(i; \mathcal{T}) = \frac{1}{|\mathcal{T}|} \sum_{\tau \in \mathcal{T}} \operatorname{median}_{k}\left[ \frac{1}{5} \sum_{c} s(\hat{m}(i, \tau, k, c); \mathrm{score}) \right]
$$

Why this design. Averaging the five budget fractions, from the first L1 iteration to the last, rewards a framework that is good early and stays good, and stops one lucky last iteration from deciding the score. When a checkpoint saved models, only those models are compared, so a later iteration that gets worse lowers the average. When it saved none, the carried-forward model is what the budget had produced so far. Two checkpoints on the same iteration contribute the same score twice; that is the average of budget fractions, and the rate is reported rather than edited out. The trade-off is intended: under a fixed budget, a framework that becomes good only at the end is penalised. Selecting on D1_sel and scoring on D1_score keeps winner's bias out of each value. The median over seeds resists one lucky or broken seed. The cluster mean of the task scores is what later tests use.

Diagnostics shown next to $J_{\mathrm{sel}}$ in the report, for the selected model at the last L1 iteration. They help interpret $J_{\mathrm{sel}}$ but are not part of the election.

- **a — Overfit gap.** $s(\hat{m}; \mathrm{eval}) - s(\hat{m}; \mathrm{score})$: how much L1's own view of its model is too optimistic. It comes from luck (noise) plus overfit; see below how we separate them.
- **b — Selection gap.** $s(\hat{m}; \mathrm{sel}) - s(\hat{m}; \mathrm{score})$: the winner's bias of selecting on D1_sel, plus noise, read with the same separation.
- **c — Rank agreement.** Kendall agreement between the D1_eval and D1_sel rankings of a framework's models, computed within each checkpoint iteration (only the models built in $t(c)$), then averaged over checkpoints and over (task, seed) pairs with at least 3 models in that iteration. Averaging removes noise but not attenuation bias: the value is lower for frameworks whose models are similar, and that stays in the average.

Luck or overfit in a gap. Any score gap, such as the two gaps here or the gaps in the experiment, is luck (noise) plus a systematic part (overfit or selection bias). We separate the two like this:

- **1. The mean gap estimates the systematic part.** Overfit is a systematic bias, while noise averages to zero, so the mean gap over (task, seed) pairs estimates overfit.
- **2. The spread estimates noise.** The spread of the gap, seed to seed and across clusters (cluster bootstrap), estimates the noise.
- **3. Overfit is declared only when clear.** Only if the cluster-bootstrap 95% interval of the mean gap excludes 0.

<a id="ph"></a>

### Harness checks before scoring

Why we need it. A score only counts if the model is usable, can be rebuilt, and did not use data it should not have. How it works: before a selected model is scored on D1_score, the harness runs three checks on it. Any failure gives $s = -\log 2$.

- **1. Output validity.** Correct horizon, no NaN or infinite values.
- **2. Reproducibility.** The harness re-runs the saved model with the seed stored in the registry and compares its error with the logged error, under the rule below.
- **3. Temporal leakage.** Training timestamps lie within D1_train.

The budget is a guarantee, not a check. The harness enforces the hard cap so that going beyond it is impossible: the run is stopped at the cap, and only models already saved in the registry count.

Why a seed is not enough. A seed makes runs identical in theory, but in practice results can still differ, for four reasons:

- **a — Unseeded generators.** Python, NumPy, PyTorch, CUDA and data-loader workers each have their own random generator.
- **b — Non-deterministic GPU operations.** Parallel sums run in a varying order, and floating-point addition is not associative.
- **c — Environment differences.** Library versions, GPU type, thread count.
- **d — External API calls at prediction time.** For example an LLM, which is not reproducible even at temperature 0.

The rule:

- **a — Seed everything, deterministic mode on.** Seed every generator and turn on deterministic mode (`torch.use_deterministic_algorithms(True)` and the related settings).
- **b — Fixed environment.** Run in a fixed, hashed container on the same GPU type.
- **c — Stable performance, for all models.** A model fails ($s = -\log 2$) if its re-run error on D1_sel differs from the logged error by more than 5% (relative).
- **d — Exact equality is only recorded.** Whether predictions are bit-identical is written to the registry, but it is not a pass condition.

Why this design. What matters is that performance is stable, not that predictions are bit-identical. It follows the 15 Nov rule: models are scored exactly as L1 outputs them, and randomness that belongs to the model is allowed. One rule for every model avoids deciding case by case which models are allowed to vary. A failure value of $-\log 2$ makes a broken model count as a bad result, never as a missing one. It is the score of a model twice as bad as seasonal naive, in the same units as every other score.

<a id="p57"></a>

### Steps 5 to 7: report, eval, elect $L1^{*}$

Step 5, report. Why: L0 must learn which frameworks worked. How: $J_{\mathrm{sel}}(i; T_{\mathrm{train}})$, its diagnostics and the key interpretation mechanisms go into a report that becomes the context of the next L0 iteration. Output: T_train results only, fed back to step 2, until T iterations. After T iterations the output is the frameworks of the last iteration, and L0's final report (below). Why this design: the report holds T_train results only. L0 never sees anything from T_eval, otherwise T_eval would stop being held out. The outer cap T is provisioned, and it is the same for every arm. L0 may stop early. It does not continue past the cap.

A risk: L0 can overfit D1_sel through the T_train feedback, by tuning frameworks until they look good on the D1_sel windows of the training tasks. The report holds $J_{\mathrm{sel}}$ and the two gaps (overfit and selection) on T_train. Safeguards: L0 only gets T_train results; the election happens on T_eval, tasks L0 never sees; we report the gap between $J_{\mathrm{sel}}$ on T_train and on T_eval across the outer iterations (RQ3); and D1_score is never used for selection.

Step 6, eval L1. Why: the final choice must be made on tasks the search never used. L0 adapts its frameworks to T_train over the iterations, so a framework can look good there by luck on those particular tasks; that is why frameworks are elected on T_eval, by $J_{\mathrm{sel}}$, not by a selection on D1_sel. How: the last-iteration frameworks are frozen. There is no L0 update: this is one pass of the outer loop, not T more L0 iterations. Each of those frameworks then runs its full inner loop of T_1 iterations on T_eval, with the S independent seeds, exactly as in step 3. Then the same step 4 follows: models are selected on D1_sel among the models of each checkpoint iteration, scored on D1_score, and aggregated into $J_{\mathrm{sel}}(i; T_{\mathrm{eval}})$. Output: $J_{\mathrm{sel}}(i; T_{\mathrm{eval}})$ for each last-iteration framework. Why the full T_1, not one inner iteration: one iteration would rank frameworks on early output, would favour fast starters, and would drop 4 of the 5 checkpoints, so $J_{\mathrm{sel}}$ on T_eval would not measure the same thing as $J_{\mathrm{sel}}$ on T_train.

Step 7, elect $L1^{*}$. How: the rule is deterministic. Models have already been selected; now frameworks are elected. The protocol is a single real run: $L1^{*}$ is the last-iteration framework with the highest $J_{\mathrm{sel}}$ on T_eval. This $L1^{*}$ is the output of L0. At the end of the run, L0 also writes a final report: its initial strategy, how it adapted, what L1 designs it tested, and what worked and what failed. That report is saved and hashed per run. It is written before the test phase, so it contains only T_train information. It is used for analysis only, in a qualitative section of the experiment; it never changes the protocol. In the experiment we repeat the protocol R times, and write $L1^{*}(r)$ for the elected framework of run r.

$$
L1^{*} = \operatorname{argmax}_{\text{last-iteration frameworks } i} J_{\mathrm{sel}}(i; T_{\mathrm{eval}})
$$

Scores that differ by less than $10^{-6}$ are equal. The framework with the lower evaluation cost wins; if those costs are also equal, the earlier framework in the iteration's fixed order wins. When frameworks are ranked rather than elected, ties use average ranks: two frameworks tied for 2nd both get 2.5. Why this design: no judgement call is left, and the same scores produce the same winner every time. $L1^{*}$'s eval score is optimistic because it is the best of several; the unbiased number comes later, from T_test with D0, in the experiment. This is the winner's bias of the argmax: picking the highest of several noisy $J_{\mathrm{sel}}$ scores also picks the luckiest.

<a id="tp"></a>

### The test plan, written once before any run

Why we need it. The experiment will produce many numbers. If we could choose a metric, a statistical test or an arm after seeing D0, we could pick whatever looks best (multiple testing, or tuning to the test period). So everything that touches D0 is decided first. This is methodology, not a step of the experiment's run order.

How it works. Once the smoke test has measured cost, and before the experiment, we write the test plan and hash it. It fixes every run, task, seed and measure: the arms, R, S, the provisioned iteration cap I, the folds and the cluster groups, the season lengths, the pinned LLM and its training cutoff, the failure multiplier, the gradient-boosting grid, the test-phase runs, the primary metric $J_0$ and the secondary metric P (both defined in B.1), and the statistics (cluster bootstrap and one-sided sign-flip, B.2 and B.3). One primary comparison is declared in advance, and its direction with it: L0 higher than random search on $J_0$, out of cluster. The sign-flip for that comparison is one-sided. Secondary arm comparisons, L0 against no-feedback and L0 against ADAS if ADAS is run, are one-sided in the same direction and Holm-corrected as a family. The primary test is not in that family. RQ4 is the mechanism plot, not a pointwise test. RQ2 and RQ3 are diagnostics. Why this design: after the hash no choice is made after seeing D0. The smoke test and the pilot may raise S or R, and may leave ADAS out. They may not change the comparison or its direction.

<a id="st"></a>

## Smoke test

Why we need it. A full experiment is expensive, and a broken pipe found late wastes all of it. So before launching, we run a small version of everything and test each guarantee the protocol relies on. How it works: each row is one thing we run, what it tests, and what counts as a pass. The smoke test checks that everything works end to end, and measures the two numbers the budget depends on: e, the GPU minutes to evaluate one candidate on one seed across the training tasks, and the LLM tokens per outer iteration. Why this design: every row targets one rule of the protocol. The smoke test does not choose the claim. It tells us whether R = 8 and S = 5 still fit.

| What we run | What we test | Pass criterion |
| --- | --- | --- |
| Seasonal naive fitted on all tasks | The MASE scale, and the drop rule | Scale at least $10^{-8}$ after the m = 1 fallback, or the task is on the hashed drop list |
| Window split of D1 | D1_score is at least one forecast horizon long | D1_score long enough on every task that is kept |
| Same configuration, same seed, twice | Determinism of s | $|\Delta s| < 0.01$ on every task |
| S seeds on the smoke-test tasks | Seed noise against the effect the plan can detect | $\mathrm{SD_{seed}} \le \mathrm{MDE}/2$. If it fails, raise S before the plan is hashed |
| Tiny end-to-end run (R = 1, a tiny B_run, 2 frameworks, 2 tasks, S = 3) | The whole pipeline, including checkpoint saves | Registry entries at every checkpoint, scores, $J_{\mathrm{sel}}$ and a report are produced |
| Sandbox probe | L1's access to data and network | L1 cannot read D1_sel, D1_score or D0; no network except the LLM endpoint |
| A deliberately over-budget framework | The budget cap | Stopped at the cap; only models already saved count |
| Re-run a sample of selected models, including known stochastic ones, under the reproducibility rule | How many models fail the 5% rule, and whether exact equality holds on our GPUs (recorded only) | Failures counted and listed; the rule itself is unchanged |
| A deliberately broken model | The failure path | It gets $s = -\log 2$ |
| Report generation | Report content, including L0's final report | No T_eval or D0 information in L0's reports; the final report is saved and hashed |
| Registry retrieval | Every model and framework retrievable by run, step, framework, task, seed and checkpoint | Lookup succeeds and the hash matches |
| Outer iterations under the cap | How many outer iterations fit in the provisioned cap, and whether the five mechanism points fall on different iterations | Cap recorded; coinciding points reported. The cap is not raised or rewritten to manufacture a curve |
| Cost measurement | e and the LLM tokens per outer iteration | Logged; they replace the assumptions in the B.6 table |

The sizing sequence, in this order. The smoke test cannot be skipped. It does not set the claim, the arms, or the metric. The plan is hashed only after the determinism check passes and both power checks pass.

1. **Smoke test.** The tiny end-to-end run: everything works. Measure e and the LLM tokens per outer iteration, and replace the assumptions in B.6. T in the rest of this page stays the outer-iteration cap. Determinism: the same configuration with the same seed, run twice, passes if $|\Delta s| < 0.01$ on every task. GPU nondeterminism can move a score by a little; that tolerance is the allowance. Also compute $\mathrm{SD_{seed}}$, the standard deviation across seeds of the cluster-level score.
2. **Pilot, the power check for R.** One fold, about 5 runs of L0 and about 5 of random search, scored only on T_train with $J_{\mathrm{sel}}$. It never uses T_eval or D0, and it is discarded. It estimates $\sigma_{\Delta}$, the standard deviation of the cluster-level paired differences, and $\mathrm{SD_{run}}$, the standard deviation of a cluster-level score across runs. $\mathrm{MDE} = 0.65 \times \sigma_{\Delta}$, the planning effect from B.6, in the pilot's units. The pilot may not change the metric, the space, the direction, or the arms.
3. **Raise S or R until both gates pass.** Seeds pass if $\mathrm{SD_{seed}} \le \mathrm{MDE}/2$; otherwise raise S, using the budget formula, and remeasure $\mathrm{SD_{seed}}$. Runs pass if $\mathrm{SD_{run}} / \sqrt{R} \le \mathrm{MDE}/2$ at the planned R; otherwise raise R the same way. The target remains R = 8, S = 5, and the floor remains R = 3, S = 3. ADAS is added only if the setting that passes both gates still has room. Neither gate may be waived to fit ADAS.
4. **Hash the test plan** with that R and S, the pinned model, and its cutoff.
5. **Experiment.** The full runs and the test phase, only after the plan is hashed.

<a id="b"></a>

## Part B. The experiment

<a id="b1"></a>

### B.1 Claim, arms, and the test phase

The experiment tests the claim. It runs each arm R times, elects one framework per run with the protocol, and scores that framework on clusters the search never used. Part B does not change how a single search elects. It adds the other arms, the sealed test, and the three roles above (primary, mechanism, diagnostics).

The question is about data sources the search never saw. A whole cluster goes to one bank, so no test task shares a publisher, system, or inputs with a training task. Within-cluster transfer is a different question, and this experiment does not ask it.

Three arms. Each one elects with steps 1 to 7, under the same provisioned iteration cap, the same S, and the same per-candidate evaluation budget. Runs are paired by shared seeds.

| Arm | How its frameworks are produced | Role |
| --- | --- | --- |
| L0 with feedback | The protocol as written. Same pinned LLM as the no-feedback arm. | The method. |
| No-feedback | The same agent, the same interface, the same budget. It never sees scores or reports. The report is the only thing removed. | Mechanism (RQ4). Holds the action space fixed. |
| Random search | Frameworks drawn from a declared space. No LLM calls. Same number of evaluated candidates and the same evaluation budget. | Primary comparator (RQ1). |

Equal budget is that contract, not a shared prompt. L0 against random search asks whether guided LLM search beats unguided sampling in the declared space. L0 against no-feedback asks whether the feedback, rather than the LLM or the number of tries, is what moves the score. Random search is not a second prompt.

ADAS (Hu, Lu and Clune, ICLR 2025) is the closest prior method: a meta-agent that searches over agent designs in code. It is added only if R = 8 and S = 5 still fit after the smoke test (B.6). If it is added, it elects with the same protocol and the same budget, with the adaptation written down before any run. It is not part of the claim, and it is not a second primary test. AIDE and BOHB are not in the experiment.

**Absolute reference.** Seasonal naive is the denominator of s. s = 0 is that baseline, not a result. The absolute reference is one pipeline, gradient boosting, fit separately on each task. It is trained on D1_train only. The grid point is chosen on D1_eval only. It never sees D1_sel, D1_score, or D0. The harness reports its s on D0 beside $J_0$. It is not an arm and it enters no test. We use a tree rather than an N-BEATS or PatchTST pipeline because a tree fit on this task has no pretraining corpus. One reference, not two.

The pipeline is fixed, so a reviewer can see it was not tuned more loosely than the frameworks.

- **Model.** LightGBM, one direct model per horizon step, L1 loss, seed 0.
- **Lags.** 1, 2, 3, m, and 2m. Hourly series (m = 24) also use lag 168. That lag is an alternative baseline. MASE still uses m = 24 on all five hourly series.
- **Calendar.** A linear time index. Hour of day when the series is finer than daily, day of week when it is finer than weekly, month of year when it is finer than yearly. Two Fourier harmonics of the seasonal period m, and two of the year.
- **Grid, eight points.** num_leaves in {15, 31}, learning_rate in {0.05, 0.1}, n_estimators in {200, 500}. min_child_samples = 20, subsample = 0.8, colsample_bytree = 0.8. For each task the harness keeps the point with the best mean s on D1_eval. A tie within $10^{-6}$ goes to fewer trees, then the lower learning rate, then fewer leaves.

Beside $J_0$ we also report, as a description and not as a test, the share of the log-gap to this reference that the framework closes: $s(\mathrm{framework}) / s(\mathrm{GBM})$. The naive score is 0, so that ratio is the fraction of the way from seasonal naive to the tree. It is computed only on tasks where the tree beats seasonal naive by at least 5% in MASE, $e(\mathrm{GBM}) \le 0.95 \, e(\mathrm{base})$. That cutoff is pre-registered. Tasks that miss it are counted and left out of the ratio.

**Why foundation models are out.** Pretrained forecasters (Chronos, TimesFM, Moirai, and models of that kind) are excluded. Their pretraining corpora overlap these public sources. The D0 seal does not touch weights that already saw the series. A win or a loss against them would mix search quality with memorization. Leaving them out limits external validity: the result does not say whether the elected framework beats a foundation model. That is a deliberate trade-off.

**What the seal does not cover.** D0 stops the protocol from fitting on the test period. It does not stop the LLM from having learned these sources in pretraining. The series are public and old: ENTSO-E-style energy data, arXiv counts, FluNet, bike counts, and the others. Two leaks, kept separate:

1. **The history before D0.** The model can know the publisher, the seasonal shape, and past shocks, and that knowledge can enter the frameworks L0 writes. This inflates absolute skill. It does not by itself favor L0 over no-feedback, because both call the same pinned model. It does favor both LLM arms over random search, which calls no LLM, and over the gradient-boosting reference, which is fit only on D1_train. We say so when we read the absolute level. We do not claim that level is what a model ignorant of these publishers would score.
2. **D0 itself.** If the pinned model's training cutoff is on or after 2025-07-01, the test window can sit inside the training data, and $J_0$ is not a prospective score. The gate: the published training cutoff must be strictly before 2025-07-01. We record the model id, the cutoff, and the vendor URL in the registry. A missing cutoff fails the gate. Browsing and web search stay off.

No model is pinned yet, so the gate is not signed off. Checked on 27 Nov 2026. Anthropic's help page, fetched that day, puts every current Claude from Haiku 4.5 upward at July 2025 or later (Haiku 4.5 through July 2025, Opus 4.6 and Sonnet 4.6 through August 2025, Opus 4.7 and the Claude 5 line in 2026). None of them clears a cutoff strictly before 2025-07-01. Claude Opus 3 (August 2023) does, and it is not a serious search model. A June 2026 compilation of vendor docs, which we re-read on the model page the day we pin, put Gemini 2.5 and the Gemini 3 family at January 2025 (clears D0) and GPT-5 / GPT-5.1 at 30 September 2024 (clears); GPT-5.2 and later were at 31 August 2025 or 1 December 2025 (fails). The search model is chosen because its cutoff is before July 2025, not because it is the default flagship.

The statistical unit is the cluster, and there are 15. More seeds or repeats do not add clusters. They only make each cluster's estimate less noisy. The budget and the minimum detectable effect are in B.6.

The test phase. How: after all R runs of every arm and fold finish (the freeze), the elected frameworks $L1^{*}(r)$ and the frameworks $L1^{*}(r, t)$ needed for the mechanism plot are saved as fully re-runnable objects: code, prompts, pinned LLM version, temperature, budget and container, all hashed. The test plan, hashed after the smoke test and before the experiment, fixes every run, task, seed and measure. Then the test phase runs once, soon after the search, before the provider changes the pinned model.

1. **Finish all R runs.** For every arm and fold; each run ends with its elected framework $L1^{*}(r)$.
2. **Save frameworks as re-runnable objects.** Code, prompts, pinned LLM version and its training cutoff, temperature, budget, container; all hashed.
3. **Run each arm fresh on each test task.** Full budget, S independent seeds, as in step 3 of the protocol: D1_train and D1_eval only for L1. Score the gradient-boosting reference on the same tasks.
4. **Select and score.** Selection on D1_sel at the 5 budget-fraction checkpoints, exactly as in the protocol; scoring on D0. D1_score is scored only for the diagnostics. The harness computes D0 scores in one batch; only Tim sees them.
5. **Read the results in order.** RQ1, then the RQ4 curves, then the diagnostics. The formulas are below.

The test-phase metrics. Why: in the test phase we no longer elect a framework. We measure the framework an arm delivered. How: in each run r, each arm is run fresh on each test task $\tau$ with the full budget and S independent seeds. For every seed k and each of the 5 budget-fraction checkpoints c, selection on D1_sel gives one model $\hat{m}(i, \tau, k, c)$, exactly as in the protocol. Here i is the framework the arm elected in run r.

Primary metric (RQ1): framework performance $J_0$. It is the protocol's $J_{\mathrm{sel}}$ formula with D0 replacing D1_score as the scoring window, so it measures a framework the way the protocol does: the average of the five checkpoint scores, which is efficiency under the budget, not final quality. It is the same formula for every arm. First one value per task, then the mean over the tasks of a cluster. A failed checkpoint scores $-\log 2$.

$$
J_{0}(i; \tau) = \operatorname{median}_{k}\left[ \frac{1}{5} \sum_{c} s(\hat{m}(i, \tau, k, c); 0) \right]
$$

$$
J_{0}(i; g) = \frac{1}{|g|} \sum_{\tau \in g} J_{0}(i; \tau)
$$

The number that enters the test is the unweighted mean of $J_0(i; g)$ over the test clusters. A cluster with more tasks does not count more than a cluster with one. One primary comparison is declared in advance, in the hashed test plan: L0 against random search on $J_0$, one-sided, L0 higher. Why $J_0$: the arms are compared on the same scale the protocol elects on, with the seeds kept independent through the median, and with no model picked after the fact.

Secondary metric: model performance P. For each seed k, $m^{*}(i, \tau, k)$ is the best model on D1_sel among that seed's last-iteration models, which is the model $\hat{m}(i, \tau, k, \mathrm{last})$ at the last checkpoint. The task value is the median over seeds of its score on D0. The reported P is then the mean inside each cluster and the unweighted mean over clusters, the same aggregation as $J_0$.

$$
P(i; \tau) = \operatorname{median}_{k} s(m^{*}(i, \tau, k); 0)
$$

Why P: the last models are what a user would deploy. P is $J_0$ restricted to the last checkpoint. A failed last model still scores $-\log 2$. P is reported next to $J_0$ and is not a second test. D1_score is still scored in the test phase, but only for the diagnostics.

Why this design. Saving frameworks rather than piles of models keeps storage small and makes the test a true re-run of what a user would get. A hashed plan means no choice is made after seeing D0. Running soon after the search keeps the LLM the same. Previously built models are never scored on D0: every D0 score comes from a fresh run in the test phase.

> **The seal rule.** D0 scores are computed only in the test phase, in one batch, by the harness. Nobody, L0 and L1 included, sees any D0 number before that, and we make no design change after Tim opens them. Only Tim sees D0.

Luck in the experiment. With many models, frameworks and tasks, some results will look good by chance. The experiment handles this as follows.

- **1. Honest score.** D0 of T_test is the score of $L1^{*}$: nobody used those tasks or that period to search or to elect. The pretraining paragraph above is the remaining leak.
- **2. The comparator is random search.** Same election rule, same evaluation budget, no LLM. Beating it is RQ1.
- **3. Diagnostics, not extra tests.** The election gap against random search, and the train/eval/test gaps, are reported so a reader can see whether RQ1 is an artifact. They are not further claims (B.5).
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

The limits. Fifteen clusters, one collection of public series. The claim is the comparison on these clusters, not a law about a task type. $L1^{*}$ differs between folds, because each fold is a separate search; the three folds are three replications, and the pooled number is a summary. The coverage rule still applies: economics, health and hydrology represented in training when possible; if a domain has no training cluster, make it training-only and add a with/without sensitivity. The old four-fold lock with "election-once" clusters is gone; any black text in the report's Definitions section that still mentions election-once is superseded.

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

### B.3 Primary, RQ1: L0 against random search

Question. On clusters the search never used, is $J_0$ of the framework L0 elects higher than $J_0$ of the framework random search elects, at the same budget?

This is the claim. $A(r)$ is the framework random search elects in the paired run $r$. The direction is pre-registered: $D(g) > 0$ means L0 is more efficient under the budget than random search. The sign-flip is one-sided in that direction. L0 against no-feedback, and L0 against ADAS if ADAS is run, are secondary arm comparisons. They use the same one-sided direction, and their p-values are Holm-adjusted as one family. The primary test is not in the family. The gradient-boosting s, and the log-gap ratio on tasks where the tree beats naive by at least 5% in MASE, sit beside the means. Neither is a term in $D(g)$.

How. For each run $r$ and each test cluster $g$, take the mean over its tasks of the difference of the task-level $J_0$; then average over runs; then report over clusters.

$$
d(r, g) = \frac{1}{|g|} \sum_{\tau \in g} \bigl[ J_{0}(L1^{*}(r); \tau) - J_{0}(A(r); \tau) \bigr]
$$

$$
D(g) = \frac{1}{R} \sum_{r=1}^{R} d(r, g)
$$

We report the mean of $D(g)$ over the G clusters, its cluster-bootstrap 95% interval, the count of clusters with $D(g)$ above 0, and the one-sided sign-flip p-value. A cluster with $D(g) = 0$ stays in the flips and contributes 0. The sign-flip treats the 15 cluster differences as independent. The three folds are the check: a pooled p-value whose folds disagree in sign is not a result. P, the last-checkpoint score, is reported next to $J_0$ and is not a second test. Secondary arm p-values, if reported, carry the Holm adjustment.

With 15 paired clusters, a one-sided test at $\alpha = 0.05$ with 80% power can detect an effect of about 0.65 times the standard deviation of the per-cluster differences (normal approximation; 0.68 using the t critical value on 14 degrees of freedom). Smaller effects are unresolved. B.6 records this as the minimum detectable effect.

Why this way. Pairing by task removes task difficulty. Averaging over runs takes search noise out before the cluster statistics. Random search uses the same election and the same evaluation budget, so the difference is the guided search against sampling in the declared space.

<a id="b4"></a>

### B.4 Mechanism, RQ4: feedback against no feedback

Question. If L0 beats random search, is that because of the feedback, or because a search that runs for many iterations gets more tries?

This is the mechanism, not a second claim. The no-feedback arm is the same agent with the report removed. Both arms are provisioned the same iteration cap. The protocol calls that cap $T$; the budget calls it $I$.

What we plot. The five points are budget fractions of that cap: the first iteration, 1/3, 1/2, 2/3, and the last iteration. $T(c)$ is the last outer iteration completed when the spent run budget first reaches fraction $c$. At each point, the framework that would be elected at that iteration, scored later on T_test:

$$
L1^{*}(r, t) = \operatorname{argmax}_{\text{frameworks } i \text{ of iteration } t} J_{\mathrm{sel}}(i; T_{\mathrm{eval}})
$$

The election at intermediate $c$ is harness-side. It is not written into L0's report, and the no-feedback arm never receives it either. Plot $J_0$ of $L1^{*}(r, T(c))$ on T_test against $c$, averaged over runs, for L0 and for no-feedback.

How to read it. If the two curves rise together, the RQ1 gap is more tries. If L0 pulls away as $c$ grows and no-feedback does not, the RQ1 gap is the feedback. If L0 does not beat random search, the curves still say whether feedback did anything. Five points, two arms. We do not test each point as its own comparison.

<a id="b5"></a>

### B.5 Diagnostics, RQ2 and RQ3

These checks go in one analysis section and the appendix. They are how a reader sees whether the RQ1 result is an artifact of the election or of the tasks. They are not further claims. The sample is 15 clusters. Treating election quality, optimism, and two overfit gaps as peer tests would spend that sample many times. We compute them. We do not power the study for them, and a sharp diagnostic is not a finding the paper adds to the claim.

D1_score is used in the test phase only here. $J_0$ does not use it. The expensive picture, the percentile of $L1^{*}$ among all last-iteration frameworks re-run on T_test, is the first thing cut if the test phase is not small beside the search budget. The optimism comparison that answers the question, $G(\text{random search}) - G(\text{L0})$, uses the T_eval score the protocol already computed and the T_test score RQ1 already computes.

#### RQ2. Does the election pick well?

When the protocol picks a model, and then a framework, does it pick a good one? Three parts: model election, optimism, and framework election.

**(a) Model election.** Whether the model selected on D1_sel for a seed is among the best of its set afterwards. For $i = L1^{*}(r)$, on the window after (D1_score then D0, pooled into one MASE), the percentile of $\hat{m}(i, \tau, k, \mathrm{last})$ among $M(i, \tau, k, \mathrm{last})$, the last-iteration models of the same seed (built in that iteration only, not cumulative), defined when that set has at least 2 models.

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

We report the distribution over $r$ of $G(\text{random search}) - G(\text{L0})$. Centred on 0 means L0's optimism is the optimism of the argmax, not an extra optimism from feedback.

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

<a id="b6"></a>

### B.6 Budget

The statistical unit is the cluster, and there are 15. More seeds or more repeats do not add clusters. They only make each cluster's estimate less noisy. Power for RQ1 comes from the 15 paired cluster differences.

With 15 paired clusters, a one-sided test at $\alpha = 0.05$ with 80% power can detect an effect of about $0.65$ times the standard deviation of the per-cluster differences. That is the normal approximation, $(z_{0.95} + z_{0.80}) / \sqrt{15}$. Using the t critical value on 14 degrees of freedom, the minimum detectable effect is $0.68$. We write $0.65$ standard deviations in the paper as the planning number. An effect smaller than that is unresolved, and the paper says so.

$R$ and $S$ are not interchangeable. $R$ is noise from the search itself, which is the larger source. $S$ is noise from training seeds. Increase $R$ before $S$. Raising $S$ mostly buys GPU time. The target is $R = 8$, $S = 5$. The minimum valid setting is $R = 3$, $S = 3$.

Search cost. $E$, the final evaluation and election cost per run, is left out. The test-phase re-score of the elected frameworks is the same judgement: we treat it as small beside the search. If the smoke test shows it is not small, diagnostic re-runs are cut before $R$ is cut.

| Symbol | Meaning |
| --- | --- |
| $A$ | Arms. 3. Becomes 4 only if ADAS is added. |
| $F$ | Folds. 3. |
| $R$ | Independent search runs per arm per fold. Target 8. |
| $S$ | Seeds per evaluation. Target 5. |
| $I$ | Provisioned outer iterations per search run. This is the protocol's cap $T$. The example uses 30 until the smoke test replaces it. |
| $\mathrm{Tok_{iter}}$ | LLM tokens per outer iteration. The example uses 40k. This is not the symbol $T$. |
| $e$ | GPU minutes to evaluate one candidate framework on one seed, across all training tasks. The example uses 3. |
| $A_{\mathrm{LLM}}$ | Arms that call the LLM. 2: L0 and no-feedback. Random search does not, because it samples the declared space without an LLM. ADAS would make this 3. |

$$
N = A \cdot F \cdot R
$$

$$
H \approx N \cdot I \cdot S \cdot e / 60
$$

$$
\mathrm{Tok} \approx A_{\mathrm{LLM}} \cdot F \cdot R \cdot I \cdot \mathrm{Tok_{iter}}
$$

$H$ is GPU hours. Divide by the number of GPUs, or by how many jobs fit on one GPU at once. API cost is $\mathrm{Tok}$ times the blended price. Agent loops send mostly input, so prompt caching cuts it. The example uses about \$3–6 per million tokens.

Worked example. Assumptions, to be replaced by the smoke test: $I = 30$, $\mathrm{Tok_{iter}} \approx 40\mathrm{k}$, $e \approx 3$ minutes. Days on one 3090 is $H / 24$, one job filling the GPU.

| Setting | R | S | Runs N | GPU-h | Days on 1×3090 | Tokens | API cost (≈\$3–6/M) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Minimum valid | 3 | 3 | 27 | ~120 | ~5 | ~22M | ~\$70–130 |
| Comfortable | 5 | 3 | 45 | ~200 | ~8–9 | ~36M | ~\$110–220 |
| Strong, the target | 8 | 5 | 72 | ~540 | ~22 | ~58M | ~\$170–350 |

The first measurement is the smoke test, of $e$ and $\mathrm{Tok_{iter}}$. Every number in the table depends on those two. ADAS is added only when the measured cost of the strong setting still fits. Adding it sets $A = 4$ and $A_{\mathrm{LLM}} = 3$, and scales $N$, $H$ and $\mathrm{Tok}$ by that change. It is not in the table above.

> **Budget.** Target $R = 8$, $S = 5$, three arms, once $e$ and $\mathrm{Tok_{iter}}$ are measured. The table is an upper picture under the example assumptions, not a request for 360 runs.

<a id="reg"></a>

## Model registry

Why we need it. $J_{\mathrm{sel}}$ needs the models saved at each budget checkpoint, the reproducibility check re-runs saved models, and the test phase re-runs saved frameworks. So at every stage we must retrieve a model or framework knowing exactly where it came from: which meta-run, which iteration, which framework, which task, which seed, which checkpoint. Without that, we end the experiment with a pile of objects of unknown origin, and we cannot answer the research questions.

How it works. Every model is saved with an immutable identity written at save time, not afterwards: run / step / framework / task / seed / checkpoint / model, plus the parent framework hash and a content hash. Nothing changes inside L1's loop at a checkpoint. The harness, outside L1, snapshots the models built in iteration $t(c)$ and stores them as the set $M(i, \tau, k, c)$. $t(c)$ is the last L1 iteration completed when spent budget first reaches fraction c; the first and last L1 iterations are checkpoints by definition. The five values of c are the first L1 iteration, 1/3, 1/2 and 2/3 of the budget, and the last L1 iteration. Frameworks for the test phase are saved as re-runnable objects (code, prompts, pinned LLM version and its training cutoff, temperature, budget, container), all hashed. L0's final report is saved and hashed per run, before the test phase. All of that lives in a single registry, the only way to retrieve anything. Before the test phase, we freeze the registry and run a retrieval check: for example, fetch every saved model of framework i at step t of run r, and the saved $L1^{*}(r)$ of every run. If a lookup fails, we do not start the test phase.

Why this design. Identity written at save time cannot be guessed later. One registry means one source of truth. The retrieval check catches missing links while we can still refuse to open the seal. A control-center web app can sit on top of this registry later for visual navigation; the registry has to be right first.

| Field | What it records |
| --- | --- |
| run | Meta-run index r (and fold, arm) |
| step | L0 iteration t |
| framework | Framework id and content hash; for saved frameworks, the full re-runnable object |
| task | Task id and which bank (T_train / T_eval / T_test) |
| seed | Seed index k |
| checkpoint | c and $t(c)$: first L1 iteration, 1/3, 1/2 or 2/3 of the budget, or last L1 iteration; the snapshot holds only models built in iteration $t(c)$ |
| model | Model id and content hash; whether a re-run was bit-identical |
| parent | Hash of the parent framework that produced it |
| L0 report | L0's final report for the run, hashed; T_train information only |
| Pinned LLM | Model id, published training cutoff, and the vendor URL the cutoff was read from. The cutoff must be strictly before 2025-07-01, or the run does not start |

<a id="q"></a>

## Our recommendations and open questions

> **Settled, 27 Nov. This supersedes the six-arm list, the "reusable framework" sentence, the R = 20 rule, and the budget B = 3 · R · 6 · (B_run + B_test) + B_pilot.** The claim is the method: guided LLM search against equal-budget random search, on data sources the search never saw. The protocol is the instrument. Primary test: RQ1, L0 against random search on $J_0$, out of cluster. Mechanism: RQ4, feedback against no feedback over iterations. RQ2 and RQ3 are diagnostics, one analysis section and the appendix. Arms: L0, no-feedback, random search. ADAS only if R = 8 and S = 5 still fit. Absolute reference: one gradient-boosting pipeline, reported, not tested. Foundation models are out because of pretraining overlap. The pinned LLM needs a published training cutoff strictly before 2025-07-01; no model is pinned yet. Budget target R = 8, S = 5, after the smoke test measures e and tokens per iteration. Minimum detectable effect about 0.65 standard deviations of the per-cluster differences. Later on 27 Nov: the score is $-\log(\mathrm{MASE}/\mathrm{MASE_{naive}})$; a failure scores $-\log 2$, with a $\times 1.5$ and $\times 4$ sensitivity; $J_0$ averages the five checkpoints (efficient under the budget); empty checkpoints carry forward; tied checkpoints share a score; the sign-flip is one-sided in a pre-registered direction and secondary arm p-values use Holm; the gradient-boosting grid is fixed; leaving out foundation models is stated as a limit on external validity. Same day, cluster groups: frequencies locked for all 15; MASE m is 24 for every hourly series, 7 for daily, 5 for TREASURY, 52 for weekly; lag 168 is an alternative baseline; no difficulty measure was used. Groups in B.2a.

> **Earlier log, superseded where it conflicts with 27 Nov.** 20 Nov: three task banks; D0 never used to elect. 22 Nov: the seven-step protocol; seasonal naive, ridge reference, MASE; last-iteration frameworks to T_eval; ties to the lower budget; no harness checks inside L1 rounds; harness checks with $s = -1$ on failure and the 5% reproducibility rule; the budget as a hard cap; the smoke test. 23 Nov: select on D1_sel, score on D1_score, no cap on models; $J_{\mathrm{sel}}$ over checkpoints; the test phase on saved frameworks; RQ1 to RQ3 with their formulas; random search as the headline comparator; clusters and 3 rotating folds. 25 Nov: six searching arms (L0 with feedback, no-feedback, ADAS, AIDE, BOHB-style, random search); the rule for R (R = 20 is the planned upper bound; the pilot may lower it); the experiment measures only unseen tasks from clusters different from training, and assumes performance on unseen tasks from a training cluster; five $J_{\mathrm{sel}}$ checkpoints (first L1 iteration, 1/3, 1/2, 2/3 of budget, last L1 iteration). 26 Nov: step 6 settled (full T_1 on T_eval, one L0 pass, frameworks frozen); independent seeds, no sharing; a checkpoint is a harness snapshot of the models built in iteration $t(c)$, not cumulative; selection compares only models of the same iteration; $t(c)$ is the last L1 iteration completed when spent budget first reaches fraction c; the protocol is a single real run, and R exists only in the experiment; D0 is never used inside the protocol, even on other tasks or clusters (temporal contamination); L0 writes a final report per run, hashed, T_train only, for analysis; given 15 clusters and one task type, the paper mainly proposes a reusable experimental framework; only the 15 primary clusters are used, and clusters with higher contamination risk are excluded. Later on 26 Nov: the hand-built arm is removed; the test plan is written and hashed once, before any run, as part of the methodology; the primary metric is $J_0$ (the protocol's $J_{\mathrm{sel}}$ formula with D0 as the scoring window), declared in advance to avoid multiple testing; the secondary metric is P (mean over tasks of the median over seeds of the D0 score of each seed's best last-iteration model on D1_sel); D1_score in the test phase is only for RQ2; D1 is split 50/20/15/15 with a gap of about one forecast horizon, with one fixed D0 start (2025-07-01) and the same D0 length for every task; L0 may overfit D1_sel through the T_train feedback, so it only sees T_train results, the election is on T_eval, RQ3 reports the $J_{\mathrm{sel}}$ gap between T_train and T_eval over the outer iterations, and D1_score is never used for selection; L0 chooses T_1 and T within its budget caps, and the checkpoints and the RQ4 points are budget fractions, so there is no rule on T; the budget formula is B = 3 · R · 6 · (B_run + B_test) + B_pilot.

- **Q-folds — Cluster lists for groups A, B and C.** *(Settled, 27 Nov)* A = ARXIV, ENERGINET, GIOS, TREASURY, ZENODO. B = BFE, MUENCHEN_RAD, STACKEX, WATERINFO_VL, XVPCA. C = FLUNET, IRCEL, LYFT, RIVM, TOR. A has no weekly cluster. Details in B.2a.
- **Q-model — Pin the LLM.** *(Open)* The published training cutoff must be strictly before 2025-07-01. Checked 27 Nov 2026: the current Claude lineup does not clear that gate. Re-read the vendor page on the day the model is pinned, and write the id, the cutoff, and the URL into the registry.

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
| Budget | Hard caps (GPU-hours, LLM tokens) enforced by the harness: one per L1 run, and B_run for a whole run of the protocol | B_run |
| Iteration | One round of L0. The test plan provisions a cap I, which the protocol calls T. L0 may stop early and does not continue past the cap | t, T, I |
| Seed | One independent L1 run for a framework, with its own context. S is fixed in the test plan; the target is 5. Seeds never share information | k, S |
| Checkpoint | Harness snapshot, outside L1, of the models built in iteration $t(c)$; nothing in L1's loop changes there; five values of c: first L1 iteration, 1/3, 1/2, 2/3 of the budget, last L1 iteration | c |
| Checkpoint iteration | The last L1 iteration completed when spent budget first reaches fraction c; first and last iterations are checkpoints by definition | $t(c)$ |
| Model list | All models of framework i on task $\tau$ and seed k, over the whole L1 loop | $M(i, \tau, k)$ |
| Model set at checkpoint | Models of that run built in iteration $t(c)$ only, not cumulative; selection compares only these | $M(i, \tau, k, c)$ |
| Meta-run | Used only in the experiment: one repetition of the protocol, ending in one elected framework. Target R = 8 per arm per fold. R is search noise; it does not add clusters | r, R |
| Test plan | Hashed after the smoke test and the pilot power check. Fixes the arms, R, S, the iteration cap, the season lengths, the score, the failure multiplier, the gradient-boosting grid, the one-sided direction, and the Holm family |  |
| Experiment budget | N = A · F · R search runs. GPU hours H ≈ N · I · S · e / 60. Tokens ≈ A_LLM · F · R · I · Tok_iter, with A_LLM = 2. Target R = 8, S = 5. Final election cost left out | H, Tok |
| T_train, T_eval, T_test | Search tasks; election tasks; experiment-only tasks | $\mathcal{T}$ |
| D1_sel | Third D1 window (15% of D1); models are selected here; frameworks are not elected here | sel |
| D1_score | Fourth D1 window (15% of D1), at least one horizon long; in the protocol, the selected model is scored here for $J_{\mathrm{sel}}$; in the test phase, used only for RQ2 | score |
| Window after | D1_score followed by D0, pooled into one MASE; experiment only | after |
| Score | $-\log(e(m; w) / e(\mathrm{base}; w))$; 0 matches seasonal naive, positive is better. A failure is scored as $-\log 2$. e is MASE | $s(m; w)$ |
| Selected model | Best on D1_sel among the models built in iteration $t(c)$. An empty checkpoint carries forward the last valid model | $\hat{m}(i, \tau, k, c)$ |
| Primary metric $J_0$ | $J_{\mathrm{sel}}$ with D0 as the scoring window: median over seeds of the mean over the 5 checkpoints, mean over tasks inside the cluster, then the unweighted mean over clusters. Averages the whole budget, not the final model | $J_0$(i; g) |
| Secondary metric P | Last-checkpoint score only, aggregated the same way. Not a test | P |
| $J_{\mathrm{sel}}$ | Same average as $J_0$, scored on D1_score. Elects the framework. Measures efficiency under the budget | $J_{\mathrm{sel}}(i; \mathcal{T})$ |
| Overfit gap | $s(\hat{m}; \mathrm{eval}) - s(\hat{m}; \mathrm{score})$; a diagnostic |  |
| Selection gap | $s(\hat{m}; \mathrm{sel}) - s(\hat{m}; \mathrm{score})$; winner's bias plus noise; a diagnostic |  |
| Elected framework | Highest $J_{\mathrm{sel}}$ on T_eval among last-iteration frameworks. Scores within $10^{-6}$ tie. Then lower evaluation cost, then the earlier framework in the iteration's order | $L1^{*}(r)$ |
| Arm | A way of producing a framework, measured on the test tasks. Three arms: L0 with feedback, no-feedback, random search. ADAS only if the target budget still fits. Same election rule, same evaluation budget, shared seeds per run | a, A |
| Test phase | One pre-planned run of the saved frameworks after the freeze; the only place D0 is scored; only Tim sees D0 |  |
| Freeze | All runs finished, frameworks saved and hashed, plan hashed; then the test phase starts |  |
| L0's final report | L0's conclusion at the end of a run (strategy, adaptations, what was tested, what worked and failed); hashed, T_train only, for analysis, never to change the protocol |  |
| Cluster | Tasks sharing a publisher, physical system or inputs; never split across task sets; the unit of inference | g, G |
| Fold | One rotation of the three groups of clusters over T_train, T_eval and T_test; there are 3 |  |
| Bootstrap interval | 95% interval from resampling clusters with replacement and recomputing the mean |  |
| Sign-flip test | One-sided. Direction pre-registered: L0 higher than the other arm. Share of the $2^G$ sign flips whose mean is at least the observed one. A zero difference stays in and counts as 0. Secondary arm p-values are Holm-adjusted |  |
| RQ1 difference | Per-cluster mean of the task-level $J_0$ of L0's framework minus random search's, averaged over runs | $d(r, g)$, $D(g)$ |
| Model percentile | Share of the other last-iteration models of the same seed that the selected model beats on the window after; 0.5 is chance | $\pi(i, \tau, k)$ |
| Optimism | Score drop from D1_score to D0 of the selected last-iteration model, minus that of the other last-iteration models of the same seed | $O(i, \tau, k)$ |
| Election gap | $J_{\mathrm{sel}}(L1^{*}(r); T_{\mathrm{eval}})$ − $J_0(L1^{*}(r); T_{\mathrm{test}})$, as a distribution over runs | $G(r)$ |
| Framework at iteration t | The framework that would be elected among iteration t's frameworks by $J_{\mathrm{sel}}$; then measured by $J_0$ on T_test for RQ4 | $L1^{*}(r, t)$ |
