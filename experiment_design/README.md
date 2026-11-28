# Experiment design (metadata and protocol)

Locked task-bank and contamination artefacts for v8_v4 / rule v4. No training data or probe excerpts. **Execution isolation** (containers, offline $D_0$, agent-free harness) is specified in `methodology_v2.tex`, §Data (Infrastructure and isolation).
Locked task-bank and contamination artefacts for v8\_v4 / rule v4. No training data or probe excerpts. **Execution isolation** (containers, offline \(D_0\), agent-free harness) is specified in `methodology_review.tex`, §Infrastructure and isolation.

| File | Description |
|------|-------------|
| `bank_lock_v8_958a.sha256` | SHA-256 manifest of locked bank, fold, rule, and probe artefact hashes (audit trail). |
| `contamination_rule_v4_ee79.md` | Current rule v4; §1–§6 reproduce frozen v3 text; v3 is not shipped separately. |
| `deviations_log_910b.md` | Append-only pre-scoring deviations (referenced in methodology). |
| `fold_feasibility_v8_v4_rulev4_results_8cdf.json` | Locked primary/secondary/tertiary fold assignments (seed 20261114). |
| `ts_task_bank_v8_v4_a205.md` | Locked primary 15-cluster bank after probe, headroom, screening. |
| `ts_task_bank_v8_v4_cov_adbd.md` | Per-fold training-domain coverage and with/without sensitivity spec. |
| `v4flash_provider_survey_f4ea.md` | Rationale for pinning `deepseek-v4-flash-0731` on Model Studio Singapore. |