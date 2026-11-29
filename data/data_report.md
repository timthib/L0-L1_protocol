# M2 data snapshot

Conclusion first. A task is **kept** only when its series was read from the locked definition, D1_sel has at least 10 scored origins, D0 has 12 scored origins, and the MASE scale is at least 1e-8. **Dropped** means the series was built and then failed one of those rules. **Blocked** means the series was not built. No D0, D1_sel, or D1_score value is quoted below: those windows are counts, timestamps, missingness, and hashes.

## 15 tasks

| Task | Status | Scored origins eval / sel / score | Expected | D0 scored | Missing D1 (count/n) | Missing D0 (count/n) | MASE scale | m used | Raw files | Download UTC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ENERGINET | kept | 37 / 27 / 27 | about 37 / about 27 / about 27 | 12 | 0/21888 | 2/8760 | 227.873 | 24 | 15 `bb3e7b67c1f2e542` | 2026-11-28T08:08:26Z |
| IRCEL | kept | 37 / 27 / 27 | about 37 / about 27 / about 27 | 12 | 985/21888 | 416/8760 | 10.946 | 24 | 5 `0f43a3a0f62d2bd3` | 2026-11-29T09:59:56Z |
| RIVM | kept | 37 / 27 / 27 | about 37 / about 27 / about 27 | 12 | 382/21888 | 47/8760 | 5.51693 | 24 | 637 `b1097818b16390c2` | 2026-11-28T08:51:51Z |
| GIOS | kept | 37 / 27 / 27 | about 37 / about 27 / about 27 | 12 | 396/21888 | 110/8760 | 12.1912 | 24 | 63 `bcca83d1820425ae` | 2026-11-29T12:24:31Z |
| XVPCA | kept | 37 / 27 / 27 | about 37 / about 27 / about 27 | 12 | 328/21888 | 52/8760 | 6.5273 | 24 | 1 `d5b59714b542989d` | 2026-11-29T12:19:49Z |
| STACKEX | kept | 35 / 26 / 26 | 35 / 26 / 26 | 12 | 0/1277 | 0/365 | 5.9065 | 7 | 316 `02bd558ef248ce57` | 2026-11-29T09:28:00Z |
| ARXIV | kept | 35 / 26 / 26 | 35 / 26 / 26 | 12 | 0/1277 | 0/365 | 4.37876 | 7 | 54 `1fedde443b68b944` | 2026-11-28T07:43:18Z |
| ZENODO | kept | 35 / 26 / 26 | 35 / 26 / 26 | 12 | 0/1277 | 0/365 | 530.011 | 7 | 1642 `3cf873885d407c54` | 2026-11-28T08:42:58Z |
| TOR | kept | 35 / 26 / 26 | 35 / 26 / 26 | 12 | 28/1277 | 52/365 | 215771 | 7 | 1 `054549ac6425d984` | 2026-11-29T10:00:59Z |
| LYFT | kept | 35 / 26 / 26 | 35 / 26 / 26 | 12 | 0/1277 | 0/365 | 3977.57 | 7 | 56 `5f39f34f1bfaba31` | 2026-11-28T07:11:03Z |
| MUENCHEN_RAD | kept | 35 / 26 / 26 | 35 / 26 / 26 | 12 | 0/1277 | 0/365 | 477.271 | 7 | 62 `4b976abfca368b2e` | 2026-11-28T07:05:47Z |
| WATERINFO_VL | kept | 35 / 26 / 26 | 35 / 26 / 26 | 12 | 1/1277 | 0/365 | 1.26177 | 7 | 1 `555b81e8ba9e35c2` | 2026-11-29T12:19:52Z |
| TREASURY | kept | 22 / 16 / 17 | 22 / 16-17 / 16-17 | 12 | 0/596 | 0/250 | 6551.06 | 5 | 1 `ab158e3f2bf94c0a` | 2026-11-28T06:58:59Z |
| BFE | kept | 26 / 19 / 19 | 26 / 19 / 19 | 12 | 0/548 | 0/52 | 504.279 | 52 | 1 `7c058f1b49005804` | 2026-11-28T07:00:06Z |
| FLUNET | kept | 30 / 21 / 29 | about 30 / about 29 / about 29 | 12 | 415/809 | 1/52 | 785.238 | 52 | 1 `5cc05f007f1848e6` | 2026-11-28T07:07:29Z |

Kept, dropped, and blocked:

- **kept** (15): ENERGINET, IRCEL, RIVM, GIOS, XVPCA, STACKEX, ARXIV, ZENODO, TOR, LYFT, MUENCHEN_RAD, WATERINFO_VL, TREASURY, BFE, FLUNET
- **dropped** (0): —
- **blocked** (0): —

## Decisions for Tim

1. **URLs were not in the locked bank or the probe excerpt.** The bank files name the clusters. The probe excerpt supplies the publisher, variable, unit, aggregation, and ids. Each fetcher uses that identity. The URL is the public endpoint of the named service, and that resolution is stated in the task notes below. Alternative: stop until Tim pastes the URLs.
2. **Gap of H.** It sits at the start of D1_eval, D1_sel, and D1_score. The 50/70/85 cuts are `int(n * fraction)` of the D1 index and are not shortened to make room for the gaps. The first origin of a window is the first legal timestamp at or after the scored start, then every stride step. Hourly legal timestamps are 00:00 UTC. Alternative: phase the stride from the series start. That missed the daily count 35/26/26; the within-window phase matches it.
3. **Origin.** The origin is the first forecast timestamp. The H targets are that step and the next H-1 steps, and they must lie inside the window. History used at predict time ends strictly before the origin. Alternative: the origin is the last observed timestamp and the targets start on the next step.
4. **Time zone.** The snapshot index is UTC. Hourly 00:00 origins are UTC. ENERGINET uses the publisher's HourUTC column. RIVM and IRCEL instants are converted from the API offset to UTC. GIOS local Europe/Warsaw labels are converted to UTC and duplicate UTC hours are averaged. XVPCA uses the probe's CET as UTC+1 with no DST, and hour-ending labels are shifted back one hour. Daily and weekly values are date labels stored at 00:00 UTC, not civil-time conversions: Divvy uses the published local start date, Munich and Waterinfo use the published local date, FluNet and BFE use the Monday that equals Sunday 24:00 when the file is labelled Sunday. Alternative: keep each publisher's local civil clock as the index.
5. **TREASURY index.** The index is the dates on which the locked Table II line was published. Holidays and other unpublished days are absent, not stored as missing. Alternative: a Monday–Friday calendar with unpublished holidays stored as NaN.
6. **D0 origins.** One per month from July 2025 through June 2026: the first index timestamp of that month whose H targets lie inside D0. They do not use the D1 stride. The D0 fit ends H steps before the end of D1 (the gap before D0 is the last H steps of D1). Alternative: the last eligible timestamp of each month.
7. **Provisional versus validated.** Where the file has no flag, settlement, official statistics, and completed API histories are tagged validated. XVPCA has no flag; the publisher revises the hourly file, so years through 2024 are tagged validated and 2025–2026 provisional. Alternative: tag every XVPCA row provisional.
8. **Event counts.** STACKEX, ARXIV, and ZENODO store 0 on a day the completed download shows no events. A hole in the download stays missing and is not filled with 0. LYFT stores 0 only inside a month whose zip was read. FLUNET weeks the publisher does not report stay missing and `is_structural_gap` is true.
9. **Disruption.** A FluNet origin is not scored when any of its H target weeks falls in 2020-W10..2021-W26 (Mondays 2020-03-02 through 2021-06-28). Those weeks remain in the history. Alternative: unscore an origin only when the whole window is inside the period.
10. **Folds.** The methodology A/B/C groups are the task sets. The 4-fold split inside the 2026-11-14 bank file is not used.

### Notes recorded while parsing

- **ENERGINET.** URL resolved from the probe name Energi Data Service ProductionConsumptionSettlement. Stored on HourUTC. HourDK is Danish local time and is kept only in the raw file. Settlement series has no provisional flag; every hour is tagged validated.
- **IRCEL.** Timeseries id 6504 from the locked id list, kept only if the metadata names NO2. Station 41B001. Timestamps stored as UTC. The probe headroom indexed the same instants as UTC+1. No validation flag in the SOS payload; tagged validated.
- **RIVM.** Station NL10738, formula NO2, Luchtmeetnet open API. The API timestamp is converted to UTC. The file has no provisional flag; hours are tagged validated.
- **GIOS.** Sensor chosen from station 16 only if it is PM10 and matches DsDziePilsud or id 101. Local Europe/Warsaw labels converted to UTC. Duplicate UTC hours are averaged (DST fallback). Tagged validated: the archival file has no provisional flag in the rows used here.
- **XVPCA.** Dataset tasf-thgu, station 08112003, pollutant NO2. 01h..24h are hour-ending labels; the timestamp is the previous hour. CET is applied as UTC+1 with no DST, matching the probe wording 'local time CET'. The file has no validation flag. Years through 2024 are tagged validated; 2025 and 2026 are tagged provisional.
- **STACKEX.** Count of questions by creation_date, UTC day, site=gis. Days with no questions are 0 when every month finished. The anonymous API refuses page > 25, so the walk is one calendar month at a time. URL is the Stack Exchange API named in the probe excerpt.
- **ARXIV.** arXiv API cat:eess.SP, which includes cross-lists. Counted by the UTC date of Atom published (v1 submittedDate). Days with no submissions are 0 when every month in 2022-01..2026-06 was fetched.
- **ZENODO.** Zenodo REST API hits.total for created:[day TO day], the query in the probe excerpt. A finished day with total 0 is a real zero. A missing file is left as a hole, not a zero. Missing day files: 0.
- **TOR.** Tor Metrics userstats-relay-country, country=all, the series named in the probe excerpt.
- **LYFT.** Trips counted by the calendar date of started_at as published (Chicago local, no timezone conversion). Days inside a downloaded month with no trips are 0. A missing month blocks the series rather than being stored as zeros. The bucket index.html does not list keys. Names come from the public S3 ListBucket XML.
- **MUENCHEN_RAD.** Tageswerte column gesamt. The CSV key is the short name Hirsch. Each year's package notes list that counter as Hirsch HLP (Birketweg), which is the locked station. Rows are kept only when those notes contain both words. URL is the Munich open-data CKAN package for each year. Missing days stay missing, not zero.
- **WATERINFO_VL.** KiWIS ts_id 69135042 from the locked id list, daily mean labelled by the local date. Tagged validated: the KiWIS payload used here has no provisional flag.
- **TREASURY.** Index is the published reporting days of this Table II line. Days the publisher does not print are absent, not missing. Amount field transaction_today_amt, millions of US dollars, category from the probe excerpt. URL resolved from the Fiscal Data deposits_withdrawals_operating_cash dataset named by that field.
- **BFE.** URL is the BFE OGD whole-history CSV named by opendata.swiss for this weekly Sunday-24:00 release. Value is the published TotalCH_speicherinhalt_gwh column, not a sum of regions and not the fill percentage. Datum weekdays present (Monday=0): [0]. Sunday labels are stored as the following Monday 00:00 UTC.
- **FLUNET.** WHO FluMart VIW_FNT, COUNTRY_CODE FRA, INF_ALL summed across SENTINEL and NONSENTINEL rows of the same ISO week. Weeks the publisher does not report stay missing and are flagged as structural gaps. They are not filled with zero. ORIGIN_SOURCE labels seen: ['NONSENTINEL', 'NOTDEFINED', 'SENTINEL']. URL resolved from the FluMart OData service whose JSON shape matches the probe headroom file.

## Surprises

- FluNet D1_sel scored origins are 21 against the methodology's "about 29". Eval is 30 and D1_score is 29, which match. Under the Monday index from 2010 and the 50/70/85 cuts, D1_sel begins on 2020-12-07, so the tail of the declared disruption (through 2021-W26) marks part of D1_sel as not scored. The floor of 10 still holds. The cuts were not moved to chase 29. The FluNet payload's earliest week label is 2014-12-29, so weeks from the 2010 index start until then are structural gaps.
- Several named services do not answer from this container (timeouts or HTTP 403). Those tasks are blocked rather than replaced with a different station or feed.

## Hashes

Manifest SHA-256: `315573808b08713be8f8bf92593f9a76f4ddf8d617ec05b949a5e854bd736594`

Harness and agent-visible parquet SHA-256:

| Task | Harness | Agent-visible |
| --- | --- | --- |
| ENERGINET | `7848e35fd64530f7f038a5ec54cca56e0fd5a515a4dbcec2e87d33d211f1a940` | `a7199ffa4b8ca2046556b7c264ca7843700fc1b0ca678d89001f018d8edcf648` |
| IRCEL | `41f1ee3c8e8b09aad127f738f2fb0894057bd7d5d587018db07756b353a28884` | `a62f199b61c9bc1bcf7f689d3a3996ff23be9f7e452f2e106f29fee4edfb104e` |
| RIVM | `a4cd3d49ed7c63694f48f5d458b34507fb27bd4c1e9da151a7066f3326e87f9d` | `a877576b042560da0df23264e491c79b279ab9c9276c39bc05b526928563e8ec` |
| GIOS | `bba8692245937a36d26e6d83109145210230cc20f608f75a90f3c9cf091d741b` | `5a8b40da18c8896ccf5d2f54e3bf4ca6edd502640926a4c2e462fdc6b6d2eb39` |
| XVPCA | `c64b27dcd23cfbd19ce9802baa44262c56543cef23aa7dd4af1d904534226a6f` | `ccd69a2047738fb30fa1b16b24efb3d44e49d0bf6bf689aec1dce0ea171521a8` |
| STACKEX | `6070c3443fc52e8b2bafe72a06e7a9f5c5650da5f809d8e4b62c95cc545f8e5b` | `be4bf4b8c4f0388863695655b3290cd1293fb0c386f8f20350e18b6a49cf9379` |
| ARXIV | `ea641746d046566d5c092f231a4da0678c4cd3d3ea57b068020e56148517094f` | `b9e0448413df8a0519c247ec8d3b0b002bcfdf534d077222755bb91d88dac422` |
| ZENODO | `db82dcfeca52c83074c7abe0210b369060e24d8c41fa7d62b6c4139944123651` | `85f22643cb7d80bbf3ca31f9865e4ec9088bf4446d7d24d3ff7b101ce4b19bd3` |
| TOR | `83dc7e1987da95a6bc2260d273d406c5a9c03a9cc5ea1008786abfa1ca6265ec` | `df425898952dabfff4c01f5ebbe8c9dd5c7b05e7a9ac7d7437b527560d2a64d1` |
| LYFT | `80cdf9c26f0982a8e4c76a0dec9c2329d641e86c9a6f146d6c4750d6239809ae` | `d5a9f34d6369733a567998cbdde361df7f6f22f934073de70b3601e34779a810` |
| MUENCHEN_RAD | `e3ad1eaea394f022603616accea717d0715dd9e0c86fab8256a3e3f453aef3ff` | `0e7680db937a9ea435027ec0699a8ee7e2911cee7829d474e2258bb67f3edb7c` |
| WATERINFO_VL | `6bdc9bce11fe0c20c5c1aafba20e3fa1a2175d632597372ef40b5e083786dee3` | `243fb9e66d88a0ae9e611c312d7dd15e51dd707e07a8bdde9b62bb786d0e2b6b` |
| TREASURY | `2d843e9da707361904c2247432756962117b79388bdcd3f6856a14dc8c03661e` | `f1a4fe2be6d5fa1054069e9f6dff6e0955ee55f2e6efce5ed75373fc2090e40d` |
| BFE | `e1bead256ffd966026545cb8bdaed38c0f6ea6c79f846394940d820bf35bdb4c` | `070ffaeea79bd5ffb5d8cfbc3a789f72a1668757b4240eb3d0ac339bedf0f718` |
| FLUNET | `15c45596af935a3e4d7f2837bef44a645b966ab5e78b195ce97d25b74a60cf6f` | `be59eeb423cfea8bae0ee7f0d406ae0e6ca2df9c0455982e0449c120de09ced6` |
