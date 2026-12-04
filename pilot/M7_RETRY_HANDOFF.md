# M7 pilot retry handoff (Singapore only)

Use this when resuming after billing/API outages. Do not start M8 or the search.

## Lab access

- `ssh nics` (jump via Cloud Agent environment)
- `ROOT=/share/timotheethibault-local/l0l1`
- Worktree: `$ROOT/wt-m7` on branch `cursor/m7-pilot-732d` (sync from origin or local commits)
- Gateway: loopback `http://127.0.0.1:8787/v1/chat/completions` — upstream must be `https://dashscope-intl.aliyuncs.com/compatible-mode/v1` only
- API key: `source $ROOT/.env` (never print `DASHSCOPE_API_KEY`)

## Decisions (fixed — do not reopen)

- M6 merged at `75c9622`. Planned **R = 8**, **S = 3**, **I = 10**, **n = 4**, **n_E = 4**, floor R = 3, end **19 Dec 2026**, test **17–18 Dec**
- Search may start **before 9 Dec 2026** (Tim 3 Dec); 9–16 Dec wall arithmetic stays in methodology as measurement only
- M6 caps per L1: 62000 tokens, 72 GPU-s, 1306 CPU core-s, hang guard 380.218 s; parallelism 35; uid 999
- Pilot: Fold 1 T_train only (ARXIV, ENERGINET, GIOS, TREASURY, ZENODO); 5 L0 + 5 paired independent; never T_eval/D0
- Real L0 + real L1 inner loop (`smoke/agent_entry.py`, `L1_COMPLETION_TOKENS=4096`); not scripted L1

## Saved state (as of 3–4 Dec 2026 outage)

- **L0 complete:** `$ROOT/m7-runs/state/l0-r1.json` … `l0-r5.json` (`completed: true`)
- **Independent partial:** `independent-r1-partial.json` (outer_step 2), r2–r5 at step 1
- **No** `pilot_summary.json` yet
- Registries under `m7-runs/*/` are temporary; discard after successful pilot per runner

## Singapore health check

```bash
set -a && source $ROOT/.env && set +a
python3 -c "
import json, urllib.request, os
b={'model':'deepseek-v4-flash-0731','messages':[{'role':'user','content':'ping'}],'max_tokens':8,'enable_thinking':False}
req=urllib.request.Request('https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions',
  data=json.dumps(b).encode(), headers={'Authorization':'Bearer '+os.environ['DASHSCOPE_API_KEY'],'Content-Type':'application/json'}, method='POST')
urllib.request.urlopen(req, timeout=60); print('SINGAPORE_OK')
"
```

Or loopback with `X-Run-Id: m7-health` — must return **HTTP 200**. Errors: `Arrearage` (400), `AccessDenied.Unpurchased` (403).

## Run pilot (resume)

Tmux on nics (Singapore-only poll, then runner):

```bash
tmux new-session -d -s m7-singapore-retry \
  -c $ROOT/wt-m7 -- $ROOT/m7-runs/singapore_retry_pilot.sh
```

Or manually after `SINGAPORE_OK`:

```bash
cd $ROOT/wt-m7
/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python -u -m pilot.runner \
  --output $ROOT/m7-runs/pilot_summary.json 2>&1 | tee -a $ROOT/m7-runs/pilot.log
```

Reuses completed L0 JSON; resumes independent from partial files. ~2.5–3 h wall when API healthy.

## After `pilot_summary.json`

1. Gates: `SD_seed ≤ MDE/2`, `SD_run/√8 ≤ MDE/2` — if fail, **stop and ask Tim** (no waive, no lower R)
2. Write `pilot/pilot_report.md` (conclusion first: S, R=8, MDE, SD_seed, SD_run, gates, signal, search before 9 Dec)
3. Update `milestones.md` M7 record + status line
4. `methodology.md` B.6: one dated paragraph after 3 Dec fit (Tim: search may start before 9 Dec; planned R stays 8)
5. Commit on `cursor/m7-pilot-732d`, push, PR

## Stop and ask Tim only if

- Seed or run gate fails
- sudo -n fails (print command)
- Cannot score without D0/T_eval
- Protocol rule change would be needed