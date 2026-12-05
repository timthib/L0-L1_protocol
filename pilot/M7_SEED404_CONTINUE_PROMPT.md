# Continue M7 seed 404 (paste into a Cloud Agent session)

Copy everything below the line into a **new Cursor Cloud Agent** on repo `timthib/L0-L1_protocol`. This session **monitors and completes seed sizing only** — it does **not** prep M8/M9 unless seed 404 finishes and Tim asks.

---

## Mission

Finish the **incremental seed gate** step: complete archive recovery if needed, run **`seed_extend` for seed 404 only**, recompute gates, **stop**. Report final **S**, **SD_seed**, **MDE/2**, gate pass/fail, and whether to run **505** or proceed to M8.

**Do not waste money:** no full S=3 pilot from scratch, no seeds 505/606 unless Tim explicitly asks after 404 gates are read.

---

## Lab (paths exist only after `ssh nics`, not on Tim’s Mac)

```bash
ssh nics
export ROOT=/share/timotheethibault-local/l0l1
export WT=$ROOT/wt-m7
export M7=$ROOT/m7-runs
export PY=/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python
cd $WT && git fetch origin && git checkout cursor/m7-seed-chain-732d && git pull
```

- **Log:** `$M7/seed_chain.log`
- **Summary:** `$M7/pilot_summary.json`
- **Archive:** `$M7/archive/manifest.json` → need **`n_jobs`** = framework count in summary (~332–384)
- **tmux:** **`m7-seed404`** (script `pilot/m7_seed404.sh` → `m7_finish_then_incremental.sh`, default **`M7_INCREMENTAL_SEEDS=404`**)
- **Singapore API:** `dashscope-intl.aliyuncs.com` only; key in `$ROOT/.env` (never print)

---

## Current state (as of 5 Dec 2026 ~14:10 CST)

- **`API_OK`** on nics; **`pilot.runner --preserve-runs`** was **resuming** (not wiping) because **`n_jobs` ≪ expected**.
- Log showed: `resuming pilot.runner`, some **l0-r\*** re-running (missing framework trees), **l0-r1/r3** resuming from **outer_step=10**.
- **Dec 4 complete S=3 science** is in `pilot_summary_s3_backup_20261204T*.json`; **404 attaches to the summary + archive produced when this resume finishes**, not that backup alone.

---

## Success criteria

1. **`archive/manifest.json`** has **`n_jobs`** equal to framework count in **`pilot_summary.json`**.
2. Log contains **`[incremental] extending seed 404`** and seed extend completes without traceback.
3. **`pilot_summary.json`** includes seed **404** in `task_seed_checkpoints`; **`statistics.gates`** updated.
4. If **`seed_gate_pass`**: stop, summarize for Tim, **do not** auto-run 505; M8 only after Tim confirms **S**.
5. If seed gate still fails at **S=4** (seeds 101,202,303,404): report numbers; **wait for Tim** before 505.

---

## Hard rules (non-negotiable)

| Do | Don’t |
|----|--------|
| Monitor `tmux attach -t m7-seed404` / `tail -f $M7/seed_chain.log` | Don’t start second tmux or parallel `pilot.runner` |
| On crash: fix branch `cursor/m7-seed-chain-732d`, `pytest pilot/tests/test_pilot.py` on nics, resume with **`m7_seed404.sh`** only | **Never** run `m7_seed_chain.sh` without checking it won’t full-rebuild (`M7_ALLOW_FULL_REBUILD` must stay unset) |
| Use **`pilot.m7_preflight`** before any manual `seed_extend` | Don’t change **LLM token caps** (62k L1, M6 hashed) |
| Optional deferral: `export M7_OFF_PEAK_ONLY=1` before restart (22:00–08:00 CST) | Don’t lower caps to “save money” |

---

## If you must intervene

**Check:**

```bash
$PY -m pilot.m7_preflight --summary $M7/pilot_summary.json --archive $M7/archive/manifest.json --require-api
ps aux | grep -E '[p]ython -u -m pilot\.(runner|seed_extend)'
$PY -c "import json;d=json.load(open('$M7/archive/manifest.json'));print('n_jobs',d.get('n_jobs'))"
```

**Restart only if tmux died and nothing is running:**

```bash
cd $WT && tmux new-session -d -s m7-seed404 -c "$WT" -- \
  bash -lc 'export ROOT=/share/timotheethibault-local/l0l1 WT=/share/timotheethibault-local/l0l1/wt-m7; bash pilot/m7_seed404.sh'
```

**Manual seed 404 only after preflight passes:**

```bash
cd $WT && set -a && source $ROOT/.env && set +a
$PY -u -m pilot.seed_extend --seed 404 --summary $M7/pilot_summary.json
```

---

## Observed costs (use for Tim, not B.6 \$0.15/M)

- S=3 pilot done earlier: **~221M tokens, ~\$85**
- **+1 seed** (`seed_extend`): **~74M, ~\$28**
- Recovery resume (in progress): one-time; **not** another full \$85 if resume logic holds

See `pilot/SINGAPORE_CREDITS.md`.

---

## Code / PR

- Branch: **`cursor/m7-seed-chain-732d`** (PR **#16** area: incremental-only scripts, `m7_seed404.sh`, preflight, no silent full rebuild).
- Key files: `pilot/m7_seed404.sh`, `m7_finish_then_incremental.sh`, `m7_incremental_seeds.sh`, `m7_preflight.py`, `seed_extend.py`, `runner.py` (resume + `archive_completed_runs`).

---

## Deliverable when terminal

One message to Tim (CST timestamp):

- Phase: resume / seed 404 / done
- **S** and seed list
- **σ_Δ**, **MDE**, **SD_seed**, **SD_run/√R**, gates
- Log tail (last 10 lines)
- Next: M8 if pass at S=4; else Tim decides 505 or stop