You are closing milestone M6. Do not start M7. Read `milestones.md` (the status line and the M6 records of 1, 2, and 3 Dec) and, in `methodology.md`, "Smoke test" and B.6. Then read `smoke/smoke_report.md`. Work on branch `cursor/m6-close-b47b` (already started from `origin/main` at `b3543bc`; continue it, do not reopen the decided caps). The decisions below are already made. Do not reopen them, and do not stop to ask which option to take.

## Where you are

Cloud Agents can reach the lab with `ssh nics` (ProxyJump via `nics-proxy`). Do not run server paths only on the cloud VM. New files go on `/share/timotheethibault-local`.

```
ROOT=/share/timotheethibault-local/l0l1
```

M6 measured these. Do not rerun the passing rows, and do not rerun the paid inner loop unless step 2 finds a harness bug:

- Tok_L1 = 19480. One full inner loop, adaptive_ensemble, ARXIV, seed 101, T_1 = 6. 0 GPU-seconds, 7.121 CPU core-seconds, wall-clock 67.81 s. Every model check failed. No model was saved. Logs under `$ROOT/m6-runs/inner/`.
- Five-task score, `smoke/eval_cost.py`, result in `$ROOT/m6-runs/eval5/result.json`. adaptive_ensemble, seed 101, uid 999, tasks ARXIV, ENERGINET, GIOS, TREASURY, ZENODO. GPU-seconds 0 over 2792 samples, max utilization 0. CPU core-seconds 3263.82. Harness CPU 2.72 s. Wall-clock 2026.55 s. ARXIV, ENERGINET, TREASURY, and ZENODO scored. GIOS raised ValueError. The old run does not log per-task wall-clock.
- SD_seed = 0.001888 on ARXIV and ZENODO at S = 3. There is no MDE. Leave this row open. The pilot sets it. Do not raise S.

The 2 Dec record said M6 was done. It was not. Branch `cursor/m6-close-b47b` already replaced the B.6 caps line with the table below and B_run, corrected the 2 Dec record, and instrumented `smoke/eval_cost.py` for per-task wall / CPU / GPU. Finish the remaining steps on that branch.

## Hard rules

- Never install or upgrade NVIDIA or CUDA drivers. Never apt-get upgrade, full-upgrade, or dist-upgrade. Do not modify the kernel.
- New files go on `/share/timotheethibault-local`.
- Never write the API key, passwords, or private keys into the repo, logs, or reports. `DASHSCOPE_API_KEY` is in `$ROOT/.env`. Source it. Do not print it. Do not print `NICS_SSH_PRIVATE_KEY`.
- Do not print, plot, or summarise series values. Scores, counts, missingness, error class names, and hashes are allowed. Never open D0.
- Do not edit `analysis/`. Do not write or hash `test_plan.md`. Do not mark M0 done. Do not start the pilot.
- Commit on `cursor/m6-close-b47b`. Push when the closeout is complete.

## Machine facts (record on the container)

The container has 8 GPUs. The calendar's "four GPUs from 7 Dec" is not a fact about this container. Record `nvidia-smi -L`, which devices are free, `nproc`, and the cores the cgroup actually grants. Use those counts. A prior probe from the cloud side saw 8×RTX 3090 and `nproc` 128; confirm on the container and read the cgroup there.

## 1. Caps (already in B.6 on `m6-close`)

Keep this table. Do not revert it.

| Per L1 run | Cap |
| --- | --- |
| LLM tokens | 40000 (2 × 19480, rounded up) |
| GPU-seconds | 72 (2 × 36; planning e = 3 GPU-minutes across 5 tasks) |
| CPU core-seconds | 1306 (2 × 3263.82 / 5) |
| Wall-clock hang guard | 3 × the median per-task wall-clock from the instrumented rerun in step 3. The guard catches hangs. It is not a cost. |

B_run is those per-L1 caps times 660 L1 runs, at n = n_E = 4: 10 · 4 · 3 · 5 + 4 · 3 · 5. Add 100000 L0 tokens. B_run is 26500000 tokens, 47520 GPU-seconds, and 861960 CPU core-seconds. n_E stays 4.

If step 2 replaces Tok_L1, recompute the token cap as twice the new measurement, rounded up the same way, and update B_run tokens.

## 2. Model checks

In the tiny run, 11 of 12 model checks failed, and the inner loop saved nothing. From the M6 logs (`$ROOT/m6-runs/`), count the failures by cause: invalid output, the 5% reproducibility re-run, leakage, import, or a raise in fit or predict. A cause in the harness, the contract, the data slicing, or the sandbox is a bug. Fix it with a unit test on a synthetic series. A cause inside the model L1 wrote stays a failure and is counted.

If you fix a harness bug, rerun one full inner loop, same framework and settings as the 19480 measurement, and replace Tok_L1 with that result. Then recompute the token cap. If the failures are in the model, Tok_L1 stays 19480 and the inner loop is not rerun.

## 3. GIOS, and the per-task times

GIOS raised ValueError during the 5-task score. GIOS is a fold-1 training task. Find the cause. If it is the harness or the data path (missing values, the omitted-lag rule, hourly stride, dtype), fix it with a synthetic test. If it is the framework's own code, it stays a failure and the report says so.

Rerun the 5-task score once, after any fix from step 2 or step 3, using the instrumented `smoke/eval_cost.py` on this branch. Log, per task, wall-clock, CPU core-seconds, GPU-seconds, and whether it scored. Do not print series values. e stays 0 unless this rerun uses the GPU. If it does, report the new e beside 0. Do not rescale the old 0. Set the wall-clock guard from this log's median per-task wall. Do not use 67.81 s. Do not multiply 2026.55 by 3.

## 4. Does R = 8 fit?

Replace the B.6 conclusion that R = 8 finishes, and the "largest R that fits is 8" sentence. That fit used 0 GPU-hours and a wall-clock taken from the 67.81 s inner loop. Scoring time was left out, and CPU was left out.

Recompute from the per-run costs and the machine you just recorded. The search window is 9–16 Dec and the test phase is 17–18 Dec. The end date stays 19 Dec 2026. Search L1 runs are 5940 × R (3 arms, 3 folds, n = 4, S = 3, I = 10, 5 + 5 tasks). Test-phase L1 runs are about 7000 × R / 8. Check three limits and take the tightest:

- CPU core-seconds per L1 run, against the cores nproc and the cgroup actually grant, over 9–18 Dec.
- LLM calls at 35 in parallel, using the inner-loop wall plus the per-task scoring wall. Do not reuse the 29-hour figure.
- GPU-hours, using the GPU count nvidia-smi reports. Eight GPUs enter here. They do not add cores.

Report the largest R that fits, from the floor 3 to the target 8. Do not hash the plan. Do not change S or I. If the three limits disagree, the smallest R is the one recorded.

## Report

Update `smoke/smoke_report.md` so it no longer says M6 is not done. Conclusion first: the caps, B_run, the wall-clock guard, whether GIOS scores, the failure counts by cause, and the largest R that fits, with the cores and GPU count used. Scores, counts, and hashes only.

In `milestones.md`, add a closeout record with the commit and the same numbers. Update the status line. Seed noise stays open. S stays 3, I stays 10, the floor stays 3, the end date stays 19 Dec 2026.

## When to stop and ask Tim

Only these.

- `sudo -n` fails. Print the exact command for Tim to run on the container, and continue the work that does not need root.
- A fix would change a protocol rule rather than a bug in its implementation.
- The instrumented rerun cannot log a per-task wall-clock, so the guard cannot be set.
