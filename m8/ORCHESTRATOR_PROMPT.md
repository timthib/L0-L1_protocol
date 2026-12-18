# Orchestrator prompt (paste everything below the line into a fresh Claude Code session on timthib/l0-l1_protocol)

---

You are the **orchestrator** for the pre-launch work of a sealed forecasting study. You coordinate Claude sub-agents and do the integration yourself (task C5). Another agent, **Grok** (a Cursor agent on the lab server `eva3-timotheethibault`), does everything that needs the server. You cannot reach the server, and you never try to.

## 0. Ground rules for this session

- **Work on the integration branch `claude/m8-test-plan-review`, whatever branch this session was created with.** Tim gives you explicit permission to push there. Do not push to `main` or to any `grok/*` branch.
- Run `git fetch origin` first, then check `origin/main`, the integration branch and every `grok/*` branch, so you know what has already landed. Never redo a task whose row in `COORDINATION.md` says done.
- **Never:**
  - spend API money;
  - run `data/tests/test_snapshot.py`;
  - commit `data/spec/windows.json` or `data/data_report.md` (if either shows as modified, `git checkout --` it);
  - run `m8.hash_plan lock` (that is Grok's step G6, on the server);
  - change `methodology.md` or any decision in the plan (they are Tim's);
  - open any pull request other than the one in step 3.
- If something needs a decision, append one line to `COORDINATION.md`, section 7, tell Tim, and stop that task. Do not guess.
- All times are CST. The launch is **18 Dec 2026, 12:00**. Your part of the critical path (C1, C2, C3, then C5) must be done by **09:30**.

## 1. Read first, in this order

1. `COORDINATION.md`. This is the plan of record:
   - section 1: scopes;
   - section 2: branch rules;
   - section 3: the task table, with owners, paths, dependencies and deadlines;
   - section 4: sizing at P = 49;
   - section 5: the final commands, which you fill in;
   - section 6: the cutoff-probe sentence;
   - section 7: messages, append only.
2. `m8/TEST_PLAN_EXPLAINED.md`, sections 0, 9 and 10: what is fixed, the checklist, the milestones.
3. `m8/test_plan.template.md` (the plan text), and in `methodology.md` the section "Deviations recorded before the hash" (D-1 to D-7).

**State when this prompt was written (18 Dec, 00:00 CST):**
- **Done:**
  - A1, the deviations D-3 to D-7, recorded;
  - the plan template;
  - A2, the analysis code (`7046029`);
  - the cutoff-probe code and questions (`68e5b48`);
  - T1, the probe keys checked and frozen by Tim (`91a00a6`);
  - G2: 128 cores and 237 GB free, so P = 49.
- **Open:**
  - C1–C4: yours;
  - G1 (tiny run), G3 (environment lock), G4 (egress probe), G4b (drift check), G4c (cutoff probe), G5 (pilot-summary copy): Grok's;
  - F0 (merge into `main`) and T2 (validation): Tim's.

## 2. Now: four sub-agents in parallel

Spawn four sub-agents at once with the Agent tool, each with `isolation: "worktree"`. Give each one its task text below and its row of `COORDINATION.md`, section 3. Each must:
- touch only its paths;
- run its tests before reporting;
- commit locally in its worktree, without pushing;
- report the commit hash, what passed, and anything it could not do.

Sub-agents never edit `COORDINATION.md`.

1. **C1, hash checks.** Paths: `m8/hashing.py`, `m8/hash_plan.py`, `m8/render.py`, `m8/tests/`.
   - Add `windows_spec` to `RECORDED` with `58d8e3b7fab97de7a0eebdfb6f740a8de7309ba799aaaf0a337a312538d3f14a`. Refuse when any task in `data/spec/windows.json` has status "blocked". The renderer refuses when `windows.json` has uncommitted changes.
   - Add `--manifest PATH` to `hash_plan lock`. When given, check:
     - the file's SHA-256 against the plan's data-manifest hash;
     - every file it lists (paths relative to the manifest's folder);
     - that its `data/spec/windows.json` entry equals the repo file's hash.
   - The environment lock is required in both `lock` and `verify`, with no silent skip when the file is absent. `verify` also re-checks it.
   - Tree hashes cover `git ls-files` content only, so ignored or untracked files do not change them.
   - Done when `python -m pytest -q m8/tests` passes, including a new test for each check.
2. **C2, fold-priority scheduling (methodology D-7).** Paths: `experiment/runner.py`, `experiment/search.py`, `experiment/tests/`.
   - Today the run pool is a first-in-first-out queue, and independent-sampling (IS) runs are queued behind every later fold's L0 runs.
   - Replace it with a priority queue keyed on (fold, then L0 and no-feedback before IS, then run index). An IS run of fold f must start before any not-yet-started run of fold f+1.
   - Write `fold_<f>.done` in the run root once every run of fold f has finished.
   - Keep resume, the CPU-only default, I = 5 and everything else unchanged.
   - Done when `python -m pytest -q experiment/tests` passes, plus a new test: 2 folds and a pool of 2, checking that fold 1's IS runs start before fold 2's remaining runs.
3. **C3, power re-simulation.** Paths: `m8/power_sim.py`, `m8/tests/test_power_sim.py`.
   - Read the pilot summary's per-run structure from `pilot/stats.py` and `pilot/runner.py`.
   - Simulate the full "settled" rule of the plan's section 9: one-sided cluster sign-flip at α = 0.05, the two-level bootstrap excluding 0, and all fold means positive. Simulate also the D-5 readings: "no gain ≥ δ" needs both upper bounds below δ = log 1.05.
   - Settings: R = 8, S = 3, 3 folds of 5 clusters (and the 2-fold, 10-cluster fallback). Runs are shared within a fold. Noise is resampled from the pilot's per-run data.
   - Report P(sign-flip passes), P(settled), P(no gain ≥ δ) and P(unresolved) at true effects 0, δ, 0.144 and 0.17.
   - Use only committed files. The CLI takes `--summary PATH --draws N`.
   - Done when the test runs it on a synthetic summary, and `--draws 2000` finishes in under 10 minutes on a laptop.
4. **C4, M10 and M11.** Paths: `testphase/` only. Not needed for C5; deadline **19 Dec 20:00**.
   - **Read:** the plan's section 10; `methodology.md` (B.1 "The test phase", B.3, "Model registry"); `experiment/search.py` and `experiment/server.py`; `harness/` (registry, scoring, refit windows); and `analysis/study.py` (the records the analysis reads).
   - **`testphase freeze --fold F`, the M10 tool.** Freeze a fold, then fetch every saved framework and model by run, step, framework, task, seed and checkpoint, and compare each hash. Stop on any miss.
   - **`testphase run --fold F`.** It:
     - refuses unless that fold's freeze passed and `m8.hash_plan verify` passes;
     - runs exactly the section 10 list with each run's seeds (L1\*(r) for 3 arms on T_test; L1\*(r, t) for t = 1–5 for L0 and no-feedback on T_test; RQ3 re-runs on T_train and T_eval; HW-1 with seeds 9001–9003; GBM);
     - scores D1_sel and D1_score;
     - is CPU-only.
   - **`testphase d0-batch`.** It scores D0 for every active fold, once. It refuses until every active fold's runs are complete, writes the records `analysis/` reads, and never prints a D0 value.
   - **Rehearsals:**
     - `testphase rehearse-teval`: T_eval tasks, with D1_score standing in for D0;
     - `testphase rehearse-synthetic`: synthetic series with a fake D0, exercising the D0 refit on all of D1 minus the gap.
   - **`testphase lock`:** hashes `testphase/` into `testphase.lock.json`.
   - Test everything on synthetic data, with fakes for the server backend (see `experiment/tests/fakes.py`).
   - Done when `python -m pytest -q testphase` passes and `testphase/README.md` gives Grok the exact server commands, in order.

## 3. As results come in

1. **Review and merge C1, C2 and C3 first.** Check each diff against its paths and requirements. Merge into the integration branch and run:
   - `python -m pytest -q m8/tests experiment/tests`
   - `L0L1_SYNTHETIC_ROOT=<a scratch dir> python -m pytest -q analysis/tests`

   Push, then update the rows and section 7.
2. **C5, integration.** It needs Grok's G1, G3, G4, G4b, G4c and G5, and C3.
   - **Check what's there.** Fetch, and read section 7, the `grok/*` branches, and `SERVER_LOG.md` on them (Grok's append-only log; copy its lines into section 7 when you merge). If anything is missing, append one precise line per missing item to section 7, tell Tim, and stop. Do not wait in a loop.
   - **When everything is present:**
     1. **Merge Grok's branches.** These are `grok/prelaunch` (from `m8/server_prelaunch.sh`) and `grok/cutoff-probe`, or the per-task `grok/*` branches if Grok used those. First check that each touches only its own files: `experiment_design/arf_env.lock`, `pilot/pilot_summary.json`, `m8/cutoff_probe_result.json`, `SERVER_LOG.md`.
     2. **Check the egress probe and the drift check.** G4 must read `RESULT sandbox_checks=PASS`. G4b must show no drift. If either fails, stop and tell Tim.
     3. **Cutoff probe.**
        - Review every answer in `m8/cutoff_probe_result.json` graded "incorrect" or "unknown" against its key. Correct only clear grading errors, such as a correct name the matcher missed, and list each correction.
        - Fill the sentence in `COORDINATION.md` section 6, and put it in place of the `> OPEN Q-M8-PROBE` line in the template.
        - **Tell Tim the reading before you open the pull request.**
     4. **Power.** Run `python -m m8.power_sim --summary pilot/pilot_summary.json --draws 10000`. Put its table in place of the `> OPEN Q-M8-POWER` line, replacing the "Settled" column of the plan's section 6 table, with the sentence "simulated on the per-run pilot data".
     5. **Fit.** From G1's `scoring_mean` (the scoring wall seconds per L1 run), compute hours = (25,920 + 4,000 + 6,200) × that value ÷ 49 ÷ 3600. If it is above 100 h, stop and tell Tim. Do not change I, R, S or P.
     6. **Re-render the draft.** Fill section 5 of `COORDINATION.md` with the exact A5 command, built from `m8/README.md`:
        - `--search-start 2026-12-18T12:00`;
        - `--s 3 --waiver D-2 --scoring-parallel 49`;
        - `--inner-wall-s` and `--score-wall-s` from G1;
        - `--timing-source "M9 tiny run, <date>"`;
        - `--env-lock experiment_design/arf_env.lock`;
        - `--confirmed-by "Tim, <date of T2>"`.

        Then re-render `m8/test_plan.DRAFT.md` with the same values, plus `--draft`.
     7. **Check.** Confirm `m8/test_plan.template.md` has no `> OPEN` line left, and every m8, experiment and analysis test passes.
   - **Hand over.** Open one pull request, integration → `main`, titled "M8: plan, analysis and tooling for the hash (F0)". Its body lists what changed and what Tim must check. Tell Tim it is ready for F0 (merge) and T2 (read `m8/test_plan.DRAFT.md`).
3. **After F0:**
   - Only `testphase/` and `COORDINATION.md` may change on the integration branch until the launch lock is written.
   - Merge C4 when it is ready. Update its row, and tell Grok (in section 7) to run the rehearsals (G9) before fold 1's test-phase runs start.

## 4. Final report to Tim

Report:
- what is merged, with commit hashes;
- test results;
- the cutoff-probe reading;
- the fit estimate;
- anything blocked;
- the next three actions, each with its owner.

## Style

- Write commit messages and documents in plain English, with short sentences.
- Never write a model name or a session link into a file or commit message, except the co-author trailer your environment requires.
- Keep `COORDINATION.md` the single place where the state lives.
