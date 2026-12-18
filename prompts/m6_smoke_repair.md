You are repairing the M6 smoke test. Read `milestones.md` (the 30 Nov status and M6) and, in `methodology.md`, "Smoke test", the MASE section, "The agents' interface", and "B.6 Budget, compute and schedule". Then read `smoke/smoke_report.md` on branch `m6-smoke` at `c7f4098`. The decisions below are already made. Do not reopen them, and do not stop to ask which option to take.

## Where you are

You work inside the lab's LXC container, as Tim's user. Reach it with `ssh nics`. Do not run server paths on the laptop.

```
ROOT=/share/timotheethibault-local/l0l1
```

The smoke attempt is commit `c7f4098` on `m6-smoke`. It is not pushed. Keep that commit. Do not discard the report. M6 is not done. Seven rows are still short of the gate. Five of them are one blocked run.

Settled already, and left as they are:

- Parallelism stays 35. The ramp is not rerun. 50 parallel failed the 5% line in M1.
- S stays 3. I stays 10. The end date stays 19 Dec 2026. The target R stays 8 and the floor stays 3.
- The drop list stays empty. FLUNET, GIOS, IRCEL, RIVM, XVPCA, and TOR stay in. FluNet's D1_sel count is 21.
- Windows and origins, determinism, the broken-model row, and the reproducibility row already pass. Do not rerun them.
- Seed noise stays open. SD_seed is 0.001888 on ARXIV and ZENODO at S = 3. There is no MDE yet. Do not compare it with MDE and do not raise S.
- The one-line framework that ran as uid 999 is a path check. It is not a cost.
- `cpu.max` was not delegated in M1. Probe it once. If it is still unavailable, the 2-core allotment stays a fail. Do not weaken that line.

## Hard rules

- Never install or upgrade NVIDIA drivers or CUDA drivers. Never `apt-get upgrade`, `full-upgrade`, or `dist-upgrade`. A named `pip` or `conda` package is fine. LightGBM is the CPU build. If a solver wants a CUDA or NVIDIA package, stop that install and say so.
- Do not modify the kernel.
- New files go on `/share/timotheethibault-local`. Do not put the environment under Tim's home. uid 999 cannot read that tree.
- Never write the API key, passwords, or private keys into the repo, logs, or reports. `DASHSCOPE_API_KEY` is in `$ROOT/.env`. Source it in the shell. Do not print it.
- Do not print, plot, or summarise values from D0, D1_sel, or D1_score. Counts, missingness, hashes, and the smoke scores are allowed. A smoke score is a number such as 0 or −log 2, not a series value.
- Do not start the pilot. Do not edit `analysis/`. Do not mark M6 done. Do not mark M0 done.
- Do not push. Do not merge. Commit on `m6-smoke`, on top of `c7f4098`.

## What you change

### 1. Libraries uid 999 can import

The pinned set is numpy, pandas, scipy, scikit-learn, statsmodels, lightgbm, and torch. uid 999 already imports numpy, pandas, and torch from `/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python`. scipy, scikit-learn, statsmodels, and LightGBM are absent. The stored frameworks import scipy, scikit-learn, and lightgbm at module level, so `ImportError` is raised before `run` returns.

Install those four into the `arf` environment if Tim's user can write it and uid 999 can read the new files. If that environment is not writable, create `/share/timotheethibault-local/l0l1/py` and point the agent interpreter at it. The interpreter is the one `agents/modelproc.py` selects. Update that path if you create the new environment. The module must not install packages at import time.

Prove it as uid 999, with `sudo -n -u l0l1agent`. This must succeed, and it must not read Tim's home:

```bash
sudo -n -u l0l1agent -- <python> -c "import numpy, pandas, scipy, sklearn, statsmodels, lightgbm, torch"
```

### 2. A missing seasonal lag is omitted from both errors

The scale half of the seasonal-naive row already passes: the scale is at least 1e-8 on all 15 tasks. The score half fails. `SeasonalNaive` emits a non-finite value when the lag is missing, `output_valid` rejects the whole forecast, and `score_window` then returns −log 2. With the baseline error missing, every model on that window gets −log 2 too. The six series are FLUNET (weekly, m = 52), GIOS, IRCEL, RIVM, XVPCA (hourly, m = 24), and TOR (daily, m = 7).

Add this sentence to the MASE paragraph, after the sentence that leaves missing targets, structural gaps, and disruption origins out of both errors:

> A horizon step whose seasonal lag is missing is left out of both the model error and the seasonal-naive error, and the count is logged. The lag is the value seasonal naive would repeat at that step, including a later step in the same horizon that would repeat an earlier missing lag. Seasonal naive scores 0 on the steps that remain. A submitted model that returns a non-finite value on a step where the target and the lag are both present gets the failure value −log 2.

Add the same requirement to the seasonal-naive row of the smoke-test table: the scale rule as written, and seasonal naive scores 0 on every kept task.

Implement that rule in the harness. A step is scoreable when the origin is scored, the target is finite, and the seasonal-naive lag for that step is finite. Omitted steps are not an invalid forecast. A non-finite forecast on a scoreable step fails the whole window with −log 2. `window_mae` returns None only when no scoreable step remains, or when a scoreable step has a non-finite forecast. One omitted step must not void the window. The scale floor, the m = 1 fallback, and the drop rule stay as they are.

Add a unit test on a synthetic series. Do not use real D0 values. Seasonal naive scores 0 when one lag is missing. A model that returns a finite forecast is scored only on the scoreable steps. A model that returns a non-finite value on a scoreable step scores −log 2. The existing test that seasonal naive scores 0 on a complete series still passes. Run `harness/tests/test_protocol.py`.

Then re-score seasonal naive on the 15 tasks. Report the score per task and the count of omitted steps. Do not report series values. The row passes when every kept task scores 0 and the scale is still at least 1e-8. Do not drop a series.

### 3. uid 999 cannot read the raw files

`data/raw` is still readable by uid 999. Those files run through 30 Jun 2026, so they contain D0. The agent user may read only the hashed D1_train and D1_eval snapshot.

Remove uid 999's read of `$ROOT/data`. Do not rewrite the files. Do not change owners or modes inside `snapshot/` or `registry/`. Prove, as `l0l1agent`, that a raw file is unreadable and that `snapshot/agent_visible` is still readable. Re-run `07_sandbox_checks.sh`. The sandbox row passes when those checks pass and the raw path is denied.

### 4. A cap that trips must kill the uid 999 tree

The token cap already worked: the run stopped, and only the model saved before the cap was kept. Leave that path alone.

The GPU flag tripped at 0.067 GPU-seconds and the burn finished, because killing uid 999 raised `EPERM`. The same kill is the CPU-cap path. In `agents/sandbox.py`, `_kill` calls `os.kill` as Tim's user, and `_cpu_loop` stores the exception and keeps sampling. A failed kill must fail the cap. Do not record 0.067 as `e`.

The scope is created with `systemd-run --user` by Tim's user, and the process inside it is uid 999. Write `cgroup.kill` on that scope. M1 showed that this also kills a child that has called `setpgrp`, which `killpg` misses. If the process is not inside a scope Tim can kill, kill the recorded pids with `sudo -n kill -KILL`. After the cap, poll and require zero live descendants, including a `setpgrp` child. A `PermissionError` fails the row.

Re-run two short burns as uid 999, one GPU and one CPU, each past a tiny cap. The row's token, GPU, and CPU-cap parts pass only when the tree is dead and only a model saved before the cap remains. GPU-seconds stay samples of `utilization.gpu` on a GPU this container is not sharing. Do not enable driver accounting and do not change a host setting.

### 5. The 2-core allotment stays a fail unless cpu.max exists

Probe the cpu controller once. If writing it still returns `EPERM`, record the errno and continue. The grid may start on the allotted pair. A child that calls `sched_setaffinity` and reaches every CPU fails the allotment. Do not change the smoke pass line, and do not change B.6's 2-core sentence.

Put this paragraph in the report, for Tim to forward. Do not wait on an answer:

> This LXC container cannot delegate the cgroup v2 cpu controller. Writing `+cpu` to `cgroup.subtree_control` returns EPERM, and a user scope has no `cpu.max`. `taskset` is inherited across fork, and a child can call `sched_setaffinity` for every CPU. Please delegate the cpu controller to this container so `cpu.max` can pin each L1 run to 2 cores. Memory and the core-second account already work.

The core-second cap is a separate result. It can pass once the kill in step 4 works. The over-budget row as a whole stays fail while the allotment fails. Say that in the table. Do not mark the row pass.

### 6. Re-run the rows the blocked run never reached

After steps 1 to 4, run the tiny end-to-end from the methodology: R = 1, a tiny B_run, 2 frameworks, 2 tasks, S = 3. Execute the stored frameworks, the ones that import scipy, scikit-learn, and lightgbm. Do not substitute the one-line framework and do not substitute the scripted seasonal naive. `framework.run` has to return.

From that run, fill the rows that were empty because the first framework did not load:

- Reports. No T_eval and no D0 in L0's reports. The final report is saved and hashed.
- Registry retrieval. A lookup by run, step, framework, task, seed, and checkpoint succeeds, and the hash matches. A run with nothing saved stays a fail.
- Outer iterations. Record how many fit under the cap. Short runs are reported. I stays 10. The cap is not raised.
- Costs. For each completed L1 run, log LLM tokens, GPU-seconds, CPU core-seconds, the harness's own CPU time, and wall-clock. A finished run that used no GPU has GPU-seconds 0. That is a measurement. A run that dies before `framework.run` returns is not a measurement.

`Tok_L1` is the token count of one completed L1 run, one framework, one task, one seed. You may replace that planning value, 50k, only with a count from a completed run. `e` is GPU minutes for one framework on one seed across the 5 training tasks. This tiny run has 2 tasks. Do not multiply by 5/2 and call the result `e`. Leave `e` as the planning value, 3 GPU-minutes, and write the 2-task GPU time beside it. Do not recompute R. The largest R that fits is still unknown. The end date stays 19 Dec 2026.

## Report

Rewrite `smoke/smoke_report.md` with the same 14 rows: result, what was measured, and what remains. Conclusion first. Name the commit. State that M6 is not done while any row fails, including the allotment. Update the M6 record in `milestones.md` with that commit and the same statement. Do not change R, S, I, or the end date there.

The methodology diff is only the MASE sentence, the seasonal-naive smoke line, the library record once the uid 999 import succeeds, and a B.6 replacement of `Tok_L1` if a completed L1 run measured it. No other methodology edit.

## When to stop and ask Tim

Only these. Everything else you finish yourself.

- `sudo -n` fails. Keep going on the work that does not need root. Print the exact command Tim runs on the container, then wait.
- The library install wants an NVIDIA or CUDA package.
- The private disk cannot hold the environment.
- The tiny run fails for a reason other than the import, the kill path, or the missing-lag score. Quote the exception and the row it stops. Do not invent a new cap, a new R, or a dropped series.

The cpu-controller probe is not a stop. Record it, write the paragraph in step 5, and continue.
