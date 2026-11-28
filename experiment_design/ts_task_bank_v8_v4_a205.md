# ts_task_bank_v8 — rule v4 bank (v8_v4)

Written 2026-11-14 ~21:58 UTC+8. Rule: contamination_rule_v4.md (sha256 6efe58ad…0a38ee, hashed 21:00:43 UTC+8; verified unchanged at 21:48). Locked ts_task_bank_v8.md and contamination_rule_v3.md not edited. v4 is post hoc (drafted after v3 results were known); disclosed in v4 §7.

## 1. v3 vs v4 §7 (21 tasks; seed 20261114; same 20 origins)
| Task | Cluster | v3 ratio/pass | v4 selected (counts/20) | v4 ratio/pass |
|---|---|---|---|---|
| E01 | ENERGINET | 0.694 PASS | ridge18/mstl_ets2 | 0.689 PASS |
| E02 | NVE | not_evaluable | — | not_evaluable |
| E03 | BFE | 0.657 PASS | ets11/ar9 | 0.537 PASS |
| H01 | RKI_GW | 1.140 FAIL | ar14/ets6 | 0.970 FAIL |
| M01 | HELSINKI | not_evaluable | — | not_evaluable |
| N03 | CHMI_HYD | 1.093 FAIL | ar15/ets5 | 1.013 FAIL |
| N05 | IRCEL | 0.793 PASS | ridge20 | 0.797 PASS |
| N06 | ZURICH | 0.745 PASS | ridge15/mstl_ets5 | 0.971 FAIL |
| N07 | TREASURY | 0.440 PASS | ar12/ets8 | 0.831 PASS |
| N09 | RIVM | 0.715 PASS | ridge17/mstl_ets3 | 0.740 PASS |
| N10 | GIOS | 0.790 PASS | ridge18/mstl_ets2 | 0.840 PASS |
| N11 | XVPCA | 0.802 PASS | ridge20 | 0.783 PASS |
| N12 | SEPA | 1.083 FAIL | ar11/ets9 | 0.992 FAIL |
| N15 | DMI | 0.851 PASS | ar16/ets4 | 0.966 FAIL |
| N18 | STACKEX | 0.748 PASS | ets19/ar1 | 0.710 PASS |
| N19 | ARXIV | 0.663 PASS | ets18/ar2 | 0.735 PASS |
| T24 | LYFT | 0.788 PASS | ets13/ar7 | 0.929 PASS |
| T28 | FLUNET | 1.377 FAIL | ets18/ar2 | 0.897 PASS |
| W01 | TOR | 1.528 FAIL | ets18/ar2 | 0.908 PASS |
| X01 | DESTATIS | not_evaluable | — | not_evaluable |
| X02 | EC_OIL | 1.543 FAIL | ar11/ets9 | 1.011 FAIL |

v4 bank primary (pre-screening): 12. Lost vs v3: ZURICH (N06), DMI (N15). Gained: TOR (W01), FLUNET (T28).

## 2. v4 §9 screening (start 21:10:01, stop ~21:53 UTC+8; 12/12 sources cap reached; 2-day cap not reached)
| ID | Source | Outcome |
|---|---|---|
| S01 | Waterinfo Vlaanderen, Gete @ Budingen daily Q | ADMITTED: CL; v4 0.753 PASS; probe a/b/c clean |
| S02 | IMGW (PL) hydrology | out: only hydrological-year files overlapping the sealed period |
| S03 | Elering (EE) | out: graded X |
| S04 | NILU (NO) air | out: API 410 Gone |
| S05 | München Hirschgarten daily bikes | ADMITTED: BL; v4 0.878 PASS; probe clean (wrong ID guessed; (c) 0.946) |
| S06 | Basel ODS | out: data 2024+ only |
| S07 | Elia load | out: graded X |
| S08 | Crossref daily DOIs | out: v4 1.066 FAIL |
| S09 | Hacker News | out: no explicit data licence |
| S10 | Zenodo daily new records | ADMITTED: CM; v4 0.833 PASS; probe clean ((c) 0.740, 0 exact) |
| S11 | bioRxiv | out: no licence |
| S12 | €STR volume | out: v4 1.078 FAIL |
Drift (deepseek-v4-flash-0731): v4s1 and v4s2 before/during/after all EM 1.0, NED 0.0.

## 3. Folds (v4 §10; fold_feasibility_v8_rulev4.py, variant B)
Primary = 15 clusters → K=4, sizes [3,4,4,4], all ≥3, all placed.
- F1: ZENODO, XVPCA, TREASURY (training lacks economics)
- F2: MUENCHEN_RAD, ENERGINET, RIVM, STACKEX
- F3: WATERINFO_VL, BFE, IRCEL, TOR (training lacks hydrology)
- F4: LYFT, FLUNET, GIOS, ARXIV (training lacks health)
Primary by domain: air 4, web 4, energy 2, mobility 2, economics 1, health 1, hydrology 1, weather 0.
Secondary 5 (air 3, web 2); tertiary 9 (air 3, web 3, energy 1, health 1, hydrology 1).

Comparison, v3/A1 bank under v4 §10: primary 12 → K=4 [3,3,3,3] (ZURICH, ARXIV, RIVM | GIOS, ENERGINET, STACKEX | TREASURY, XVPCA, LYFT | DMI, BFE, IRCEL; training lacks economics in one fold). Domains: air 4, energy 2, mobility 2, web 2, economics 1, weather 1. Secondary 6; tertiary 8. (A1 locked folds as before: K=5 3/2/2/2/3.)

## 4. Issues
1. v4 is post hoc. Pass status changed for 4 tasks (N06, N15 → FAIL; T28, W01 → PASS).
2. Single-cluster domains (economics, hydrology, health) cannot have training coverage when they are in the test fold; the §10 coverage check fails for 3 of 4 folds. This is structural; no K in {3,4,6} avoids it.
3. Screening gate order: v4 §7 ran before the probe (cost). Admission is unaffected. Some sources had fewer than 2 grading searches (batched).
4. Basel ODS: one unfiltered request returned two 2025-04-03 rows (pre-sealed but outside the window). Discarded.
5. Quarantine dir /home/box/quarantine_sealed is still readable by the box user (same UID).
6. The v4 header says "≈21:05"; the hash timestamp is 21:00:43 UTC+8.
