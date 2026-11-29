You are building milestone M3 ("The harness") of a research study. Read `milestones.md` (the 29 Nov status, M1's record, M2's record, and M3) and, in `methodology.md`, the sections on the model contract, scoring, the checks before scoring, checkpoints, the election, and the budget. The methodology is validated: do not change it. M1 and M2 have already measured the machine and built the snapshot. Your job is to implement the referee and its tests.

## Where you are

You work inside the lab's LXC container, as Tim's user. Reach it with `ssh nics`. Do not run server paths on the laptop.

```
ROOT=/share/timotheethibault-local/l0l1
$ROOT/wt-m1/          branch m1-risk-probes. Probes, gateway, permission scripts, the report.
$ROOT/wt-m2/          branch m2-data-snapshot. Fetchers, build, windows, tests. Mostly uncommitted.
$ROOT/snapshot/       15 parquet files, both views, drop_list.json, manifest.json. Owned by l0l1harness.
$ROOT/data/           raw downloads. Do not rewrite them.
```

The manifest SHA-256 is `315573808b08713be8f8bf92593f9a76f4ddf8d617ec05b949a5e854bd736594`. All 15 tasks are kept. FluNet's D1_sel count is 21, against about 29 in the plan. It is not a drop.

Measured limits, from M1. Use these. Do not re-run the paid ramp.

- Realistic LLM calls: 35 at a time. 50 parallel failed the 5% line (3 of 50 HTTP 429).
- Memory cap: `memory.max` on a `systemd-run --user` scope. Planning value 4 GB.
- CPU core-seconds: the scope's `cpu.stat`, children included. `cpu.max` is not delegated. The tree cap is the supervisor in `wt-m1/setup/probes/05_cpu_fallback.py`.
- GPU-seconds: sample `utilization.gpu` on a GPU this container is not sharing. Per-process GPU time is not available. GPU 1 was occupied during the probes.

Users `l0l1agent` and `l0l1harness` exist. `snapshot/`, `registry/`, and `work/` are owned by `l0l1harness`. Tim's user cannot list them. The firewall and the three agent-side checks were not confirmed after that ownership change.

## Hard rules

- Never install or upgrade NVIDIA drivers or CUDA drivers. Never `apt-get upgrade`, `full-upgrade`, or `dist-upgrade`.
- Do not modify the kernel.
- Keep new files on `/share/timotheethibault-local`. The conda interpreter at `/share/timotheethibault-nfs/miniconda3` is the one that has pyarrow.
- Never write the API key, passwords, or private keys into the repo, logs, or reports. `DASHSCOPE_API_KEY` is in `$ROOT/.env`. Source it in the shell. Do not print it.
- Do not print, plot, or summarise D0 values, or the values in D1_sel and D1_score. Counts, timestamps, missingness, and hashes only.
- Do not change ownership, firewall rules, or the snapshot files. Read them as `l0l1harness` if Tim's user cannot.
- Do not push. Commit on a new branch `m3-harness`.

## First, close what M1 and M2 left open

1. On `m1-risk-probes`, commit the 35-wide probe change and `setup/risk_probe_report.md` if they are still uncommitted. On `m2-data-snapshot`, commit the fetchers, the build, the tests, `windows.json`, and `data/data_report.md`. Do not commit `$ROOT/data/` or `$ROOT/snapshot/`.
2. Confirm the firewall. If `sudo -n` fails, stop and ask Tim to run, on the container:

```bash
cd /share/timotheethibault-local/l0l1/wt-m1 && sudo setup/apply_firewall.sh
```

3. Run `wt-m1/setup/probes/07_sandbox_checks.sh` as `l0l1agent`. The three checks are: no hidden data, no network except the gateway, writes only in the run directory. Record pass or fail in the M1 report. If a check fails, stop and tell Tim before writing the harness around a sandbox that does not hold.

## What to build

`harness/` on branch `m3-harness`, with one unit test per protocol rule:

- `fit(history)` and `predict(history, origin)`. The harness slices every window. The model never chooses its own rows.
- Refit once per window. Roll forward over the origins.
- Score `s = −log(MASE / MASE_naive)`. Failure value `−log 2`. Seasonal naive scores 0 on every task.
- Checks before scoring: valid output, the 5% reproducibility re-run, no leakage.
- Checkpoints: the first, the last, and 3 evenly spaced, or all of them when there are fewer than 5. The test cases are 6 iterations → 1, 2, 4, 5, 6, and 3 iterations → 1, 2, 3.
- Best-so-far selection on D1_sel. Scoring on D1_score. Ties within 1e-6. Hand-over ranking of the top n_E. Election on T_eval.
- Budget on tokens, GPU-seconds, and CPU core-seconds, using the methods above. A run is 35 calls at a time, not 50.
- Registry: identity written at save time, and the retrieval API.
- The gradient-boosting reference with the fixed grid from the methodology, and HW-1. Hash HW-1. Do not tune it on D1_sel, D1_score, or D0.

Use the windows in `wt-m2/data/spec/windows.json`. A synthetic series is enough for the unit tests. Do not rescore D0.

## When to stop and ask Tim

- `sudo` is required and the firewall or the sandbox checks are still open.
- A protocol rule cannot be implemented as written.
- A test would need D0 values to be printed.
- The private disk has too little free space for the harness and the registry.
