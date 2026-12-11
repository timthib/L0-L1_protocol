# M7 pilot debrief: results, interpretation, decision

**11 Dec 2026.** This closes M7. It replaces the 4 Dec plan to add seeds one at a time. The numbers come from `pilot/pilot_report.md` (4 Dec run) and from deviations D-1 and D-2 in `methodology.md`.

## In one paragraph

The pilot passed the run gate and failed the seed gate. The seed gate as first written had an error: it left out the 1/√S. That is now fixed. Even corrected, the seed gate still fails, by about 2.6×. The signal check also says that inside one search, frameworks differ by less than seed noise, so a null on the main comparison (RQ1) is expected. **We run the full experiment anyway, at R = 8 and S = 3, as a declared deviation.** The goal is to measure B.7: what the sealed comparison rules out, and how much a naive evaluation overstates the result.

## What the pilot ran

One fold (fold 1), training tasks only: ARXIV, ENERGINET, GIOS, TREASURY, ZENODO. Five L0 runs and five paired independent-sampling runs. Settings: I = 10, n = 4, S = 3 (seeds 101, 202, 303), temperature 0.7, `deepseek-v4-flash-0731`. T_eval, T_test and D0 were never loaded. Run on 4 Dec 2026, after a Singapore billing retry.

## Results

Scores are log relative error: 0.69 means a factor of two in MASE.

| Quantity | Value | Reading |
| --- | --- | --- |
| σ_Δ, spread of the paired cluster gaps | 0.221 | sets the MDE |
| MDE = 0.65 × σ_Δ | 0.144 | about a 15% gap |
| Gate bar, MDE/2 | 0.072 | about 7% |
| SD_seed, spread of one framework across seeds | 0.320 | about 38% |
| **Seed gate, corrected: SD_seed/√3** | **0.185** | **fail, about 2.6× the bar** |
| SD_run | 0.200 | |
| **Run gate: SD_run/√8** | **0.071** | **pass, by 0.001** |
| Signal ratio: between-framework spread / seed spread | 0.74 (target ≥ 2) | **no clear feedback signal** |
| Mean paired gap, L0 minus independent | −0.084 | not interpretable: 5 clusters, training tasks only |

Cluster gaps: ARXIV +0.001, ENERGINET −0.387, GIOS −0.060, TREASURY +0.210, ZENODO −0.183.

Cost: the pilot used about 221M tokens, about $85 at the observed $0.38 per million. Mistaken reruns added about 514M tokens, about $200. Most of that came from the archive bug described below.

## The 1/√S error

The seed gate was written on 27 Nov as `SD_seed ≤ MDE/2`. That compares the spread of **a single seed** with the bar. The gate's stated purpose is that L0 must not learn from noise. What L0 and the election actually see is J_sel, which takes the **median over S seeds**. The noise that matters therefore shrinks with S. The gate's own remedy, "raise S and remeasure", and the 4 Dec plan to add seeds both assume that. No document gives a reason for the single-seed form. It is a specification error.

**Fixed** (D-1, 10 Dec): the gate is now `SD_seed/√S ≤ MDE/2` in the methodology, the milestones and `pilot/stats.py`.

**The fix doesn't change the verdict.** At S = 3 the corrected value is 0.185 against 0.072. Passing would need about S = 20, which doesn't fit the budget or the schedule. The median that J_sel uses is slightly noisier than a mean (about 0.67 × SD_seed at S = 3, against 0.58), so the corrected gate is, if anything, lenient.

We looked at several ways to write the gate. One of them, dividing by √(S·R), made it pass. It was rejected: R has no role inside a single search, and that form duplicates the run gate. A gate formula is judged by its stated purpose, not by whether it passes.

## Interpretation

- **Seed noise is large compared with everything the study cares about.** One framework re-run with a new seed moves by about 38%. The design can detect about 15%. The smallest gain a practitioner would act on (δ) is 5%.
- **Inside one search, L0 is mostly choosing on noise.** Frameworks from the same round differ by less than one framework differs across seeds (ratio 0.74, against a target of 2). The methodology's pre-written reading applies: **a null RQ1 is expected, and B.7 is the lead result.**
- **The run gate passes, but narrowly.** Run-to-run spread is essentially all seed noise: the median of 3 seeds alone accounts for about 0.21 of SD_run's 0.20. Averaging over 8 runs is what brings it under the bar, and only just.
- **The pilot can't say anything about the direction of the effect.** The mean gap of −0.084 comes from 5 training clusters, with no seal. It is not a result.

## Decision

**Run the full experiment: R = 8, S = 3, temperature 0.7, three arms, three folds.** Decision by Tim, recorded as deviation D-2 in `methodology.md`. It waives the seed gate, which the methodology forbids. It is declared as a waiver, not presented as a pass.

**Why run.** Two measurements need the sealed experiment and can't come from the pilot:

1. **B.7(1), what the sealed RQ1 interval rules out.** Expect an unresolved result or a null. The interval will only reach gains of roughly the MDE's size, so the paper states the smallest gain the design could rule out next to δ = 5%.
2. **B.7(2), how much a naive evaluation overstates.** For each arm: the elected framework's score on tasks the search could reach, minus its sealed score. Also: whether the gap between arms survives the seal, and the pre-/post-cutoff difference net of the gradient-boosting reference. Electing on noisy scores should produce a large overstatement. Measuring how large, on sealed data, is the point.

The project also has to produce results by its end date.

**Fixed before the hash (D-2):**

- The paper states that the seed gate failed, with these numbers.
- The pilot's signal reading stands: a null RQ1 is expected, and B.7 leads.
- RQ1 is still tested as declared. No reading of it may claim the design was powered for seed noise.
- No gate, S, R or temperature changes after the hash. Temperature stays 0.7: at 0 the seeds would become near-copies, and the gate would pass only because the repeats stopped being repeats.

**Schedule and cost.** The end date is 25 Dec 2026. The search is 47,520 L1 runs, about 9.35 days at 35 in parallel. The test phase is about 1.4 days. **The search must start by 13 Dec.** API cost is about $560 for the search and $80 for the test phase. A slow API spell eats the buffer, not R.

## What went wrong in the engineering, and what is fixed

- **Empty framework archive (fixed 10 Dec).** At the end of every run, the pilot deleted the whole run directory, framework trees included, before the archive step ran. The archive step then skipped the missing frameworks without error and wrote an empty manifest (0 of 384). Resumes then re-ran full searches. Now the end-of-run cleanup keeps framework trees, and archiving stops with an error if any framework is missing. Two regression tests cover this; both fail on the old code.
- **Data spec overwritten by tests.** `data/tests/test_snapshot.py` rebuilds `data/spec/windows.json` and `data/data_report.md` when the raw data is missing, and replaces the real files with "blocked" ones. Never run it in a checkout that will be hashed.
- **Not ready yet.** The M9 search runner: the pilot runner covers two arms, fold 1, election on training tasks, and discards the registry. M10, the freeze and retrieval check, and M11, the test-phase runner, also don't exist yet. M9 has to be built and checked on a small run before 13 Dec. M11 can be built while the search runs.

## Next

1. M8: review the test plan proposal, fill in R = 8, S = 3, D-1 and D-2, and the 25 Dec end date, then hash it.
2. M9: build the search runner, do a small run on the server, launch by 13 Dec.
3. M10 and M11: build them during the search.
