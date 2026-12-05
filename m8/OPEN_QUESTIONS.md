# M8: decisions taken, and what is still open

Updated 5 Dec 2026. `m8/test_plan.PREVIEW.md` is the plan as it stands. S and R are still letters,
and the pilot numbers are still blank.

## Decided

| Topic | Decision | Who |
| --- | --- | --- |
| Seeds | Each run has its own seeds; the three arms of a run share them. seed = 1000·fold + 100·run + k. | Tim (rule); Claude (formula) |
| Model families | The 9-family list is only a label put on each selected model after the run, to count how varied an arm's models were. It never restricts L1. The list is kept as written in B.5 and fixed now, so it cannot be chosen after seeing which arm looks more varied. | Claude, on Tim's question |
| What the hash pins | M8 hash: everything that defines the test (plan, methodology, analysis, harness, starting context, clusters, windows, data manifest, environment lock). Launch lock at search start: the code that runs the search (agents, arms, runner, L1 entry, gateway, loaders). | Claude, as asked |
| B_run and S | B_run = per-L1 caps × 220·S L1 runs + 100000 L0 tokens. It scales with S, because each framework is evaluated on S seeds. At S = 3 this gives the M6 value. | Claude (follows from the B.6 definition) |
| Run gate | Checked at the R actually hashed, not at R = 8. | Methodology rule; now enforced in code |

## Still open

### 1. Can R = 8 finish by 19 Dec? (needs two numbers from nics)

**The problem.** On the S = 3 pilot numbers, the run gate passes only at R = 8 (SD_run/√R must be
≤ MDE/2 = 0.072: R = 8 gives 0.071, R = 7 gives 0.076, R = 6 gives 0.082). With the B.6 timings,
R = 8 does not finish by 19 Dec at S = 4 or 5. "Hash at the largest R that fits" would then break
a gate, and the gates may not be waived.

**Why B.6 is pessimistic.** B.6 counts each L1 run as 193.8 s of LLM work plus 401.4 s of scoring,
all inside the 35 parallel LLM slots. That copies the pilot code, which holds an LLM slot while it
scores (`pilot/runner.py`, `with gate.semaphore`). Scoring makes no API call. It is CPU work on 128
cores. If scoring gets its own slots, the 35 slots carry only the inner loops.

**What that changes** (B.6 timings, search starting 6 Dec 12:00):

| Scoring | S = 4, R = 8 | S = 5, R = 8 |
| --- | --- | --- |
| Inside the 35 LLM slots (today) | 343 h needed, 300 h available: no | 429 h: no |
| 48 separate CPU slots | 169 h: yes | 211 h: yes |

**Solution.** The search runner scores outside the LLM slots. This is part of building the runner,
which has to be done anyway, and it doesn't change any rule of the protocol. The plan's sizing then
uses measured pilot timings, not the 3 Dec single-framework timings.

**Needed from nics:**
- the pilot's real per-run timings (`m8/pilot_timing.py`, read-only);
- the machine's memory, which sets how many 4 GB scoring jobs can run at once (`free -g`).

**Watch:** best-so-far scoring (section 2) scores every model on D1_sel, not one model per L1 run.
That multiplies the scoring work, and the measured timings decide whether it still fits.

### 2. Pilot sized under a scoring shortcut (Tim)

The pilot scored each L1 run's 5 checkpoints with its *final* model. The protocol scores, at each
checkpoint, the model that was best on D1_sel *so far*. The two agree when the last model is also
the best one, but not in general. σ_Δ, SD_seed and SD_run were measured with the shortcut.

**Recommendation:** accept them for sizing and log a deviation. Rescoring would mean new L1 runs,
because the pilot never kept each iteration's model. The search uses the protocol rule. The code is
in `pilot/checkpoint_fidelity.py`.

### 3. Environment lock file (needs a command on nics)

The methodology hashes a lock file of the Python environment with the plan. None exists. Proposed
command, run as the harness user on nics:

    conda list -p /share/timotheethibault-nfs/miniconda3/envs/arf --explicit --md5 > $ROOT/wt-m7/experiment_design/arf_env.lock

Then commit the file.

### 4. The search runner is not built yet (engineering, Claude)

`experiment/runner.py` plans the jobs and checks the hash and the endpoint, but it does not run
anything. Still to build:
- a loader for the T_eval tasks of folds 1–3 that never opens D0 (`pilot/bank.py` only loads Fold 1 T_train);
- the no-feedback arm;
- the election on T_eval (full L1 runs of the 4 handed-over frameworks, then the pick);
- scoring outside the LLM slots, with best-so-far selection;
- the run registry that the monitor reads.

The plan can be hashed before this is finished, because the code is pinned at launch, not at M8.
The search cannot start until it is finished and tested on a tiny run.

### 5. Process

- The `methodology-v1` tag has never been pushed (M0). The M8 gate needs a tag on the hashed commit,
  and the hash kept in two places. Proposed: tag `test-plan-v1` on the commit that adds
  `m8/test_plan.lock.json`, and email the hash to Tim.
- The fix to `pilot/runner.py` (`6c8cf63`) is on `claude/peaceful-dijkstra-5f5oy2` only, not on `main`.
- The pilot logged about 8.5 GPU-seconds per L1 run. B.6 says e = 0. That is well under the 72 s cap,
  but the "about 0 GPU-hours" sentence should be re-read.
