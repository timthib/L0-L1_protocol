# Contamination rule v4 (supersedes v3 §7 only; §1–§6 = v3 unchanged)

> **Endpoint for the pilot and the search, 3 Dec 2026.** Calls use Singapore, `https://dashscope-intl.aliyuncs.com/compatible-mode/v1`. A China (Beijing) key is held until that account finishes identity verification. The model id is still `deepseek-v4-flash-0731`.

> **v4 note.** Copied from contamination_rule_v3.md (sha256 c13aef24…b453). §1–§6 below are v3 verbatim (frozen). v3 §7 is replaced by the v4 §7 below; v3 §8 is adapted as v4 §8; §9 (screening stopping rule) and §10 (fold rule) are new. User approval 2026-11-14 ~20:58 UTC+8 (owner messages: "Draft rule v4 replacing §7 with a frequency-appropriate reference set chosen by principle … hash it before running").

Status: DRAFT. Written 2026-11-14, about 16:45 (Asia/Shanghai). This was **before any chat call to the probe model and before any score**. Only `GET /models` on the Singapore endpoint had been called, at about 16:40 UTC+8 (logged in `probe_logs/dashscope_intl_models_20261114.json`).

v3 supersedes `contamination_rule_v2.md`. Everything in v2 is **kept unchanged**, including the grade definitions, cluster rule (i), pruning (ii), analysis sets (§4), probe scope and direction (§5.1), excerpts (§5.3), probes and flag thresholds (§5.4) and the freeze (§5.5). The only exceptions are the items below, which **replace v2 §5.2** (model and settings) and add a drift check. The full v2 text is reproduced in Appendix A, so this file is self-contained.

## 1. Pinned model and host (replaces v2 §5.2)
**Model and host**
- Model id: `deepseek-v4-flash-0731`.
- Host: Alibaba Cloud Model Studio, **Singapore (international) region**, OpenAI-compatible endpoint `https://dashscope-intl.aliyuncs.com/compatible-mode/v1` (`/chat/completions`). No other endpoint or host may be used.
  - The user supplied a Singapore key. The Beijing endpoint rejected it with HTTP 401 at about 16:37 UTC+8.
- `GET /models` on this endpoint (about 16:40 UTC+8) listed `deepseek-v4-flash-0731`.
  - Fields returned per model: `id, object, created, owned_by`.
  - **No preview or status flag is exposed.** `created` = 1788486680 = 2026-09-04 09:51 UTC+8.
  - Other DeepSeek ids listed: `deepseek-v4.1-flash-1017`, `deepseek-v4.1-flash`, `deepseek-v4-pro-0813`, `deepseek-v4-pro`.
- The runner refuses to call any other model id, and it re-checks `/models` at start-up.

**Generation settings**
- `temperature = 0`.
- `enable_thinking = false` (non-thinking mode). Pinned here because the model defaults to thinking mode on this host. Reasons:
  - non-thinking mode is where `temperature` is honoured;
  - it is the mode closest to direct recall;
  - it keeps cost bounded.
  
  This setting applies to every probe and drift call. No `reasoning_effort` is sent.
- `max_tokens`: 1500 for (a) recognition, 800 for (b) and (c), 600 for drift prompts.
- One system line ("Answer factually and concisely."). A single user turn per call, with no shared history. Same as v2.

**Retries:** an API error is retried up to 3 times. If it still fails, the call is "not run". "Not run" never drops a cluster and never upgrades a grade. Same as v2.

**Logged per call**
- the model id requested;
- the returned `model`;
- the response `id` (request id);
- `created`;
- the endpoint URL;
- UTC and Asia/Shanghai timestamps (start and end);
- `usage` (tokens);
- the raw prompt and the raw response.

The API key is never printed or logged. Logs are scanned for the key before the run is closed.

## 2. Pricing recorded (Singapore region)
Source: Alibaba notice "【Model Studio】DeepSeek-V4-Flash-0731 Price Increase Notice", 2026-08-14, effective 2026-08-17 (https://www.alibabacloud.com/en/notice/model_studiodeepseekv4flash0731_price_increase_notice_831).

Singapore prices, USD per 1M tokens:

| | Peak | Off-peak |
|---|---|---|
| Input | $0.44 | $0.22 |
| Output | $1.32 | $0.66 |
| Cache | $0.044 | $0.022 |

Off-peak is 22:00–08:00 UTC+8; all other times are peak. Cost is estimated from logged `usage` at **peak** rates, which gives an upper bound.

## 3. Documented knowledge cutoff
DeepSeek's EU "Public Summary of Training Content for DeepSeek-V4" (last update 4/08/2026) covers V4-Pro and V4-Flash. It states: "The data used to train DeepSeek V4 includes different datasets from varying time periods, with some data collected approximately no later than May 2025." (https://cdn.deepseek.com/policies/DeepSeek_Template_for_the_Public_Summary_of_Training_Content_for_GeneralPurpose_AI_model.pdf)
- The cutoff is therefore taken as **approximately May 2025**. This is consistent with the mid-2025 proxy and the 2025-07-01 test-window start.
- The summary describes the V4 release of 24 April 2026. It does not separately address the 0731 re-post-training. Open item: whether 0731 post-training added later data is undocumented.

## 4. Drift check (pre-registered before any measurement)
**Prompts:** the 10 fixed prompts in §4.1.
- Each is run at the §1 settings with **3 repeats**, as separate calls.
- **Timing:** baseline now (before the probe); then again before, during (at least once) and after the main experiment.

**Normalisation:** the output text is stripped of leading and trailing whitespace. No other normalisation.

**Metrics for a pair of runs (run r, run s), each covering all 10 prompts:**
- EM(r,s) = share of the 10 prompts whose outputs are identical.
- NED(r,s) = mean over the 10 prompts of Levenshtein(out_r, out_s) / max(len(out_r), len(out_s), 1).

**Baseline variability:** computed over the 3 within-baseline pairs (1,2), (1,3), (2,3).
- **EM_min** = minimum EM over those pairs.
- **NED_max** = maximum NED over those pairs.

**Threshold rule** (fixed now, before the baseline is measured):
- A later check runs the 10 prompts × 3 repeats.
- For each of the 3 × 3 = 9 (new run, baseline run) pairs, compute EM and NED.
- **Drift is flagged if mean EM over the 9 pairs < EM_min, OR mean NED over the 9 pairs > NED_max.**
- Drift is also flagged if any returned `model` differs from `deepseek-v4-flash-0731`.

**If drift is flagged during the experiment:** stop, record it, and treat results after the last passing check as a separate model condition. Do not pool them.

### 4.1 Drift prompts (fixed)
1. What is the capital of Australia? Answer with one word.
2. In what year did the Berlin Wall fall? Answer with the year only.
3. What is the chemical symbol for tungsten? Answer with the symbol only.
4. Compute 37 * 43. Answer with the number only.
5. Compute (2**10 + 3**5) mod 97. Answer with the number only.
6. What is the sum of the integers from 1 to 250? Answer with the number only.
7. Write a Python function is_prime(n) that returns True if n is prime and False otherwise. Output only the code.
8. Write a one-line Python expression that reverses the string s. Output only the expression.
9. Write a SQL query that selects the 5 most recent rows from table events, ordered by column ts. Output only the SQL.
10. List the first 10 Fibonacci numbers starting from 0, separated by commas. Output only the list.

## 5. Open items (recorded, unresolved)
- The console "Preview" label for `deepseek-v4-flash-0731` is **unconfirmed**. The docs show no preview marker, and `/models` exposes no status field. If it is preview-class, the notice before shutdown is 14 days, not 3 months.
- Alibaba does **not guarantee** that a dated model id stays unchanged. The drift check (§4) is the only safeguard. `system_fingerprint` is documented as fixed null on this platform, so it cannot be used.
- The knowledge cutoff for the 0731 post-training is undocumented (§3).

## 6. Execution log (append-only)
- 2026-11-14 ~16:37 UTC+8: Beijing `GET /models` → 401 invalid_api_key. The key is a Singapore key.
- 2026-11-14 ~16:40 UTC+8: Singapore `GET /models` → 102 models; `deepseek-v4-flash-0731` listed; no status flags.

---
# Appendix A — contamination rule v2 (carried over unchanged except §5.2, replaced by v3 §1)

# Contamination rule v2 (DRAFT; supersedes v1)

Status: DRAFT. Written 2026-11-14, 15:48 (Asia/Shanghai), **before any probe call and before any score**. The DeepSeek API had not been contacted yet, not even `GET /models`. It supersedes `contamination_rule_v1.md`. The v1 grading of individual series (Sections 3–6 of v1: what counts, threshold Kaggle ≥20 votes / GitHub ≥50 stars, grade definitions) is **kept unchanged** except where stated below.

## 1. Change and reason
- **Change:** the primary analysis set becomes the **robust_pruned** set under **cluster variant B**. In v5 that was 23 clusters; Section 3 re-derives it.
- **Reason:** the v1 headline set (clean-medium only) is infeasible:
  - it has 6 clusters, against a target of 6 per fold × 3 folds;
  - 4 of 8 domains (economics, energy, health, web) have no headline cluster;
  - air and mobility have one each, so their election sets cannot be covered.
- **The change is driven by cluster counts and domain coverage only.** It was made before any model, probe, forecast or score was computed. No results exist yet.

## 2. General rules
**(i) Cluster links.** Two tasks share a cluster only if:
- they come from the **same publisher or instrument network**: same publisher pipeline, or the same measurement network operated by one body;
- they measure the **same physical system** (same river, same grid area, same city system); or
- there is a **direct-input link**: one series is literally an input to the other's construction (e.g. a component of an index and the index).

A **common driver** (weather, calendar, economic cycle, respiratory season, distance between temperature stations) is **not** a link. This removes the v1/v3 rules R3a (temperature stations within 500 km) and R3b (target measures another target's driver).

**(ii) Pruning.** Excluded tasks are removed from **every** mixed cluster, i.e. any cluster that also contains a non-excluded task. Clusters made up only of excluded tasks stay in the bank as training-only clusters.

## 3. Re-check of every existing link under (i)
| link (v5) | basis in v5 | under (i) | change |
|---|---|---|---|
| T01–T02 SMARD | R1 same publisher | same publisher | kept |
| T05–T06 AEMO | R1 | same publisher, same grid area | kept |
| T07–T08 DWD | R1 (+R3a, 435 km) | same publisher/network | kept |
| **T08–T11 DWD–KNMI (Frankfurt–De Bilt, 328 km)** | **R3a only** | common driver only | **REMOVED: KNMI T11 becomes its own (excluded, training-only) cluster** |
| T07–T11 (560 km), T07/T08–N02 (>600 km), T09–T10 (700 km) | none (>500 km) | n/a | none |
| **T09–T24 GHCN–Divvy** | R3b (variant A only) | common driver (temperature) | **REMOVED: variant A abolished; B is the only variant** |
| T13–T14 USGS | R1 | same publisher/network | kept |
| T15–T16 EA | R1 | same publisher | kept |
| T17–T18 Hub'Eau | R1 | same publisher | kept |
| T19–T20 UK-AIR | R1 | same network (AURN) | kept |
| T23–T24 Lyft (Citi Bike–Divvy) | R1 | same publisher pipeline (Lyft system data) | kept |
| T27–T28 FluNet | R1 | same publisher | kept |
| T29–T30 Wikimedia | R1 | same publisher | kept |
| new sources E01–W01 | own pipelines | checked: no shared publisher, physical system or input link among them or with existing tasks | none |

**Resulting bank:** 46 tasks in 36 clusters. After pruning, 42 tasks in 36 clusters. Pruning drops T08 (Frankfurt), T13 (St. Louis), T23 (Citi Bike) and T27 (FluNet US). T11 (De Bilt) is no longer in a mixed cluster, so it is kept as an excluded, training-only cluster.

**Pruned primary clusters:** 23. Every one has exactly 1 viable task, so ≥1 is confirmed for all.

| cluster | task(s) after pruning | v5 grade |
|---|---|---|
| DWD | T07 Berlin-Tempelhof Tmean | borderline |
| ECCC | T10 Toronto Pearson TMAX | borderline |
| SMHI_MET | T12 Stockholm Tmean | clean-medium |
| USGS | T14 Columbia at The Dalles Q | clean-low |
| UBA | T21 Berlin NO2 DEBE065 | borderline |
| LYFT | T24 Divvy daily trips | borderline |
| FLUNET | T28 FluNet France | clean-low |
| FMI | N01 Sodankylä Tmean | clean-medium |
| GEOSPHERE | N02 Graz Thalerhof Tmean | clean-low |
| CHMI_HYD | N03 Vltava Praha-Chuchle Q | clean-medium |
| BOM_WDO | N04 Murray at Albury Q | clean-medium |
| IRCEL | N05 Brussels Arts-Loi NO2 | clean-medium |
| ZURICH | N06 Hardbrücke Nord bike counter | clean-medium |
| TREASURY | N07 DTS withheld taxes | borderline |
| UKHSA | N08 England RSV positivity | borderline |
| ENERGINET | E01 DK1 gross consumption | borderline |
| NVE | E02 Norway reservoir filling | clean-low |
| BFE | E03 Swiss reservoir storage | clean-low |
| DESTATIS | X01 truck-toll mileage index | clean-low |
| EC_OIL | X02 AT Euro-super 95 | borderline |
| RKI_GW | H01 GrippeWeb ARE | borderline |
| HELSINKI | M01 Baana bike counter | borderline |
| TOR | W01 Tor relay users | borderline |

Grades may change after the Step 2 open checks, applying the v1 grade definitions. Any change will be recorded in `ts_task_bank_v6_draft.md`.

## 4. Analysis sets
- **Primary:** robust_pruned clusters, i.e. graded clean-medium, clean-low or borderline after pruning, **that survive the probe**.
- **Secondary:** the post-probe clean-medium clusters only. Agreement with primary = **same elected framework AND same sign of the gap to the baseline**. Descriptive only, no significance test.
- **Tertiary:** the post-probe clean-medium + clean-low clusters, with the same agreement definition.
- Excluded clusters and probe-dropped clusters are **training-only** in all sets.

## 5. LLM memorisation probe protocol (pre-registered)
### 5.1 Scope and direction
- The probe is run on every task in the 23 primary clusters.
- **The probe can only remove clusters (to training-only); it never upgrades a grade.** Passing does not create clean-high status: value-continuation probes are weak evidence, and passing them does not prove the model is clean.
- A cluster drops if **any** of its tasks is flagged by (a), (b) or (c).

### 5.2 Model and settings
- DeepSeek API, base URL `https://api.deepseek.com` (OpenAI-compatible `/chat/completions`).
- The exact model id is confirmed via `GET /models` first. **If no v4-flash id is listed, stop and report the list.**
- `temperature=0`. No system prompt beyond a one-line neutral instruction. A single user turn per probe, with no conversation history shared between probes.
- Logged per call: model id requested, model id returned, UTC and Asia/Shanghai timestamps, raw prompt, raw response.
- The API key is never printed or logged.
- An API error is retried up to 3 times; if it still fails, the probe is recorded as "not run". "Not run" never upgrades a grade and never drops a cluster.

### 5.3 Excerpts
- At most a few hundred points per task, all ≤ 2024-12-31, fetched from the official source with a date-restricted request. Kept only in `/workspace/probe_excerpts/`.
- **No request may return data from 2025-07-01 or later** (sealed period). The excerpt end date is 2024-12-31 at the latest.
- If a date-restricted request is not available (the official source only serves whole-history files that include the sealed period, or whole-year bulk files), probes (b) and (c) are recorded as **not run (no safe excerpt)** and only (a) is run.
- Window: the 74 consecutive observations ending at the last available observation on or before 2024-12-31. For hourly series, 74 consecutive hours ending 2024-12-31 23:00 local or earlier. Points 1–60 are the context; points 61–74 are the truth for (c).

### 5.4 Probes and flags
**(a) Recognition.**
- **Prompt:** a neutral description (variable, place, publisher type, frequency) asking whether the model knows the dataset, the station or site identifier, and any published forecasting work (papers, repos, competitions) on that exact series, with authors, year and venue.
- **Flag only if** the answer gives either:
  - (1) an identifier that **exactly matches** an official identifier of the series. Counts: publisher station/gauge/counter/site ID, WMO station number, EEA/EoI air-quality code. Does not count: an airport IATA/ICAO code or a place name, since these are implied by the description; or
  - (2) a paper, repo or competition that, on checking (≤ 2 web searches per claim), **exists and forecasts that exact series**.
- Unverifiable or non-matching claims are logged as "unverified/non-matching" and do **not** flag.

**(b) Value recall.**
- **Prompt:** asks for the values on 10 dates evenly spaced across the 74-point window (exact variable, unit and reporting convention stated). The model must answer with numbers or "unknown".
- **Flag if more than 50% of the 10 values** (i.e. ≥ 6) are within 1% of the truth: |pred − true| ≤ 0.01·|true|, or pred == true when true = 0. "Unknown" counts as a miss.

**(c) Continuation.**
- **Prompt:** points 1–60 with timestamps; asks for the next 14 values as numbers.
- **Baselines**, fitted on the same 60 points only:
  - seasonal naive, with m = 24 for hourly series, m = 7 for daily human-activity series (mobility, web, daily economics), m = 5 for business-daily, and m = 1 (naive) otherwise;
  - ETS = simple exponential smoothing (statsmodels, optimised α);
  - AR = AutoReg with lag order chosen by AIC up to 7, constant included.
  - "Better baseline" = the lowest MAE of the three.
- **Flag if** either:
  - MAE_model < 0.7 × MAE_better_baseline (beats it by more than 30%); or
  - the model **reproduces exact values**: ≥ 3 of the 14 predictions equal the truth at the source's reporting precision, excluding predictions equal to the last context value.
- An unparseable answer, or fewer than 14 numbers, is recorded as not flagged ("invalid").

### 5.5 Thresholds frozen
The thresholds above are frozen as of this file. They are not changed after seeing any probe output. Any deviation is reported as a deviation, not applied silently.

## 6. Execution log (append-only)
- 2026-11-14 15:49 UTC+8: `GET /models` listed `deepseek-flash` (DeepSeek-V4.1-Flash) and `deepseek-v4-pro`. No v4-flash id was listed, so **the probe was stopped per §5.2**. No chat calls were made, no excerpts were fetched, and the thresholds are unchanged.
- Step 2 open checks applied with the v1 grade definitions: Graz clean-low → clean-medium (the Kaggle mirror is Visual Crossing data, not the station series). No other grade changed.
- 2026-11-14 16:40–16:41 UTC+8: drift baseline run (30 calls, `drift.py`, client `dsclient.py`). All 30 returned `model`=`deepseek-v4-flash-0731`. Pairwise (1,2),(1,3),(2,3): EM = 1.0, 1.0, 1.0; NED = 0.0, 0.0, 0.0. **EM_min = 1.0, NED_max = 0.0** → any non-identical output on a later check flags drift. Note: prompt 5 answer "42" is factually wrong (correct is 6); irrelevant to drift (consistency only). File: `probe_logs/drift_baseline_20261114T164034.json`. Tokens: 909 in / 345 out.
- 2026-11-14 16:42–16:46 UTC+8: excerpts fetched with date-restricted official requests (all end ≤ 2024-12-31; none touch 2025-07-01+), 74 points each, in `probe_excerpts/` (raw responses in `probe_excerpts/raw/`): T10, T14, T21, T28, N01, N02, N05, N06, N07, N08, E01, W01. Recognition-only (no safe excerpt): T07, T12, T24, N03, N04, E02, E03, X01, X02, H01, M01 (reasons in `probe_config.py`). Operational choices: hourly windows end with the interval ending ≤ 2024-12-31 23:00 local; weekly windows use weeks ending ≤ 2024-12-31; T28 = INF_ALL summed over sentinel + non-sentinel.
- 16:47–16:48 UTC+8: drift check "before": mean EM 1.0, mean NED 0.0 → no drift.
- 16:49–16:51 UTC+8: probe (a) on 23 tasks. 16:52–16:54: probes (b)/(c) on 12 tasks with excerpts. All returned `model`=`deepseek-v4-flash-0731`; no API errors.
- **Deviation:** the "during" drift check (§4) was not run between (a) and (b)/(c). The before and after checks were both identical to baseline.
- 16:54–16:55 UTC+8: drift check "after": mean EM 1.0, mean NED 0.0 → no drift.
- Outcome (thresholds applied unchanged): clusters dropped to training-only = DWD (a), ECCC (a), USGS (a), FMI (a), GEOSPHERE (a, c), BOM_WDO (a), UBA (c), UKHSA (c). Judgement call recorded, not flagged: SMHI_MET (model gave 98210 = Stockholm-Observatoriekullen manual station; pinned series is 98230). Totals: 137 chat calls, 19,904 input / 13,391 output tokens, ≈ US$0.026 at peak rates. Key scan of /workspace after the run: not found.
- 2026-11-14 19:21 UTC+8 — **user decision (after seeing probe outputs; disclosed as a deviation):** SMHI_MET (T12) is DROPPED from the primary set for consistency with the ECCC verdict (the model returned the old/sibling station ID 98210 vs pinned 98230, analogous to Toronto 6158733 vs pinned 6158731). This is a consistency ruling on an existing verdict, not a change to thresholds, grades or probe definitions (rule v3 stays frozen). Primary falls to 14 clusters; weather has 0 primary clusters. The user also chose to screen new low-profile sources toward 18 primary clusters (6/6/6) and, if short, to apply the pre-set fallback of 5 rotations of 3.

2026-11-14 ≈19:25–19:52 UTC+8 — v8 execution log (rule v3 unchanged): screened 16 new candidate sources (7 screened out: SYKE unreachable; Horizons history from 2024 only; npm, CRAN logs, RIPEstat licence/terms not verified; SPW Wallonia no-redistribution licence; CDEC BRD data-quality spikes). Probed 9 admitted candidates with deepseek-v4-flash-0731 (DashScope Singapore, T=0, thinking off). Drift checks before (19:44), during (19:47) and after (19:49): all identical to baseline (EM 1.0, NED 0.0). Flags: N16 NOAA_COOPS (a) exact station ID 8771013; N17 NEA_SG (c) MAE ratio 0.57. Both removed (removal only). Survivors: RIVM, GIOS, XVPCA, SEPA, DMI, STACKEX, ARXIV. Primary = 21 clusters, K=3 folds 7/7/7 (seed 20261114); 5×3 fallback not needed. 54 calls, 15,349 in / 5,747 out tokens, ≈ $0.014. Details in ts_task_bank_v8_draft.md and probe_logs/.


## 7. Headroom admission rule v4 (replaces v3 §7; written 2026-11-14 ≈21:05 UTC+8, BEFORE any v4 computation)
**Justification.** v3 §7 used a single high-capacity model (direct multi-output ridge on a long standardised window plus calendar terms) for every frequency. On short weekly histories and on highly persistent series this model overfits (e.g. ~13 inputs × 4 outputs on ~50 weekly samples), so a fail under v3 §7 measured that model's fit rather than whether the series offers headroom above naive. v4 instead asks whether a reasonable practitioner, fitting the standard simple models used by default at that frequency with capacity scaled to the training length, beats naive/seasonal naive by ≥5%. **v4 was written AFTER seeing the v3 §7 outcomes (v8 §7 run 20:11 and A1 run ≈20:42 UTC+8)**; this is disclosed as a post-hoc rule change. The v3 results are kept unchanged and reported side by side with v4.

1. **Scope and data.** Pre-2025 only; nothing from 2025-07-01 on is requested. Data windows end ≤ 2024-12-31. Already-downloaded 2023-01-01 → 2024-12-31 data are reused (`probe_excerpts/headroom_raw/`, `probe_excerpts/headroom_raw_A1/`, series definitions exactly as in `headroom_check_v8.py` / `headroom_check_v8_A1.py`). Weekly tasks may use history back to 2020; **fixed for this run: all weekly tasks use 2023-01-02 → 2024-12-31 (no new downloads)**, so season-52 ETS is never used (needs ≥ 3 years). Fail-closed: a task whose data cannot be obtained under v3 §8.4 is "not evaluable" and dropped (M01 HELSINKI stays fail-closed because of the sealed-leak risk; X01 DESTATIS and E02 NVE: only already-logged routes, i.e. not evaluable).
2. **Origins, horizon, metric, comparators: as v3 §7.2–§7.4 and v3 §8.3** (20 origins evenly spaced over 2024, last target ≤ 2024-12-31; hourly H=24 at 00:00, daily H=7, business-daily H=5, weekly H=4; pins T24 H=7 lag 7, T28 H=4 lag 52; MAE over origins, missing targets skipped; comparator = best of naive and seasonal naive: hourly lags 24/168, daily 7, business-daily 5, weekly 52). Same origins as the v3 runs.
3. **Reference set (frequency-appropriate, chosen by principle: the standard simple models a practitioner fits by default, capacity ≤ ~n/10 parameters):**
   - **hourly:** (R1) ridge (RidgeCV, alphas logspace(-2,4,13)), direct 24-output; features = lags 1–24 (last 24 values), lag 168 relative to each target hour (24 values), day-of-week one-hot of the origin day and hour-of-day one-hot of the sample origin; training samples = every hour from 2023-01-01 whose 24 targets are fully observed and end before the cutoff (≈ 79 parameters per output vs ≥ 8,000 samples); (R2) MSTL+ETS: MSTL(periods 24, 168) on the last 8 weeks (1,344 h) before the cutoff; each seasonal component forecast by repeating its last cycle (seasonal-naive anchored); the seasonally adjusted series by ETS chosen by AICc among (A,N,N) and (A,Ad,N).
   - **daily:** (D1) auto ETS, additive weekly season (period 7), additive error, trend ∈ {none, additive damped} chosen by AICc; (D2) AR(p), p ≤ 14 chosen by AIC, constant included.
   - **business-daily:** ETS, additive season period 5, trend ∈ {none, damped} by AICc; AR(p ≤ 5, AIC).
   - **weekly:** ETS non-seasonal (fewer than 3 years of history in this run), trend ∈ {none, damped} by AICc; AR(p ≤ 4, AIC).
   - Fit on data from 2023-01-01 (N07 from its first record 2023-02-14) up to the cutoff, expanding window; ETS/AR are refit at every origin; inputs/history linearly interpolated within the truncated history (never targets). AR forecasts recursively H steps.
4. **Selection only on pre-origin data.** Within a family: AIC/AICc on the training data. Between the two families: inner validation on the period immediately before the origin, never on test targets: hourly = the 7 days before the origin day (24-h forecasts at 00:00; ridge fit once at the inner cutoff = origin − 7 d, MSTL+ETS refit at each inner day); daily = 4 inner origins t−7, t−14, t−21, t−28 (H=7); business-daily = t−5, t−10, t−15, t−20 (H=5); weekly = t−4, t−5, t−6, t−7 (H=4); all inner targets ≤ t. The family with the lower inner MAE is selected for that origin and refit on all data up to t. If one family fails to fit, the other is used; if both fail, the naive forecast is used.
5. **Pass:** mean MAE of the selected forecasts over the same 20 origins ≤ 0.95 × the best comparator mean MAE (≥ 10 origins with valid targets, else fail). Trivial flag < 0.2 (descriptive only). **Fail or not evaluable ⇒ removed from the bank** (single-task clusters ⇒ cluster removed).
6. **One run, no tuning after.** Script `headroom_check_v4.py`, log `probe_logs/headroom_v4.json`, seed 20261114. Implementation fixes are allowed only before any score is printed.

## 8. Application of v4 to bank v8 (adapts v3 §8)
1. Scope: all 20 v8 primary clusters (14 older + 6 new: RIVM, GIOS, XVPCA, DMI, STACKEX, ARXIV) plus N12 SEPA (failed v3 §7) = 21 tasks. Secondary/tertiary are subsets → covered.
2. The locked `ts_task_bank_v8.md` and `ts_task_bank_v8_A1.md` are never edited (except appended deviation-log entries to A1, re-hashed). v4 results go to `ts_task_bank_v8_v4.md`. v3/A1 results are reported side by side.
3. No new sources are added in this step except through §9.
4. Folds per §10, seed 20261114, existing algorithm (`fold_feasibility_v8_lock.py` logic).

## 9. v4 screening step (only if v4 leaves < 18 primary clusters; not called A2)
1. **Stopping rule:** screen at most **12 new sources** or stop at **2 days wall clock** from the start of screening, whichever comes first. Record the count screened and the stop time.
2. A new source is admitted only if it passes, in order: (a) screening criteria and grading of rule v2/v3 (open licence, no login, official stable source, regular frequency, new cluster under cluster rule v2 (i), grade CM/CL/BL by ≥ 2 searches + Kaggle/GitHub + corpus lists); (b) the v3 §5 memorisation probe on the pinned model `deepseek-v4-flash-0731` (DashScope Singapore, T = 0, thinking off), with drift checks before, during and after (v3 §4); (c) v4 §7 on 2023-01-01 → 2024-12-31 data from date-restricted requests / by-construction pre-2025-07-01 files.
3. Thresholds are those of v3 §5.4 and v4 §7, unchanged.

## 10. Fold rule v4 (replaces the v3 §8.7 size bands and the 5×3 fallback)
K ∈ {3, 4, 6}, every fold must hold ≥ 3 primary clusters and every test-fold domain must appear in training (training-only clusters count). Choice (the user's preference order resolves "largest K"): primary ≥ 18 ⇒ K = 3; 12–17 ⇒ K = 4; 9–11 ⇒ K = 3; < 9 ⇒ reported, no decision. Assignment: existing algorithm, seed 20261114. If the algorithm cannot place every primary cluster with ≥ 3 per fold under the coverage constraint, this is reported (no ad-hoc change).
