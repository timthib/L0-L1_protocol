You are running milestone M7, the pilot. Read `milestones.md` (the status line, the M6 records of 1 and 2 Dec, and M7) and, in `methodology.md`, "Smoke test" (the sizing sequence, step 2 and step 3), "The framework score J_sel", "Steps 5 to 7", B.1, B.2 (folds), and B.6. Then read `smoke/smoke_report.md`. Work from `origin/main` at `b3543bc` or later. The decisions below are already made. Do not reopen them, and do not stop to ask which option to take.

## Where you are

You work inside the lab's LXC container, as Tim's user. Reach it with `ssh nics`. Do not run server paths on the laptop.

```
ROOT=/share/timotheethibault-local/l0l1
PILOT=$ROOT/m7-pilot        new, mode 700, not in git
```

M6 is done. Measured, and not to be rerun:

- Tok_L1 = 19480 tokens: one full inner loop, `adaptive_ensemble`, ARXIV, seed 101, T_1 = 6.
- e = 0 GPU-minutes: `adaptive_ensemble`, seed 101, across ARXIV, ENERGINET, GIOS, TREASURY, and ZENODO. CPU core-seconds 3263.82 for those 5 tasks. Harness CPU 2.72 s. Wall-clock 2026.55 s. GIOS raised ValueError and did not score.
- Parallelism is 35 LLM calls. cpu.max holds each L1 scope to 2 cores. The sandbox, the kill path, and the registry lookups pass.
- SD_seed = 0.001888 on ARXIV and ZENODO at S = 3. There is no MDE yet. The pilot sets it.
- S = 3, I = 10, target R = 8, floor R = 3. The end date is 19 Dec 2026.

The pilot, from the methodology: fold 1, about 5 L0 runs and about 5 independent-sampling runs, scored only on T_train with J_sel. It never uses T_eval or D0, and it is discarded afterwards. It estimates σ_Δ, SD_run, and SD_seed, and it runs the signal check. MDE = 0.65 σ_Δ. Both gates must pass before M8. Neither may be waived.

## Hard rules

- Never install or upgrade NVIDIA or CUDA drivers. Never `apt-get upgrade`, `full-upgrade`, or `dist-upgrade`. Do not modify the kernel.
- New files go on `/share/timotheethibault-local`.
- Never write the API key, passwords, or private keys into the repo, logs, or reports. Do not print the key.
- Use the Singapore key until China finishes identity verification. `$ROOT/.env` sets `DASHSCOPE_API_KEY` and `DASHSCOPE_BASE_URL=https://dashscope-intl.aliyuncs.com/compatible-mode/v1`, with no spaces around `=`. `DASHSCOPE_API_KEY_CHINA` stays unused. Source the whole file before starting the gateway: `set -a; source "$ROOT/.env"; set +a`. Do not send the Singapore key to `dashscope.aliyuncs.com`. The model id stays `deepseek-v4-flash-0731`. If something is already listening on port 8787, restart it after sourcing `.env`. A running gateway keeps the key and the host it was started with. Off-peak and cache are in `AGENT_GPU_GUIDE.md` section 2a.
- Fold 1: T_train is group A (ARXIV, ENERGINET, GIOS, TREASURY, ZENODO). Group B (T_eval) and group C (T_test) are not run, scored, read, or listed. There is no election in the pilot.
- Do not print, plot, or summarise series values from any window. Scores, counts, missingness, and hashes are allowed. Never open D0.
- Do not edit `analysis/`. Import from it. It is hashed in M8.
- Do not write or hash `test_plan.md`. That is M8. Do not mark M0 done.
- Do not push. Do not merge. Commit on a new branch `m7-pilot` from `origin/main`.
- Keep the pilot registry. Do not delete it. "Discarded" means that no pilot number enters a test in the paper.

## Before any pilot run

### 1. The caps the search will use

The pilot runs under the caps that M8 will hash. Otherwise its noise estimates do not carry over. The M6 caps cannot be used as they stand. A token cap equal to the single measurement of 19480 would cut off about half of all runs. A GPU cap of 0 GPU-seconds forbids every torch model, which changes the search space, and the pilot may not change the space. The CPU cap of 3263.82 core-seconds was measured over 5 L1 runs and is not the cost of one. The rule: a cap is twice the measured cost per L1 run. The GPU cap comes from the planning e.

| Per L1 run | Cap |
| --- | --- |
| LLM tokens | 40,000 (2 × 19480, rounded up) |
| GPU-seconds | 36 (planning e = 3 GPU-minutes over 5 tasks) |
| CPU core-seconds | 1,306 (2 × 3263.82 / 5) |
| Wall-clock hang guard | 3 × the median wall-clock per task in the 2 Dec 5-task log. The guard catches hangs. It is not a cost. |

B_run, for a whole run, is the per-L1 caps times the provisioned L1 runs at the planning n = 4: I · n · S · |T_train| + n_E · S · |T_eval| = 10 · 4 · 3 · 5 + 4 · 3 · 5 = 660 L1 runs. Add 100,000 L0 tokens, which is about twice the M4 L0 spend per iteration times I. So B_run is 26,500,000 tokens, 23,760 GPU-seconds, and 861,960 CPU core-seconds. If L0 picks n = 6, the run reaches B_run before I = 10. That is intended, because budgets are matched in cost, not in iterations. Put these values into `arms/driver.py`, replacing `TOKEN_CAP`, `GPU_CAP`, `CPU_CAP`, and `N_E = 2` with values read from one config file, `pilot/caps.yaml`. The search reads the same file. Replace the "Caps for one L1 run" line in B.6 with this table and the B_run line. That is the only B.6 edit before the pilot.

### 2. Why the model checks fail

In M6, 11 of 12 tiny-run models failed the model check, and every check failed in the inner loop. If that rate holds, almost every J_sel is −log 2, and the pilot measures the noise of failures. From the M6 logs, count the failures by cause: invalid output, the 5% reproducibility re-run, leakage, import, or a raise in `fit` or `predict`. Report the counts. A cause in the harness, the contract, the data slicing, or the sandbox is a bug. Fix it with a unit test on a synthetic series. A cause inside the model L1 wrote is data. It stays a failure and is counted.

### 3. GIOS

GIOS raised ValueError in the 5-task evaluation. GIOS is a T_train task in fold 1. Find where the raise comes from. If it comes from the harness or the data path (missing values, the omitted-lag rule, hourly stride, dtype), fix it with a synthetic test. If it comes from the framework's own code, it stays a failure, and the report says so. Rerun the 5-task evaluation once after the fixes. Record GPU-seconds, CPU core-seconds, and wall-clock per task, and whether each task scored. Do not rescale e. e stays 0 unless this rerun uses the GPU, in which case report the new value beside it.

### 4. Write the pilot analysis before the pilot runs

Write `pilot/pilot_stats.py` and test it on a synthetic registry from `analysis/synthetic.py`, or on `$ROOT/m5-synthetic/`. Commit it, and write its SHA-256 into `pilot/pilot_report.md` before the first pilot run starts. The definitions are fixed here:

- **Run score per cluster.** For each run, take the framework that the arm ranks first by J_sel on T_train among the frameworks it would hand over: for L0, its last-iteration frameworks; for independent sampling, the top n_E of everything it evaluated. Its value for cluster g is that task's term in J_sel: the median over seeds of the mean over checkpoints of s on D1_score. Each cluster in the locked bank has one task.
- **σ_Δ.** Pair L0 run r with independent-sampling run r. d(g, r) = L0 score minus IS score. D(g) is the mean over pairs. σ_Δ is the SD of D(g) over the 5 clusters. Also report the SD over all (g, r) pairs. MDE = 0.65 σ_Δ.
- **SD_run.** For each arm and cluster, the SD of the run score across runs. Pool over clusters and arms as the root mean of the variances. Report the per-arm values too.
- **SD_seed.** For each run's top framework and each task, the SD across the S seeds of the seed-level score (mean over checkpoints). Pool as above.
- **Signal check.** For each L0 iteration with n ≥ 2, the SD across its frameworks of J_sel on T_train. Take the median over iterations and runs. Divide it by the pooled across-seed SD of a framework's J_sel. There is **signal** if the ratio is at least 2, and **no signal** otherwise. This line is fixed before the pilot runs.
- **Gates.** Seeds pass if SD_seed ≤ MDE/2. Runs pass if SD_run / √R ≤ MDE/2 at R = 8. If the R gate fails, the needed R is ⌈(2 · SD_run / MDE)²⌉. Raise R before S.
- **Failure rate.** The share of L1 runs with no valid model at any checkpoint, per arm and per task.

### 5. Seeds and the schedule

Use pilot seeds from a range that the search will not use. Record the range in the report. Runs are paired by shared seeds, as in the search.

e is 0, so the pilot does not need four GPUs. Start it as soon as steps 1 to 4 are committed, on the one free GPU. Do not wait for 7 Dec. Check which GPUs are occupied at start and record that.

## The pilot

Five L0 runs on fold 1, concurrently, at I = 10, S = 3, with LLM parallelism 35. When L0 run r finishes, start independent-sampling run r. It spends what L0 run r spent, on each of the three resources separately. No-feedback is not in the pilot. Write everything to `$PILOT/registry`. Run the M5 status view on the live feed, which keeps only T_train, and check it at least twice a day.

Log, per L1 run: tokens, GPU-seconds, CPU core-seconds, harness CPU, wall-clock, and the cause of any failure. Log, per outer run: the iterations completed, the stop reason (I, B_run, or an L0 stop), and the spend on each resource.

## After the pilot

Run `pilot/pilot_stats.py` at the hash recorded before the pilot. Do not edit it after seeing the pilot's output. A bug found afterwards goes into a new file, and the report shows both outputs.

Then recompute what fits by 19 Dec 2026, from the pilot's own measurements and not from the M6 inner loop alone. The search is 9 to 16 Dec and the test phase 17 to 18 Dec. Check three limits and take the tightest: CPU core-seconds per L1 run against the container's cores (`nproc`, and the cores the cgroup actually grants), LLM calls at 35 in parallel, and GPU-hours. Report the largest R that fits, between the floor of 3 and the target of 8.

Set R and S by the methodology's step 3: the larger of R = 8 and the needed R, if it fits. If it does not fit, stop (see below). Raise S only if the seed gate fails, then remeasure SD_seed with the extra seeds on the same top frameworks.

## Report

Write `pilot/pilot_report.md`, with the conclusion first: R, S, the signal reading, and whether both gates pass. Include σ_Δ, MDE, SD_run, SD_seed, and the signal ratio, each with its inputs. Note that σ_Δ comes from 5 clusters and is a crude estimate. The rule does not change because of that. Then: the stats script hash, the caps and B_run, the failure counts by cause before and after the step 2 fixes, the GIOS finding, the throughput, the largest R that fits, and the seed range. Scores only, no series values.

Record S, R, and the signal reading in the methodology's pilot step as one dated line ("Recorded before the hash"). If R or S changed, update the B.6 setting row and the schedule. No other methodology edit. Add an M7 record to `milestones.md` with the commit and the same numbers.

## When to stop and ask Tim

Only these. Everything else you finish yourself.

- `sudo -n` fails. Print the exact command for Tim to run on the container, and continue the work that does not need root.
- After the first outer iteration of all 5 L0 runs, more than half of the L1 runs have no valid model. Stop launching, and report the failure counts by cause.
- σ_Δ is 0 or undefined, so the MDE is 0.
- The gates need an R or an S that does not fit by 19 Dec 2026. Report the needed values and the largest R that fits. Do not waive a gate, and do not drop a task.
- The API error rate stays above 5% for more than 30 minutes.
- A fix would change a protocol rule rather than a bug in its implementation.
