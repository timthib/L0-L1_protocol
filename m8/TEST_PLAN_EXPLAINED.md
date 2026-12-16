# The sealed test plan, explained

**16 Dec 2026.** This file explains what the study tests, how it tests it, and why. It is not the test plan, and nothing in it is hashed. It follows the draft plan of 12 Dec (`m8/test_plan.DRAFT.md` on `claude/m9-search-runner`), `methodology.md` (steps 1–7, B.1–B.7, deviations D-1 and D-2, the settled note of 10 Dec), `pilot/M7_DEBRIEF.md`, the analysis code in `analysis/` on that branch, and `m8/TEST_PLAN_REVIEW.md`. No hash lock file is on any branch yet. Where the methodology and this file differ, the methodology wins.

**In one sentence.** One test is fixed before the search: does guided search (L0) beat independent sampling on J₀, on clusters and a time period that nobody searched?

| Quantity | Value |
| --- | --- |
| Arms × folds × runs | 3 × 3 × 8 = 72 searches |
| Seeds per evaluation, S | 3 |
| L1 runs in the search | 47,520 (plus about 2,880 RQ4 runs on T_eval) |
| Statistical unit | 15 clusters, one series each |
| Smallest detectable effect (MDE) | 0.144 in s, about 15% in MASE |
| Smallest gain worth having (δ) | log 1.05 ≈ 0.049, a 5% MASE gain |

Units throughout: s is a log ratio of MASE. A value of 0.049 is a 5% change in MASE, and 0.69 is a factor of 2. To convert a value x of s into a MASE change, compute e^x − 1.

---

## 1. The seal: who may see which data

Two seals act at once.

- **Tasks.** In each fold, the 15 clusters split into three groups of 5: search (T_train), election (T_eval) and test (T_test). Test clusters are not used until the end.
- **Time.** D0, the test window (1 Jul 2025 – 30 Jun 2026), starts after the LLM's training cutoff (about May 2025). No one sees a D0 number before the test phase, and only Tim sees D0.

### Folds

| Group | Clusters |
| --- | --- |
| A | ARXIV, ENERGINET, GIOS, TREASURY, ZENODO |
| B | BFE, MUENCHEN_RAD, STACKEX, WATERINFO_VL, XVPCA |
| C | FLUNET, IRCEL, LYFT, RIVM, TOR |

| Fold | T_train (search) | T_eval (election) | T_test (sealed) |
| --- | --- | --- | --- |
| 1 | A | B | C |
| 2 | B | C | A |
| 3 | C | A | B |

Every cluster is a test cluster exactly once. Pooling the three folds therefore gives 15 cluster values. Each fold is a separate experiment: no framework, log or memory passes between folds.

### Windows of each series

D1 runs from the task's start date to 30 Jun 2025. It is cut in time order, with a gap of one horizon H between windows.

| Window | Share | Who uses it |
| --- | --- | --- |
| D1_train | 50% of D1 | L1 fits models |
| D1_eval | 20% | L1 checks its own models |
| D1_sel | 15% | Harness only: picks the best model so far |
| D1_score | 15%, ends 30 Jun 2025 | Harness only: scores the picked model |
| D0 | 1 Jul 2025 – 30 Jun 2026, 12 monthly origins | Test phase only |

### During the search

| | D1_train | D1_eval | D1_sel | D1_score | D0 |
| --- | --- | --- | --- | --- | --- |
| **T_train** | L1 trains | L1 checks | Harness selects | Harness scores → J_sel, **reported to L0** (the feedback) | unused |
| **T_eval** | L1 trains (the 4 handed-over frameworks) | L1 checks | Harness selects | Harness scores → J_sel, **elects L1\***; never shown to L0 | unused |
| **T_test** | unused | unused | unused | unused | sealed |

### In the test phase (once, after the freeze)

| | D1_train | D1_eval | D1_sel | D1_score | D0 |
| --- | --- | --- | --- | --- | --- |
| **T_train** | L1\* re-run fresh (RQ3) | re-run | select | diagnostics | J₀ for RQ3, not the test |
| **T_eval** | L1\* re-run fresh (RQ3) | re-run | select | diagnostics | J₀ for RQ3, not the test |
| **T_test** | fresh runs: L1\*, RQ4 frameworks, HW-1 | fresh runs | select, best so far per checkpoint | B.7 period gap (before the cutoff) | **J₀: the test** (RQ1), one batch |

---

## 2. One search run, and how the three arms differ

Every arm runs the same pipeline, with the same caps and the same LLM (`deepseek-v4-flash-0731`, temperature 0.7). Within a run, all three arms use the same seeds. Only steps 2 and 5 differ: what the agent writing frameworks gets to see.

1. **Context.** The same text for every arm: the objective, the task type, the rules and the budget. It contains no forecasting hints.
2. **Write frameworks.** 4 frameworks per iteration, as code and prompts, hashed.
3. **L1 on T_train.** Each framework × 5 tasks × 3 seeds. Each L1 run is an LLM agent building models, capped at 62k tokens.
4. **Select and score.** At 5 checkpoints, the harness picks the best model so far on D1_sel and scores it on D1_score. The result is J_sel.
5. **Report.**
   - L0 with feedback: the T_train report (J_sel, gaps, diagnostics) goes back to L0, which revises its frameworks.
   - No-feedback: the agent sees the frameworks it wrote earlier, but no score and no report.
   - Independent sampling: no history and no scores. Each framework is written independently from the same prompt, until spending reaches the paired L0 run's spend on any one resource.
6. **Hand over.** The top 4 by J_sel on T_train, taken over all iterations. The rule is the same for every arm.
7. **Elect on T_eval.** The 4 frameworks run in full on unseen tasks with 3 seeds. The one with the highest J_sel becomes L1\*(r).
8. **Later, the test.** L1\*(r) is re-run fresh on T_test and scored on D0. That score is J₀.

Steps 2–5 repeat for 10 iterations. The budget for one run (B_run) is 41M tokens, 47,520 GPU-seconds and 861,960 CPU core-seconds, which is 660 L1 runs.

---

## 3. The hand-over: best of all iterations, or the last iteration?

Step 6 hands 4 frameworks to the election. The current rule takes the 4 best by J_sel on T_train among all 40 frameworks of the run. The alternative takes the 4 frameworks of iteration 10. With n = 4, "the best 4 of the last iteration" means the whole last iteration, so there would be no selection on T_train at all.

| Consideration | Best 4 of all iterations (current) | Last iteration |
| --- | --- | --- |
| Bias in the sealed score | None. The election uses T_eval and the score uses T_test, so luck on T_train cannot reach J₀. | None, for the same reason. |
| Winner's bias on T_train | Larger: the top 4 of 40 noisy scores inflates J_sel(T_train) of the handed-over set. This matters only for the naive numbers in B.7 (2) and RQ3, which measure it. | None: there is no selection on T_train. |
| Quality of what is handed over | Better when frameworks really differ. Close to a random 4 when T_train scores are mostly noise. | Better only when later iterations really improve and the T_train ranking is too noisy to find them. |
| Does it assume the answer to RQ4? | No. If later iterations are better, they tend to win the ranking. If not, earlier ones are kept. | Yes. It assumes the search ends better than it started, which is what RQ4 tests. |
| Independent sampling | Same rule: the best 4 of everything sampled. This is the best-of-N baseline from earlier work. | Undefined. The "last batch" is 4 arbitrary draws, so IS would lose its selection step and become a weaker baseline. Using a different rule per arm is the confound rejected on 28 Nov. |
| RQ4 curve | The same rule on iterations 1..t, so the curve shows what a run would deliver if stopped at t. | Would compare single iterations, which is a different question. |

**A toy model.** It illustrates the trade-off; it is not data from the study.
- True quality of a framework from iteration t: gain × (t − 1)/9 + spread × z.
- Observed J_sel on T_train: true quality plus noise, in units of that noise.
- T_eval gets fresh noise.

At spread 0.4 and gain 0.3, averaged over 4,000 draws:

| | All iterations | Last iteration |
| --- | --- | --- |
| True quality of the elected framework, relative to the run's average | 0.41 | 0.30 |
| Winner's bias on T_train of the handed-over 4 | 1.57 | 0.00 |
| Winner's bias on T_eval of the elected framework | 0.98 | 0.96 |
| Mean iteration of the handed-over 4 | 5.9 | 10.0 |

**Recommendation: keep the best of all iterations, and measure the luck on T_train.** Luck on T_train costs only hand-over efficiency, never the honesty of J₀. The last-iteration rule would answer RQ4's question in advance and remove independent sampling's selection step. Three diagnostics need no new runs and should be pre-registered:

1. The iteration each handed-over framework came from, per arm.
2. The winner's bias of the hand-over: J_sel(T_train) − J_sel(T_eval), over the 4 handed-over frameworks.
3. Kendall agreement between the T_train and T_eval ranks of those 4.

A sealed counterfactual would also elect from the last iteration and test that framework. It would cost about 3,600 extra L1 runs, which do not fit in the roughly 30 hours of schedule slack. Changing the rule now would change the methodology (settled 28 Nov), the plan and the runner already built. If the plan has been hashed on the server, the rule can no longer change.

---

## 4. A method card for every framework (proposal)

A framework is code and prompts. Its strategy for searching over models lives in `prompts.md` and `framework.py`. The rules forbid naming a forecasting method in the code, so the strategy is prose that L1 follows. A card states that strategy in words, in fixed fields, so frameworks can be compared without reading their code.

- **What it says.** The pinned LLM writes this after the search, at temperature 0, from a fixed and hashed prompt that reads `prompts.md`, `framework.py` and `config.yaml`. Fields:
  - context given to L1;
  - search over models: how candidates are proposed, how it moves between model families, when it exploits;
  - training method: validation scheme, refits, ensembling;
  - what changed from its parent (L0 and no-feedback only).
- **What it did.** Measured from the registry, with no LLM involved:
  - models built per seed;
  - model families used (the same 9-family list);
  - T₁ reached;
  - share of failed submits;
  - tokens spent.
- **Why after the search, and not written by L0.** If L0 wrote the card, it would enter L0's own history and the no-feedback arm's history. That changes what the agents see, and the starting context is pinned. A card written after the search touches nothing in the experiment. It is never shown to an agent and never enters an election.
- **Cost.** About 2,900 frameworks × about 10k tokens ≈ 30M tokens, about $11. Pre-register the prompt and the fields alongside the diversity measures, so the cards cannot be tuned to tell a story.

---

## 5. The math, question by question

Each question below gives its estimand, how it is judged, and how it is read. "In the code today" notes where `analysis/`, which the hash pins, differs from the methodology.

### 5.0 Shared building blocks

The score of model m on window w is measured against seasonal naive. A failed model scores −log 2. The appendix repeats the analysis with failure values of −log 1.5 and −log 4.

$$ s(m;w) = -\log\frac{e(m;w)}{e(\mathrm{base};w)}, \qquad s_{\mathrm{fail}} = -\log 2 $$

Checkpoints. With K ≥ 5 completed L1 iterations, they are the first iteration, the last, and 3 evenly spaced between them. With K < 5, every iteration is a checkpoint.

$$ t_j = 1 + \operatorname{round}\Big(\frac{j(K-1)}{4}\Big), \quad j = 0,\dots,4 $$

Selection: the best model so far on D1_sel.

$$ \hat m(i,\tau,k,c) = \arg\max_{m \in M(i,\tau,k,c)} s(m;\mathrm{sel}) $$

The framework score: mean over tasks of the median over seeds of the mean over checkpoints.

$$ J_{\mathrm{sel}}(i;\mathcal T) = \frac{1}{|\mathcal T|}\sum_{\tau\in\mathcal T} \operatorname{median}_k \Big[\frac{1}{|C|}\sum_{c\in C} s(\hat m(i,\tau,k,c);\mathrm{score})\Big] $$

Hand-over and election:

$$ \mathcal H(r) = \operatorname{top}_4 \{ J_{\mathrm{sel}}(i;T_{\mathrm{train}}) : i \text{ in any iteration of } r\}, \qquad L1^*(r) = \arg\max_{i\in\mathcal H(r)} J_{\mathrm{sel}}(i;T_{\mathrm{eval}}) $$

Ties within 10⁻⁶ go to the earlier framework (iteration, then position).

Test-phase metrics. J₀ is J_sel's formula with D0 as the scoring window. P keeps only the last checkpoint.

$$ J_0(i;\tau) = \operatorname{median}_k \Big[\frac{1}{|C|}\sum_{c} s(\hat m(i,\tau,k,c);0)\Big], \qquad P(i;\tau) = \operatorname{median}_k s(\hat m(i,\tau,k,\mathrm{last});0) $$

$$ J_0(i;g) = \frac{1}{|g|}\sum_{\tau\in g} J_0(i;\tau) $$

### 5.1 RQ1 · L0 against independent sampling (the claim, the only primary test)

- **Question.** On clusters the search never used, is J₀ of the framework L0 elects higher than J₀ of the framework independent sampling elects, at the same cost?
- **Estimand.** The mean over 15 clusters of D(g). D(g) is the L0-minus-IS difference in J₀ on cluster g, averaged over the 8 paired runs of the fold where g is a test cluster.
- **Test.** An exact one-sided sign-flip over all 2¹⁵ = 32,768 sign patterns, at α = 0.05. A cluster with D(g) = 0 stays in and contributes 0.
- **Checks fixed in advance.**
  - A 95% cluster bootstrap: 10,000 draws, seed 20261130.
  - A two-level bootstrap that resamples runs within each fold, then clusters. It is needed because the 5 test clusters of a fold share the same elected frameworks.
  - The three fold means must agree in sign.
- **Reading.** RQ1 is **settled** only if the sign-flip passes, the two-level interval excludes 0, and all three folds are positive. If the sign-flip passes but a check fails, both are reported and RQ1 is not called settled.
- **Why.** Independent sampling is the baseline that matched meta-search in earlier work (Gideoni, Risi and Gal 2026). Beating it at equal cost, on sealed data, is the claim. Pairing by run and seed removes task difficulty. Averaging over runs removes search noise before the cluster statistics.

$$ d(r,g) = \frac{1}{|g|}\sum_{\tau\in g}\big[J_0(L1^*_{\mathrm{L0}}(r);\tau) - J_0(L1^*_{\mathrm{IS}}(r);\tau)\big], \qquad D(g) = \frac{1}{R}\sum_{r=1}^{R} d(r,g), \qquad \bar D = \frac{1}{15}\sum_{g} D(g) $$

Sign-flip:

$$ p = \frac{1}{2^{15}} \sum_{\varepsilon \in \{\pm1\}^{15}} \mathbf 1\Big[\frac{1}{15}\sum_g \varepsilon_g D(g) \ge \bar D\Big], \qquad \text{reject if } p \lt 0.05 $$

Cluster bootstrap, with $g^{*}$ drawn from the 15 clusters with replacement:

$$ \bar D^{*}_b = \frac{1}{15}\sum_{j=1}^{15} D(g^{*}_{bj}), \qquad \mathrm{CI} = [q_{0.025}, q_{0.975}], \qquad U = q_{0.95} $$

Two-level bootstrap. Within each fold, draw $r^{*}_1,\dots,r^{*}_8$ from that fold's runs with replacement and recompute $D^{*}(g) = \frac{1}{R}\sum_j d(r^{*}_j, g)$. Then resample clusters as above.

Fold check and the settled rule:

$$ \bar D_f = \frac{1}{5}\sum_{g \in T_{\mathrm{test}}(f)} D(g), \qquad \text{settled} \iff p \lt 0.05 \;\wedge\; 0 \notin \mathrm{CI}_{2L} \;\wedge\; \bar D_1, \bar D_2, \bar D_3 \gt 0 $$

Power. With the pilot's $\sigma_\Delta = 0.221$:

$$ \mathrm{MDE} = (z_{0.95}+z_{0.80})\,\frac{\sigma_\Delta}{\sqrt{15}} \approx 0.65\,\sigma_\Delta = 0.144 $$

### 5.2 B.7 (1) · What the RQ1 interval rules out (lead result)

- **Question.** If L0 does not win, how large a gain can we still rule out?
- **Estimand.** U, the one-sided 95% upper bound of D̄ from the cluster bootstrap. U is the smallest gain the design rules out. δ = log 1.05 ≈ 0.049 is fixed in advance.
- **The three readings, checked in order:**
  1. **L0 is more efficient.** The sign-flip passes. This is the claim.
  2. **No gain of δ or more.** The sign-flip fails and U < δ. Guided search does not beat independent sampling by 5% or more, at this budget, on these clusters. That is a finding.
  3. **Unresolved.** Neither of the above. The paper states the interval and U, the smallest gain it rules out.
- The same three readings are given for L0 against no-feedback.

$$ \text{reading} = \begin{cases} \text{claim} & p \lt 0.05 \\ \text{no gain} \ge \delta & p \ge 0.05 \text{ and } U \lt \delta \\ \text{unresolved} & \text{otherwise} \end{cases} \qquad \text{gain ruled out} = e^{U} - 1 $$

**What to expect.** On the pilot's scale, U sits about $1.645 \times 0.221/\sqrt{15} \approx 0.094$ above D̄. Reading 2 therefore needs L0 to look about 0.045 *worse* than IS. With D̄ near 0, U ≈ 0.094, which rules out gains above about 10%, not 5%. This estimate comes from 5 training clusters scored with the pilot's shortcut, so treat it as a planning scale.

**In the code today.**
- "Claim" fires on the sign-flip alone, even when RQ1 is not settled.
- U comes from the one-level bootstrap only, which the methodology calls too narrow with few clusters.
- The review recommends two changes, recorded as a deviation before the hash: "claim" only when RQ1 is settled, and "rules out δ" only when the two-level U is below δ too.

### 5.3 RQ4 · Feedback against no feedback (mechanism)

- **Question.** If L0 wins, is it because of the scores it receives, or because more iterations mean more tries?
- **Estimand.** For L0 and no-feedback: J₀ on T_test of the framework that would have been elected had the run stopped after outer iteration T(c). There are 5 points, chosen by the checkpoint rule applied to outer iterations. The elections at each point are made by the harness during the search and are never shown to the agent.
- **How judged.** A plot of two curves with 5 points each, averaged over runs and clusters, with no pointwise tests. Separately, the overall L0 − no-feedback difference gets RQ1's sign-flip, one-sided and Holm-adjusted in a family of one (so the adjustment changes nothing), plus the B.7 (1) readings.
- **Reading.**
  - If the curves rise together, the RQ1 gain comes from more tries.
  - If L0 pulls away as c grows and no-feedback does not, the gain is the feedback.
  - If L0 does not beat IS, the curves still show whether the feedback did anything.

$$ L1^*(r,t) = \arg\max_{i \in \operatorname{top}_4\{J_{\mathrm{sel}}(\cdot;T_{\mathrm{train}}) \text{ over iterations } 1..t\}} J_{\mathrm{sel}}(i;T_{\mathrm{eval}}) $$

$$ \mathrm{curve}_a(c) = \frac{1}{15}\sum_g \frac{1}{R}\sum_r J_0\big(L1^*_a(r,T(c)); g\big), \qquad a \in \{\mathrm{L0},\mathrm{NF}\} $$

$$ D_{\mathrm{NF}}(g) = \frac{1}{R}\sum_r \big[J_0(L1^*_{\mathrm{L0}}(r);g) - J_0(L1^*_{\mathrm{NF}}(r);g)\big], \qquad p_{\mathrm{Holm}} = p \ (\text{family of one}) $$

### 5.4 B.7 (2) · How much a naive evaluation overstates (lead result)

- **Question.** Most studies of design search report the winner's score on tasks and periods the search could reach. How far is that from the sealed score, and does the gap between arms survive the seal?
- **Three quantities.**
  - **From the tasks, per arm.** The election score, or the search score, minus the sealed score. This is G(r) of RQ2 (c), reported for every arm.
  - **Of the arm gap.** L0 − IS as a naive study would report it (on T_eval), next to the sealed D̄.
  - **From the period.** On test tasks: the score on D1_score (before the cutoff) minus the score on D0 (after it), net of the same drop for gradient boosting, which never saw an LLM.
- **How judged.** These are measurements with cluster-bootstrap 95% intervals, not tests. A gap is called systematic only if its interval excludes 0.
- **Reading.**
  - If the naive gap is positive and the sealed gap is not, the seal changes the conclusion.
  - A positive Δ_time means LLM-built frameworks do relatively better on the period the model could have seen. That mixes memorisation with any regime change, and the paper says so.

$$ O^{\mathrm{eval}}_a(r) = J_{\mathrm{sel}}(L1^*_a(r);T_{\mathrm{eval}}) - J_0(L1^*_a(r);T_{\mathrm{test}}), \qquad O^{\mathrm{train}}_a(r) = J_{\mathrm{sel}}(L1^*_a(r);T_{\mathrm{train}}) - J_0(L1^*_a(r);T_{\mathrm{test}}) $$

$$ N(r) = J_{\mathrm{sel}}(L1^*_{\mathrm{L0}}(r);T_{\mathrm{eval}}) - J_{\mathrm{sel}}(L1^*_{\mathrm{IS}}(r);T_{\mathrm{eval}}) \quad \text{next to} \quad \bar D $$

$$ \Delta_{\mathrm{time}}(a,r,\tau) = \big[J_{\mathrm{score}}(L1^*_a(r);\tau) - J_0(L1^*_a(r);\tau)\big] - \big[s(\mathrm{GBM};\mathrm{score}) - s(\mathrm{GBM};0)\big] $$

**In the code today.**
- The per-arm O has a mean but no interval.
- The naive gap has an interval over T_eval clusters, but "naive minus sealed" is never computed as one number with an interval.
- The naive gap for no-feedback is missing.
- All of these need fixing before the hash.

### 5.5 RQ2 · Does the election pick well? (diagnostic, not powered)

- **(a) Model election.** For each seed of the elected framework on each test task: the share of that seed's other models that the selected model beats on the window "after" (D1_score then D0, pooled into one MASE). 0.5 is chance; 1 is a perfect pick. It is averaged over tasks, seeds and runs, and defined when the seed built at least 2 models.
- **(b) Optimism.** The selected model's drop from D1_score to D0, minus the average drop of the seed's other models. The second term removes the plain change of period and leaves the selection bias.
- **(c) Framework election.** The election gap G(r): the elected framework's T_eval score minus its sealed score. Report the distribution over runs of G(IS) − G(L0).
- **How judged.** Means, spreads and cluster-bootstrap 95% intervals, with no p-values. A selection bias or an overfit is declared only if the interval of the mean gap excludes 0.
- **Reading.**
  - π well above 0.5: D1_sel picks models that really are better.
  - O > 0: selecting on D1_sel is optimistic beyond the change of period.
  - G(IS) − G(L0) centred on 0: L0's optimism is the optimism of the argmax, with nothing extra from feedback.

With $M = M(i,\tau,k,\mathrm{last})$, the set of all models the seed built, and $|M| \ge 2$:

$$ \pi(i,\tau,k) = \frac{\#\{m \in M : e(m;\mathrm{after}) \gt e(\hat m;\mathrm{after})\}}{|M|-1} $$

$$ O(i,\tau,k) = \big[s(\hat m;\mathrm{score}) - s(\hat m;0)\big] - \frac{1}{|M|-1}\sum_{m\ne\hat m}\big[s(m;\mathrm{score}) - s(m;0)\big] $$

$$ G(r) = J_{\mathrm{sel}}(L1^*(r);T_{\mathrm{eval}}) - J_0(L1^*(r);T_{\mathrm{test}}), \qquad \text{reported: } \{G_{\mathrm{IS}}(r) - G_{\mathrm{L0}}(r)\}_r $$

Also in every T_train report (step 4), for the model selected at the last L1 iteration:

- overfit gap: $s(\hat m;\mathrm{eval}) - s(\hat m;\mathrm{score})$;
- selection gap: $s(\hat m;\mathrm{sel}) - s(\hat m;\mathrm{score})$;
- rank agreement: Kendall τ between the D1_eval and D1_sel rankings of a framework's models.

**In the code today.** O has a cluster-bootstrap interval. π and G(IS) − G(L0) have means only, with no interval.

### 5.6 RQ3 · Overfitting to tasks, and through the feedback (diagnostic, not powered)

- **Overfit to tasks.** Re-run the elected framework fresh and score it with J₀ on D0, in all three roles. Each cluster is in T_train in one fold, in T_eval in another and in T_test in the third. So for each cluster: J₀ when it was a search (or election) task, minus J₀ when it was a test task. Only the role of the task changes, not the period.
- **Overfit through the feedback.** At each RQ4 point: J_sel on T_train minus J_sel on T_eval of the framework elected so far. No D0 is needed.
- **How judged.**
  - Overfit to tasks: the mean over 15 clusters with a cluster-bootstrap 95% interval. Overfit is declared only if the interval excludes 0.
  - Feedback gap: read off the plot; it is not a family of tests.
- **Reading.** A gap that grows with c for L0 but not for no-feedback means L0 is chasing the training windows.
- **Caveat.** L1\* differs between folds, so each cluster's three values come from three different searches.

With $f_{\mathrm{role}}(g)$ the fold in which cluster g has that role, and each $J_0$ averaged over the 8 runs of that fold:

$$ \mathrm{OF}_{\mathrm{train}}(g) = J_0\big(L1^*_{f_{\mathrm{train}}(g)}; g\big) - J_0\big(L1^*_{f_{\mathrm{test}}(g)}; g\big), \qquad \mathrm{OF}_{\mathrm{eval}}(g) = J_0\big(L1^*_{f_{\mathrm{eval}}(g)}; g\big) - J_0\big(L1^*_{f_{\mathrm{test}}(g)}; g\big) $$

$$ \mathrm{FG}(r,c) = J_{\mathrm{sel}}\big(L1^*(r,T(c));T_{\mathrm{train}}\big) - J_{\mathrm{sel}}\big(L1^*(r,T(c));T_{\mathrm{eval}}\big) $$

### 5.7 Descriptions and references (never tests, never enter a choice)

- **Framework distance.** The mean pairwise 1 − Jaccard similarity of the code tokens of `framework.py` plus prompts, with comments and whitespace removed. It is reported per run, per arm, and by iteration for L0 and no-feedback.
- **Model families.** The number of distinct families among a run's selected models, from a fixed 9-family list (naive and seasonal naive, exponential smoothing, ARIMA, Theta, linear and ridge, tree boosting, neural network, ensemble, other), assigned from the estimator classes each model imports. The list only labels models after the run; it never restricts L1.
- **Gradient boosting (GBM).** One fixed LightGBM pipeline (8-point grid chosen on D1_eval), scored like any model and reported beside J₀. The log-gap ratio covers only tasks where the tree beats seasonal naive by at least 5%.
- **HW-1.** A hand-written framework with no search, run in the test phase only. It answers "does any search beat not searching?".
- **Failure sensitivity.** Everything above repeated with failure values of −log 1.5 and −log 4. **In the code today:** not implemented.

$$ \mathrm{dist}(r) = \binom{n_r}{2}^{-1} \sum_{i\lt j} \Big(1 - \frac{|A_i \cap A_j|}{|A_i \cup A_j|}\Big) $$

$$ \rho(a,\tau) = \frac{J_0(L1^*_a;\tau)}{s(\mathrm{GBM};0)} \quad \text{only where } e(\mathrm{GBM}) \le 0.95\, e(\mathrm{base}) $$

---

## 6. Why a null RQ1 is expected

The numbers come from the M7 pilot: fold 1, training tasks only. They are given in s units, with the equivalent MASE change.

| Quantity | s | MASE |
| --- | --- | --- |
| δ, smallest gain worth having | 0.049 | 5% |
| Run gate bar, MDE/2 | 0.072 | 7% |
| Run noise after 8 runs, SD_run/√8 | 0.071 | 7% |
| Expected U above the mean | 0.094 | 10% |
| MDE, smallest detectable effect | 0.144 | 15% |
| Seed noise after 3 seeds, SD_seed/√3 | 0.185 | 20% |
| Run noise, one run (SD_run) | 0.200 | 22% |
| σ_Δ, spread of the paired cluster gaps | 0.221 | 25% |
| Seed noise, one seed (SD_seed) | 0.320 | 38% |

- **The seed gate fails.** Even with the √S correction (D-1), 0.185 is about 2.6 times the 0.072 bar. Running anyway is declared as deviation D-2: it is reported as a failure, not as a pass.
- **The run gate passes, narrowly.** 0.0707 against 0.072, a margin of 0.001.
- **The feedback carries little signal.** Inside one search, frameworks differ by less than seed noise: the ratio is 0.74, against a target of 2. L0's feedback is therefore mostly noise.
- **So B.7 leads the paper.** Its second part needs no power: electing on noisy scores should produce a large gap between the election score and the sealed J₀, and measuring that gap on sealed data is the point.
- **Caveat.** All of these numbers were measured with the pilot's shortcut, which scored every checkpoint with the final model rather than the best model so far (Q-M8-SCORING).

---

## 7. What the hash pins, and when

| Step | What it pins or does |
| --- | --- |
| M8 plan hash | The plan, methodology, analysis code, harness, GBM, HW-1, starting context, cluster assignment, window code and spec, data manifest, environment lock |
| M9 launch lock | Agents, arm drivers, runner, L1 entry point, LLM gateway, data loaders |
| Search | 72 runs, about 225 h at 35 in parallel; about $560 of API |
| M10 freeze | Every elected framework saved and re-runnable; the retrieval check must pass |
| M11 test phase | About 7,000 L1 runs, about 33 h. **Not built and not pinned yet** |
| D0 opened | One batch, seen only by Tim; read in order RQ1 → RQ4 → diagnostics; no design change afterwards |

## 8. Still open before the hash

1. **Q-M8-N.** The runner fixes n = 4 frameworks per iteration and runs all 10 iterations; the methodology lets L0 choose both. Record this as a deviation.
2. **Q-M8-SCORING.** The pilot's final-model shortcut. Record it as D-3, a caveat on every D-1 and D-2 number.
3. **B.7.** Fix the reading rule and the intervals in `analysis/` (see the "In the code today" notes in section 5).
4. **Failure sensitivities, M11, and the hash checks.** Implement the sensitivities, write M11's spec and give it its own lock, and add the hash checks on the window spec, the data manifest and the environment lock (`m8/TEST_PLAN_REVIEW.md`, B4–B6).
5. **New, from this explainer.** Decide whether the three hand-over diagnostics (section 3) and the method card (section 4) are pre-registered, or reported as exploratory.
