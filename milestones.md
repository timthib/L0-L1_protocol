# Milestones: from the validated methodology to frozen results

Status on 4 Dec 2026 (evening CST). M1–M6 are done. M6 closed at `2971f07`. M7 initial pilot merged (`#14`): five L0 and five independent-sampling runs on fold 1 T_train; summary at `/share/timotheethibault-local/l0l1/m7-runs/pilot_summary.json`. **Seed gate failed** at **S = 3** (SD_seed > MDE/2); **run gate passed**. Tim approved **incremental seed remeasure** (one new seed per pass, max **S = 6**; seeds **404, 505, 606** after **101, 202, 303**). Branch `cursor/m7-seed-chain-732d` (`#15`): `pilot/archive.py`, `pilot/seed_extend.py`, `pilot/m7_seed_chain.sh`, runner `--preserve-runs`. On **nics**, tmux **`m7-seed-22`** runs the chain from **22:00 CST 4 Dec** (`m7-runs/seed_chain.log`). The first pilot **discarded framework trees** with no `m7-runs/archive/`; the chain may **re-run pilot S = 3 once** with archive kept, then extend seeds only. **M7 not closed** until gates pass with final **S**. **M8 / search not started.** M0's text is committed; the `methodology-v1` tag does not exist, so M0 is not done. Cloud Agents: `ssh nics`. End **19 Dec 2026** unchanged. Planned **R = 8**, floor **R = 3**; largest R that fits on wall arithmetic is still **6**. Target venue ICML 2027.

## Done by 30 Nov

Counts, timestamps, missingness, and hashes only. No series values.

**M0.** The methodology text is committed. The `methodology-v1` tag does not exist, so M0 is not done.

**M1, branch `m1-risk-probes`, `7715a78`.** Realistic calls hold at 35 at a time. 50 parallel failed the 5% line, so the plan uses 35. The firewall printed `firewall_apply_ok uid=999 port=8787`. `07_sandbox_checks.sh` printed `RESULT sandbox_checks=PASS`. `MemoryMax=4G` is set on a `systemd-run --user` scope. CPU core-seconds come from that scope's `cpu.stat`. `cpu.max` is not delegated. The tree cap is the supervisor in `wt-m1/setup/probes/05_cpu_fallback.py`: it remembers every descendant and kills by pid. `prlimit` alone does not cap a tree, and `killpg` misses a `setpgrp` child. The 2-core allotment is `taskset` / `sched_setaffinity`. A child can widen its own affinity. GPU-seconds are samples of `utilization.gpu` on a GPU this container is not sharing. Per-process GPU time does not exist here. GPU 1 was occupied during the probes.

**M2, branch `m2-data-snapshot`, `54b297d`.** All 15 tasks are kept. The manifest SHA-256 is `315573808b08713be8f8bf92593f9a76f4ddf8d617ec05b949a5e854bd736594`. FluNet's D1_sel count is 21. It is not a drop. Scored origins, D1_eval / D1_sel / D1_score, and D0: hourly 37 / 27 / 27 and 12; daily 35 / 26 / 26 and 12; TREASURY 22 / 16 / 17 and 12; BFE 26 / 19 / 19 and 12; FLUNET 30 / 21 / 29 and 12. The raw files and the parquet snapshot are not in git.

**M3.** `98eefd7` on `m3-harness`, then the fix `3866aaa` on `m3-harness-fix`, then the methodology commit `f5d718a`. Twenty-three protocol tests pass. The HW-1 hash is `35839c6a52a3632060670dbaf9c409c7e9cc1d46e3b2684012e679d054c7c8cf`, not `8769ff1a…`. The registry reloads. Calendar columns follow the origin timestamp. HW-1 iterations 5 and 6 build the median of the D1_eval top 3. A run with no completed iteration has one failure score, −log 2.

**M4, branch `m4-agents`, `89e0a30`.** One tiny run of each arm, on a synthetic series with ARXIV's shape (daily, H = 7, m = 7). One outer iteration, n = 2, S = 1. The snapshot was not read. Each arm elected a framework and wrote a run-local registry under `/share/timotheethibault-local/l0l1/m4-runs/`. The tool process ran as uid 999. Sixteen arm tests pass. The no-feedback harness report has no score line. `framework.run` was stored and not executed: the L1 of this run is scripted and submits seasonal naive, so the L0 scores are 0. scipy, scikit-learn, statsmodels, and LightGBM do not import for uid 999. LightGBM stays uninstalled.

**M5, branch `m5-analysis`, `4a1fbe7`.** Analysis is `analysis/`. The status page is `monitor/`. The methodology was not edited, and M4 was not rerun. The snapshot was not opened. Synthetic registries use the harness schema, with identity written at save time. They live at `/share/timotheethibault-local/l0l1/m5-synthetic/` and are not in git. `effect` and `null` are mode 700, about 30M each. `ops` is the run registry the page reads.

On the planted effect, L0 minus independent sampling, the mean of D(g) is 0.375. The cluster interval and the two-level interval are both [0.375, 0.375]. The sign-flip p is 1/32768. All 15 clusters are above 0. The folds agree. RQ1 is settled on that synthetic registry. J₀ is 0.5 and P is 0.75.

The planted null is not rejected, in two places. On the effect registry the secondary comparison is all zeros: the sign-flip p is 1, the Holm p is 1, and the one-sided upper bound is below δ = log 1.05. The primary test is not in that family. On the null registry the primary sign-flip p is 12952/32768. The interval includes 0. ZENODO has D(g) = 0 and stays in. The three folds do not agree in sign, so the pooled result is not a result.

The status page ran as uid 999. That user cannot read `m5-synthetic/effect` or `snapshot/harness_only`. The page shows progress, budget against the caps, the failure rate, and API errors. A task-bank record is refused.

`methodology.md` is the reference. Section names below (B.6, "Smoke test", etc.) point into it. Where this file simplifies, the methodology wins.

Each milestone states:
- **Goal**: what is true once it is done.
- **Why**: what goes wrong without it.
- **Work**: what has to be built or run.
- **Gate**: the check that must pass before anything that depends on it starts.
- **Output**: the files or artifacts it leaves behind.
- **Depends on**: which milestones must be done first.

```mermaid
flowchart LR
    M0[M0 Freeze method] --> M1[M1 Risk probes]
    M0 --> M2[M2 Data snapshot]
    M1 --> M3[M3 Harness]
    M2 --> M3
    M1 --> M4[M4 Agents and arms]
    M3 --> M6[M6 Smoke test]
    M4 --> M6
    M5[M5 Analysis code and status view] --> M8
    M6 --> M7[M7 Pilot]
    M7 --> M8[M8 Hash test plan]
    M8 --> M9[M9 Search]
    M9 --> M10[M10 Freeze and retrieval check]
    M10 --> M11[M11 Test phase]
    M11 --> M12[M12 Read and write]
```

## Calendar

| Dates | Milestone | GPUs | Gate in one line |
| --- | --- | --- | --- |
| 28 Nov | M0 Freeze the method | – | Methodology committed and tagged |
| 28–29 Nov | M1 Risk probes | 1 | ~50 parallel LLM calls work; sandbox holds |
| 28 Nov – 1 Dec | M2 Data snapshot | – | ≥ 10 origins in D1_sel per kept task; snapshot hashed |
| 29 Nov – 5 Dec | M3 Harness | 1 | One unit test per protocol rule, all passing |
| 29 Nov – 5 Dec | M4 Agents and arms | 1 | One tiny run of each arm, end to end |
| 29 Nov – 6 Dec | M5 Analysis code, status view | – | Analysis runs on a synthetic registry |
| 5–6 Dec | M6 Smoke test | 1 | All 14 rows pass; real costs replace planning values |
| 7–8 Dec | M7 Pilot | 4 | Seed and run noise gates pass at the chosen S and R |
| 9 Dec | M8 Hash the test plan | – | Plan and analysis code hashed |
| 9–16 Dec | M9 Search | 4 | 3 arms × 3 folds × R runs finished |
| 17 Dec | M10 Freeze and retrieval check | – | Every lookup succeeds and its hash matches |
| 17–18 Dec | M11 Test phase | 4 | D0 scored in one batch |
| 19 Dec → | M12 Read and write | – | Submission |

M1 and M2 run in parallel. M3 and M4 are the critical path: if they slip past 5 Dec, the smoke test eats into the 4-GPU window.

**GPU access ends 25 Dec 2026 (recorded 5 Dec).** Every step that needs the lab machines (pilot seeds, M9 search, M11 test phase, and any rerun) must finish on the server by 25 Dec. After that date there is no GPU or lab CPU time. The freeze stays 19 Dec, so 20–25 Dec is the only slack for reruns. Copy the full registry off the server before 25 Dec.

---

## M0 · Freeze the method (28 Nov)

**Goal.** One fixed, versioned methodology that every later step points to.

**Why.** The test plan (M8) and the paper both cite the methodology. If the text keeps moving, nobody can say which version a run followed.

**Work.** Commit `methodology.md` with the 28 Nov updates. Tag the commit, for example `methodology-v1`. Clone the repository onto the server's private local disk.

**Gate.** The tag exists, and the server clone is at that commit.

**Record, 29 Nov.** The text is committed. The `methodology-v1` tag does not exist, so M0 is not done.

**Output.** A git tag. The repository at `/share/<USERNAME>-local/l0l1/repo`.

**Depends on.** Nothing.

---

## M1 · Check the biggest risks first (28–29 Nov)

**Goal.** Know, before building anything, whether the machine, the LLM endpoint and the sandbox can support the plan.

**Why.** Three things could break the schedule and would be found too late if we built first:
- the LLM endpoint may not sustain ~50 parallel calls from the lab network;
- the LXC container may not allow per-run CPU limits (cgroups) or per-user firewall rules;
- the pinned snapshot may be unavailable, or may not report tokens.

Each one is cheap to test now and expensive to discover on 6 Dec.

**Work.**
1. **Container inventory:** OS, GPUs, driver, cores, RAM, disk paths and free space, sudo.
2. **LLM endpoint** (Model Studio, Singapore, `deepseek-v4-flash-0731`):
   - one call;
   - token usage reported per call;
   - whether the `seed` and `temperature` parameters are accepted;
   - a concurrency ramp at 1, 10, 25, 50 and 75 parallel calls, with latency p50/p95, error rate and rate-limit responses.
3. **Resource limits:** can each L1 run get its own cgroup with `cpu.max`, `memory.max` and a readable `cpu.stat`? If not, does the fallback work (`prlimit` + `psutil` + `taskset`)? Can GPU time be measured per process?
4. **Sandbox:**
   - create the agent user and the harness user;
   - check that the agent user cannot read the harness directory and cannot reach the internet except the LLM endpoint;
   - check that it can write only to its own work directory.
5. **A report** with go / no-go per item and the measured numbers.

**Gate.**
- About 50 parallel calls succeed at usable latency.
- Token counts are available per call.
- One CPU-limit method works.
- The sandbox probe passes all three checks (no hidden data, no network except the endpoint, no writes outside the work directory).

If parallelism fails, the schedule and R are revised now, not after the pilot.

**Record, 29 Nov.** Done at `7715a78`. Realistic calls hold at 35. The firewall printed `firewall_apply_ok uid=999 port=8787`. `07_sandbox_checks.sh` printed `RESULT sandbox_checks=PASS`. See "Done by 29 Nov".

**Output.** `setup/risk_probe_report.md`, probe scripts in `setup/probes/`, the two Linux users and the firewall or proxy rule, left in place for M3 and M4.

**Depends on.** M0 (repository on the server).

---

## M2 · Data snapshot (28 Nov – 1 Dec)

**Goal.** The 15 series downloaded, cleaned by the fixed series rules, cut into windows, hashed, and stored so that the agents can read only what they are allowed to read.

**Why.** Every score in the study depends on these files. If they change after the hash, the seal is meaningless. The windows decide what each actor sees, so they must be computed once, by code, from the rules in the methodology.

**Work.**
1. Download each series from its source, from its D1 start date to 30 Jun 2026. Record the URL, the download date and the raw file hashes.
2. Apply the series rules:
   - structural gaps stay missing, never zero;
   - FLUNET 2020-W10 to 2021-W26 is a declared disruption period (kept as history, not scored).
3. Cut D1 into D1_train / D1_eval / D1_sel / D1_score (50 / 20 / 15 / 15, gaps of H between them). Fix D0 from 1 Jul 2025 to 30 Jun 2026.
4. Compute the forecast origins per window (stride H; hourly stride 120 h at 00:00; 12 monthly origins in D0). Compare the counts with the origins table in the methodology.
5. Compute the MASE scale on D1_train (m by frequency, with the fallbacks to m = 1). Write the drop list.
6. Write two views:
   - agent-visible: data up to the end of D1_eval only;
   - harness-only: the full series, including D1_sel, D1_score and D0.
7. Write a manifest with the SHA-256 of every file, and hash the manifest.

**Seal discipline.** The agent building the snapshot handles D0 values but must never print, plot or summarise them. It reports only counts, missingness and hashes.

**Gate.**
- At least 10 origins in D1_sel for every kept task.
- D0 has 12 complete origins for every kept task.
- Origin counts are within tolerance of the methodology's table.
- The drop list is written.
- The manifest is hashed.

**Record, 29 Nov.** Done at `54b297d`. All 15 tasks are kept. FluNet's D1_sel count is 21. It is not a drop. Hourly scored origins are 37 / 27 / 27 and D0 is 12. Daily are 35 / 26 / 26 and 12. TREASURY is 22 / 16 / 17 and 12. BFE is 26 / 19 / 19 and 12. FLUNET is 30 / 21 / 29 and 12. See "Done by 29 Nov".

**Output.** `data/` code in the repository (committed). The snapshot on the server under `/share/<USERNAME>-local/l0l1/data/` (not committed). `data_report.md` with counts, decisions and hashes.

**Depends on.** M0. It runs in parallel with M1. M1 later moves the snapshot to its final owners and permissions.

---

## M3 · The harness (29 Nov – 5 Dec)

**Goal.** The plain-code referee that makes the results trustworthy, implemented and unit-tested.

**Why.** The claim is only as strong as the harness. Every protocol rule (windows, selection, scoring, failure values, checkpoints, hand-over, election, ties, budget caps) lives here. A bug found during the search costs the whole run.

**Work.**
- The model contract: `fit(history)` and `predict(history, origin)`, with the harness controlling every slice of data passed in.
- Refit once per window, roll forward over the origins.
- Scoring: s = −log(MASE / MASE_naive), with the failure value −log 2.
- The three checks before scoring: valid output, the 5% reproducibility re-run, no leakage.
- Checkpoints by iteration count: the first, the last and 3 evenly spaced, or all iterations if fewer than 5. Best-so-far selection on D1_sel, scoring on D1_score.
- J_sel and its diagnostics, the hand-over of the top n_E, the election on T_eval with the tie-breaks.
- Budget enforcement on three resources (LLM tokens, GPU-seconds, CPU core-seconds), using the method M1 validated.
- The registry: identity written at save time, plus the retrieval API.
- The gradient-boosting reference with its fixed grid, and HW-1. HW-1 must be hashed before the pilot.

**Gate.**
- One unit test per protocol rule, all passing. That includes the checkpoint rule (6 iterations → 1, 2, 4, 5, 6; 3 iterations → 1, 2, 3), ties within 1e-6, the failure value, the reproducibility rule and the hand-over ranking.
- Seasonal naive scores 0 on every task.

**Output.** `harness/` in the repository, its tests, HW-1 hashed.

**Depends on.** M1 (limit method, users), M2 (windows and data layout).

**Record, 29 Nov.** Done. `98eefd7`, then the fix `3866aaa`, then the methodology commit `f5d718a`. Twenty-three protocol tests pass. The HW-1 hash is `35839c6a52a3632060670dbaf9c409c7e9cc1d46e3b2684012e679d054c7c8cf`, not `8769ff1a…`. The registry reloads. Calendar columns follow the origin timestamp. HW-1 iterations 5 and 6 build the median of the D1_eval top 3. A run with no completed iteration has one failure score, −log 2.

---

## M4 · The agents and the three arms (29 Nov – 5 Dec)

**Goal.** L0 and L1 working through the fixed agents' interface, and the three arm drivers producing frameworks under equal cost.

**Why.** This is the largest piece of engineering and the one most likely to slip. The arms must differ only in what B.1 declares: scores removed for no-feedback; history and scores removed for independent sampling.

**Work.**
- **L1's tool loop:** the sandboxed Python with the pinned libraries, the three data calls, `submit_model`, and the limits (30 tool calls per iteration, 10 minutes per fit).
- **L0's loop:** the shared starting context, the frameworks it writes (`framework.py`, prompts, `config.yaml`), the report built from T_train results only, and its final report.
- **No-feedback driver:** the same loop, with every score removed from the report.
- **Independent sampling driver:** fresh frameworks from the same starting context, until the paired L0 run's spent cost (all three resources) is reached.
- **LLM gateway:** all calls go through one gateway that counts tokens per run, which is where the token cap is enforced.

**Gate.**
- One tiny run of each arm completes end to end and writes to the registry.
- The no-feedback report contains no score (checked by a test, not by eye).

**Output.** `agents/` and `arms/` in the repository.

**Depends on.** M1 (endpoint, sandbox, gateway feasibility). Its integration with M3 happens in M6.

**Record, 30 Nov.** Done, with the limits below. Branch `m4-agents` at `89e0a30` (the agents landed in `f685172`; this commit scores only complete frameworks and elects the earlier one on a tie). The run is not in git. It lives in `/share/timotheethibault-local/l0l1/m4-runs/`.

The gateway is DashScope, model `deepseek-v4-flash-0731`. L0 spent 4,673 tokens, 0 GPU-seconds, and 0.110 CPU core-seconds, and elected `adaptive_ensemble` (`a552d0b8ef3ae3b9fc9e9bbd0560ba230f70f663a703c1f555d81b15f65edf40`). No-feedback spent 5,365 tokens and elected `adaptive_ensemble` (`b9aa823529f3775250e44dd3f64de6f3157ec151f5876e57692b716a458e8899`). Independent sampling drew until each of the three resources had reached that L0 spend, then wrote its own final report: 8,468 tokens, 0 GPU-seconds, 0.197 CPU core-seconds, four frameworks, elected `adaptive_ensemble` (`a03bb7940856920d6e1a094cdc8851291b0cc01d32ab5452ebad75ccc24a7d60`). The three resources are compared separately. They are not added into one cost. GPU 7 was the free device. GPU-seconds are 0 because the submitted model does not use the GPU.

Sixteen tests in `arms/tests/test_arms.py` pass. The no-feedback check is one of them, and the run also refuses to keep a report that still matches that check. Both no-feedback files on disk have no `J_sel` line. The final report still contains the prose word "scores". The checker looks for the singular word, so that line stays.

Left as they are. None of them failed this gate:

- The L1 that ran is `agents/scripted_l1.py`. It calls `task_spec`, `get_train`, `get_eval`, and `submit_model`. The model repeats the value from m steps earlier. `framework.run` is not called. M6 is where a stored framework has to run.
- The validity check and the scoring reload run as uid 999 with `/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python`. That interpreter imports numpy, pandas, and torch. python 3.14 does not: its numpy sits in Tim's home, which uid 999 cannot read. scipy, scikit-learn, statsmodels, and LightGBM are absent from the `arf` environment. LightGBM stays uninstalled until Tim says otherwise. The shared starting context still says all seven import.
- The tool payload stops at the end of D1_eval. The scoring reload is a second process, same uid, and it receives the series. This run's series was synthetic.
- A child can widen its affinity. `taskset` is the allotment, not a seal. The scope's `cpu.stat` still counts the time. Same finding as M1.
- On a `J_sel` tie within 1e-6 the driver passes equal costs, so the earlier framework wins. It does not fold the three resources into the harness's single evaluation cost. The harness tie-break is unchanged, for when a single cost is supplied.

---

## M5 · Analysis code and a status view (29 Nov – 6 Dec, in parallel)

**Goal.**
- The statistics written as code before any real result exists.
- A small monitor for the 7-day search.

**Why.** If the analysis is written after the results, every choice in it is open to doubt. Hashing the analysis code with the test plan fixes the statistics as code, not just as prose. The monitor catches budget blow-ups, API errors and stalled runs while there is still time to act.

**Work.**
- **Analysis:**
  - J₀ and P per cluster;
  - D(g), the cluster bootstrap and the one-sided sign-flip (32,768 flips);
  - the two-level bootstrap and the check that folds agree in sign;
  - Holm for the secondary comparisons;
  - the RQ4 curves, the RQ2/RQ3 diagnostics, B.7 (1) and (2), and the diversity measures.

  Test it on a synthetic registry with a planted effect and a planted null.
- **Status view:** a read-only page over the registry showing progress per arm, fold and run; budget burned against the caps; failure rate; API errors. It never reads D0, and it does not display T_eval scores.

**Gate.**
- On synthetic data, the analysis recovers the planted effect and does not reject the planted null.
- The status view runs as a user that cannot read D0.

**Output.** `analysis/` (to be hashed in M8), `monitor/`. Results charts wait until M12.

**Depends on.** The registry schema from M3. It can start from the schema alone.

**Record, 30 Nov.** Done. See "Done by 30 Nov".

---

## M6 · Smoke test (5–6 Dec)

**Goal.** Every guarantee the protocol relies on is tested on a tiny version of the whole pipeline, and the real costs are measured.

**Why.** A broken pipe found during the search wastes it. The budget table in B.6 still runs on two guesses (50k tokens and 3 GPU-minutes per L1 run). This milestone replaces them with measurements.

**Work.** The 14 rows of the smoke-test table in the methodology:
- seasonal naive and the MASE scale;
- windows and origins;
- determinism (|Δs| < 0.01);
- seed noise;
- a tiny end-to-end run;
- the sandbox probe from the agent's side;
- the LLM endpoint;
- over-budget frameworks on each of the three resources;
- the reproducibility rule;
- a broken model;
- report content (no T_eval or D0);
- registry retrieval;
- outer iterations under the cap;
- the cost measurements (tokens, GPU, CPU per L1 run, the harness's own CPU load).

**Gate.** All 14 rows pass. The budget formula is recomputed with the measured e, tokens and CPU. If the target R = 8 no longer fits the schedule, the plan will be hashed at the largest R that fits (floor 3).

**Output.** `smoke/smoke_report.md`, the updated B.6 numbers, the caps per L1 run.

**Depends on.** M3, M4.

**Record, 1 Dec.** Not done. Branch `m6-smoke` at `7574ef8`. The seasonal-naive score, the sandbox, the tiny run, the reports, the registry, and the outer-iteration count pass. The cost row is open. One full inner loop returned: `adaptive_ensemble`, ARXIV, seed 101, T_1 = 6, 19480 tokens, 0 GPU-seconds, 7.121 CPU core-seconds, harness CPU 0.00002 s, wall-clock 67.81 s. Tok_L1 is 19480. e stays 3 GPU-minutes, because no model was saved and the 5-task evaluation was not run.

**Record, 2 Dec.** Not closed. The 5-task evaluation returned: `adaptive_ensemble`, seed 101, uid 999, tasks ARXIV, ENERGINET, GIOS, TREASURY, and ZENODO. GPU-seconds were 0 over 2792 samples, max utilization 0. CPU core-seconds were 3263.82. Harness CPU was 2.72 s. Wall-clock was 2026.55 s. e is 0 GPU-minutes. ARXIV, ENERGINET, TREASURY, and ZENODO scored. GIOS raised ValueError and did not score. Tok_L1 stays 19480. The B.6 cap line from that day cannot be used (it set the token cap to 19480, the GPU cap to 0, and the CPU cap to 3263.82, and it said R = 8 finishes by 19 Dec 2026 from 0 GPU-hours and the 67.81 s inner-loop wall). The wall-clock hang guard is not set. The 2-core allotment passes by cpu.max: an 8-process burn that widened its affinity used 1.989 cores. The over-budget row passes. Seed noise stays open: SD_seed = 0.001888 on ARXIV and ZENODO at S = 3, and there is no MDE. S stays 3, I stays 10, the target R stays 8, the floor stays 3, and the end date stays 19 Dec 2026. The 1 Dec record stands as the state before that run.

**Record, 3 Dec.** Closeout started, not done. Branch `cursor/m6-close-b47b`. B.6 now has the twice-measured caps table (40000 tokens, 72 GPU-seconds, 1306 CPU core-seconds) and B_run (26500000 tokens, 47520 GPU-seconds, 861960 CPU core-seconds) at n = n_E = 4. `smoke/eval_cost.py` logs per-task wall, CPU, and GPU. Cloud Agents reach the container with `ssh nics` (jump `101.6.68.30:8888` → `10.1.3.43`). A probe saw 8×RTX 3090 and `nproc` 128; confirm cgroup cores on the container during closeout. Still open: model-check failure counts by cause, GIOS, the instrumented 5-task rerun, the wall-clock hang guard, and the largest R that fits. Seed noise stays open. S stays 3, I stays 10, the floor stays 3, the end date stays 19 Dec 2026. Prompt: `prompts/m6_close.md`.

**Record, 3 Dec, closeout.** Done. Branch `cursor/m6-close-b47b` at `2971f07`. Tok_L1 is 30904 (the 1 Dec 19480 was cut off at 700 completion tokens). e is 0 GPU-minutes, confirmed on the instrumented rerun: 0 GPU-seconds over 2706 samples, max utilization 0. Caps: 62000 tokens, 72 GPU-seconds, 1306 CPU core-seconds, hang guard 380.218 s. B_run is 41020000 tokens, 47520 GPU-seconds, and 861960 CPU core-seconds. GIOS does not score (ValueError in the framework's Ridge fit on NaN). Inner-loop failures by cause: import 1, raise in fit or predict 5, invalid output 0, reproducibility 0, leakage 0. The container has 8 RTX 3090 GPUs and 128 cores, and the cgroup grants 128. The largest R that fits is 6. Seed noise stays open. S stays 3, I stays 10, the floor stays 3, the end date stays 19 Dec 2026.

---

## M7 · Pilot (7–8 Dec)

**Goal.** Know how noisy the study is, and therefore how many seeds and runs it needs. Also know whether the feedback carries any signal at all.

**Why.** If seeds are too noisy, L0 learns from noise. If runs are too noisy, R = 8 cannot resolve the effect. Both must be checked before the hash. The pilot also says in advance whether a null RQ1 is expected, so the reading cannot be chosen after D0.

**Work.** About 5 L0 runs and 5 independent-sampling runs on one fold, scored on T_train only with J_sel. It never touches T_eval or D0 and is discarded afterwards. It estimates:
- σ_Δ, which sets the MDE (0.65 σ_Δ);
- SD_seed;
- SD_run;
- the signal check: the spread between frameworks of one iteration, compared with the spread of one framework across seeds.

**Gate.**
- SD_seed ≤ MDE/2. If not, raise S and remeasure.
- SD_run / √R ≤ MDE/2. If not, raise R.

Neither gate may be waived to fit the budget. The signal-check result is recorded before the hash.

**Output.** `pilot/pilot_report.md` with S, R and the signal reading.

**Depends on.** M6.

**Record, 4 Dec (initial pilot).** Pilot done on `cursor/m7-pilot-732d` after Singapore billing recovery (`dashscope-intl.aliyuncs.com` only). Resumed from saved L0 state and independent partials; wall ~3 h at parallel gate 35. σ_Δ = 0.221, MDE = 0.144, SD_seed = 0.320, SD_run = 0.200, SD_run/√8 = 0.071. Seed gate **fail**; run gate **pass**. Signal reading: null RQ1 expected, B.7 (2) leads. PR **#14** merged. Runner wrote `pilot_summary.json` then removed run dirs and `state/`; **no framework archive** was kept (gap fixed in seed-chain branch).

**Record, 4 Dec (seed remeasure).** Tim: raise **S** only **one seed at a time**, merge into the existing pool, recompute all gates (σ_Δ, MDE, SD_seed, SD_run/√R); do not re-run L0 for prior seeds; cap **S = 6**; do not waive gates or lower **R** to pay for **S**. Implementation on `cursor/m7-seed-chain-732d`: before discard, `archive_m7_runs` copies frameworks to `m7-runs/archive/` with `manifest.json`; `pilot.seed_extend --seed <id>` runs L1 for the new seed only on archived frameworks and updates `pilot_summary.json`. `pilot/m7_seed_chain.sh` loops **404 → 505 → 606** until `SD_seed ≤ MDE/2` or S = 6. Scheduled on nics: tmux **`m7-seed-22`**, start **22:00 CST 4 Dec 2026**. Handoff for parallel prep: `pilot/M7_PARALLEL_SESSION_PROMPT.md` (M8/M9 scaffold while chain runs). **M7 closes** when remeasure passes; then Tim confirms final **S** for M8.

---

## M8 · Hash the test plan (9 Dec) · point of no return

**Goal.** Every choice that touches the final test is written down and hashed before the search starts.

**Why.** After this point, no decision can be influenced by results. This is what makes the primary test valid, and what a reviewer will check.

**Work.** One test-plan file fixing:
- the arms, R, S, I, n_E, and the caps on the three resources and the CPU allotment;
- the folds and groups, the season lengths and the drop list;
- the pinned LLM with its cutoff wording and source;
- the failure value and its sensitivities, the gradient-boosting grid and HW-1;
- the metrics J₀ and P, the one-sided direction, the sign-flip, the two-level bootstrap, the Holm family, δ = log 1.05;
- the diversity measures;
- the hashes of the data manifest and the analysis code.

Hash it, commit it, and copy the hash off the server.

**Gate.** The hash exists in at least two places, and the repository is tagged.

**Output.** `test_plan.md` and its SHA-256.

**Depends on.** M5, M7.

---

## M9 · The search (9–16 Dec)

**Goal.** All search runs finished: 3 arms × 3 folds × R runs (72 at R = 8). Each run ends with its elected framework and the frameworks the RQ4 curves need.

**Why.** This is the experiment itself.

**Work.** Launch the runs with ~50 L1 runs in parallel on 4 GPUs. Watch the status view. Copy hashes, the plan, the snapshot and the registry index off the server every day (the cluster has no backups).

**Gate.** Every planned run has an elected L1\*(r) in the registry, and every failure is logged.

**Output.** The full registry. About 0 GPU-hours at the measured $e$. API cost follows the measured Tok_L1 in B.6.

**Depends on.** M8.

---

## M10 · Freeze and retrieval check (17 Dec)

**Goal.** Everything the test phase needs is saved, hashed and retrievable.

**Why.** The test phase re-runs saved frameworks. A missing link found after D0 is opened cannot be fixed without breaking the seal.

**Work.**
- Save every L1\*(r) and every L1\*(r, t) as a re-runnable object: code, prompts, pinned LLM and cutoff, temperature, budget, environment lock file.
- Freeze the registry.
- Run the retrieval check: fetch every saved model of framework i at step t of run r, and every L1\*(r).

**Gate.** Every lookup succeeds and every hash matches. If one fails, the seal is not opened.

**Output.** The frozen registry, copied off the server.

**Depends on.** M9.

---

## M11 · The test phase (17–18 Dec) · sealed

**Goal.** Every arm's elected framework scored once on data nobody used: the test clusters, on D0.

**Why.** This is the honest number. It runs right after the search, before the provider can retire the pinned snapshot.

**Work.**
- Run each elected framework fresh on its test tasks with S seeds, along with the gradient-boosting reference and HW-1.
- Run the RQ3 re-runs on T_train and T_eval, and the RQ4 points.
- Select at the checkpoints on D1_sel and score on D0 in one batch. D1_score is scored only for the diagnostics.

**Gate.** All D0 scores are computed in one batch. Only Tim sees them, and no design change follows.

**Output.** The test-phase results file, hashed. About 0 GPU-hours at the measured $e$.

**Depends on.** M10.

---

## M12 · Read, then write (19 Dec →)

**Goal.** The paper.

**Why.** The reading order is fixed so that the story cannot be chosen after the fact.

**Work.**
- Run the hashed analysis code.
- Read in order: RQ1 (with B.7 (1)), the RQ4 curves, the diagnostics (RQ2, RQ3, diversity), then B.7 (2).
- Build the results charts.
- Put P beside J₀ in the main table.
- Write up the two headline results whatever RQ1 shows.

Intro, related work and method can be drafted during M9 from the methodology.

**Gate.** The analysis output matches the hashed code. Every deviation from the plan is listed in a deviations log.

**Output.** The ICML 2027 submission.

**Depends on.** M11.

---

## Decided now, so we do not decide under pressure

| If | Then |
| --- | --- |
| The endpoint cannot sustain ~50 parallel calls (M1) | Fewer runs in parallel; revise the schedule and R before the hash |
| M3 or M4 slips past 5 Dec | The smoke test moves into the 4-GPU window; hash at the largest R that fits, floor 3; the end date stays |
| A series misses the D1_sel floor or lacks complete D0 data (M2) | Drop it, log it as a deviation, re-hash the drop list before any run |
| The pilot shows no feedback signal above seed noise (M7) | Hash the plan as written; a null RQ1 is expected; B.7 (2) leads the paper |
| SD_seed or SD_run too large (M7) | Raise S or R by the budget formula; never waive a gate |
| The sign-flip passes but the two-level bootstrap includes 0, or the folds disagree in sign | Report both; RQ1 is not called settled |
| The provider announces retirement of the snapshot | Bring the test phase forward; it must use the same snapshot as the search |
| A step slips past 19 Dec | Use 20–25 Dec only; GPU access ends 25 Dec 2026, so nothing that needs the server is planned after it |
| Data loss on the server | Daily off-server copies of hashes, plan, snapshot and registry index; full registry at the freeze |

## Values still to confirm before M8

| Value | Default | Set by |
| --- | --- | --- |
| n_E, frameworks handed over per run | 4 | Tim |
| Model-family list for the diversity measure | 9 families (B.5) | Tim |
| CPU cores and memory per L1 run | 2 cores, 4 GB | M1, M6 |
| Caps per L1 run (tokens, GPU-s, CPU core-s) | from measured cost | M6 |
| CPU-limit method | cgroup v2, else prlimit + psutil + taskset | M1 |
| R and S | R = 8, S = 3 | M7 |
