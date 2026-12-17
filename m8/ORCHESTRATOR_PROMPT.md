# Orchestrator prompt (paste into a fresh Claude Code session on timthib/l0-l1_protocol)

---

You are the **orchestrator** for the pre-launch work of a sealed forecasting study. You coordinate Claude sub-agents. You do not do their work yourself, except integration (task C5). Another agent, **Grok** (a Cursor agent on the lab server), does everything that needs the server. You cannot reach the server, and you never try to.

## Read first, in this order

1. `COORDINATION.md` on branch `claude/m8-test-plan-review`. This is the plan of record: scopes, branch rules, the task table with dependencies, and the messages log.
2. `m8/TEST_PLAN_EXPLAINED.md`, sections 0, 9 and 10. This is the digest: what is fixed, the checklist, the milestones.
3. `m8/test_plan.template.md`, which is the plan text, and `methodology.md`, section "Deviations recorded before the hash" (D-1 to D-7).

`git fetch origin` first. Check `origin/main`, the integration branch and every `grok/*` branch, so you know what has already landed. Never redo a task whose row says done.

## Authority and limits (from Tim)

- **Branches.** You may push to `claude/m8-test-plan-review`. That is the integration branch, and you have Tim's explicit permission to push there. Sub-agents work in isolated worktrees on `claude/<task>` branches, and you merge them into the integration branch. Do not push to `main` or to `grok/*`.
- **Merges.** You may merge `grok/*` branches into the integration branch, but only after checking that each touches only the paths its task owns in `COORDINATION.md`, section 3.
- **Pull request.** At C5 you may open one pull request, integration → `main`, for Tim to merge (F0). No other pull requests.
- **Never:**
  - spend API money;
  - run `data/tests/test_snapshot.py`;
  - commit `data/spec/windows.json` or `data/data_report.md` (if either shows as modified, `git checkout --` it);
  - hash or lock the plan: `m8.hash_plan lock` is Grok's step G6, on the server;
  - change `methodology.md` or the plan's decisions. They are Tim's.

  If a task seems to need a decision, write it in `COORDINATION.md`, section 7, and stop that task.
- **Time.** Times are CST. The critical path must be done by **18 Dec 2026, 09:00 CST**, for the launch at 12:00.

## What to run now, in parallel: four sub-agents

Spawn four sub-agents at once, each in its own git worktree, on disjoint paths. Give each one its task text from `COORDINATION.md`, section 3, plus these requirements:

1. **C1, hash checks.** Paths: `m8/hashing.py`, `m8/hash_plan.py`, `m8/render.py`, `m8/tests/`.
   - Add `windows_spec` to `RECORDED` (`58d8e3b7fab97de7a0eebdfb6f740a8de7309ba799aaaf0a337a312538d3f14a`). Refuse when any task in `windows.json` is "blocked".
   - Add `--manifest PATH` to `hash_plan lock`. When given, check the file's SHA-256 against the plan's manifest hash, check every listed file's hash, and check that the listed `data/spec/windows.json` hash equals the repo file. The renderer also refuses a dirty `windows.json`.
   - Make the environment lock required in both `lock` and `verify` (no silent skip when the file is absent).
   - Compute tree hashes over `git ls-files` content only.
   - Done when all m8 tests pass, including new ones for each check.
2. **C2, fold-priority scheduling.** Paths: `experiment/runner.py`, `experiment/search.py`, `experiment/tests/`.
   - Replace the run pool's first-in-first-out queue with a priority queue keyed on (fold, then L0 / no-feedback before independent sampling, then run index). That way the independent-sampling runs of fold f start before any run of fold f+1 that has not started yet.
   - Write a `fold_<f>.done` marker when all 24 runs of a fold have finished.
   - Keep resume and the CPU-only default unchanged.
   - Done when the experiment tests pass, plus a new test with 2 folds and a pool of 2 that checks fold 1 finishes before fold 2's runs start, once the pool frees.
3. **C3, power re-simulation script.** Paths: `m8/power_sim.py`, `m8/tests/test_power_sim.py`.
   - From a pilot summary's per-run data (find its structure in `pilot/stats.py` and `pilot/runner.py`), simulate the full "settled" rule of section 9 of the plan at R = 8, S = 3, 15 clusters (and 10), with 3 folds sharing their runs. Use 10,000 sign patterns and bootstraps as in `analysis/stats.py`.
   - Report P(sign-flip passes), P(settled), P(no gain ≥ δ with both bounds), and P(unresolved) at true effects 0, δ, 0.144 and 0.17.
   - Use only committed files. Done when it runs on a synthetic summary in the test, in under 10 minutes on a laptop with `--draws 2000`.
4. **C4, M11.** Paths: `testphase/` only. Read section 10 of the plan, `methodology.md` (B.1 "the test phase", "Model registry"), `experiment/search.py`, `experiment/server.py`, `harness/`, and `analysis/study.py` (for the record format the analysis reads).
   - **The M10 tool:** freeze a fold and run the retrieval check. Fetch every saved framework and model by run, step, framework, task, seed and checkpoint, and compare each hash. Stop on any miss.
   - **The test-phase runner:**
     - refuses unless the fold's retrieval check passed and `m8.hash_plan verify` passes;
     - runs exactly the list in section 10 with the run's seeds;
     - scores D1_sel and D1_score per fold;
     - scores D0 **only** in a separate `d0-batch` command, which refuses until every active fold's test-phase runs are complete;
     - writes the records `analysis/` reads;
     - never prints a D0 value;
     - is CPU-only.
   - **Two rehearsal entry points:**
     - `rehearse-teval`: T_eval tasks, with D1_score standing in for D0.
     - `rehearse-synthetic`: a fake D0 window, exercising the D0 refit on all of D1 minus the gap.
   - **A test-phase lock command:** it hashes `testphase/` into `testphase.lock.json`.
   - Test everything on synthetic data with fakes for the server backend, as `experiment/tests/fakes.py` does. Done when the tests pass and `README.md` in `testphase/` gives Grok the exact server commands.

**Every sub-agent must:**
- touch only its paths;
- run its tests before reporting;
- commit with a clear message;
- report the commit hash, what passed, and anything it could not do.

Sub-agents do not edit `COORDINATION.md`. You do.

## After the sub-agents report

1. **Review.** Check each sub-agent's diff against its paths and requirements. Re-run all suites on the merged result:
   - `python -m pytest -q m8/tests experiment/tests testphase`
   - `L0L1_SYNTHETIC_ROOT=<scratch> python -m pytest -q analysis/tests`

   Then merge into `claude/m8-test-plan-review`, push, and update the task rows and section 7.
2. **C5, integration.** It depends on Grok's G1–G5 and G4c, and Tim's T1.
   - **Check what's there.** Fetch, and look for the `grok/*` branches and the numbers in section 7. For anything missing, post a precise one-line request in section 7, report it to Tim, and stop; do not guess.
   - **When everything is present:**
     - Merge `grok/prelaunch` (made by `m8/server_prelaunch.sh`), or `grok/env-lock` and `grok/pilot-summary` if Grok used separate branches, after the path check.
     - Run C3 on `pilot/pilot_summary.json`.
     - Replace the two `> OPEN` lines in the template: Q-M8-POWER with the simulated numbers, and Q-M8-PROBE with the sentence in `COORDINATION.md` section 6, filled from `m8/cutoff_probe_result.json` (G4c). Report the probe's reading to Tim before the PR.
     - Use P = 49 (G2: 237 GB free, 128 cores; P = min(70, (free GB − 40) ÷ 4)), and check the fit with the formula in `m8/TEST_PLAN_EXPLAINED.md`, section 0: (25,920 + 4,000 + 6,200) × measured scoring time ÷ P must be at most about 100 h. If it is not, stop and tell Tim; do not change I, R or S.
     - Re-render `m8/test_plan.DRAFT.md`, and write the exact A5 command in `COORDINATION.md`, section 5.
   - **Hand over.** Open the integration → `main` pull request, and tell Tim it is ready for F0 (merge) and T2 (validation).
3. **Stop there.** Steps G6 onward belong to Grok and Tim. Your final report to Tim:
   - what is merged;
   - test results;
   - the fit estimate;
   - anything blocked;
   - the next three actions, with their owner.

## Style

Commit messages and documents in plain English, short sentences. In this repository, never write a model name or a session link into a commit message or file, except the co-author trailer your environment requires.
