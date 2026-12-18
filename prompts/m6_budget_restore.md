You are correcting one edit on the M6 repair. Read `smoke/smoke_report.md` and the B.6 budget table in `methodology.md` on branch `m6-smoke` in `/share/timotheethibault-local/l0l1/wt-m6`. The tip is `980f4b8`, which sits on `12fec0b`. Do not reopen the repair. Do not rerun the smoke rows.

## What is wrong

`12fec0b` wrote `Tok_L1 = 1984` into B.6 and scaled the token and API columns with it. The target row now says about 94M tokens and about $14, and the whole study about $18. The GPU-hour column is still the planning value of `e`, 3 GPU-minutes, so the table mixes one measured token count with the old GPU guess.

1984 is the token count of `adaptive_ensemble` on ARXIV, seed 101. That run's model check failed. Eleven of the twelve L1 runs failed the model check. The one that passed, `dynamic_blend` on ARXIV, seed 303, used 1448 tokens. Wall-clock is about 17 seconds, harness CPU is about 0, and GPU-seconds are 0. `Tok_L1` in B.6 is the token count of a full inner loop: `T_1` iterations and up to 30 tool calls. These stored frameworks are one short exchange. They do not replace the planning value of 50k.

The smoke report keeps the twelve-row log. The planning table goes back.

## What you change

In `methodology.md`, restore the B.6 planning figures. The `Tok_L1` line reads:

> LLM tokens per L1 run. Planning value 50k. A smoke run of the two stored frameworks used 1448 to 2002 tokens. Eleven of the twelve model checks failed. That count is in the smoke report. It does not replace this planning value.

Restore the worked table:

| Setting | R | S | I | Runs N | L1 runs L | GPU-h | Days on 1×3090 | Tokens | API cost |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Minimum valid | 3 | 3 | 10 | 27 | ~18k | ~180 | ~7 | ~0.9B | ~$135 |
| Comfortable | 5 | 3 | 10 | 45 | ~30k | ~300 | ~12 | ~1.5B | ~$220 |
| **The target** | 8 | 3 | 10 | 72 | ~48k | ~475 | ~20 | ~2.4B | ~$360 |

The sentence beside the search again says the whole study is about 600 GPU-hours and about $450 of API under the planning values. The budget callout again says about 600 GPU-hours and $450 of API under the planning values, replaced when a full inner loop has been measured. `e` stays 3 GPU-minutes. Do not recompute R. S stays 3, I stays 10, and the end date stays 19 Dec 2026.

Do not write 52 seconds in as the wall-clock hang guard. Three times the median of this smoke run is not the guard for a full inner loop. Leave the guard unset.

In `smoke/smoke_report.md`, the cost row's result is `open`. The per-run table stays, including 1984, the range 1448 to 2002, GPU-seconds 0, the CPU core-seconds, the harness CPU, and the wall-clock. The note says these are logged and do not replace the B.6 assumptions. The API rate limit stays the M1 result, 35 parallel. Do not rerun the ramp. M6 stays not done.

In the M6 record in `milestones.md`, the cost row is open for the same reason. The planning value of `Tok_L1` stays 50k. The sentence that `Tok_L1` is 1984 comes out. The allotment fail, the open seed-noise row, and the untouched R, S, I, and end date stay as written.

No other methodology edit. Do not change the missing-lag sentence, the library record, the 2-core pass line, or the kill path. Do not start the pilot. Do not mark M6 done.

## Commit and push

Commit on `m6-smoke`, on top of `980f4b8`. Then push that branch to origin. Do not merge. Do not force-push. If the push is rejected, stop and give Tim the branch name and the commit. The cluster keeps no backups, so the push is part of this task.

## When to stop and ask Tim

- The push is rejected.
- Restoring the table would require a number that is not the planning value above.

The cpu controller stays a recorded fail. Do not probe it again. Do not edit its paragraph.
