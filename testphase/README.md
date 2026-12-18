# testphase/ (M10 and M11)

The freeze and retrieval check (M10), the test-phase runner (test plan, section 10), the one D0
batch, and the two rehearsals. Run every command from the repository root on the server.

Roots (defaults; change them with `--root` and `--search-root` on every command):

- frozen search (M9): `/share/timotheethibault-local/l0l1/m9-runs`
- test phase (M11): `/share/timotheethibault-local/l0l1/m11`

Exit codes: 0 done, 1 not complete or a failed check, 2 refused.

## Commands, in order

### 1. Freeze each fold (M10), once its search is complete

```
python -m testphase freeze --fold 1
python -m testphase freeze --fold 2
python -m testphase freeze --fold 3
```

The retrieval check covers every saved framework and model, by run, step, framework, task, seed
and checkpoint: result, run_meta, election and final-report hashes; every framework tree; every
saved object (object hash, directory hash); a fresh load of each run's registry with every
record's content hash; the framework, iteration and selected-model lookups against the L1
documents; J_sel, the hand-over and the election recomputed (with the harness and with
`analysis/`); the RQ4 points. It stops on the first fold with any miss and writes
`m11/freeze/fold<F>.failed.json` (no record for that fold is written). On a pass it writes
`m11/freeze/fold<F>.json`. Running it again on an unchanged fold gives the same `index_sha256`; a
changed one is refused. A fold under the D-7 fallback (fold 3 not run) is simply not frozen.

### 2. Rehearsals (both must pass before the lock)

```
python -m testphase rehearse-synthetic
python -m testphase rehearse-teval --frameworks <directory of the pilot's fold-1 frameworks>
```

- `rehearse-synthetic`: synthetic series and a fake D0; no API, no data. A fake search (the real
  M9 runner on the fake gateway), the real freeze, the real per-fold runs (fake L1, real
  scoring), the real D0 batch (D0 fit on all of D1 minus the gap), `analysis/` on the records,
  and a check that a second D0 batch refuses. About one minute with `--r 1 --s 1 --outer-i 2`;
  the defaults (`--r 2 --s 2 --outer-i 5`) take a few minutes. Do not pass `--tasks-per-bank`
  for the run the lock uses (the lock refuses a cut run).
- `rehearse-teval`: real L1 runs (gateway, uid 999, CPU only) of 2 pilot frameworks (`--limit`)
  on fold 1's T_eval tasks with S seeds, the real scoring path, then the D0 code with D1_score
  standing in for D0, plus GBM and HW-1 on one T_eval task (`--no-references` skips them).
  Never on T_test; no D0 is read. `--frameworks` is scanned for every directory holding
  `framework.py`, `prompts.md` and `config.yaml` (for example a pilot run's `frameworks/` under
  `/share/timotheethibault-local/l0l1/m7-runs/`). Cost: 2 x 5 x S L1 runs (30 at S = 3).

Each writes `m11/rehearsal/<kind>/report.json` with `status` and `problems`.

### 3. Lock the test-phase code

```
git status --short testphase/     # must be empty
python -m testphase lock
```

It runs `python -m m8.hash_plan verify` (add `--plan`, `--plan-lock` if the plan is not at
`m8/test_plan.md` and `m8/test_plan.lock.json`; any other argument the integration branch's
`m8.hash_plan verify` needs, such as the environment lock, goes through `--hash-plan-arg`, once
per argument). `m8.hash_plan verify` itself also checks the environment lock and
`data/spec/windows.json`. The lock then requires both rehearsal reports to have passed
on this exact `testphase/` tree, and writes `m11/testphase.lock.json` (once). Copy the printed
`lock_sha256` off the server now, before any D0 score exists. If `testphase/` changes later, `run`
and `d0-batch` refuse.

### 4. Run each frozen fold

```
python -m testphase run --fold 1 --score-parallel 32 --parallel-gate 35
python -m testphase run --fold 2 --score-parallel 32 --parallel-gate 35
python -m testphase run --fold 3 --score-parallel 32 --parallel-gate 35
```

Refuses unless `m8.hash_plan verify` passes, the test-phase lock verifies, and the fold's freeze
verifies (all before any data is loaded). Runs exactly the section 10 list with each run's seeds
(1000·fold + 100·run + k): L1*(r) on T_test for every arm, the RQ4 frameworks L1*(r, t) on
T_test, and the RQ3 re-runs of L1*(r) on T_train and T_eval; GBM and HW-1 on the fold's T_test
tasks. Scores D1_sel (checkpoint selection) and D1_score; for RQ2, every model of M(last) of the
T_test runs of L1*(r) is also scored on D1_score. CPU only. D0 is not loaded. It resumes where it
stopped: run the same command again after a failure. When every L1 run and reference is done it
writes `m11/fold<F>/done.json`. `python -m testphase status` shows progress (no scores).

### 5. The D0 batch, once, after every active fold is complete

```
python -m testphase d0-batch --folds 1,2,3 --score-parallel 32
```

Under the D-7 fallback (fold 3 dropped): `--folds 1,2`. Refuses until every active fold is frozen
and has `done.json`, and refuses a second time (`m11/d0_batch.done.json` exists). It scores on D0
(fit on all of D1 minus the gap) every selected model, the RQ2 models, GBM on all 15 tasks and
HW-1 on the active folds' T_test tasks, and writes:

- `m11/analysis_registry/`: the records `analysis/` reads (framework, checkpoint, reference);
- `m11/hw1_registry/`: the HW-1 rows (arm `hw1`, seeds 9001..9000+S), which `analysis/` has no
  reader for yet.

It never prints a D0 value: every line it prints has its decimal numbers masked, and an error
prints only its masked message.

### 6. Analysis (Tim only reads D0)

```
python -m analysis --registry /share/timotheethibault-local/l0l1/m11/analysis_registry --out <file>
```

## Tests

```
python -m pytest -q testphase
```

About two minutes, no API and no data: fakes for L1 and the server, synthetic series and a fake
D0.
