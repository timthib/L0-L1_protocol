# Exploratory run X1: the election's rivals on the test tasks

Written 29 Dec 2026, before the run starts. **Exploratory.** This run was chosen after the sealed
analysis of the hashed plan (v3) had been read. Nothing here changes or replaces a pre-registered
result, and every number it produces is reported as exploratory.

## Why

The hashed plan's RQ2 asks whether the election picks well. Its cheapest form is in the plan (model
election π, optimism O, election gap G). The direct form, "the percentile of L1* among all
handed-over frameworks re-run on T_test" (methodology B.5), was the first thing cut for cost before
the hash. This run does it.

## What runs

- For every frozen search run r (72: 3 arms × 3 folds × 8), H(r) is the n_E = 4 frameworks the run
  handed over to the election, and L1*(r) ∈ H(r) the elected one.
- Each of the 3 other members of H(r) is run on the fold's 5 T_test tasks with the run's 3 seeds, as
  the test phase ran L1*(r): same checkout (cc999c2), same locked `testphase/` code (the test-phase
  lock must verify), same pinned LLM, same caps, CPU only, scored on D1_sel and D1_score, then on D0
  in one batch after all three folds are complete.
- A unit the test phase already ran (a rival that was also an RQ4 point) is reused, not re-run.
  L1*(r)'s own T_test units are the test phase's.
- 193 frameworks, 2,895 new L1 runs (search records, 29 Dec). Each L1 run is capped at 62,000
  tokens, so at most about 180 M tokens; about 95 M expected.
- Code: `exploratory/rivals/rivals.py`. It writes only under its own root and only reads the frozen
  search root and the test-phase root. It never prints a D0 value.

## Before the run

1. The pinned model still answers: the 10-prompt drift check (`loop/bin/drift_check.py`) returns
   `deepseek-v4-flash-0731` on all 30 calls, and against the 25 Dec check differs on no prompt other
   than prompt 5 (the known discrepancy). Otherwise the run does not start.
2. `rivals.py check` passes: plan v3 hash verifies, the test-phase lock verifies on the checkout,
   the three fold freezes verify, the test phase is complete and its D0 batch has run, enough disk.
3. The sandbox gate passes as the sandbox user, before the canary and again after it:
   `L0L1_GATE_NO_ROOT=1 L0L1_DENY_READ=<paths> setup/launch_gate.sh` (no root needed: its behaviour
   checks run as l0l1agent through the same `sudo -n -u l0l1agent` the runner uses; only the
   listing of the firewall rules is skipped). The denied paths include the test phase's sealed-year
   scores and registries, its lock, and this run's root and score folders, all checked to exist first.
4. A canary of 3 L1 runs on fold 1 finishes with the sandbox user (uid 999) and no infrastructure
   error.

## What is computed (file `rivals_summary.json`, read first by Tim)

For framework i and task τ, J_0(i; τ) as in the plan (median over seeds of the mean over the five
checkpoints of s on D0; a failed checkpoint scores −log 2). For run r, J(i) is its mean over the 5
T_test tasks.

- π_frame(r) = (number of rivals with J below J(L1*) + ½ × ties) / 3. Chance is 0.5, 1 a perfect pick.
- Elected is best: whether J(L1*) is the highest of the 4. Chance is 0.25.
- Regret(r) = max over H(r) of J − J(L1*). Zero when the election picked the best.
- Rival gap(r) = J(L1*) − mean of J over the 3 rivals.
- Spearman correlation, over the 4 candidates, between the election score J_sel(·; T_eval) and J.

Per arm: the mean of each over its 24 runs, with a bootstrap 95% interval over runs (10,000 draws,
seed 20261229). Runs of the same fold share their 5 test tasks, so this interval is too narrow; the
three fold means are reported beside it.

## How it is read

- No p-values. "Better than chance" is said only when the 95% interval of mean π_frame lies above
  0.5, and always with the word exploratory.
- Arms are described side by side, not tested against each other.
- If a fold cannot complete, the run reports the folds that did and says so.

## What it cannot show

Four candidates per run is a small set; fresh L1 runs add seed noise the election never saw; and
the choice to run this was made after the sealed results were known.
