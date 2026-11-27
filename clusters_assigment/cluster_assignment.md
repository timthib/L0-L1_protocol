# Cluster assignment for the three-fold rotation design

Valid. Frequencies and MASE periods are filled for all 15 clusters. No difficulty measure exists, and none was used.

## Assignment

| Cluster | Domain | Series | Frequency | m | Grade | Group |
|---|---|---|---|---:|---|---|
| ENERGINET | energy | DK1 gross electricity consumption (MWh) | hourly | 24 | borderline | A |
| BFE | energy | Swiss hydro reservoir energy content (GWh, Sunday 24:00) | weekly | 52 | clean-low | B |
| IRCEL | air | NO2, Brussels Arts-Loi (41B001) | hourly | 24 | clean-medium | C |
| RIVM | air | NO2, Wekerom-Riemterdijk (NL10738) | hourly | 24 | clean-medium | C |
| GIOS | air | PM10, Dzierżoniów ul. Piłsudskiego | hourly | 24 | clean-medium | A |
| XVPCA | air | NO2, Manlleu, Osona (08112003) | hourly | 24 | borderline | B |
| TREASURY | economics | Daily Treasury Statement, withheld individual/FICA taxes ($M) | business-daily | 5 | borderline | A |
| STACKEX | web | New questions on gis.stackexchange.com | daily (UTC day, counted from events) | 7 | clean-medium | B |
| ARXIV | web | eess.SP submissions including cross-lists, by submission date | daily (UTC day, counted from events) | 7 | clean-low | A |
| ZENODO | web | daily new records | daily | 7 | clean-medium | A |
| TOR | web | Directly connecting relay users, all countries | daily | 7 | borderline | C |
| LYFT | mobility | Divvy trips (T24) | daily | 7 | borderline | C |
| MUENCHEN_RAD | mobility | Hirschgarten bike counts | daily | 7 | borderline | B |
| WATERINFO_VL | hydrology | Gete at Budingen discharge | daily | 7 | clean-low | B |
| FLUNET | health | FluNet France (T28) | weekly | 52 | clean-low | C |

Hourly MASE uses m = 24 on all five hourly series. Lag 168 is an alternative baseline only. TREASURY is business-daily, so m = 5.

## Rules

- Five clusters in each of A, B and C.
- IRCEL with RIVM, and ZENODO with ARXIV, in the same group.
- TREASURY, FLUNET and WATERINFO_VL in three different groups.
- Balance score is domain plus frequency only. Contamination grade is reported and is not in the score. There is no difficulty measure.
- Among assignments at the minimum score, keep those with the suggested frequency split: hourly 2/1/2, daily 2/3/2, weekly 0/1/1 across A/B/C. A has no weekly cluster. TREASURY (business-daily) is in A.

## Balance

Score **7.333333** (minimum **7.333333**). Valid assignments **16380**. At the minimum **672**, of which **56** match the suggested frequency split. Draw uniform with `random.Random(20261127)` after sorting those candidates.

### Domain

| Group | Counts |
|---|---|
| A | air: 1, economics: 1, energy: 1, web: 2 |
| B | air: 1, energy: 1, hydrology: 1, mobility: 1, web: 1 |
| C | air: 2, health: 1, mobility: 1, web: 1 |

Sum of squared deviations: 4.666667.

### Frequency

| Group | Counts |
|---|---|
| A | business-daily: 1, daily: 2, hourly: 2 |
| B | daily: 3, hourly: 1, weekly: 1 |
| C | daily: 2, hourly: 2, weekly: 1 |

Sum of squared deviations: 2.666667.

## Checks

All passed before the files were written.

- 15 clusters, each with a frequency and an integer m.
- Totals: 5 hourly, 7 daily, 1 business-daily, 2 weekly.
- Every hourly series has m = 24 and alternative lag 168. TREASURY has m = 5. Both weekly series have m = 52. Every daily series has m = 7.
- No cluster has a baseline MASE or a difficulty value. The score dimensions are domain and frequency.
- Chosen groups have size 5, the two pairs share a group, and the three singleton domains are separated.
- Chosen frequency counts equal the suggested split.
- SHA-256 of `cluster_assignment.json`: `ab2ac6b46270027ca00dceb9b0f21f595114ac8294b950e1f8627629722b6654`.

## Reproducibility

- Exhaustive enumeration of labelled 5/5/5 partitions. No series file is read and there is no network call.
- Seed **20261127**. Candidates sorted by the member tuples of A, B, C before the draw, so the seed picks an index and not a hash order.
- Groups: A = ARXIV, ENERGINET, GIOS, TREASURY, ZENODO; B = BFE, MUENCHEN_RAD, STACKEX, WATERINFO_VL, XVPCA; C = FLUNET, IRCEL, LYFT, RIVM, TOR.
