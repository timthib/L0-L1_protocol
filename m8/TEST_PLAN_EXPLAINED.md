# M8 test plan: final digest, to verify before validating and hashing

**16 Dec 2026.** This digest says what the plan fixes, what each test computes and how it is read, the outcomes to expect, and what must be true before the hash. It is not the plan and is not hashed: the plan is `m8/test_plan.md`, rendered from `m8/test_plan.template.md`.

Inputs:
- the draft plan of 12 Dec (`m8/test_plan.DRAFT.md` on `claude/m9-search-runner`);
- `methodology.md`, with deviations D-1 and D-2 and the settled note of 10 Dec;
- `pilot/M7_DEBRIEF.md`;
- `m8/TEST_PLAN_REVIEW.md`;
- the second-pass review and verification of 16 Dec.

Where the methodology and this digest differ, the methodology wins until a deviation is recorded.

Status: no lock file is on any branch. Items marked **[Tim]** need a decision. Items marked **[proposed D-n]** become deviations recorded in `methodology.md` before the hash.

---

## 0. Read this first: the schedule no longer fits

The 10 Dec note says the search must start by 13 Dec to finish by 25 Dec. It is now 16 Dec, and git shows no hash and no launch.

| If the search starts | Search (188–255 h) | Test phase (≈33 h) | Earliest end |
| --- | --- | --- | --- |
| 17 Dec, 00:00 | ends 24–27 Dec | +1.4 days | **26–29 Dec** |

D-2 fixes R = 8, S = 3 and the temperature. After the hash none of them may change, and R is never lowered to pay for time. So:

- **[Tim]** Move the end date to about 30 Dec. Confirm the container allocation to that date. This is recorded as a deviation before the hash.
- The alternative is to change R before the hash, which D-2 currently forbids. It would need its own deviation, and R = 8 is the only value at which the run gate passes.

If the search has already started on the server, the hash already exists there and this digest is a check of it. Say so, and the items below become deviations against a hashed plan.

---

## 1. What the plan fixes

| Item | Value | Source |
| --- | --- | --- |
| Arms | L0 with feedback; no-feedback; independent sampling (IS). No ADAS. | B.1 |
| Folds | 3; groups A, B, C rotate through search, election and test. | B.2, B.2a |
| R, runs per arm per fold | 8 (72 searches) | D-2 |
| S, seeds per evaluation | 3 | D-2 |
| I, outer iterations | 10, all run | **[proposed D-4]** (Q-M8-N) |
| n, frameworks per iteration | 4, every arm | **[proposed D-4]** (Q-M8-N) |
| n_E, frameworks handed over | 4 | step 5 |
| T₁, L1 inner iterations | chosen by L0, 6–20 | agents' interface |
| Seeds | 1000·fold + 100·run + k; the three arms of a run share them; HW-1 uses 9001–9003; GBM uses 0 | draft plan |
| LLM | `deepseek-v4-flash-0731`, Model Studio Singapore, temperature 0.7, for L0 and L1 in every arm | B.1 |
| Caps per L1 run | 62,000 tokens; 72 GPU-s; 1,306 CPU core-s; 2 cores, 4 GB; 30 tool calls per iteration; 10 min per fit; hang guard 380.218 s | B.6 |
| B_run | 41,020,000 tokens; 47,520 GPU-s; 861,960 CPU core-s (660 L1 runs + 100k L0 tokens) | B.6 |
| IS stopping rule | Stop when spend reaches the paired L0 run's spend on any one resource, **or at 60 frameworks**, whichever comes first. Report how often the cap binds. | **[proposed D-6]** |
| Windows | D1 split 50/20/15/15 in time order, gap H; D0 = 1 Jul 2025 – 30 Jun 2026, 12 origins | protocol |
| Horizons, m | hourly 24/24, daily 7/7, business-daily 5/5, weekly 4/52 | protocol |
| Drop list | empty; one disruption period (FLUNET 2020-W10 to 2021-W26), never scored | M2 |
| Failure value | −log 2; sensitivities −log 1.5 and −log 4 | step 4 |
| δ | log 1.05 ≈ 0.049 (unchanged) | B.7 |
| Statistics | α = 0.05 one-sided; exact sign-flip, 2¹⁵ patterns; cluster bootstrap with 10,000 draws, seed 20261130; two-level bootstrap with the same draws and seed; Holm family = {L0 vs no-feedback} | B.3 |
| References | GBM (fixed 8-point grid) and HW-1, both descriptive | B.1 |

---

## 2. The seal

| | D1_train | D1_eval | D1_sel | D1_score | D0 |
| --- | --- | --- | --- | --- | --- |
| **T_train** (search) | L1 trains | L1 checks | harness selects | harness scores → J_sel → **L0's feedback** | test phase only (RQ3) |
| **T_eval** (election) | L1 trains | L1 checks | harness selects | harness scores → J_sel → **elects L1\*** (never shown to L0) | test phase only (RQ3) |
| **T_test** (sealed) | test phase only | test phase only | test phase only | test phase: B.7 period gap | **J₀, the test**, one batch, only Tim |

- **Tasks.** Every cluster is a test cluster exactly once, so the three folds pool to 15 cluster values.
- **Time.** D0 starts after the LLM's cutoff.
- **Evidence for the cutoff, to state in the plan.** The only source is DeepSeek's own wording, "some data collected approximately no later than May 2025", in its EU public summary of training content. It is approximate and comes from the vendor. The snapshot id ends in `0731`. If that means 31 Jul 2025, the release postdates D0's start (1 Jul 2025), so the plan relies on the vendor's statement. **[Tim]** decides whether to run an optional probe of the model's knowledge of June–August 2025 events, costing a few dollars.
- **Network egress.** M1 recorded `firewall_apply_ok uid=999` and `sandbox_checks=PASS`. Re-run the sandbox probe on the M9 machine before launch, and record the output.

---

## 3. One search run

1. Shared context.
2. Write 4 frameworks.
3. L1 on T_train: 5 tasks × 3 seeds.
4. Select on D1_sel, score on D1_score, giving J_sel.
5. Report: L0 gets J_sel; no-feedback gets its own past frameworks only; IS gets nothing.
6. Repeat steps 2–5 for 10 iterations.
7. Hand over the **top 4 by J_sel on T_train over all iterations**, the same rule for every arm.
8. Run the 4 in full on T_eval.
9. Elect L1\*(r), the highest J_sel on T_eval.
10. After the freeze, re-run L1\*(r) fresh on T_test and score it on D0: this is J₀.

**Hand-over rule: kept as "best of all iterations".** Luck on T_train cannot reach J₀, because the election uses T_eval and the score uses T_test. The last-iteration rule has two problems. It would assume RQ4's answer. And with n = 4 it would remove IS's best-of-N selection, the confound rejected on 28 Nov.

Pre-registered as descriptive:
- the iteration each handed-over framework came from, per arm;
- the T_train → T_eval drop of the handed-over 4. This mixes winner's bias with the change of tasks, and the two cannot be separated. Read it only as a comparison between arms.

The Kendall check is dropped: with 4 frameworks it is too noisy to read.

**Method cards: exploratory.** A post-hoc summary of each framework's model search, written by the pinned model at temperature 0 from a fixed prompt. Measured facts come from the registry. The cards are never shown to agents, enter no choice, and are labelled exploratory in the paper.

---

## 4. Shared math

$$ s(m;w) = -\log\frac{e(m;w)}{e(\mathrm{base};w)}, \qquad s_{\mathrm{fail}} = -\log 2 $$

$$ t_j = 1 + \operatorname{round}\Big(\frac{j(K-1)}{4}\Big),\ j = 0..4 \ (K \ge 5;\ \text{else every iteration}), \qquad \hat m(i,\tau,k,c) = \arg\max_{m \in M(i,\tau,k,c)} s(m;\mathrm{sel}) $$

$$ J_{\mathrm{sel}}(i;\mathcal T) = \frac{1}{|\mathcal T|}\sum_{\tau\in\mathcal T} \operatorname{median}_k \Big[\frac{1}{|C|}\sum_{c\in C} s(\hat m(i,\tau,k,c);\mathrm{score})\Big] $$

$$ \mathcal H(r) = \operatorname{top}_4 \{ J_{\mathrm{sel}}(i;T_{\mathrm{train}}) \}_{i \in r}, \qquad L1^*(r) = \arg\max_{i\in\mathcal H(r)} J_{\mathrm{sel}}(i;T_{\mathrm{eval}}) $$

$$ J_0(i;\tau) = \operatorname{median}_k \Big[\frac{1}{|C|}\sum_{c} s(\hat m(i,\tau,k,c);0)\Big], \qquad P(i;\tau) = \operatorname{median}_k s(\hat m(i,\tau,k,\mathrm{last});0) $$

---

## 5. The tests

### RQ1, the only primary test: L0 against IS on J₀

$$ d(r,g) = \frac{1}{|g|}\sum_{\tau\in g}\big[J_0(L1^*_{\mathrm{L0}}(r);\tau) - J_0(L1^*_{\mathrm{IS}}(r);\tau)\big], \quad D(g) = \frac{1}{R}\sum_{r} d(r,g), \quad \bar D = \frac{1}{15}\sum_g D(g) $$

$$ p = 2^{-15} \sum_{\varepsilon \in \{\pm1\}^{15}} \mathbf 1\Big[\tfrac{1}{15}\textstyle\sum_g \varepsilon_g D(g) \ge \bar D\Big] $$

- **Intervals.** Cluster bootstrap: CI = [q₀.₀₂₅, q₀.₉₇₅] and U = q₀.₉₅. The two-level bootstrap resamples runs within each fold, then clusters.
- **Settled rule.** $p \lt 0.05 \ \wedge\ 0 \notin \mathrm{CI}_{2L} \ \wedge\ \bar D_1,\bar D_2,\bar D_3 \gt 0$, with $\bar D_f$ the mean of D(g) over fold f's 5 test clusters.
- **The sign-flip stays at the cluster level.** A run-level flip has a type I error of 0.19–0.30 when clusters differ.

### B.7 (1), lead result: what RQ1 rules out

Readings, checked in order. **[proposed D-5]** tightens the first two:

$$ \text{reading} = \begin{cases} \text{claim} & \text{RQ1 settled} \\ \text{no gain} \ge \delta & \text{not a claim, and } U \lt \delta \text{ and } U_{2L} \lt \delta \\ \text{unresolved} & \text{otherwise} \end{cases} \qquad \text{smallest gain ruled out} = e^{U} - 1 $$

- **What D-5 changes.** The methodology reads "claim" off the sign-flip alone, and "rules out" off the one-level bootstrap. D-5 asks for "settled" and for both bounds. The analysis code must change to match.
- **δ stays 0.049.** It was fixed on 27 Nov as the smallest gain worth acting on. Raising it to what the design can reach, after the pilot, would look like tuning.
- **Pre-registered instead.** U is reported as "the smallest gain ruled out". The plan states the expected U ≈ D̄ + 0.094 (about 10% when D̄ ≈ 0) and the outcome probabilities in section 6.
- The same readings apply to L0 against no-feedback.

### RQ4, mechanism: L0 against no-feedback

$$ L1^*(r,t) = \arg\max_{i \in \operatorname{top}_4\{J_{\mathrm{sel}}(\cdot;T_{\mathrm{train}})\}_{1..t}} J_{\mathrm{sel}}(i;T_{\mathrm{eval}}), \qquad \mathrm{curve}_a(c) = \frac{1}{15}\sum_g \frac{1}{R}\sum_r J_0(L1^*_a(r,T(c));g) $$

- **One pre-registered contrast, described rather than tested, with a cluster-bootstrap 95% interval:**

$$ \Delta_{\mathrm{RQ4}} = \big[\mathrm{curve}_{\mathrm{L0}}(5) - \mathrm{curve}_{\mathrm{L0}}(1)\big] - \big[\mathrm{curve}_{\mathrm{NF}}(5) - \mathrm{curve}_{\mathrm{NF}}(1)\big] $$

- **Secondary test.** The overall difference between L0 and no-feedback gets the same sign-flip, Holm-adjusted in a family of one, plus the B.7 (1) readings.

### B.7 (2), lead result: how much a naive evaluation overstates

Three measurements with cluster-bootstrap 95% intervals, not tests:

$$ O^{\mathrm{eval}}_a(r) = J_{\mathrm{sel}}(L1^*_a(r);T_{\mathrm{eval}}) - J_0(L1^*_a(r);T_{\mathrm{test}}) \quad (\text{and } T_{\mathrm{train}} \text{ in place of } T_{\mathrm{eval}}) $$

$$ N(r) = J_{\mathrm{sel}}(L1^*_{\mathrm{L0}}(r);T_{\mathrm{eval}}) - J_{\mathrm{sel}}(L1^*_{\mathrm{IS}}(r);T_{\mathrm{eval}}) \ \text{ next to } \bar D, \text{ and the difference } N - \bar D $$

$$ \Delta_{\mathrm{time}}(a,r,\tau) = \big[J_{\mathrm{score}} - J_0\big](L1^*_a(r);\tau) - \big[s(\mathrm{GBM};\mathrm{score}) - s(\mathrm{GBM};0)\big] $$

- **Fix the unit and pairing.** Each cluster's T_eval role in one fold is paired with its T_test role in another, averaged over runs.
- **Code needed.** Intervals for O per arm, the difference N − D̄ with an interval, and the same gap for no-feedback.

### RQ2 and RQ3: diagnostics, not powered, no p-values

$$ \pi = \frac{\#\{m \in M : e(m;\mathrm{after}) \gt e(\hat m;\mathrm{after})\}}{|M|-1}, \qquad O = [s(\hat m;\mathrm{score}) - s(\hat m;0)] - \frac{1}{|M|-1}\sum_{m\ne\hat m}[s(m;\mathrm{score}) - s(m;0)] $$

$$ G(r) = J_{\mathrm{sel}}(L1^*(r);T_{\mathrm{eval}}) - J_0(L1^*(r);T_{\mathrm{test}}), \qquad \{G_{\mathrm{IS}}(r) - G_{\mathrm{L0}}(r)\}_r $$

$$ \mathrm{OF}_{\mathrm{train}}(g) = J_0(L1^*_{f_{\mathrm{train}}(g)};g) - J_0(L1^*_{f_{\mathrm{test}}(g)};g), \qquad \mathrm{FG}(r,c) = J_{\mathrm{sel}}(L1^*(r,T(c));T_{\mathrm{train}}) - J_{\mathrm{sel}}(\cdot;T_{\mathrm{eval}}) $$

- Each is read through its mean and a cluster-bootstrap 95% interval. A bias is declared only if the interval excludes 0.
- **π and G(IS) − G(L0) need intervals in the code.**
- **FG mixes overfit with the change from T_train to T_eval tasks.** It is read only as the difference between L0 and no-feedback, where the task change is common to both and cancels.

### Descriptions

Framework distance (1 − Jaccard over code tokens), model families (9-family list), the GBM log-gap ratio, HW-1, failure sensitivities at −log 1.5 and −log 4 (**not implemented yet**).

---

## 6. Expected outcomes, to state in the plan

**Pilot scale.** These numbers come from fold 1, T_train only, scored with the pilot's final-model shortcut, **[proposed D-3]**.
- σ_Δ = 0.221, with a 95% CI of [0.13, 0.64] (5 clusters). So the MDE could be anywhere from 0.09 to 0.41.
- MDE = 0.144 at the point estimate.
- The seed gate fails: SD_seed/√3 = 0.185 against 0.072. This is waived as D-2, not a pass.
- The run gate passes: 0.0707 against 0.072.
- The signal ratio is 0.74, against a target of 2.

**Outcome probabilities at σ_Δ = 0.221.** "Sign-flip" is the test alone; "settled" is the full rule.

| True D | P(sign-flip passes) | P(settled) | P(no gain ≥ δ) | P(unresolved) |
| --- | --- | --- | --- | --- |
| 0 | 5% (α) | < 5% | 18–28% | ≈ 70–75% |
| δ = 0.049 | ≈ 21% | lower | ≈ 5% | ≈ 75% |
| 0.144 (MDE) | ≈ 80% | **≈ 65%** | ≈ 0 | ≈ 35% |
| ≈ 0.17 | | ≈ 80% | ≈ 0 | |

How these were computed:
- The sign-flip and "no gain" columns use a normal approximation (standard error 0.057).
- "Settled" comes from the 16 Dec simulation, which assumed normal noise and had no per-run pilot data.
- Before the hash, re-run that simulation on the per-run pilot summary from the server, and put its numbers in the plan.
- Raising R from 8 to 12 would add only about 5 points of power: the limit is the 15 clusters.

**Expected headline.** "Unresolved", with "no gain above about 10%" as the bound that B.7 (1) reports. B.7 (2) needs no power and leads the paper.

---

## 7. Cost and time

| Item | L1 runs | API |
| --- | --- | --- |
| Search | 47,520 | ≈ $680–700 at the observed tokens (24% above plan) |
| RQ4 elections on T_eval | ≈ 4,700–7,100 (simulated, not 2,880) | ≈ $85–100 |
| M11 test phase | up to ≈ 6,200 | ≈ $85 |
| Method cards | — | ≈ $11 |
| **Total** | | **≈ $900–950**, plus contingency |

- **[Tim]** Approve a ceiling of about $1,100.
- Search wall time is 188–255 h. It is a throughput estimate on a dynamic pool of 35 slots; adding 1 slot saves about 3%.
- Independent sampling waits for its paired L0 run, so schedule L0 runs first.

---

## 8. M11, the test phase

M11 produces J₀ and opens D0 once. It exists only as prose today.

- **Before the hash:** a written spec in the plan. It covers inputs (the frozen registry and the plan lock), the runs (L1\* for every arm, the RQ4 frameworks, the RQ3 re-runs, HW-1 and GBM), the seeds, the windows, and the output format that `analysis/` reads. It must refuse to run unless the M10 retrieval check and `hash_plan verify` both pass.
- **During the search:** build M11 in its own directory, outside the launch lock.
- **Rehearse M11 end to end, twice.**
  1. On **T_eval** tasks, or the pilot's fold-1 frameworks, with D1_score standing in for D0. Never on T_test before the freeze.
  2. On synthetic series with a fake D0 window. D0 refits on all of D1 minus the gap, unlike D1_score, so rehearsal 1 never runs that path.
- **Before D0 is opened:** hash M11 into a third lock, and copy the hash off the server.

---

## 9. Checklist before validating and hashing

**Decisions [Tim]**
- ☐ End date and container allocation (section 0).
- ☐ API ceiling (section 7).
- ☐ The cutoff probe: yes or no (section 2).
- ☐ Accept proposed D-3 (pilot shortcut), D-4 (n = 4, I = 10), D-5 (B.7 (1) readings), D-6 (IS cap of 60).
- ☐ Confirm "best of all iterations" as the hand-over rule, the hand-over diagnostics as descriptive, and the method cards as exploratory.

**Methodology and plan text**
- ☐ Record D-3 to D-6, and the end-date move, in "Deviations recorded before the hash".
- ☐ In the plan, state:
  - the cutoff evidence and the `0731` caveat;
  - the outcome probabilities and the expected U;
  - the RQ4 contrast;
  - the IS cap;
  - the M11 spec and its rehearsals;
  - the cost and time.
- ☐ List which passages of the methodology are superseded: the 19 Dec end date, "largest R is 6", and the 4 Dec seed plan.
- ☐ Close `> OPEN Q-M8-N` and `> OPEN Q-M8-SCORING` in the template.

**Analysis code (pinned by the hash)**
- ☐ "Claim" only if RQ1 is settled; "rules out δ" requires both bounds below δ.
- ☐ B.7 (2): intervals for O per arm, the difference N − D̄, and no-feedback's naive gap.
- ☐ Intervals for π and for G(IS) − G(L0).
- ☐ The RQ4 contrast with its interval.
- ☐ Failure sensitivities at −log 1.5 and −log 4, substituted at the checkpoint level, with selection unchanged.
- ☐ The hand-over diagnostics (iteration of origin; the T_train → T_eval drop).

**Runner (launch lock)**
- ☐ The IS cap of 60 frameworks, and a count of how often it binds.
- ☐ L0 runs scheduled first.
- ☐ The hang guard's scope matches the plan text (review B7c).

**Hash procedure**
- ☐ `windows.json` checked against `58d8e3b7…`, with no task marked "blocked".
- ☐ The data manifest verified against the file on the server, and `manifest.json` committed.
- ☐ The environment lock (conda + pip) is present and verified, by both lock and verify.
- ☐ The pilot summary, or its SHA-256, committed.
- ☐ Tree hashes are taken over git-tracked files only.

**Evidence**
- ☐ The sandbox egress probe re-run on the M9 machine, with its output recorded.
- ☐ The power simulation re-run on the per-run pilot data.

**Final**
- ☐ Render `m8/test_plan.md` with `--waiver D-2`, then `hash_plan lock`.
- ☐ Commit the plan and the lock.
- ☐ Tag `methodology-v1` and `test-plan-v1`, and push both tags.
- ☐ Keep the hash in two places off the server.
