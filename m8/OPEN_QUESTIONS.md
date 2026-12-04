# Open questions before the M8 hash

Written 4 Dec 2026 (evening CST) while the M7 seed chain runs. Each one blocks the hash: the
template keeps a `> OPEN` line for the ones that change plan text, and `m8.render` refuses while
any is left. Settle, then delete the `> OPEN` line in `m8/test_plan.template.md` and record the
decision here with who decided and when.

Numbers marked "S = 3" come from the initial pilot record (milestones, 4 Dec). They will move when
the seed chain adds seeds.

## Blocking the size of the study

**Q-M8-RGATE. The run gate does not pass at R = 6.** `pilot/stats.py` evaluates the run gate at
PLANNED_R = 8. B.6 says the largest R that fits is 6. At S = 3: SD_run/√8 = 0.0707 passes
(MDE/2 = 0.072), but SD_run/√7 = 0.0756 and SD_run/√6 = 0.0816 fail. The run gate needs
R ≥ 8. "Hash at the largest R that fits" and "never waive a gate" can conflict. `m8/feasibility.py`
refuses in that case and stops for Tim. Needs: Tim's rule when the gate needs a larger R than
the wall fits (move the search start earlier? accept a later study end? something else?). Lowering
R or S is not an option.

**Q-M8-WALL. Which wall numbers decide "fits"?**
- The B.6 per-L1 wall (595.157 s = 193.8 s inner loop + 401.4 s mean scoring) was measured
  before the pilot, on one framework. The pilot ran 5760 L1 runs. Its 10840 s wall covers only
  the resumed part, so it cannot be used as is. The pilot logs on nics should give a real
  per-L1 wall at 35 parallel.
- B.6 splits the time into a 192 h search window (9–16 Dec) and a 48 h test window.
  `m8/feasibility.py` pools the time from the search start to 19 Dec 00:00 CST (19 Dec stays
  buffer). The two give different "largest R" (from 9 Dec at S = 3: R = 6 under B.6, R = 7
  pooled). Which one is the rule?
- Best-so-far scoring (Q-M8-SCORING) scores every passing model on D1_sel, not one per L1 run.
  That raises harness scoring time, up to T_1 times.
- Search start date: 5 Dec at the earliest (Tim, 3 Dec: may start before 9 Dec). With a 5 Dec
  12:00 start and B.6 walls, the largest R that fits is 8 / 7 / 6 / 5 at S = 3 / 4 / 5 / 6.

**Q-M8-BRUN-S. Does B_run scale with S?** B_run (41020000 tokens) was sized as 660 L1 runs at
S = 3. At S = 4 a run needs 880 L1 runs. If B_run stays fixed, L0 is capped earlier at higher S.
The 4 Dec note ("L1 load multiplies by S/3") suggests it scales.

## Blocking the plan text

**Q-M8-SEEDS. Same seeds for every run?** The pilot used seeds 101, 202, 303 (+404, 505, 606) for
every run. The methodology says the runs are "paired by shared seeds" but does not say whether
run r has its own seeds. `experiment/runner.py` currently reuses the plan's list for every run.

**Q-M8-SCORING. Pilot sizing under the pilot's scoring shortcut.** The pilot scored every
checkpoint with the L1 run's final passing model, not the best-so-far model on D1_sel at each
checkpoint (`pilot/checkpoint_fidelity.py` has the protocol rule and a comparison). σ_Δ,
SD_seed and SD_run were measured under the shortcut. Options:
- (a) accept them, and say so in the plan;
- (b) rescore the archived frameworks under the protocol rule before the hash. This needs new
  L1 runs with `record_iteration_code`, because the pilot never kept per-iteration models.
The search scorer must use the protocol rule either way.

**Q-M8-ENVLOCK. No environment lock file exists.** The methodology hashes a conda lock file of
the pinned environment with the plan. None is in the repo. Proposed: on nics, as the harness user,
`conda list -p /share/timotheethibault-nfs/miniconda3/envs/arf --explicit --md5 > experiment_design/arf_env.lock`,
then commit it. Who runs it, and is `arf` the environment that is pinned? (M4: scipy, sklearn,
statsmodels and LightGBM did not import there for uid 999 on 30 Nov.)

**Q-M8-FAMILIES. Diversity family list.** Milestones lists it as "to confirm before M8": the 9
families in B.5, as implemented in `analysis/diagnostics.py` FAMILIES. Confirm.

**Q-M8-CODE-SCOPE. Which code is pinned by the hash?** Pinned today: `analysis/`, `harness/`,
HW-1, GBM, `agents/context.py`, the cluster assignment, the windows spec. Not pinned: `agents/`
(L0/L1 loops), `arms/`, `experiment/`, `pilot/` (scorer). The experiment runner is a scaffold
(see below). Either it is finished and pinned before the hash, or the plan says it is not pinned.

## Process

- **Q-M8-TAG.** The `methodology-v1` tag does not exist, so M0 is not done. The M8 gate also
  needs a repository tag. Which commit gets which tag, and who pushes it?
- **Q-M8-OFFSERVER.** The M8 gate needs the hash in at least two places. Which ones (this repo,
  plus an email or Drive file to Tim)?
- **Q-M7-FIX.** The syntax fix to `pilot/runner.py` (`6c8cf63`) is on
  `claude/peaceful-dijkstra-5f5oy2` only. Merge to `main`?
- **Q-M9-NOT-WIRED.** `experiment/runner.py` plans and guards but does not run. Missing pieces:
  - a T_eval loader for folds 1–3 that never opens D0 (`pilot/bank.py` loads Fold 1 T_train only);
  - the no-feedback arm;
  - steps 6–7 on T_eval;
  - the best-so-far scorer wired in;
  - the run registry for `monitor/`, and the RQ4 points.
  That is real engineering, not a config change. A 5 Dec search start depends on it.
- **Q-M8-GPU.** The pilot logged 48933 L1 GPU-seconds over 5760 L1 runs (about 8.5 s per run),
  while B.6 uses e = 0. That is under the 72 s cap, but the "about 0 GPU-hours" line should be
  re-read.
