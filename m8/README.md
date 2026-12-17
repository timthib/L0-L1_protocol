# M8 launch runbook

Prepared 4 Dec 2026 while the M7 seed chain runs. Nothing here starts the search.
`ROOT=/share/timotheethibault-local/l0l1`, `PY=/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python`.

## 0. While the chain runs (nics)

```bash
cd $ROOT/wt-m7 && $PY -m monitor.health --root $ROOT --tmux m7-seed-22
```

The command prints one JSON line and exits 1 on an alert: Arrearage or other billing errors, a
non-Singapore endpoint, a crash, a stalled log, or a dead tmux session. Add `--watch 300` to
repeat it every 5 minutes.

## 1. When the chain stops

```bash
$PY -m pilot.closeout --summary $ROOT/m7-runs/pilot_summary.json --search-start 2026-12-05T12:00
```

This is a preview. The state is `pass`, `fail_s6` (stop for Tim) or `in_progress`. It also
re-checks the run gate at R = 8, 7 and 6, and shows the wall fit.

```bash
$PY -m m8.feasibility --summary $ROOT/m7-runs/pilot_summary.json --start 2026-12-05T12:00
```

This proposes R, or refuses and says why. Exit code 2 means stop for Tim. Add
`--scoring-parallel N --inner-wall-s X --score-wall-s Y` with the measured pilot timings
(`python m8/pilot_timing.py --summary ...`) to size with scoring outside the LLM slots.

## 2. Tim confirms S (and settles `m8/OPEN_QUESTIONS.md`)

Then write the M7 record:

```bash
$PY -m pilot.closeout --summary $ROOT/m7-runs/pilot_summary.json --search-start <start> --s-confirmed-by "Tim, <where/when>" --write
```

## 3. Render the plan, commit, hash

```bash
$PY -m m8.render --summary $ROOT/m7-runs/pilot_summary.json --search-start <start> --s <S> --confirmed-by "Tim, <where/when>" --env-lock experiment_design/arf_env.lock
```

The render refuses while open questions remain or a gate fails at the chosen R. Commit
`m8/test_plan.md` before running the next command.

```bash
$PY -m m8.hash_plan lock
```

This writes `m8/test_plan.lock.json` and prints TEST_PLAN_HASH. Commit the lock, tag the
commit, and copy the hash off the server.

## 4. Search guard (M9, once the runner is wired)

```bash
TEST_PLAN_HASH=<hash> $PY -m experiment.runner
```

This is a dry run: it verifies the lock and the Singapore endpoint, and lists the jobs.
`--execute` is not wired yet.

## 17 Dec 2026 update: D-3 to D-7

The template, `m8.feasibility` and `m8.render` now follow methodology D-4 (I = 5, n = n_E = 4) and D-7
(all work ends 24 Dec 2026, 00:00 CST). The runner defaults to CPU only (D-6); `--use-gpus` overrides
it and is never used for the hashed launch. `m8/test_plan.DRAFT.md` was re-rendered from the debrief
numbers with a planning scoring pool of 48. Before the final render: run the tiny check and read
`scoring_mean`, set `--score-parallel` from `free -g` (about (GB − 40) ÷ 4), settle the two `> OPEN`
lines (Q-M8-PROBE, Q-M8-POWER), and land the analysis changes listed in `m8/TEST_PLAN_EXPLAINED.md`
section 9. Use `--search-start 2026-12-18T12:00` (or the real start) in the command below.

## Hash before the 13 Dec launch (12 Dec 2026: R = 8, S = 3, D-1, D-2, 25 Dec)

Sections 1 to 4 above predate D-1/D-2. Use this sequence instead. The renderer now applies the
corrected seed gate (SD_seed/√S), takes the declared D-2 waiver with `--waiver D-2` (never by
default), ends on 25 Dec, and counts the RQ4 runs on T_eval in the schedule.
`m8/test_plan.DRAFT.md` is a review copy rendered here from the debrief numbers; it cannot be hashed.

```bash
cd <checkout of claude/m9-search-runner>; export PYTHONPATH=.
# 1. Environment lock (as the harness user), then commit it
$PY -m m8.env_lock write        # writes experiment_design/arf_env.lock and prints its SHA-256
git add experiment_design/arf_env.lock && git commit -m "Add the arf environment lock (M8)"
# 2. Measured per-run times from the pilot, for the schedule line
$PY -m m8.pilot_timing --summary $ROOT/m7-runs/pilot_summary.json
# 3. Tim settles the two "> OPEN" lines in m8/test_plan.template.md (Q-M8-N, Q-M8-SCORING):
#    replace each with a "Settled (Tim, <date>): ..." sentence, and commit
# 4. Render the plan, commit it, hash it, tag it
$PY -m m8.render --summary $ROOT/m7-runs/pilot_summary.json --search-start 2026-12-13T12:00 \
    --s 3 --waiver D-2 --confirmed-by "Tim, 10 Dec 2026 (D-2)" --scoring-parallel 32 \
    --inner-wall-s <inner median from step 2> --score-wall-s <scoring mean from step 2> \
    --timing-source "M7 pilot summary, m8.pilot_timing, 4 Dec 2026" \
    --env-lock experiment_design/arf_env.lock
git add m8/test_plan.md && git commit -m "Render the M8 test plan"
$PY -m m8.hash_plan lock        # prints TEST_PLAN_HASH
git add m8/test_plan.lock.json && git commit -m "Hash the M8 test plan" && git tag test-plan-v1
# 5. Right before --execute
$PY -m m8.env_lock check && $PY -m m8.hash_plan verify
```

## Files

| File | Role |
| --- | --- |
| `test_plan.template.md` | The plan with slots and `> OPEN` lines |
| `test_plan.PREVIEW.md` | The plan as it stands, S and R as letters (`python -m m8.render --preview`); not for hashing |
| `env_lock.py` | Write or check the arf environment lock (conda explicit + pip) |
| `pilot_timing.py` | Real per-run timings from the pilot summary, for the wall fit |
| `OPEN_QUESTIONS.md` | What must be settled before the hash |
| `feasibility.py` | Gates at (S, R), wall fit, proposed R |
| `render.py`, `hash_plan.py`, `hashing.py` | Render, lock, verify |
