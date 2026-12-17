# Coordination: Claude (cloud) and Cursor (server)

**Updated 17 Dec 2026.** Read this file before starting any task, and update it in the same commit as the work. The plan of record is `m8/TEST_PLAN_EXPLAINED.md` (digest, sections 0, 9 and 10) and `m8/test_plan.template.md`.

## Who can do what

| | Claude (cloud session) | Cursor (on nics) |
| --- | --- | --- |
| Repository | Reads every branch. Pushes only to `claude/m8-test-plan-review` unless Tim allows another. | Pushes to its own `cursor/*` branches. |
| Server (`/share/...`, snapshot, pilot summary, GPUs, conda env) | **No access** | Yes |
| Runs | Python tests that need no server data; synthetic registries | The tiny run, the search, the freezes, the test phase, the D0 batch |
| API calls | None | Yes, within the approved ceiling (about $1,100) |

## Branches

- **Integration branch: `claude/m8-test-plan-review`.** It holds the M9 runner merged in (`claude/m9-search-runner` at `22aee96`) plus everything since. Cursor branches from it and merges it before each task. Do not build on `claude/m9-search-runner` any more: it is behind.
- **Cursor:** one short-lived branch per task, `cursor/<task>`. Claude merges it into the integration branch after checking that it touches only the files in the ownership table below.
- **Launch:** the hash and the launch are done from one commit of the integration branch, tagged `test-plan-v1`.

## File ownership (one writer per path; ask in this file before crossing)

| Path | Owner |
| --- | --- |
| `methodology.md`, `m8/` (template, tooling, digest, reviews), `analysis/`, `COORDINATION.md` | Claude |
| `experiment/` (runner, config, server backend) | Claude until launch; after the launch lock, changes only as logged deviations, by whoever is on the server |
| M11 test-phase runner (new directory `testphase/`) | Claude writes it; Cursor runs the rehearsals on the server |
| `experiment_design/arf_env.lock`, `pilot/pilot_summary.json` (copy), server logs and records | Cursor |
| `data/` | Nobody. Never run `data/tests/test_snapshot.py`; if `data/spec/windows.json` or `data/data_report.md` show as modified, `git checkout --` them. |

## Tasks (milestones in `m8/TEST_PLAN_EXPLAINED.md`, section 10)

| # | Task | Owner | Status |
| --- | --- | --- | --- |
| A1 | Deviations D-3 to D-7 in `methodology.md` | Claude | done (`db1e025`) |
| A1b | Template with every decision; DRAFT rendered; I = 5, 24 Dec in tooling; runner I = 5 and CPU-only by default | Claude | done (`db1e025`) |
| A2 | Analysis code: D-5 readings, two-level U, B.7 (2) intervals and N − D, intervals for π and G, RQ4 contrast, failure sensitivities, hand-over diagnostics, G = 10 | Claude | done (see the commit after `7fbf243`); 30 analysis tests pass |
| A3 | Hash checks: `windows.json` recorded value and no blocked task; manifest verified against the server file; env lock required in lock and verify; git-tracked tree hashes | Claude (code) | to do |
| A4a | Tiny run, CPU-only: `PYTHONPATH=. $PY -m experiment.runner --tiny 2>&1 \| tee $ROOT/m9-tiny.log`; report `scoring_mean` from `$ROOT/m9-tiny/tiny_summary.json` here | Cursor | to do |
| A4b | Report `free -g` and `nproc` here; Claude sets `--score-parallel` from them | Cursor | to do |
| A4c | Environment lock as the harness user: `$PY -m m8.env_lock write`; commit `experiment_design/arf_env.lock` | Cursor | to do |
| A4d | Sandbox egress probe on the launch machine: `setup/probes/07_sandbox_checks.sh`; paste the RESULT line here | Cursor | to do |
| A4e | Commit a copy of `$ROOT/m7-runs/pilot_summary.json` to `pilot/pilot_summary.json` (T_train statistics only) | Cursor | to do |
| A4f | Power re-simulation of the "settled" rule on the per-run pilot data (closes `> OPEN Q-M8-POWER`) | Claude writes the script; Cursor runs it if it needs server data | to do |
| A4g | Cutoff probe record: date, question, result, file (closes `> OPEN Q-M8-PROBE`) | Tim | to do |
| A5 | Final render with `--waiver D-2`, Tim validates, `hash_plan lock`, tags, hash kept in two places | Cursor runs on the server; Tim validates | after A2–A4 |
| A6 | Launch, fold by fold, CPU-only | Cursor | 18 Dec, 12:00 CST |
| B2 | M11 (`testphase/`), rehearsals, test-phase lock | Claude code; Cursor rehearses | 18–20 Dec |
| B3–B8 | Freezes, test-phase runs, fallback check (22 Dec 12:00), D0 batch, copies off | Cursor | 20–24 Dec |

## Messages

Append dated one-line notes here (newest last). Numbers from the server go here first.

- 17 Dec, Claude: integration branch is `claude/m8-test-plan-review` at `db1e025` or later. Waiting for A4a, A4b and A4g.
- 17 Dec, Claude: A2 done. `analysis/` changed, so its tree hash in the plan changed; the DRAFT is re-rendered. The analysis tests now run off the server too: set `L0L1_SYNTHETIC_ROOT` to any writable directory, or leave it unset on nics to use the private disk. Next for Claude: A3 (hash checks), then B2 (M11).
