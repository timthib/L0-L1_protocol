# Parallel session while M7 seed chain runs (nics)

Copy everything below the line into a new Cloud Agent session. Do **not** start M9 search or hash M8 until the seed gate passes and Tim confirms **S**.

---

## Context

- Repo: `timthib/L0-L1_protocol`, branch **`cursor/m7-seed-chain-732d`** (merge to `main` if needed).
- Lab: `ssh nics`, `ROOT=/share/timotheethibault-local/l0l1`, worktree `WT=$ROOT/wt-m7`.
- **Running now:** tmux `m7-seed-22` — at **22:00 CST** runs `pilot/m7_seed_chain.sh` → log `$ROOT/m7-runs/seed_chain.log`.
- **Archive was missing** after the first pilot; chain may **re-run pilot S=3 with `--preserve-runs`** once (~3h), then **`seed_extend`** seeds **404, 505, 606** one at a time until **SD_seed ≤ MDE/2** or **S=6**.
- Monitor: `tail -f $ROOT/m7-runs/seed_chain.log` and `pilot_summary.json` → `statistics.gates.seed_gate_pass`.
- Protocol: `methodology.md`, milestones **M7→M8→M9**. End **19 Dec 2026**. Do not read D0 / T_test / T_eval for sizing. Singapore only: `dashscope-intl.aliyuncs.com`.

## Your job (build while seed chain runs)

Prepare **M8** and **M9 launch** so we can hash and start search **the same day the seed gate passes** (target **5 Dec 2026** if gate passes overnight).

### Allowed without final S (prep only)

1. **Test plan draft** (`test_plan.md` or path per milestones M8): arms, metrics, statistics, folds, caps, model pin — use placeholders `S={{S}}` and `R={{R}}` where needed; document that **R** may be **6** (largest that fits) vs target **8**.
2. **M8 hash tooling**: script that hashes test plan + analysis + manifest references per methodology; unit test on a fixture.
3. **Experiment runner scaffold** (if missing): 3-fold, 3-arm driver reusing `pilot/runner.py` / `arms/` patterns — **gated** behind `TEST_PLAN_HASH` env; no production runs.
4. **Pilot closeout automation**: when `seed_gate_pass`, update `pilot/pilot_report.md`, milestones M7 record with final **S**, σ_Δ, gates; template only until gate passes.
5. **Monitor / smoke** for search: extend `monitor/` for API billing errors (Arrearage), tmux health — no search start.
6. **Fix pilot scoring fidelity** (optional, high value): align `score_l1_checkpoints` with harness best-so-far per checkpoint (methodology step 4) — test with harness tests; do not invalidate running chain.

### Forbidden until Tim + gates

- Do **not** start M9 search.
- Do **not** publish final M8 hash with a guessed **S**.
- Do **not** waive seed/run gates or lower **R** to pay for **S**.

### When seed chain finishes (or you check mid-run)

- Read `$ROOT/m7-runs/pilot_summary.json` → `config.seeds`, `statistics`.
- If **seed_gate_pass**: stop for Tim to confirm **S**, then fill test plan, hash (M8), update methodology B.6 with measured **S** and wall **R**.
- If fail at **S=6**: stop and report; do not start search.

### Commands

```bash
ssh nics
tail -f $ROOT/m7-runs/seed_chain.log
cd $ROOT/wt-m7 && git pull   # or sync from origin/main / seed-chain branch
```

### PRs

- M7 pilot merged **#14**.
- Seed chain **#15** — merge when green.