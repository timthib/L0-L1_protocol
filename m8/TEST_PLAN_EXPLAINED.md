# M8 test plan: final digest, to verify before validating and hashing

**17 Dec 2026.** This digest says what the plan fixes, what each test computes and how it is read, the outcomes to expect, and what must be true before the hash. It is not the plan and is not hashed: the plan is `m8/test_plan.md`, rendered from `m8/test_plan.template.md`.

Inputs:
- the draft plan of 12 Dec (`m8/test_plan.DRAFT.md` on `claude/m9-search-runner`);
- `methodology.md`, with deviations D-1 and D-2 and the settled note of 10 Dec;
- `pilot/M7_DEBRIEF.md`;
- `m8/TEST_PLAN_REVIEW.md`;
- the second-pass review and verification of 16 Dec.

Where the methodology and this digest differ, the methodology wins until a deviation is recorded.

Status: no lock file is on any branch. Items marked **[Tim]** still need a decision. Items marked **[D-n]** become deviations recorded in `methodology.md` before the hash.

**Decided by Tim, 16–17 Dec:**
- I = 7 outer iterations, down from 10 (D-4). This is now subject to the deadline check in section 0.
- n_E = 4 is kept.
- D-3 and D-5 are accepted.
- Independent sampling stops on its paired L0 run's spend; there is no framework cap.
- The API ceiling of about $1,100 is approved.
- **Plan as if all access ends on 25 Dec 2026.** The container (8 RTX 3090, 128 cores) is the only hardware.
- **D-6, CPU-only, confirmed.** It adds no cost and no hardware.
- No cutoff probe: it was already done.
- The hand-over rule stays "best of all iterations".
- D-7 accepted: fold by fold. If the search is late, the unfinished work moves to a paid CPU machine, keeping all 3 folds. Dropping fold 3 is only the last resort.

---

## 0. Read this first: everything must finish before 25 Dec

**Hard deadline.** All access ends on 25 Dec. The search, the freeze, the test phase, the single D0 batch and the final copy off the server must all be done by **24 Dec 00:00 CST**. That keeps 24 Dec as margin. Without J₀ there is no study.

**Where the time goes.** The M9 runner holds an API slot only while an L1 run's inner loop runs: 194 s at 35 in parallel. Scoring has its own pool (`--score-parallel`, default 32). Scoring costs about 401 s per scored model (M6), and best-so-far scoring scores more than one model per L1 run.
- The API side is about 60 h at I = 7.
- **The binding side is scoring on the CPU.** GPUs do not help, and **D-6 (CPU-only) costs nothing**: it keeps the hardware identical for every arm and phase.
- An L1 run uses only about 0.15 cores on average (28.5 core-s over 194 s), so most of the 128 cores can score. The limit is memory, at 4 GB per scoring job.

**Estimated hours.** Starting 18 Dec 12:00, about 124 h are usable after freeze and rehearsal overhead. Scoring hours = runs × 401 s × k ÷ P, where k = scored models per L1 run and P = parallel scoring jobs. Test phase included, ±15% not shown.

| | P = 32, k = 1 | P = 64, k = 1 | P = 64, k = 2 |
| --- | --- | --- | --- |
| **I = 7** (34,560 + ≈ 5,000 RQ4 runs) | ≈ 159 h · **does not fit** | ≈ 80 h · fits | ≈ 159 h · **does not fit** |
| **I = 5** (25,920 + ≈ 4,000 RQ4 runs) | ≈ 126 h · borderline | ≈ 63 h · fits | ≈ 126 h · borderline |

**[Tim] Two numbers from the server decide I:**
1. **k, the measured scoring wall time per L1 run.** Read `scoring_mean` in `$ROOT/m9-tiny/tiny_summary.json` (M9 runbook, step 2). If the tiny run has not been done, run it. It costs well under $1.
2. **Memory: `free -g`.** This sets P: about (free GB − 40) ÷ 4, at most about 70 for the cores.

**Rule.** Keep I = 7 if the estimate with the measured k and P is at most about 100 h, which leaves about a day of margin. Otherwise set I = 5, the minimum that still gives RQ4 its five points (at iterations 1–5). Decide before the hash. After it, I cannot change.

**D-7, accepted (Tim, 17 Dec): run fold by fold, with a pre-registered fallback.**
- **Order.** Run fold 1's 24 search runs first: L0 and no-feedback, then IS as each paired L0 run ends. Start fold 2's L0 runs while fold 1's IS runs finish. Then fold 3. Freeze each fold once its runs end.
- **Early test runs.** Start each frozen fold's test-phase L1 runs at once. They see only D1_train and D1_eval.
- **D0 stays one batch.** All D0 scoring still happens in one sealed batch, after the last fold. No D0 number exists earlier.
- **Fallback: keep all 3 folds by moving the unfinished work to a paid CPU machine** (Tim, 17 Dec).
  - **Trigger.** Check at 22 Dec 12:00 CST. If the runner's progress shows that the remaining search, the test phase and the D0 batch cannot finish on the container by 24 Dec 00:00, move the unfinished work. Do it no later than 24 Dec 00:00, while the container is still reachable.
  - **What moves.** The runner's resume state: finished L1 runs, iterations already recorded, and frozen folds. Also the read-only data snapshot, the frozen registry and the environment lock. The runner resumes from the finished L1-run files, so nothing that is done is redone.
  - **Same conditions.**
    - Same environment lock (conda + pip) and same code commit.
    - Same caps. The caps are in CPU core-seconds, not wall time, so a different CPU does not change any arm's budget.
    - The same sandbox: a separate agent user, read-only access to D1_train and D1_eval only, and a firewall that allows only the Model Studio endpoint.
  - **Prepared before it is needed, by 21 Dec.**
    - Provision the machine.
    - Install the environment lock.
    - Re-run the M1 sandbox probe, and record the output.
    - Run the determinism check across the two machines. A saved model re-scored on both must agree within |Δs| < 0.01, the smoke-test rule. If it does not, the move is a confound, and the last resort below applies.
  - **Reported.**
    - The registry records the host of every L1 run and every scoring job.
    - The paper reports what ran where.
    - The 380 s hang guard is wall-clock, so the paper reports guard kills per host and per arm.
  - **Seal.** The harness-only data (D1_sel, D1_score, D0) moves only into the new machine's harness-only directory. D0 is still scored in one sealed batch, and only Tim sees it.
  - **Cost.** Paid CPU only, roughly a few hundred dollars for 2–3 days of a large CPU instance; it depends on the provider. The API cost does not change.
- **Last resort.** If the backup machine cannot be made ready or fails the determinism check, drop fold 3 whole and run RQ1 on the 10 clusters of folds 1–2. Then the sign-flip has 2¹⁰ = 1,024 patterns, the paper reports the cut, and the analysis must accept G = 10 (today it raises unless G = 15).

**Also before 25 Dec:**
- Copy the registry, hashes and logs off the server daily.
- Copy the D0 batch results and the analysis output the moment they exist.

If the search has already started on the server, the hash exists there and this digest is a check of it. Every change below then becomes a deviation against a hashed plan.

---

## 1. What the plan fixes

| Item | Value | Source |
| --- | --- | --- |
| Arms | L0 with feedback; no-feedback; independent sampling (IS). No ADAS. | B.1 |
| Folds | 3; groups A, B, C rotate through search, election and test. | B.2, B.2a |
| R, runs per arm per fold | 8 (72 searches) | D-2 |
| S, seeds per evaluation | 3 | D-2 |
| I, outer iterations | **7**, or **5** if the deadline check fails (section 0). At least 5 are needed for RQ4. RQ4 points: 1, 3, 4, 6, 7 at I = 7; 1–5 at I = 5 | **D-4**, Tim 16 Dec |
| n, frameworks per iteration | 4, every arm | **D-4** (Q-M8-N) |
| n_E, frameworks handed over | 4 (kept) | step 5, Tim 16 Dec |
| T₁, L1 inner iterations | chosen by L0, 6–20 | agents' interface |
| Seeds | 1000·fold + 100·run + k; the three arms of a run share them; HW-1 uses 9001–9003; GBM uses 0 | draft plan |
| LLM | `deepseek-v4-flash-0731`, Model Studio Singapore, temperature 0.7, for L0 and L1 in every arm | B.1 |
| Hardware | CPU only for the search and the test phase; GPUs hidden; `--score-parallel` set from the server's memory | **D-6**, confirmed 17 Dec |
| Schedule | Fold by fold; on the container until 24 Dec 00:00 CST; unfinished work moves to a prepared paid CPU machine if late; fold 3 dropped only as a last resort | **D-7**, accepted 17 Dec |
| Caps per L1 run | 62,000 tokens; 1,306 CPU core-s; GPU 0 under D-6 (otherwise 72 GPU-s); 2 cores, 4 GB; 30 tool calls per iteration; 10 min per fit; hang guard 380.218 s | B.6 |
| B_run | At I = 7: 480 L1 runs (7·4·3·5 + 4·3·5) → 29,860,000 tokens (with 100k L0 tokens) and 626,880 CPU core-s. At I = 5: 360 L1 runs → 22,420,000 tokens and 470,160 CPU core-s | B.6 formula, D-4 |
| IS stopping rule | Stop when spend reaches the paired L0 run's spend on any one resource, or B_run. This is the equal-cost comparison, so no framework cap. The runner's 60-batch stop (240 frameworks) is only a runaway guard that B_run reaches first; if it ever binds, log it as a deviation. IS starts only after its paired L0 run ends, so L0 runs are scheduled first. | B.1, runner |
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
- **Evidence for the cutoff, to state in the plan.**
  - DeepSeek's own wording, "some data collected approximately no later than May 2025", in its EU public summary of training content.
  - A cutoff probe, already done (Tim, 17 Dec). The plan should cite its date and result, or the file where they are recorded.
  - The snapshot id ends in `0731`. The plan notes that a 31 Jul 2025 release would postdate D0's start, which is why the vendor's statement and the probe both matter.
- **Network egress.** M1 recorded `firewall_apply_ok uid=999` and `sandbox_checks=PASS`. Re-run the sandbox probe on the M9 machine before launch, and record the output.

---

## 3. One search run

1. Shared context.
2. Write 4 frameworks.
3. L1 on T_train: 5 tasks × 3 seeds.
4. Select on D1_sel, score on D1_score, giving J_sel.
5. Report: L0 gets J_sel; no-feedback gets its own past frameworks only; IS gets nothing.
6. Repeat steps 2–5 for 7 iterations (IS: until the paired spend is reached).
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

**Pilot scale.** These numbers come from fold 1, T_train only, scored with the pilot's final-model shortcut (**D-3**, accepted). The pilot also ran I = 10 with GPUs visible. D-3 only discloses how the sizing numbers were measured. The experiment itself uses the protocol's rule, so nothing in it changes.

The pilot is not re-run at I = 7. The debrief shows the run-to-run spread is almost entirely seed noise (the median of 3 seeds alone gives about 0.21 of SD_run's 0.20), so I should barely move it. But the run gate passes by only 0.001, and the plan must say it was measured at I = 10.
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

At I = 7, n_E = 4. Search L1 runs = 72 × 3 × 5 × (4·I + n_E) = 34,560.

| Item | L1 runs | API |
| --- | --- | --- |
| Search | 34,560 (−27% against I = 10) | ≈ $500, at the observed tokens (24% above plan) |
| RQ4 elections on T_eval | ≈ 4,700–7,100 (simulated at I = 10; probably a little fewer at I = 7) | ≈ $70–100 |
| M11 test phase | up to ≈ 6,200 (does not depend on I) | ≈ $85 |
| Method cards | — | ≈ $8 |
| **Total** | | **≈ $680** at I = 7, **≈ $560** at I = 5; both within the approved ceiling of ≈ $1,100 |

- **Wall time.** Set by scoring on the CPU, not by the API: see the table in section 0. The total must fit before 24 Dec 00:00 CST.
- **Compute.** CPU only (D-6). The search, RQ4 and the test phase use about 46,000 L1 runs × ≈ 673 core-s ≈ 31M core-s. That is under 3 days of the container's 128 cores, so CPU is not the limit.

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
- ☑ API ceiling of about $1,100.
- ☑ D-3 (pilot shortcut) and D-5 (B.7 (1) readings) accepted.
- ☑ D-4: n = 4 and I = 7, with n_E = 4 kept.
- ☑ IS stops on the paired spend, with no framework cap.
- ☑ Plan as if all access ends on 25 Dec.
- ☑ D-6: CPU-only for the whole experiment.
- ☑ No new cutoff probe (one was already done).
- ☑ "Best of all iterations" kept as the hand-over rule.
- ☐ Read `scoring_mean` from the tiny run and `free -g` on the server, then fix I = 7 or I = 5 and `--score-parallel` (section 0).
- ☑ D-7: fold-by-fold schedule; move to a paid CPU machine if late; drop fold 3 only as a last resort.
- ☐ Choose and provision the backup CPU machine by 21 Dec; approve its cost.
- ☐ Hand-over diagnostics descriptive and method cards exploratory (as proposed).

**Methodology and plan text**
- ☐ Record D-3 to D-7 in "Deviations recorded before the hash". D-4 must say the pilot ran at I = 10. D-6 replaces the pinned RTX 3090 environment with CPU-only. All work on the container ends by 24 Dec 00:00. D-7 records the move to a paid CPU machine and its trigger.
- ☐ Cite the cutoff probe: its date, its result and where it is recorded.
- ☐ In the plan, state:
  - the cutoff evidence and the `0731` caveat;
  - the outcome probabilities and the expected U;
  - the RQ4 contrast;
  - the IS stopping rule (paired spend or B_run, with the 60-batch runaway guard);
  - I = 7, B_run at I = 7, the RQ4 points and the CPU-only hardware (D-6);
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
- ☐ `experiment/config.py`: `I_FIXED` set to the chosen I, and B_run recomputed from it. Check the RQ4 points.
- ☐ D-7: schedule fold by fold. Start each frozen fold's test-phase L1 runs early, and keep the D0 scoring for one sealed batch.
- ☐ Record the host of every L1 run and scoring job in the registry.
- ☐ Backup machine: environment lock installed, sandbox probe passed, cross-machine determinism check (|Δs| < 0.01) passed.
- ☐ `analysis/`: accept G = 10 for the fold-3 fallback (2¹⁰ sign-flip patterns).
- ☐ D-6: launch with no GPUs visible and the GPU cap at 0. Check that torch runs on CPU inside the 2-core allotment.
- ☐ Log it if the 60-batch IS guard ever binds.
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
