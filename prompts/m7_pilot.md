You are running milestone M7 (Pilot). Do not start M8 and do not hash a test plan. Read `milestones.md` (the status line, the M6 closeout record, and M7) and, in `methodology.md`, the Smoke-test follow-on steps for the pilot, B.6, and the power / MDE wording. Then read `smoke/smoke_report.md` for the measured costs and the largest R that fits. M6 must be closed before you change S or R.

## Where you are

Reach the lab with `ssh nics`. Do not run server paths only on the cloud VM.

```
ROOT=/share/timotheethibault-local/l0l1
```

Use the caps, B_run, wall-clock guard, Tok_L1, e, and the largest R that fits from the M6 closeout. Do not remeasure those unless a pilot run proves a harness bug.

## Hard rules

- Never install or upgrade NVIDIA or CUDA drivers. Never apt-get upgrade, full-upgrade, or dist-upgrade. Do not modify the kernel.
- New files go on `/share/timotheethibault-local`.
- Never write the API key, passwords, or private keys into the repo, logs, or reports. `DASHSCOPE_API_KEY` is in `$ROOT/.env`. Source it. Do not print it.
- Do not print, plot, or summarise series values. Scores, counts, missingness, error class names, and hashes are allowed. Never open D0. Never touch T_eval windows for ranking beyond what the harness already allows on T_train for this pilot.
- Do not edit `analysis/` beyond what the pilot report needs to call. Do not write or hash `test_plan.md`. Do not mark M0 done. Do not start the search.
- Commit on a new branch `m7-pilot` from the closed M6 tip (or `origin/main` once M6 is merged). Push when the pilot report is done.

## What to run

About 5 L0 runs and 5 independent-sampling runs on **one fold**, scored on **T_train only** with `J_sel`. Discard afterwards. It never uses T_eval or D0 for the pilot reading.

Estimate and record:

- σ_Δ (cluster-level paired differences), which sets MDE = 0.65 × σ_Δ in the pilot's units;
- SD_seed;
- SD_run;
- the signal check: spread of `J_sel` on T_train between frameworks of one iteration, against the spread of the same framework across seeds.

## Gates

- Seeds: SD_seed ≤ MDE/2. If not, raise S by the budget formula, remeasure SD_seed. Do not waive.
- Runs: SD_run / √R ≤ MDE/2 at the planned R (the largest R M6 said fits, target still 8, floor 3). If not, raise R the same way. Do not waive.
- Signal: if the between-framework spread is not clearly larger than the across-seed spread, record that a null RQ1 is expected and B.7 leads the paper. Hash the plan as written later in M8; do not change the claim after D0.

S starts at 3, I stays 10, floor stays R = 3, end date stays 19 Dec 2026. The target remains R = 8 unless the gate forces a change within the M6 budget fit.

## Output

`pilot/pilot_report.md`: conclusion first — S, R, MDE, SD_seed, SD_run, whether each gate passes, and the signal reading. Scores, counts, and hashes only. Update the M7 record and the status line in `milestones.md`.

## When to stop and ask Tim

- `sudo -n` fails; print the exact command and continue what does not need root.
- A gate would require changing a protocol rule rather than S or R within the budget formula.
- The pilot cannot score on T_train without reading D0 or T_eval content it must not see.
