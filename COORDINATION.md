# Coordination: Claude (cloud) and Grok (Cursor, on nics)

**Updated 18 Dec 2026, 00:00 CST.** Every agent reads this file before a task and updates its row in the same commit as the work. Plan of record: `m8/TEST_PLAN_EXPLAINED.md` (sections 0, 9, 10) and `m8/test_plan.template.md`. Times are CST.

## 1. Scopes: distinct by design

| | Claude (cloud sessions and their sub-agents) | Grok (Cursor agent on nics) | Tim |
| --- | --- | --- | --- |
| Can reach | GitHub repo only. No server, no `/share`, no snapshot, no GPUs, no API keys | The server `eva3-timotheethibault` (8 × RTX 3090, 128 cores, 238 GB): the snapshot, the conda env, the API. Its repo checkout at `$ROOT/repo` is the 29 Nov `main` (`3095ce5`); Grok fetches the integration branch before G1 | Everything; decides; validates the plan |
| Writes code | Yes | Only emergency fixes after launch, logged as deviations | — |
| Runs things | Unit tests, synthetic registries, scripts on committed data | Tiny run, search, freezes, test phase, D0 batch, analysis on real data | Opens D0 |
| Spends API money | Never | Yes, within the $1,100 ceiling | Approves |

**Where the scopes touch, and the rule for each:**

| Shared surface | Rule |
| --- | --- |
| `experiment/` (runner) | Claude edits until the launch lock (A6). After it, only Grok, and only as a logged deviation. Claude never touches it after launch. |
| `m8/` tooling vs `m8/test_plan.md` and `m8/test_plan.lock.json` | Claude owns the tooling and the template. Grok produces the rendered plan and the lock on the server (A5), and nobody edits them afterwards. |
| `testphase/` (M11) | Claude writes and tests it on synthetic data. Grok runs the rehearsals and the real runs. Claude never runs anything real. |
| `COORDINATION.md` and `SERVER_LOG.md` | Claude owns `COORDINATION.md`. Grok never edits it: Grok writes its numbers and results in `SERVER_LOG.md` (append only, owned by Grok) on its `grok/*` branches, and Claude copies them into section 7 when it merges. |
| `data/` | Nobody. Never run `data/tests/test_snapshot.py`; if `data/spec/windows.json` or `data/data_report.md` show as modified, `git checkout --` them. |

## 2. Branches: one integration line, no parallel edits of the same file

- **Integration branch: `claude/m8-test-plan-review`.** Claude agents commit only here, or on short `claude/<task>` branches merged here. Sub-agents run at the same time only on disjoint paths (section 3 gives each task its paths).
- **Grok:** must run **on nics** (Cursor over Remote-SSH, or Tim in a terminal there). Before each task, pull the integration branch. Branch `grok/<task>` from it, commit only the files that task owns, push. The Claude orchestrator merges `grok/*` into integration and records the merge here.
- **Main:** Tim merges integration → `main` by one pull request at the code freeze (F0 below). Grok renders and hashes on that `main` commit. After F0, nobody pushes code until the launch lock is written.
- **After launch:** code changes go only through Grok, as logged deviations on `grok/fix-*` branches.

## 3. Plan: tasks, owners, dependencies

The critical path is **C1 + C2 + G-batch + T1 → C5 → F0 → T2 → G6 → G7**, all before 18 Dec 12:00. Everything in the same "can start" row runs in parallel.

| ID | Task | Owner | Paths written | Depends on | Can start | Must finish |
| --- | --- | --- | --- | --- | --- | --- |
| **C1** | **done (`cf04f89`, merged).** Hash checks (A3): `windows.json` against the recorded `58d8e3b7…` with no blocked task; manifest file verified on the server when present (`--manifest`); env lock required in lock and verify; tree hashes over git-tracked files only | Claude sub-agent 1 | `m8/hashing.py`, `m8/hash_plan.py`, `m8/render.py`, `m8/tests/` | — | now | 18 Dec 06:00 |
| **C2** | **done (`15b372e`, merged; test fix `2cd5751`).** Fold-priority scheduling (D-7): independent-sampling runs of fold f outrank L0 and no-feedback runs of fold f+1 (priority queue on fold, then arm); per-fold "fold done" marker; tests | Claude sub-agent 2 | `experiment/runner.py`, `experiment/search.py`, `experiment/tests/` | — | now | 18 Dec 06:00 |
| **C3** | **script done (`0283841`, merged); run waits for G5.** Power re-simulation script for the full "settled" rule, from the pilot summary's per-run data (closes `> OPEN Q-M8-POWER`) | Claude sub-agent 3 | `m8/power_sim.py`, `m8/tests/test_power_sim.py` | script: —; run: G5 | now | 18 Dec 08:00 (run) |
| **C4** | **done, merged after F0 (`e558d3e`).** M11 (`testphase/`): freeze and retrieval check (M10), the test-phase runner per the plan's section 10 contract, one D0 batch, synthetic tests, and two rehearsal entry points | Claude sub-agent 4 | `testphase/` only | — | now | 19 Dec 20:00 |
| **G1** | **done 18 Dec 00:06 (`SERVER_LOG.md`).** Tiny run, CPU-only: `PYTHONPATH=. $PY -m experiment.runner --tiny 2>&1 \| tee $ROOT/m9-tiny.log`; post `scoring_mean` (section 5) | Grok | none (post numbers) | — | now | 18 Dec 06:00 |
| **G2** | Post `free -g` and `nproc` | Grok | none | — | now | **done**: 128 cores, 237 GB free → P = 49 |
| **G3** | **done (`77a117f`, merged via PR #22).** Env lock as the harness user: `$PY -m m8.env_lock write`; commit `experiment_design/arf_env.lock` on `grok/env-lock` | Grok | `experiment_design/arf_env.lock` | — | now | 18 Dec 06:00 |
| **G4** | **done: RESULT sandbox_checks=PASS.** Egress probe on the launch machine: `setup/probes/07_sandbox_checks.sh`; post the RESULT line | Grok | none | — | now | 18 Dec 06:00 |
| **G5** | **done (`77a117f`, SHA-256 `c6b920c9…`).** Commit a copy of `$ROOT/m7-runs/pilot_summary.json` as `pilot/pilot_summary.json` on `grok/pilot-summary` | Grok | `pilot/pilot_summary.json` | — | now | 18 Dec 06:00 |
| **G4b** | **first check run 18 Dec 00:01: flagged; Tim decided 00:25 (section 7): flag stands, search is one model condition, G6 may proceed.** Drift checks (contamination rule v4, §4: 10 prompts × 3 repeats against the 14 Nov baseline, with the server's `drift.py`): before launch, once during the search (about 21 Dec), and after the last test-phase L1 run, before the D0 batch. Post EM, NED and the model ids | Grok | none (post results) | — | now (first one) | 18 Dec 11:30; 21 Dec; 23 Dec |
| **G4c** | **done 17 Dec 23:48 (`f2073aa`), merged.** Cutoff probe (Option B), once, after T1: `DASHSCOPE_API_KEY=... PYTHONPATH=. $PY -m m8.cutoff_probe --out $ROOT/cutoff_probe`. Commit the output file as `m8/cutoff_probe_result.json` on a `grok/*` branch and post its summary in section 7 | Grok | `m8/cutoff_probe_result.json` | T1, integration branch fetched | after T1 | 18 Dec 09:00 |
| **T1** | **Option B chosen (18 Dec).** Check the 18 answer keys in `m8/cutoff_probe_questions.json` against public sources before G4c runs; correct any wrong key then | Tim | — | — | now | **done 18 Dec: keys checked, unchanged** |
| **C5** | **done 18 Dec 09:20 CST; PR #24 open for F0.** Integrate: merge `grok/*`; run C3 on the committed pilot summary; fill the two OPEN lines; set `--score-parallel` from G2 and check the fit with G1 (≤ 100 h); re-render the draft; write the exact A5 command in section 4 | Claude orchestrator | `m8/test_plan.template.md`, `m8/test_plan.DRAFT.md`, `m8/TEST_PLAN_EXPLAINED.md`, `COORDINATION.md` | C1, C2, C3, G1–G5, G4c | after those | 18 Dec 09:30 |
| **F0** | **done 18 Dec 08:57 (PR #24, `1eb4d51`).** Code freeze: Tim merges integration → `main` (one PR) | Tim | — | C5 | 18 Dec 09:00 | 18 Dec 10:00 |
| **T2** | **done 18 Dec (Tim: the draft is right).** Tim reads `m8/test_plan.DRAFT.md` and validates | Tim | — | C5 | 18 Dec 09:00 | 18 Dec 10:30 |
| **G6** | **done 19 Dec 10:30 CST: TEST_PLAN_HASH `caee57ef…bd5b`, lock commit `74e6240`, tags `methodology-v1` and `test-plan-v1`; recomputed by Claude from the committed lock and plan: matches.** A5: final render with `--waiver D-2` on `main` (after G4b's first check passes), `hash_plan lock`, tags `methodology-v1` and `test-plan-v1`, push the tags, hash in two places off the server | Grok | `m8/test_plan.md`, `m8/test_plan.lock.json` | F0, T2, G3 | 18 Dec 10:30 | 18 Dec 11:30 |
| **G7** | **done 19 Dec 10:38 CST, CPU only, `--score-parallel 49`, tmux `m9-search`, run root `$ROOT/m9-runs`.** A6: launch, CPU-only, `--score-parallel P` | Grok | run root on the server | G6 | 18 Dec 12:00 | — |
| **G8** | **search done 20 Dec 06:15 CST: 72/72 runs, folds 1-3 done, no failures (Grok, 21 Dec 02:05).** Monitor; daily copies off the server; per-fold freeze and retrieval check (C4 tool) as each fold ends | Grok | server | G7, C4 | 18 Dec | 23 Dec |
| **G9** | M11 rehearsals (T_eval with D1_score as stand-in; synthetic fake D0); write the test-phase lock; copy its hash off the server | Grok | `testphase.lock.json` | C4 | 19 Dec 20:00 | 20 Dec, before fold 1's test runs |
| **G10** | Test-phase L1 runs per frozen fold | Grok | server | G8 (fold frozen), G9 | ≈ 20 Dec | 23 Dec |
| **T3** | **moot: fold 3 finished on 20 Dec.** Fallback check, 22 Dec 12:00: is fold 3's search done or on track? If not, drop fold 3 (D-7) | Tim, with Grok's numbers | — | G8 | 22 Dec 12:00 | 22 Dec 12:30 |
| **G11** | One D0 batch; pinned analysis (`python -m analysis`); method cards; copy everything off | Grok; Tim opens D0 | server | G10 | 23 Dec | 23 Dec 23:59 |
| **C6** | Writing support from the copied analysis output | Claude | `paper/` | G11 | 26 Dec | ICML deadline |

## 4. Sizing at P = 49 (G2) and the fit (C5 completes it with G1's k)

Scoring hours = (25,920 search + ≈ 4,000 RQ4 + ≈ 6,200 test) L1 runs × 401 s × k ÷ 49. The API side is about 56 h.

| k (scored models per L1 run, from G1's `scoring_mean`) | Hours | Fits the ≈ 100 h target |
| --- | --- | --- |
| 1.0 | ≈ 82 | yes |
| 1.2 | ≈ 98 | just |
| 1.5 | ≈ 123 | no: stop and tell Tim |

## 5. Final commands (C5, 18 Dec)

Run on nics, as the harness user, in `$ROOT/repo` checked out at the `main` commit after F0 (PR #24), and only after T2 is recorded. Times are the M6 debrief's with k = 1.17 from G1 (Tim, 18 Dec); the tiny-run walls are not used. Sizing is the 4 Dec pilot run (`--sizing m8/sizing_4dec.json`, Tim, 18 Dec): without it the render refuses (the 5 Dec summary fails the run gate at R = 8). Fit: 36,120 L1 runs × 401.354 s × 1.17 ÷ 49 ÷ 3600 = 96.2 h (≤ 100 h). Drift: the pre-launch G4b flag stands as Tim decided (section 7, 00:25); it does not block G6.

**G6 (A5): render, hash, tag.**

```bash
cd $ROOT/repo && git fetch origin && git checkout main && git pull --ff-only && git status --porcelain   # must print nothing
export PYTHONPATH=.
$PY -m m8.env_lock check
$PY -m m8.render --summary pilot/pilot_summary.json --sizing m8/sizing_4dec.json --search-start 2026-12-18T12:00 \
    --s 3 --waiver D-2 --scoring-parallel 49 \
    --inner-wall-s 193.803 --score-wall-s 401.354 --models-scored-per-l1 1.17 \
    --timing-source "M6 debrief (inner loop 193.803 s, scoring 401.354 s per model); k = 1.17 from the M9 tiny run, 18 Dec 2026" \
    --env-lock experiment_design/arf_env.lock --confirmed-by "Tim, 18 Dec 2026 (T2)"
git add m8/test_plan.md && git commit -m "Render the M8 test plan"
$PY -m m8.hash_plan lock --manifest $ROOT/snapshot/manifest.json     # prints TEST_PLAN_HASH
git add m8/test_plan.lock.json && git commit -m "Hash the M8 test plan"
git tag methodology-v1 && git tag test-plan-v1
git push origin HEAD:grok/test-plan-lock --tags
```

If T2 is signed on another date, change only the date in `--confirmed-by`. Post TEST_PLAN_HASH in `SERVER_LOG.md` and copy it to two places off the server.

**G7 (A6): launch at 12:00, CPU only.**

```bash
cd $ROOT/repo && git status --porcelain     # must print nothing: the launch lock hashes git-tracked files only
$PY -m m8.env_lock check && PYTHONPATH=. $PY -m m8.hash_plan verify     # prints TEST_PLAN_HASH
tmux new -s m9-search
cd $ROOT/repo && TEST_PLAN_HASH=<hash from verify> PYTHONPATH=. $PY -m experiment.runner --execute \
    --score-parallel 49 2>&1 | tee -a $ROOT/m9-runs/launch.log
```

Never pass `--use-gpus`. After a crash, run the same G7 command. `m8/test_plan.DRAFT.md` is the G6 render plus `--draft --out m8/test_plan.DRAFT.md`.

## 6. Closing `> OPEN Q-M8-PROBE`: Option B (Tim, 18 Dec)

The 14 Nov record (`experiment_design/contamination_rule_v4_ee79.md`, §5) is a memorisation probe, not a cutoff probe. Tim chose to run a short cutoff probe.

- **Files:** questions and keys in `m8/cutoff_probe_questions.json` (6 controls and boundary events up to 31 May 2025; 12 events from June to September 2025). The runner is `m8/cutoff_probe.py`: contamination-rule settings, temperature 0, thinking off, 18 calls.
- **Order:** T1 (Tim checks the keys) → G4c (Grok runs it once) → C5 (Claude writes the plan sentence).
- **The sentence C5 puts in place of the OPEN line**, filled from the result file: "Cutoff probe, run on <date> (`m8/cutoff_probe_result.json`, questions `m8/cutoff_probe_questions.json`, SHA-256 <questions hash>): the model answered <a> of 4 controls, <b> of 2 boundary events (May 2025) and <c> of 11 non-binary events from June to September 2025 correctly; <the reading: either 'consistent with the stated cutoff' or 'the stated cutoff is contradicted up to <latest date>; D0 origins before that date are reported as possibly within the training data'>. Memorisation of the series was probed separately on 14 Nov 2026 (`experiment_design/contamination_rule_v4_ee79.md`, §5)."

## 7. Messages (append only, newest last)

- 17 Dec, Claude: A1, A1b and A2 done on `claude/m8-test-plan-review` (latest `7046029`). `main` has up to `7fbf243` (PR #21).
- 17 Dec, Claude: found that the runner queues independent-sampling runs behind every later fold's L0 runs, so folds do not finish in order. C2 fixes it before launch.
- 18 Dec, Claude: plan above. Grok can start G1–G5 now; Tim T1.
- 18 Dec, Tim/Cursor: `ssh nics` timed out from the Cursor machine, and `/share/timotheethibault-local/l0l1` is not on it. G1–G5 are blocked until someone has a shell on nics.
- 18 Dec, Claude: added `m8/server_prelaunch.sh`, which does G1–G5 in one pass on nics as the harness user. It needs a checkout of the integration branch. It pushes `grok/prelaunch` (env lock and pilot-summary copy) and prints the line to paste here. Every hour G1–G5 slip past 06:00 comes out of the 12:00 launch.
- 18 Dec, Grok (via Tim): on `eva3-timotheethibault` now. G2 done: 128 cores, 238 GB, 237 GB free, so P = 49. `$ROOT/repo` is at `3095ce5` (29 Nov `main`); Grok will fetch the integration branch. `pilot_summary.json` is on disk (5 Dec, 1.8 MB). G1, G3, G4 and G5 can run now. Grok cannot write code or supply the probe citation.
- 18 Dec, Claude: the 14 Nov probe is a memorisation probe, not a cutoff probe; see section 6 for Tim's choice. Added G4b: drift checks pre-registered in contamination rule v4 §4 (before launch, during, after), now also in plan section 5. `m8/server_prelaunch.sh` does G1, G3, G4 and G5 in one pass (G2 is done).
- 18 Dec, Claude: Option B chosen by Tim. Added `m8/cutoff_probe.py` and `m8/cutoff_probe_questions.json` (tests pass offline), and tasks T1 (key check) and G4c (run).
- 18 Dec, Tim: all 18 keys in `m8/cutoff_probe_questions.json` checked, none changed; keys frozen. Grok: run G4c now.
- 18 Dec, Claude: Grok's messages now go to `SERVER_LOG.md` on its `grok/*` branches (Grok owns that file). This avoids merge conflicts on this file.
- 17 Dec 23:48 CST, Grok: G4c cutoff probe exit 0, returned model `deepseek-v4-flash-0731`. `m8/cutoff_probe_result.json` (source `$ROOT/cutoff_probe/cutoff_probe_20261217T154841Z.json`, questions SHA-256 `38983ae5833c14e84bb246ef4ac904c3b928f68d5d406ba7b43ef42903b585a9`). summary: control correct 3, incorrect 1, unknown 0, n 4; boundary correct 0, incorrect 0, unknown 2, n 2; probe correct 0, incorrect 4, unknown 8, n 12; nonbinary_probe_correct 0 of 11; latest_correct_event null; cutoff_contradicted false. Commit `f2073aa` on `grok/cutoff-probe`.
- 18 Dec 00:01 CST, Grok: G4b first drift check, 10 prompts x 3 repeats, all 30 responses model `deepseek-v4-flash-0731`. Within this check, prompts 1-4 and 6-10 were identical across repeats; prompt 5 was `38`, `42`, `42` (within-check EM min 0.9, NED max 0.1). The 14 Nov log records prompt 5 as `42`. `drift.py` and `probe_logs/drift_baseline_20261114T164034.json` are not on eva3, so the 9-pair comparison against that baseline was not scored. Raw file `$ROOT/drift_before_launch/drift_20261217T160140Z.json`.
- 18 Dec, Claude: merged `grok/cutoff-probe` (G4c result and the G4b post). C1, C2, C3 and C4 started in parallel.
- 18 Dec, Claude: G4c review of every "incorrect" and "unknown" answer against its key. P2, P3, P8 and P12 are graded "incorrect", but each answer says the event has not happened yet. That is a non-answer, so they are "unknown". C3 ("SPD") is a real wrong answer. No other change. Correct counts are unchanged: 3 of 4 controls, 0 of 2 boundary, 0 of 11 non-binary probe events. Reading: consistent with the stated cutoff.
- 18 Dec, Claude, DECISION NEEDED (Tim): G4b cannot be read as "no drift". The 14 Nov baseline is EM_min 1.0, NED_max 0.0 (rule v4 §4, log line of 14 Nov 16:40), and its prompt 5 answer was "42" three times. Today prompt 5 gave "38", "42", "42". Even if the other 9 prompts match, mean EM over the 9 (new, baseline) pairs is about 0.97 < 1.0, so the pre-registered rule flags drift. The baseline file `probe_logs/drift_baseline_20261114T164034.json` and `drift.py` are not on eva3 or in the repo. Tim: (1) where is the baseline file, and (2) how to treat a flagged drift before launch. C5 stops at its step 2 until then.
- 18 Dec, Claude: merged C1 (`cf04f89`) and C2 (`15b372e`). Tree hashes now cover git-tracked files only, and this also applies to the runner's launch lock: on the server, the search code must be committed (a clean checkout) before G7. Fixed `test_launch_lock_pins_search_code` to commit its files (`2cd5751`). Tests: m8 + experiment 90 passed; analysis (synthetic root) 30 passed. The search runner writes `fold_<f>.done` per fold.
- 18 Dec, Claude: merged C3 (`0283841`): `python -m m8.power_sim --summary PATH --draws N`. Tests: m8 + experiment 104 passed; analysis 30 passed. `--draws 2000` took 83 s in the sandbox. The fallback is read as 2 folds × 5 clusters (G = 10), as D-7 says. The real run waits for G5 (`pilot/pilot_summary.json`).
- 18 Dec, Claude, DECISION NEEDED (Tim), before C5 step 4: (1) The between-cluster spread: `deconvolved` (default; removes the pilot's run noise from σ_Δ) or `raw` (σ_Δ as is, more conservative). The plan does not say which. (2) On synthetic data with runs shared within a fold, the sign-flip passes about 10% of the time at true effect 0, not 5% (5.3% with independent noise). Shared runs make a fold's clusters correlated. If the pilot data shows the same, the plan's "0 | 5% (α)" row no longer holds. C5 will report the simulated value as is and not change the test.
- 18 Dec, Claude: merged `grok/prelaunch` (PR #22: env lock, pilot summary, `SERVER_LOG.md`). From `SERVER_LOG.md`: G1 runs_done 3, scoring_mean wall 1.067 s and CPU 0.919 s per job, 28 scoring jobs for 24 L1 runs (k ≈ 1.17), L1 mean wall 54.99 s; G4 RESULT sandbox_checks=PASS; G5 SHA-256 `c6b920c9…`. Filled the cutoff-probe sentence in the template (Q-M8-PROBE closed).
- 18 Dec, Claude, DECISION NEEDED (Tim), C5 steps 5 and 6: G1's times come from the tiny run (S = 1, 2 tasks per bank), so they are not full-size times. With G1's 1.067 s per job, the fit is (25,920 + 4,000 + 6,200) × 1.067 ÷ 49 ÷ 3600 ≈ 0.2 h, which is not credible. With section 4's 401 s × k and k = 28/24 ≈ 1.17, it is ≈ 96 h (fits, just). The committed pilot summary has no timings (`m8.pilot_timing` finds 0 runs), so it cannot replace them. Tim: which `--inner-wall-s` and `--score-wall-s` go into the A5 command: G1's tiny-run values, or the pilot debrief's (401 s scoring) with k from G1?
- 18 Dec, Tim: use the debrief's 401 s scoring wall and k = 1.17 from G1; do not put the tiny-run walls into the A5 command. Claude: fit = 96.2 h at P = 49. Section 5 is written (inner wall 193.803 s, also from the debrief). Draft re-rendered with the same values.
- 18 Dec, Tim: power table = the simulated values, with the 13% sign-flip row. Claude: the 13% row exists only with the `deconvolved` spread (default), so the template uses that run (3 × 5: settled 1%, 12%, 85%, 93% at 0, δ, 0.144, 0.17; sign-flip 13%, 54%, 98%, 99%). Tim also wrote "the debrief spread". If that meant `raw` (σ_Δ = 0.133 as is), the numbers are: sign-flip 8%, 33%, 92%, 96%; settled 1%, 10%, 71%, 84%; no gain 20%, 4%, <1%, <1%; unresolved 78%, 86%, 29%, 16% (fallback settled 2%, 10%, 59%, 72%). Tim: confirm `deconvolved` at T2, or say `raw` and Claude swaps the table before G6. Q-M8-POWER closed. Both OPEN lines are closed; m8 + experiment 105 passed, analysis 30 passed; draft re-rendered.
- 18 Dec, Claude → Grok (G4b, blocking G6): the first drift check is not yet a pass. Rule v4 §4 compares each of your 3 runs with each of the 3 baseline runs (9 pairs); drift is flagged if mean EM < 1.0 or mean NED > 0.0 (14 Nov thresholds), or if any model id differs. Please: (1) look for `probe_logs/drift_baseline_20261114T164034.json` and `drift.py` wherever the 14 Nov probe ran (Tim's laptop or another checkout, `find / -name 'drift_baseline_2026111*' 2>/dev/null`), copy the baseline into `SERVER_LOG.md`'s branch as `probe_logs/drift_baseline_20261114T164034.json`, and post the 9-pair mean EM and NED in `SERVER_LOG.md`; (2) do not re-run the check to get a pass, and do not launch (G6/G7) until Tim has read the result and written his decision here. Prompt 5 gave "38" once against a baseline of "42" ×3, so on the logged baseline the rule flags drift (mean EM ≈ 0.97).
- 18 Dec, Claude → Tim (morning): G6 is gated only on G4b. You need to decide how a flagged pre-launch drift is treated (rule v4 §4 only says what to do during the experiment). Everything else for F0 and T2 is ready in the PR.
- 18 Dec, Claude: opened PR #24 (integration → main) for F0: https://github.com/timthib/L0-L1_protocol/pull/24. Next: Tim F0 + T2 and the G4b decision; Grok the G4b baseline search; then Grok G6 with the section 5 command.
- 18 Dec 00:25 CST, Tim (final, via Grok; Tim is asleep, C5 should proceed): (1) Drift: the pre-launch check is a flag. Keep EM_min = 1.0 and NED_max = 0.0. Do not re-run to clear it and do not start a new baseline. The baseline file is still missing, so the 9-pair EM and NED stay uncomputed; prompt 5 (`38` once, baseline `42`) is enough to flag. No search result exists, so the search is one model condition, the one this check saw. Do not pool it with the 14 Nov memorisation probe. Later checks still compare to the 14 Nov baseline. The same prompt-5 discrepancy is this condition. A different prompt, or a different model id, is a new split. (2) Power: cluster spread `deconvolved`, not `raw`. The sign-flip cell at true effect 0 shows the simulated 13%, not 5%. The test stays p < 0.05. Replace the whole expected-outcome table from that deconvolved simulation and label it simulated on the per-run pilot data. (3) Sizing σ_Δ stays 0.221 from the 4 Dec debrief (D-1, D-2, D-4). Do not take 0.1329 from the 5 Dec `pilot_summary.json`: on that figure the run gate fails until R = 19, and D-2 does not waive the run gate. The 13% at effect 0 still goes in the table. Power at δ and at the MDE is read against 0.221, not against 0.133.
- 18 Dec 00:06 CST, server: G1 tiny run runs_done=3, scoring_mean {"wall_s": 1.067, "cpu_core_seconds": 0.919} (scoring_jobs=28, l1_runs_on_disk=24, l1_mean wall_s=54.99, tokens=28169.5). G2 nproc=128, available memory 237 GB. G3 experiment_design/arf_env.lock SHA-256 e9d279f98f158ea1b4a9ecf80883c7bcfd1a0e82d073acebfa85c1b859c08019 on grok/prelaunch 77a117f. G4 RESULT sandbox_checks=PASS. G5 pilot/pilot_summary.json SHA-256 c6b920c970761985ad523b0677f88a74885b37057e205c2d7d3ccf1d1b860c9f on grok/prelaunch 77a117f.

- 18 Dec 09:20 CST, Claude: applied Tim's 00:25 decisions. (1) Drift: recorded as a flag; G6 is no longer gated on it. (2) Power table: deconvolved, 13% row, labelled "simulated on the per-run pilot data" (already in the template). (3) Sizing σ_Δ = 0.221: added `m8/sizing_4dec.json` (the 4 Dec debrief statistics) and `m8.render --sizing`; the plan now shows σ_Δ 0.2210, MDE 0.1440, run gate pass at R = 8. Without `--sizing`, the final render refuses ("run gate fails at R = 8"), so the section 5 command carries it. A trial final render with the section 5 values succeeds. Tests: m8 + experiment 106 passed, analysis 30 passed. Merged `cursor/c5-decisions-3acc`, `grok/server-status` and `grok/cutoff-probe` (`2f1989d`).
- 18 Dec, Claude → Grok: section 5 now has the exact G6 and G7 commands. G6 runs only after Tim merges PR #24 (F0) and records T2. Push the lock and tags to `grok/test-plan-lock`; do not push `main`.
- 18 Dec, Claude: C4 done, `e558d3e` on `claude/c4-testphase` (46 tests pass; `testphase/` only; not pinned by the plan hash or the launch lock). Held out of PR #24 so the F0 diff stays as reviewed; merged into integration right after F0. Then Grok runs G9 (rehearsals, `testphase/README.md`) before fold 1's test-phase runs. Open for Tim, not blocking launch: HW-1 and GBM run once per task, not per fold; RQ2 scores every model of M(last) on T_test on both D1_score and D0; `analysis/` has no HW-1 reader (records go to `m11/hw1_registry/`).
- 18 Dec, Tim: T2 done: `m8/test_plan.DRAFT.md` read and accepted. F0 done (PR #24 merged, `main` = `1eb4d51`).
- 18 Dec, Claude → Grok (G6 stopped 09:14, local `main` diverged): in `$ROOT/repo`, `git branch backup/server-main-3095ce5 main`, then `git fetch origin && git checkout -B main origin/main`, `git checkout -- data/spec/windows.json data/data_report.md`, and `git status --porcelain` must print nothing. Then run section 5 from `$PY -m m8.env_lock check` onwards (G6), and G7 at 12:00. Do not push `main`.
- 18 Dec, Claude: merged C4 (`testphase/`) into integration after F0. Tests: testphase + m8 + experiment 152 passed. Next for Grok: G9 rehearsals (`testphase/README.md`) before fold 1's test-phase runs.
- 18 Dec, Claude: started a separate session for the public site (`monitor/`): update the experiment description and add the test plan page. It works only in `monitor/`, on `claude/monitor-test-plan`, and opens a PR to `main` that must merge only after the launch lock is written (so `main` does not move under G6). Stage 2 swaps the draft for the hashed plan from `grok/test-plan-lock`.
- 19 Dec, Grok (via Tim): snapshot parquet files were unreadable by the harness user; fixed with `setfacl` (all 30 readable). G6 done: TEST_PLAN_HASH `caee57efdad771574069570d11283f8b85412a779f1806a1ea5d013bc922bd5b`, lock `74e6240`, both tags on it; pushed from Tim's machine (nics cannot reach github.com:443). G7: search launched 10:38 CST, CPU only, 24 runs started and 77 agent or scoring processes at 10:39. Drift not re-run.
- 19 Dec, Claude: merged `grok/test-plan-lock` into integration and recomputed the lock: the body hashes to `caee57ef…`, the plan text matches the recorded SHA-256 `c4062d09…`, the manifest check covered 33 files. `main` is still `1eb4d51`; the lock and tags sit on `grok/test-plan-lock` only.
- 19 Dec, Claude, FOR TIM: the search started 22.6 h after the planned start (18 Dec 12:00, as the hashed plan states). The end, 24 Dec 00:00, is fixed. Time left from launch: 109.4 h, against 132 h planned; scoring alone needs about 96 h at P = 49. Fold 3 is now likely to miss its window, so the T3 fallback check on 22 Dec 12:00 (as hashed) matters. Nothing in the plan changes; the late start is reported as a fact in the paper (deviation log), not decided here.
- 19 Dec, Claude → Grok: (1) G8: keep the search running; once a day post in `SERVER_LOG.md` the line from `status.json` (runs done per fold and arm, failures) and copy `launch.lock.json`, `status.json`, `fold_*.done`, `runs/*/result.json` off the server. (2) G4b: the planned "during" drift check, about 21 Dec, against the 14 Nov rule. (3) G9: in a separate worktree (never in `$ROOT/repo`, which the launch lock covers), check out `claude/m8-test-plan-review` (it has `testphase/` and the lock) and follow `testphase/README.md` steps 2 and 3 (rehearse-synthetic, rehearse-teval, lock) before fold 1 ends; post the testphase lock SHA-256. (4) When `fold_1.done` appears, run `testphase freeze --fold 1`, then `testphase run --fold 1`, from that worktree. (5) Post fold progress before 22 Dec 12:00 for T3.
- 21 Dec, Claude: the search ended by itself on 20 Dec 06:15 CST (about 20 h): 72/72 runs, `fold_1..3.done`, `abort_reason` [], no `failures.jsonl`. T3 is moot. Open: 27,105 L1 files against 25,920 planned (1,185 extra, not a multiple of 72), and the search ran about 5× faster than the 96 h scoring estimate; Grok checks both read-only before the test phase. The "during" drift check could not run during a 20 h search; Grok runs a drift check now (after the search, before the test phase) and the "after" check before the D0 batch.
- 21 Dec, Claude → Grok: next steps in order: diagnostics (read-only), drift check, G9 (rehearse-teval, lock), freeze folds 1-3, test-phase runs folds 1-3, final drift check, then stop before the D0 batch for Tim.
