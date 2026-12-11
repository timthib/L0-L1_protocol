# M7 pilot

> **Correction, 10 Dec 2026.** The seed gate is now $\mathrm{SD_{seed}}/\sqrt{S} \le \mathrm{MDE}/2$ (methodology D-1). Recomputed: SD_seed/√3 = 0.185 against MDE/2 = 0.072, so the **seed gate still fails**. Tim decided to run the search at S = 3 anyway; this is recorded as deviation D-2 in the methodology, with its consequences. The text below is the original 4 Dec report.

The pilot finished on 4 Dec 2026 after a Singapore billing retry. **S stays 3** and the **planned R stays 8** (not changed in this run). **MDE** = 0.144 (0.65 × σ_Δ). **SD_seed** = 0.320 exceeds **MDE/2** = 0.072, so the **seed gate fails**. **SD_run** = 0.200 and **SD_run/√8** = 0.071 is at or below MDE/2, so the **run gate passes**. **Both noise gates do not pass.** Do not raise S or R without Tim. Do not hash the test plan or start the search until seed noise is resolved.

**Signal:** between-framework J_sel spread is not clearly larger than across-seed spread (ratio 0.74 < 2). Reading: **null RQ1 expected; B.7 (2) leads** if the hashed plan proceeds unchanged.

Fold 1, T_train only (ARXIV, ENERGINET, GIOS, TREASURY, ZENODO). Five L0 and five independent-sampling runs, I = 10, n = 4, S = 3, parallel gate 35, uid 999, loopback gateway upstream `https://dashscope-intl.aliyuncs.com/compatible-mode/v1`. D0, T_eval, and T_test were not loaded. Registries under `m7-runs/` were discarded after summary.

Manifest SHA-256: `315573808b08713be8f8bf92593f9a76f4ddf8d617ec05b949a5e854bd736594`. Wall-clock for the resumed run: 10840 s (~3.0 h). Summary JSON on the server: `/share/timotheethibault-local/l0l1/m7-runs/pilot_summary.json`.

## Gates (planned R = 8)

| Quantity | Value | Gate |
| --- | --- | --- |
| σ_Δ | 0.221 | sets MDE |
| MDE | 0.144 | 0.65 × σ_Δ |
| MDE/2 | 0.072 | threshold |
| SD_seed | 0.320 | **fail** (need ≤ MDE/2) |
| SD_run | 0.200 | |
| SD_run/√8 | 0.071 | **pass** (≤ MDE/2) |

## Cluster-level paired differences D(g) (L0 − independent)

Clusters: ARXIV, ENERGINET, GIOS, TREASURY, ZENODO (fold 1 tasks). Mean D = −0.084.

| Cluster | D(g) |
| --- | --- |
| ARXIV | 0.001 |
| ENERGINET | −0.387 |
| GIOS | −0.060 |
| TREASURY | 0.210 |
| ZENODO | −0.183 |

## Elected J_sel on T_train (winners)

| Run | L0 J_sel | Independent J_sel |
| --- | --- | --- |
| 1 | −0.305 | −0.176 |
| 2 | −0.291 | −0.239 |
| 3 | −0.238 | −0.302 |
| 4 | −0.356 | −0.287 |
| 5 | −0.416 | −0.185 |

Framework hashes for elected L0 winners (run 1–5): `b780129a92a97ad8…`, `b764c800bd11d25d…`, `682d3d796f715a6d…`, `71f5dbd7f30a8cc4…`, `73e3dc8a5bece19f…` (full hashes in `pilot_summary.json`).

## L1 totals (pilot)

| Measure | Count / total |
| --- | --- |
| L1 runs | 5760 |
| uid 999 scopes | 5760 |
| LLM tokens | 221023098 |
| L1 CPU core-seconds | 195287 |
| L1 GPU-seconds | 48933 |
| Harness eval CPU core-seconds | 73209 |

## Schedule note

Tim decided on 3 Dec 2026 that the **search may start before 9 Dec 2026** once M7 gates and M8 are satisfied; the **planned R stays 8**. The 9–16 Dec wall arithmetic in methodology B.6 stays as a planning reference only.

## Singapore / gateway

During the 3–4 Dec outage, Model Studio Singapore returned **Arrearage** (HTTP 400) and **AccessDenied.Unpurchased** (HTTP 403). After billing cleared on 4 Dec, direct and loopback completions returned **HTTP 200** for `deepseek-v4-flash-0731`.