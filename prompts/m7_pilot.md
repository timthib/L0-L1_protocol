You are running milestone M7 (Pilot). Do not start M8. Do not hash a test plan. Do not start the search. Read `milestones.md` (the status line, the M6 closeout, and M7) and, in `methodology.md`, the Smoke-test follow-on steps for the pilot, B.6, and the power / MDE wording. Then read `smoke/smoke_report.md`. M6 is merged. The decisions below are already made. Do not reopen them, and do not stop to ask which option to take.

## Decided on 3 Dec

Tim will run the experiment before 9 Dec 2026. R stays 8. S starts at 3. I stays 10. The floor stays 3. The end date stays 19 Dec 2026. The test phase stays 17–18 Dec.

M6 recorded that the largest R that fits is 6. That fit assumed the search occupies only 9–16 Dec (192 hours). At the measured wall, 35 calls in parallel, R = 7 needs 196.4 search hours and misses that window. R = 8 needs 224.5 search hours and 33.1 test hours. The test window holds 33.1 hours. The 192-hour window does not hold 224.5. That start date is withdrawn. Do not adopt 6. Do not recompute a smaller R. Do not edit the M6 cost table.

One L1 run's wall in that arithmetic is the inner-loop wall, 193.803 s, plus the mean per-task scoring wall, 401.354 s. Search L1 runs are 5940 × R. Test-phase L1 runs are 7000 × R / 8. Leave those inputs alone.

A search of 224.5 hours finishes before 17 Dec only if it starts by about 15:30 on 7 Dec, on the same calendar as the 9–16 Dec window, and nothing else is using the 35-wide gate. The pilot uses that same gate, so it has to finish before the search starts. If the pilot cannot finish in time for that start, stop and ask Tim. Do not lower R to make room.

## Where you are

Reach the lab with `ssh nics`. Do not run server paths only on the cloud VM.

```
ROOT=/share/timotheethibault-local/l0l1
```

Branch from `origin/main` (M6 is merged at `75c9622`). Do not continue `cursor/m6-close-b47b`.

Use the M6 caps. Do not remeasure them unless a pilot run proves a harness bug.

| Per L1 run | Cap |
| --- | --- |
| LLM tokens | 62000 |
| GPU-seconds | 72 |
| CPU core-seconds | 1306 |
| Wall-clock hang guard | 380.218 s |

B_run at n = n_E = 4 is 41020000 tokens, 47520 GPU-seconds, and 861960 CPU core-seconds. Tok_L1 is 30904. e is 0 GPU-minutes. Parallelism stays 35. n_E stays 4.

## Hard rules

- Never install or upgrade NVIDIA or CUDA drivers. Never apt-get upgrade, full-upgrade, or dist-upgrade. Do not modify the kernel.
- New files go on `/share/timotheethibault-local`.
- Never write the API key, passwords, or private keys into the repo, logs, or reports. `DASHSCOPE_API_KEY` is in `$ROOT/.env`. Source it. Do not print it. Do not print `NICS_SSH_PRIVATE_KEY`.
- Do not print, plot, or summarise series values. Scores, counts, missingness, error class names, and hashes are allowed. Never open D0. Never read T_eval or D0 series for the pilot.
- Do not edit `analysis/` beyond what the pilot report needs to call. Do not write or hash `test_plan.md`. Do not mark M0 done. Do not start the search. Do not install LightGBM.
- Commit on the new branch. Push when the pilot report is done.

## What to run

One fold. Fold 1: group A is T_train (ARXIV, ENERGINET, GIOS, TREASURY, ZENODO). About 5 L0 runs and 5 independent-sampling runs, paired by run. Independent sampling spends the paired L0 run's tokens, GPU-seconds, and CPU core-seconds. It does not match on iteration count.

Score on T_train only, with J_sel. The pilot never uses T_eval or D0. Discard the registries afterwards. They are not the experiment. Write them under `$ROOT/m7-runs/`. Do not copy them into a search registry.

Use the real L0 and the real L1 inner loop, the one M6 measured, with `L1_COMPLETION_TOKENS = 4096`. Do not use `agents/scripted_l1.py`. Do not use the M4 tiny run (one task, n = 2, S = 1, 20 calls). If the full outer loop is not wired for five tasks, build the pilot runner on the harness and that inner loop. Do not change a protocol rule to make the runner shorter. I stays 10, n stays 4, S starts at 3.

Run as uid 999, through the gateway on the container. The caps and the hang guard apply. A framework that fails its check is a model failure and is counted. GIOS raised ValueError in the smoke test because that framework's Ridge fit rejects NaN. The harness passes missing values through. The same failure in a pilot framework stays a model failure. Do not change the harness to make GIOS score.

At this loop the pilot is about 600 L1 runs per arm-run, about 6000 L1 runs in total, about 28 hours at 35 in parallel. That figure is the size of the run. It is not a cap. Do not shrink I, n, or S to shorten it.

## What to estimate

On T_train, cluster by cluster. Each of these five tasks is its own cluster.

- σ_Δ, the standard deviation of the cluster-level paired differences, L0 minus independent sampling, on J_sel. MDE = 0.65 × σ_Δ, in the pilot's units.
- SD_seed, the standard deviation across seeds of the cluster-level score. Do not reuse 0.001888. That figure had no MDE.
- SD_run, the standard deviation of a cluster-level score across runs.
- The signal check: the spread of J_sel on T_train between frameworks of one iteration, against the spread of the same framework across seeds.

The pilot may not change the metric, the space, the direction, or the arms.

## Gates

- Seeds: SD_seed ≤ MDE/2. If it fails, stop and ask Tim before raising S. Do not lower R to pay for a higher S. Do not waive the gate.
- Runs: SD_run / √8 ≤ MDE/2. The planned R in that line is 8. If it fails, stop and ask Tim. Do not raise R. Do not lower R. Do not waive the gate.
- Signal: if the between-framework spread is not clearly larger than the across-seed spread, record that a null RQ1 is expected and B.7 (2) leads the paper. Do not change the claim. Do not hash the plan.

## Report

`pilot/pilot_report.md`, conclusion first: S, R = 8, MDE, SD_seed, SD_run, whether each gate passes, the signal reading, and that the search starts before 9 Dec 2026. Scores, counts, and hashes only.

In `milestones.md`, add the M7 record and update the status line. Planned R is 8. The 9 Dec search start is withdrawn. The end date stays 19 Dec 2026. Seed noise is closed by this pilot, or it stays open if you stopped to ask. Do not mark M8 done.

In `methodology.md` B.6, add one dated paragraph after the 3 Dec fit: on 3 Dec Tim decided the search may start before 9 Dec 2026, so the planned R stays 8. Leave the 9–16 Dec arithmetic in place. It is the measurement under a start date that is no longer the plan. Do not delete it, and do not replace the measured costs.

## When to stop and ask Tim

Only these.

- `sudo -n` fails. Print the exact command, and continue the work that does not need root.
- The seed gate or the run gate fails.
- The pilot cannot finish before a search start that still leaves 224.5 hours before 17 Dec.
- The pilot cannot score on T_train without reading D0 or T_eval.
- A fix would change a protocol rule rather than a bug in its implementation.
