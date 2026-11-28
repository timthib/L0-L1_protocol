# ts_task_bank_v8_v4 — training-coverage addendum (v8_v4_cov)

Written 2026-11-14 ~22:10 UTC+8, before any scoring. Applies to ts_task_bank_v8_v4.md (sha256 348f5f13…0095f) and fold_feasibility_v8_v4_rulev4_results.json (sha256 cba7bdc7…ef0a). Neither file has been edited. Rule: contamination_rule_v4.md §10 ("every test-fold domain must appear in training (training-only clusters count)"). Training-only clusters are the excluded (X) and probe-dropped clusters (v3 §8/§9, carried into v4). Clusters that fail headroom are dropped from the bank and are not used. No cluster contains sealed-period data.

## 1. Per-fold coverage (primary, K=4, seed 20261114)
| Fold | Test domain | Scored test cluster | Training-only clusters covering the domain in this fold's training set |
|---|---|---|---|
| F1 | economics | TREASURY (N07, BL) | ETA (T26 US initial claims, X) |
| F3 | hydrology | WATERINFO_VL (S01, CL) | USGS (T14, probe-dropped), BOM_WDO (N04, probe-dropped), EA (T15–T16, X), HUBEAU (T17–T18, X) |
| F4 | health | FLUNET (T28, CL) | UKHSA (N08, probe-dropped) |
| F2 | none of the three | — | — |

Every domain is covered, so no domain moves to training-only. Counts and folds are unchanged and the fold rule was not re-run.
Not available as cover (headroom-failed, so removed from the bank): EC_OIL, DESTATIS (economics); RKI_GW (health); CHMI_HYD, SEPA (hydrology). Pruned X tasks T13 (USGS) and T27 (FluNet US) are not used.
Correction to ts_task_bank_v8_v4.md issue 2: the "election_uncovered" field means no other *scored* cluster in training. It does not mean missing training coverage. Under §10 coverage is satisfied in all folds.

## 2. Methods caveat
Economics, health and hydrology each have a single scored primary cluster. In the fold where that cluster is tested, domain coverage in training comes only from training-only clusters (X or probe-dropped). Contamination grading decides only which clusters are scored test clusters; training-only clusters may be memorised by the model, but they are never scored. Economics coverage rests on a single weekly X cluster (ETA), which is the weakest case.

## 3. Pre-registered sensitivity analysis (with/without)
- **Headline (with):** all 15 primary clusters, 4 folds as locked.
- **Sensitivity (without):** the same runs and metrics, recomputed excluding the scored test clusters whose domain coverage relies only on training-only clusters: TREASURY (F1), WATERINFO_VL (F3), FLUNET (F4). That leaves 12 scored clusters (F1 2, F2 4, F3 3, F4 3). Secondary and tertiary sets get the same exclusion where these clusters are present (tertiary: WATERINFO_VL, FLUNET → 9 becomes 7).
- No re-training. Both are computed from the same predictions. Both are always reported side by side.
- The headline stays the primary result. If the with/without conclusions differ in direction, or the without-interval no longer supports the headline claim, the claim is reported as dependent on the single-cluster domains.
