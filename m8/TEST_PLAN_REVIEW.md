# Review of the M8 test plan proposal

**11 Dec 2026.** Reviewed: `m8/` on `origin/claude/peaceful-dijkstra-5f5oy2` (commit `8532c72`, 5 Dec), checked against `methodology.md` (last changed in `8b35355`), `milestones.md` M8, and `pilot/M7_DEBRIEF.md`. Line numbers point into the proposal branch. The plan itself is not edited, and nothing is hashed. The proposal's tests (`m8/tests`, `experiment/tests`) pass, 25 of 25, on a detached checkout. They test the tooling as written, which includes the stale rules listed below.

## Verdict: not ready to fill and hash. Fix these first.

The plan is well built. It covers almost every M8 item, and the tooling (render, lock, verify) is the right shape. But it was written for the 4 Dec world: seed gate passes or nothing is hashed, end date 19 Dec, S still to be raised. **As written it cannot record D-2 truthfully.** The template says "Neither gate is waived". The renderer refuses to produce a plan while the seed gate fails, and it uses the uncorrected seed gate formula. Bending the tooling until it renders would put a false statement inside the sealed document.

Apart from that, three things that the 11 Dec decision puts at the centre of the paper are under-specified, in the plan and in the analysis code it pins:
- **B.7.** It now leads the paper.
- **The failure sensitivities.**
- **The test phase.** Its runner does not exist yet.

Each needs a fix before the hash. A fix made after the hash is a deviation.

Estimated work: about a day of text and tooling edits. Most of it is mechanical. Items B1, B3 and B5 need decisions from Tim (listed at the end). All of it fits before a 13 Dec start, but only if M9 is not also waiting on the same person.

---

## Blocking issues, in priority order

### B1. The plan contradicts D-2, and the tooling cannot render an honest waiver

| Where | What it says | Why it is wrong now |
| --- | --- | --- |
| `m8/test_plan.template.md:136-137` | "The plan may start only when both noise gates pass … Neither gate is waived." | D-2 waives the seed gate. Hashing this sentence seals a false statement. |
| `m8/test_plan.template.md:147` | "SD_seed … so the seed gate {{SEED_GATE}}" | Shows raw SD_seed. D-1 compares SD_seed/√S with MDE/2. |
| `m8/feasibility.py:110` | `seed_gate_pass = sd_seed <= mde_half` | This is the uncorrected gate. D-1 requires `sd_seed / sqrt(s) <= mde_half`, as in `pilot/stats.py`. |
| `m8/feasibility.py:225-227`, `m8/render.py:89-93, 130-132` | `decide()` returns no R when the seed gate fails. `render` then refuses. | No final plan can be produced at R = 8, S = 3 without patching. |
| `m8/feasibility.py:9-12` | "never waive a gate" | This is the old rule. D-2 is a recorded exception to it. |

**Fix.**
1. Correct the formula to D-1.
2. Add an explicit waiver path, for example `--seed-gate-waiver D-2`, that:
   - renders the seed gate as **`FAIL (0.185 > 0.072), waived by D-2`**, never as "pass";
   - is refused for any other gate, or without the flag.
3. Replace section 6's opening with a **"Gates and the declared waiver"** subsection that states:
   - both values, corrected 0.185 and uncorrected 0.320, against 0.072, and that about S = 20 would be needed to pass;
   - the run gate, 0.0707 ≤ 0.072, a pass by about 0.001;
   - the signal ratio, 0.74 against a target of 2;
   - **D-2's four consequences, verbatim:** the paper states the failure; a null RQ1 is expected and B.7 leads; no RQ1 reading may claim the design was powered for seed noise; nothing changes after the hash.

Two smaller points:
- **Do not "fix" this by changing the gate formula until it passes.** The debrief rejects √(S·R) for exactly that reason, and the plan should say so in one line.
- **The signal-reading slot is too narrow.** Its value is `null_rq1_expected_b7_2_leads` (`template:163`), but D-2 says B.7 as a whole leads, (1) and (2). Make the label match.

### B2. Stale facts in the plan and the tooling

| Where | Stale | Should be |
| --- | --- | --- |
| `template:20` | "Study end: 19 Dec 2026, unchanged" | 25 Dec 2026 (settled note, 10 Dec, `methodology.md:760`) |
| `template:151, 154, 159`; `feasibility.py:45-46` (`DEFAULT_END`) | "finishes by 19 Dec" | 25 Dec. The search must start by 13 Dec. |
| `template:154-157` | "If 8 cannot finish, R is the largest that can, floor 3" | R = 8, fixed by D-2. "R is not lowered after the hash" (`methodology.md:760`). Delete the rule for choosing R. |
| `template:17`; `render.py:81-84` | "Final S confirmed by Tim" | "R = 8, S = 3, temperature 0.7 and waiver D-2 confirmed by Tim, 10 Dec" |
| `feasibility.py:34-35, 197-200` | `SEED_ORDER` 101…606, `S_MAX = 6` | The 4 Dec seed-remeasure plan is withdrawn (`methodology.md:760`). Remove it, or the renderer keeps validating against a dead plan. |
| `test_plan.PREVIEW.md:20` | Methodology at `b29091f`, SHA `f6c4c209…` | `methodology.md` has changed since (D-1, D-2, the 25 Dec note). Today's SHA is `8058001c…` at `8b35355`. It must be re-taken at the commit that is hashed. |
| `template:159-161` and the `SCORING_PARALLEL` / `TIMING_SOURCE` slots | Sizing by decoupled scoring slots | Record the 10 Dec arithmetic: 595.157 s per L1 run, 35 in parallel, search 224.5 h, test 33.1 h, about $560 + $80 at $0.38 per million tokens. Or state the measured M9 timings, if they exist by then. |
| `template:167` | `> OPEN Q-M8-SCORING` | Close it as deviation D-3 (see B8). |
| `m8/OPEN_QUESTIONS.md:18-46` | "Can R = 8 finish by 19 Dec?" | Superseded. Close it (see the recommendations below). |

### B3. B.7 is the lead result, but the plan and the pinned analysis leave it open

The plan states B.7 in four lines (`template:214-218`). The analysis code it pins (`analysis/stats.py`, `analysis/diagnostics.py`) implements only part of it. Whatever is not fixed before the hash gets decided after D0, and that is the result the paper leads with.

**a. "The smallest gain the design could rule out" has no definition.**
- `methodology.md:789` requires it if the pilot shows that δ is out of reach. The pilot shows that. At σ_Δ ≈ 0.22, the one-sided upper bound sits about 1.645 · 0.221/√15 ≈ **0.094** above the observed mean.
- So "no gain of δ = 0.049 or more" is reachable only if L0 is observed to be about 0.045 *worse* than independent sampling. With a zero mean, the design rules out gains of roughly 10% in MASE, not 5%.
- Caveat: this rests on 5 training clusters, scored under the shortcut in B8.
- **Fix.** The plan defines the reported quantity, for example "the one-sided 95% upper bound of mean D, read as the smallest gain ruled out". It records this pilot-based expectation now, so that a "≈ 10%" bound cannot later be presented as a surprise or as a near-miss of δ.

**b. The "rules out δ" reading uses the bound the methodology calls too narrow.**
- `analysis/stats.py:186-192` and `analysis/study.py:127-130` read B.7 (1) off the one-level cluster bootstrap (`upper95`).
- `methodology.md:523` says that bootstrap "with few clusters … is too narrow". It also ignores the shared L1\*(r) inside a fold, which is why the two-level bootstrap exists.
- If RQ1 is null, "rules out δ" is the reading most likely to be claimed. A too-narrow interval makes that claim easier.
- **Fix.** Require both the one-level and the two-level 95% upper bounds to be below δ, and report both. This is stricter than the methodology text, so record it as a deviation before the hash (D-4).

**c. A "claim" reading can be printed when RQ1 is not settled.**
- `b7_reading()` returns `"claim"` whenever the sign-flip rejects (`analysis/study.py:127`). It does so even when the two-level interval includes 0 or the folds disagree, where B.3 says RQ1 is not settled.
- **Fix.** The reading is `"claim"` only if `settled`. Otherwise it is "sign-flip passes, not settled", reported as such.

**d. The B.7 (2) estimands and intervals are not fixed.**
- `b7_overstatement()` reports per-arm overstatement as a mean over runs **with no interval**. `methodology.md:779` says these are "measurements with cluster-bootstrap intervals".
- It computes a naive gap per T_eval cluster and the sealed gap on T_test clusters, but **never their difference**. "How much a naive evaluation overstates the arm gap" is the headline number, and it has no estimand or interval.
- The same reading for L0 against no-feedback (`methodology.md:787`) is missing from the plan text.
- **Fix.** For each B.7 (2) quantity, the plan names the unit (cluster), the pairing (the cluster's T_eval role in one fold against its T_test role in another), the aggregation over runs, and the interval: cluster bootstrap and two-level, with the same draws and seed. Then implement this before the hash.

### B4. The failure-value sensitivities are pre-registered but not implementable

- `template:173` and `methodology.md:233` promise the analysis with −log 1.5 and −log 4. `analysis/` has only `FAILURE_S = −log 2`, and no path recomputes with another value.
- The level of substitution is also open:
  - checkpoint scores only, with selection on D1_sel unchanged;
  - or failed models' D1_sel scores too, which can change which model is selected.
- Those give different numbers.
- **Fix.** The plan fixes the level. Recommended: substitute at the checkpoint and the test score only, and keep selection as run. The analysis implements this, and the registry must keep the `failed` flag per checkpoint (it does: `analysis/records.py:41`). The plan also adds "failure rates and short-run counts reported beside J_0" (`methodology.md:233, 274`). It is missing from the plan text.

### B5. The test phase (M11) is not committed to at all

- The runner does not exist. The plan's section 10 (`template:233-238`) is five lines. The hash pins `harness/` and `analysis/`. The launch lock (`m8/hashing.py:54-62`) pins `experiment/` *at search start*.
- If M11 is written inside `experiment/` during the search, it breaks the launch lock: "the search stops if any of it changes", `template:128-130`.
- If M11 is written anywhere else, **nothing pins it.**
- The methodology lists "the test-phase runs" among what the plan fixes (`methodology.md:356`).

**Fix, before the hash:**
1. **Enumerate the test-phase runs** in the plan. This is the ~7000 L1 runs in B.6:
   - L1\*(r) for all three arms on T_test;
   - L1\*(r, T(c)) at the 5 RQ4 points for L0 and no-feedback;
   - the RQ3 re-runs on T_train and T_eval, stating for which arms (B.6's 7000 implies all three);
   - HW-1, with seeds 9001…9000+S, and GBM;
   - the seeds (the run's own) and the windows scored (D0, D1_score, after).
2. **Decide now whether the RQ2 "expensive picture" is run or cut** (`methodology.md:612`: "the first thing cut"). Otherwise the cut is chosen after the search, possibly after seeing costs or results.
3. **Write a functional spec of M11** in the plan or a hashed appendix:
   - inputs: the frozen registry and the plan lock;
   - it refuses unless the M10 retrieval check passed and `hash_plan verify` passes;
   - D0 is scored in one batch; the output format is what `analysis/` reads; it never prints D0 to anyone but Tim.
4. **Commit to a third lock.** M11 lives in its own directory, for example `testphase/`, outside the launch-locked paths. It is tested on synthetic registries only. Its tree hash is written and copied off the server at the freeze, before D0 is opened. A seal that never pins the code that opens it is the weakest point a reviewer will find.

### B6. The hash procedure would not let a reviewer verify the seal

What `m8/hash_plan.py` and `m8/hashing.py` hash is close, but not enough.

**a. `data/spec/windows.json` can be hashed stale or blocked.**
- It is in `REFERENCES` (`hashing.py:48`), but it is not in `RECORDED` (`hashing.py:21-25`), unlike the cluster assignment and HW-1. Nothing checks its content.
- The lock's `git_dirty` check (`hash_plan.py:87-88`) catches an *uncommitted* overwrite. That is what the snapshot test leaves behind, which is good.
- But it misses an overwrite that was committed, and it misses an overwrite on the server's own checkout followed by `git add -A`.
- The renderer does no dirty check at all. It would write the overwritten file's hash into the plan, and only the lock step would object.
- **Fix:**
  - add `windows_spec: 58d8e3b7…` (today's value, unchanged since M2 `54b297d`) to `RECORDED`;
  - refuse if any task has `"status": "blocked"` or the drop list is non-empty;
  - check that the hash equals the `data/spec/windows.json` entry inside the snapshot `manifest.json`, which records it (`data/build_snapshot.py:383`).

**b. The snapshot test damages more than `windows.json`.**
- `data/build_snapshot.main()` also rewrites the server snapshot's `drop_list.json`, `manifest.json` and `manifest.sha256` under `ROOT` (`data/build_snapshot.py:374-391`).
- Run with raw data missing, it would replace the real manifest whose SHA the plan quotes.
- The plan or the runbook should forbid running it on the server checkout, not only in "a checkout that will be hashed". The lock should verify the manifest file, see the next point.

**c. The data manifest hash is never checked against anything.**
- The plan quotes `315573…` from the M2 record (`render.py:161-164`). Neither render nor lock reads the manifest file.
- **Fix.** On the server, the lock reads `ROOT/snapshot/manifest.json`, checks its SHA-256, and re-hashes every parquet it lists.
- Commit `manifest.json` to the repo. It holds paths and hashes only, no series values. A reviewer can then check the chain plan → manifest → windows.json → build script.

**d. The environment lock is silently skipped when it is absent.**
- `hash_plan.py:80-82` checks the env lock only `if env_path.is_file()`. `verify_lock` (`hash_plan.py:113-128`) never checks `external` at all.
- **Fix.** Require the file, inside the repo, committed. Verify it in both lock and verify.

**e. The pilot numbers behind D-2 are not pinned.**
- `pilot_summary.json` lives on the server only. The waiver's numbers (0.185, 0.072, 0.0707, 0.74) should be verifiable.
- **Fix.** Commit a copy (T_train statistics only), or its SHA-256 at least. Also pin `pilot/stats.py` at the commit that produced it.

**f. The tree hashes read the disk, not git.**
- `_tree_files` (`hashing.py:77-88`) includes untracked and git-ignored files. An ignored artefact under `harness/` or `analysis/` changes the hash but is invisible in a clean clone, so the reviewer cannot reproduce it.
- **Fix.** Hash `git ls-files` content, or record `git rev-parse HEAD:harness` tree ids next to the SHA-256.

**g. Minor.**
- The stale-reference check accepts any 64-hex string anywhere in the plan (`hash_plan.py:73-76`), not the hash in the right slot.
- `METHODOLOGY_TAG_STATUS` is computed and never used (`render.py:119`).

### B7. Execution rules the plan leaves open

These are protocol behaviours that M9 will implement. The launch lock pins the code, but the plan text should fix the rule, so that the code can be checked against it.

**a. When independent sampling stops** (`template:50-52`).
- "Spends what its paired L0 run spent, on each of the three resources separately" can mean "stop when the first resource reaches L0's spend" or "stop when all do".
- Recommend: **stop at the first resource reached; never exceed L0 on any resource; report all three.**
- Also state that IS run r starts only after L0 run r has finished. This also affects the schedule, see N1.

**b. Frameworks cut by the budget.** A framework whose S × 5 L1 runs did not all finish when B_run (or the IS cap) ran out: is it ranked for the hand-over? Recommend: **only fully evaluated frameworks enter the hand-over**, the same for every arm.

**c. The hang guard's scope.**
- 380.218 s is three times the median *per-task scoring* wall (`methodology.md:732`). `pilot/runner.py:309` applies it to the **whole L1 inner loop**.
- The measured inner loop was 194 s at T_1 = 6. T_1 may go up to 20, and the per-fit limit is 10 minutes, which can never be reached under a 380 s whole-run guard.
- So the guard acts as a hidden cap. L0 can learn it from feedback and IS cannot, and that is a confound in RQ1.
- **Fix.** Fix in the plan what the guard applies to, and re-derive it for the L1 run, for example from the T_1 = 20 worst case. Report guard kills per arm.
- I could not check the pilot logs for how often the guard fired. That check is worth doing.

**d. Seeds of L0's own calls, and of the election runs on T_eval.** The plan gives L1 seeds only (`template:40-48`). State that L0 and the election use the run's seeds, and how.

### B8. The pilot's scoring shortcut must be a recorded deviation, and it qualifies the D-2 numbers

- `OPEN_QUESTIONS.md:48-56` and `template:167`: the pilot scored every checkpoint with the final model, not best so far.
- σ_Δ, SD_seed, SD_run and the signal ratio, **every number in D-1 and D-2**, were measured that way. I cannot tell the direction of the bias.
- **Fix.** Record it as D-3 in `methodology.md` before the hash, not only in the plan. Say in the plan that the waiver's numbers carry this caveat. The paper's statement of the failed gate must too.

---

## Non-blocking issues

- **N1. Schedule slack is thinner than stated, and two risks are unpriced.**
  - Slack: starting at 13 Dec 00:00 CST, 224.5 h + 33.1 h ends about 23 Dec 17:30. That leaves about 30 h, not the "about a day for the freeze and a day of buffer" in `methodology.md:760`.
  - Risk 1, best-so-far scoring: the 10 Dec arithmetic scores one model per L1 run. Best-so-far scoring scores every model on D1_sel (`OPEN_QUESTIONS.md:45-46`). With scoring inside the LLM slots, two scored models per run already push the search to about 376 h, which does not fit. Decoupled scoring is therefore required, not optional, and the M9 small run must measure it before 13 Dec.
  - Risk 2, IS sequencing (B7a) may leave slots idle near the end.
  - The container allocation past 19 Dec "must be confirmed" (`methodology.md:743`). Confirm it before the hash.
  - Pre-commit in the plan what happens if the search is not finished by 25 Dec: R is not lowered, no partial analysis, the end date moves as a logged deviation.
- **N2. Holm family of one.** `HOLM_FAMILY = ("l0_vs_no_feedback",)`. Say in the plan that the adjustment is the identity, and that no comparison may be added after the hash.
- **N3. GBM grid incomplete in the text.** `template:188-194` omits `min_child_samples = 20`, `subsample = 0.8`, `colsample_bytree = 0.8` and the tie-break (`methodology.md:440`). The code hash pins them, but the plan should match. The log-gap's 5% cutoff has no window in the methodology. The code uses D0 (`analysis/diagnostics.py:612`). Fix it in the text.
- **N4. Weekly m.** Resolve "52, or 1 if history < 3 × 52" (`template:87`) to the value in `windows.json` (`m_used`) for BFE and FLUNET.
- **N5. Precedence rule.** "If they disagree, this file is wrong" (`template:5-7`) is a problem after the hash, because `methodology.md` still contains superseded text: 19 Dec, "the largest R is 6", and the 4 Dec note that hashes only with a passing S (`methodology.md:728-758`). List the passages that D-1, D-2 and the 10 Dec note supersede, and fix the precedence for any conflict found after the hash.
- **N6. Snapshot retirement.** Say now what happens if `deepseek-v4-flash-0731` is retired before the test phase. Recommend: no substitute model, and report it. Otherwise the choice is made later.
- **N7. B_run assumes n = 4.** L0 may choose n up to 6. Say that B_run binds, and how a run ends when it does (ties to B7b).
- **N8. CPU cap derivation.** The CPU cap of 1306 is twice the *harness scoring* CPU per task, which `methodology.md:769` says is charged to no arm. The cap may be loose or arbitrary for what L1 actually spends. I am not sure this matters at 2 cores. Flagged, not resolved.
- **N9. GPU.** The pilot logged about 8.5 GPU-seconds per L1 run, against e = 0 in B.6 (`OPEN_QUESTIONS.md:86-87`). That is under the 72 s cap. Correct the "about 0 GPU-hours" wording in the plan's sizing.
- **N10. Run gate margin.** State it as 0.0707 against 0.072, a pass by 0.001 under the B8 shortcut. Do not state it as a clear pass.
- **N11. Tags.** `methodology-v1` was never pushed (M0 still open). Tag `methodology-v1` and `test-plan-v1` on the hashed commit, push both, and keep the hash in two places off the server (M8 gate).

---

## Open questions: recommended answers

From `m8/OPEN_QUESTIONS.md` on the proposal branch.

**The "Decided" table (`OPEN_QUESTIONS.md:8-14`):**

| Item | Recommendation | Reason |
| --- | --- | --- |
| Seeds, `1000·fold + 100·run + k` (line 10) | Keep. Add the seeds of L0's calls and of the election (B7d). | Pairs arms by shared seeds, as `methodology.md:408` requires. No collisions for R ≤ 9 and S ≤ 99. |
| Model families as post-hoc labels (line 11) | Keep. | Fixed before the run, never restricts L1. Matches `methodology.md:669`. |
| What the hash pins (line 12) | Keep, and extend: manifest file, pilot summary, env lock required, and the third lock for M11 (B5, B6). | As written, the code that opens the seal is pinned by nothing. |
| B_run scales with S (line 13) | Keep. It is moot at S = 3, where it gives the B.6 value of 41,020,000 tokens. | Follows from the B_run definition (`methodology.md:741`). |
| Run gate checked at the hashed R (line 14) | Keep. At R = 8 it passes by 0.001. State that margin. | `methodology.md:385`. |

**Still open:**

1. **Can R = 8 finish by 19 Dec?** (`OPEN_QUESTIONS.md:18-46`). **Close it as superseded.** The 10 Dec note sets the end at 25 Dec with R = 8 fixed (`methodology.md:760`). Decoupled scoring stays an M9 engineering requirement (N1), not a plan parameter. The plan states the 10 Dec arithmetic and the "R not lowered after the hash" rule.
2. **Pilot sized under the scoring shortcut** (`OPEN_QUESTIONS.md:48-56`). **Accept the numbers for sizing, and record the shortcut as D-3 in `methodology.md` before the hash.** Rescoring needs new L1 runs the schedule cannot carry. D-2's statement of the failed gate must carry the caveat, because the plan must not present those numbers as measured under the protocol rule (B8).
3. **Environment lock file** (`OPEN_QUESTIONS.md:58-65`). **Run the proposed `conda list --explicit --md5`, and also capture `pip freeze` from the same environment. Commit both.** `methodology.md:326` hashes a lock of the environment, and `--explicit` misses pip-installed packages. Make the lock step fail if the file is missing (B6d).
4. **Search runner not built** (`OPEN_QUESTIONS.md:67-78`). **Agree that the plan can be hashed before M9 is finished, but only with B7's rules written into the plan.** Disagree that this extends to M11 (B5). The launch lock pins what M9 does. The plan must say what M9 should do, so that the launch lock can be checked against it.
5. **Process** (`OPEN_QUESTIONS.md:80-87`).
   - **Tag `test-plan-v1` and `methodology-v1` on the lock commit, push both tags, email the hash, and copy it off the server.** This meets the M8 gate (`milestones.md:352`) and closes M0.
   - Merge only `m8/` and `experiment/` from the proposal. Its `pilot/runner.py` fix predates the 10 Dec archive fix on this branch, so check which version wins in the merge.
   - Correct the GPU sentence (N9).

**`> OPEN Q-M8-SCORING`** (`template:167`). This is the same as question 2: close it as D-3.

---

## For Tim to decide before the plan is filled

1. The wording of the waiver subsection (B1), and the new labels for the gate and the signal reading.
2. B.7 (1): require the two-level upper bound for "rules out δ", as D-4 (B3b). Fix the "smallest gain ruled out" estimand (B3a).
3. The level of the failure sensitivity (B4).
4. RQ2's expensive percentile: run it or cut it (B5).
5. Independent sampling's stopping rule and frameworks cut by the budget (B7a, B7b). The hang guard's scope (B7c).
6. The contingency if the search overruns 25 Dec, and confirmation of the container allocation past 19 Dec (N1).
