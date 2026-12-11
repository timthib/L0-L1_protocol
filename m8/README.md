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

## Files

| File | Role |
| --- | --- |
| `test_plan.template.md` | The plan with slots and `> OPEN` lines |
| `test_plan.PREVIEW.md` | The plan as it stands, S and R as letters (`python -m m8.render --preview`); not for hashing |
| `pilot_timing.py` | Real per-run timings from the pilot summary, for the wall fit |
| `OPEN_QUESTIONS.md` | What must be settled before the hash |
| `feasibility.py` | Gates at (S, R), wall fit, proposed R |
| `render.py`, `hash_plan.py`, `hashing.py` | Render, lock, verify |
