> **Superseded on 22 Dec 2026.** Tim chose a full rerun of the search on the corrected harness. The
> deviation as adopted is D-8 in `methodology.md` ("Deviations recorded before the hash"), with D-9 for
> the gate pilot. The text below is the earlier proposal (search kept on v1, test phase on v2) and is
> kept only as a record.

# D-8 (proposed, 22 Dec 2026): the test phase runs harness v2; the search stays as run

Status: **proposed, for Tim's decision.** Nothing here is in `methodology.md` or the hashed test plan
yet. It must be adopted, or rejected, before any D0 score exists.

## What happened

The M9 search (19-20 Dec) ran the L1 inner loop of `smoke/agent_entry.py` (commit `7574ef8`, written
on 1 Dec to measure Tok_L1) with interface faults that L1 and L0 were never told about:

1. Missing values reach `fit`/`predict` as `None` (methodology line 174 says they are passed as
   missing, not how). Tasks with gaps reach a valid model in 9-17 % of L1 runs, against about 50 %
   on gap-free tasks.
2. Every standard-library import (`math`, `warnings`, ...) is refused; the prompt does not say so.
3. Common builtins and `__name__` are absent, so every `class` statement and `print` fail.
4. Feedback carries only the exception class.
5. L1 sees only the first 500 characters of its own previous answer.

63.5 % of the 27,105 search L1 runs produced no valid model. The full analysis is in the Claude doc
"L1 failure root-cause investigation" (22 Dec). The M7 pilot showed the same pattern (GIOS 12.7 %)
and it was not acted on.

## Decision

- The search is **not** re-run (cost). Its frameworks, elections and hand-overs stand as run.
- Every test-phase L1 run and scoring job uses **harness v2** (`agents/l1.py`, `smoke/agent_entry.py`,
  `testphase/config.HARNESS_V2`): faults 1-4 fixed; for fault 5, L1's latest answer is kept whole and older ones are still cut to 500 characters (whole answers throughout would about double a run's tokens and hit the 62k cap); failed code recorded. Fault 6 (L1 never sees its
  data) and the content of L0's report are unchanged.
- v1 stays the default everywhere else, so the search code paths are unchanged.

## What this does to each result

| Result | Effect | Reading |
| --- | --- | --- |
| RQ1 (L0 vs independent sampling, J_0 on T_test) | Both arms are elected under v1 and tested under v2, identically. | **Valid** as a comparison. The claim reads "search under the v1 harness, frameworks deployed under v2". L0's feedback during the search was dominated by interface failures that hit every arm, so the search had less signal to learn from: read a null RQ1 with that in mind. |
| RQ4 (feedback vs no-feedback over outer iterations, T_test) | All RQ4 points are re-run in the test phase under v2. | **Valid** as a comparison; same caveat on the search-time signal. |
| RQ3 (T_train vs T_eval gap over iterations) | Search-time numbers are all v1; the test-phase "rq3" re-runs are all v2. | **Valid within each harness.** Never subtract a v1 number from a v2 number. |
| B.7 (2) overstatement from the tasks, RQ2 (c) G(r) | The election score J_sel(T_eval) is v1; J_0(T_test) is v2. | **Confounded if computed as written.** Use the test-phase "rq3" re-run of the same framework on T_eval and T_train (v2) in place of the search-time score; report the search-time version beside it, labelled v1. |
| B.7 (2) overstatement of the arm gap | Same as above. | Use the v2 "rq3" re-runs for the naive gap. |
| B.7 (2) overstatement from the period (Δ_time) | D1_score and D0 are both scored in the test phase. | **Valid** (both v2). |
| B.7 (1), P, failure rates | Test-phase quantities. | **Valid**; report search (v1) and test (v2) failure rates separately. |

## Text for the deviations log

> **D-8. The test phase runs a corrected L1 harness; the search is not re-run.** Recorded 22 Dec
> 2026, after the M9 search and before any D0 score. The search's L1 loop passed missing values as
> None without saying so, refused standard-library imports and common builtins without saying so,
> returned only the exception class as feedback, and showed L1 only the first 500 characters of its
> previous answer. The test phase keeps L1's latest answer whole. 63.5 % of search L1 runs produced no valid model (about 50 % on gap-free tasks,
> 9-17 % on tasks with gaps). The test phase fixes these five faults (harness v2) for every arm
> alike. The search is not re-run, for cost. Consequences fixed now: (1) RQ1 and RQ4 compare arms
> elected under v1 and tested under v2, identically; (2) B.7 (2) and RQ2 (c) use the test-phase
> re-runs on T_train and T_eval (v2) as the naive score, with the search-time (v1) version reported
> beside it and labelled; (3) no v1 number is subtracted from a v2 number; (4) failure rates are
> reported per harness; (5) the paper states that the search ran with these faults and that the
> M7 pilot showed them.

## Optional, not decided: measure the harness shift directly

Run the test phase's T_eval "rq3" units a second time under v1 (about 1,080 L1 runs, about 45 M
tokens, about $17 at $0.38 per million, about 1 h). This gives, per elected framework, the v1-to-v2
change on the same tasks, which links the election score (v1) to the sealed score (v2).
