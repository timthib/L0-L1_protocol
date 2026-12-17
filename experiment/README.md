# M9 search runner: runbook

`ROOT=/share/timotheethibault-local/l0l1`, `PY=/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python`.
Run from a checkout of `claude/m9-search-runner` on nics, as the harness user. The loopback gateway
(`127.0.0.1:8787`, Singapore upstream) must be up, as in M7.

GPU-seconds are the device utilisation of the assigned GPU (M1: per-process accounting is not
visible in this LXC), so keep runs off any GPU another tenant is using: check `nvidia-smi` and pass
`--gpus 0,2,3,...` to `--tiny` and `--execute`. Use the same list on every restart.

## 1. Dry run (anywhere, no API, no data)

```bash
PYTHONPATH=. $PY -m experiment.runner --dry-run            # full plan: 72 runs, estimate, guard status
PYTHONPATH=. $PY -m experiment.runner --dry-run --jobs     # every job
PYTHONPATH=. $PY -m experiment.runner --dry-run --tiny-plan
```

## 2. Tiny end-to-end check (server, ~25 L1 runs, well under $1)

1 run per arm, fold 1, I = 1, n = n_E = 2, S = 1, 2 tasks per bank. Same code path as the launch,
written to `$ROOT/m9-tiny/` (never to the launch root).

```bash
tmux new -s m9-tiny
cd <checkout> && PYTHONPATH=. $PY -m experiment.runner --tiny 2>&1 | tee $ROOT/m9-tiny.log
```

Pass when: exit code 0; `$ROOT/m9-tiny/tiny_summary.json` has `runs_done: 3`; the L1 runs show
`sandbox_uid: 999` in `runs/*/l1/*/*/*.json`; every run dir has `result.json`,
`final_report.sha256`, `saved/<hash>/object.json`; `scoring_mean` gives the per-job scoring wall
and CPU (needed to check the schedule, see the report). Re-running the same command must finish
at once (everything reused). To try the resume path, interrupt it with Ctrl-C mid-run and start it
again. Delete `$ROOT/m9-tiny` before a second clean tiny run.

## 3. Full launch (after M8 is hashed)

```bash
$PY -m m8.hash_plan verify            # prints TEST_PLAN_HASH
tmux new -s m9-search
cd <checkout> && TEST_PLAN_HASH=<hash> PYTHONPATH=. $PY -m experiment.runner --execute \
    2>&1 | tee -a $ROOT/m9-runs/launch.log
```

The first launch writes `$ROOT/m9-runs/launch.lock.json` (the search code's hashes). After a
crash, an API outage that outlasted the ~2.3 h back-off, or a reboot: fix the cause and run the
**same command**. Finished L1 runs, recorded L0 iterations and finished runs are reused; changed
code is refused. Progress: `$ROOT/m9-runs/status.json`; failures: `$ROOT/m9-runs/failures.jsonl`.
Runs start in fold order (D-7): fold, then L0 and no-feedback before independent sampling, then
run index. When every run of fold f has finished, the launcher writes `$ROOT/m9-runs/fold_<f>.done`.

Copy off the server daily: `launch.lock.json`, `status.json`, `fold_*.done`, `runs/*/result.json`,
`runs/*/final_report.sha256`, `runs/*/saved/*/object.sha256`.

## Layout of one run (`$ROOT/m9-runs/runs/<run_id>/`)

| Path | What |
| --- | --- |
| `frameworks/<name>/` | Every framework L0 wrote (never deleted) |
| `iterations/itNN.json`, `itNN.done.json` | L0's output for iteration NN; its finished J_sel records |
| `l1/<bank>/<hash>-<name>/<task>-s<seed>.json` | One finished L1 run with its checkpoint scores |
| `registry/` | The model registry (kept; M10 freezes it) |
| `search_done.json` | All frameworks, J_sel(T_train), search spend |
| `final_report.txt`, `.sha256` | L0's final report, T_train only |
| `election.json` | Hand-over, J_sel(T_eval), L1*(r), RQ4 points L1*(r, T(c)) |
| `saved/<framework_hash>/` | Re-runnable object: `framework/`, `object.json`, `object.sha256` |
| `result.json` | Written last, after every check passed |
