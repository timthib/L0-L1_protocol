# Singapore API credits (`deepseek-v4-flash-0731`)

Upstream: `https://dashscope-intl.aliyuncs.com/compatible-mode/v1`. All M7+ search traffic uses the loopback gateway (`setup/gateway/llm_gateway.py`), which logs `cached_tokens` when DashScope returns them.

## 1. Implicit context caching (default)

- Shared **prefix ≥ 1024 tokens** is billed at **10%** of standard input price.
- **Harness rule:** keep a **stable system message** first (L0: `starting_context` in `agents/l0.py`); put **varying** history, reports, and task text in **user** turns only.
- Do **not** prepend changing content before the shared system block.
- Monitor cache hits: `python -m pilot.summarize_gateway_usage` on `gateway_logs/usage.jsonl`.

## 2. Batch inference (50% off)

- OpenAI-compatible **Batch API** (JSONL jobs), **not** eligible for cache discount at the same time.
- Use for **non-latency-sensitive** work: offline relabeling, bulk re-scoring, post-hoc analysis — **not** the live pilot/search inner loop (real-time gateway + paired runs).
- M8+ bulk eval replicas may use batch where the protocol allows async completion.

## 3. AI general-purpose savings plan

- Monthly commit on Alibaba Cloud for **tiered discounts (up to ~47%)** on pay-as-you-go with the **same API key**.
- Covers DeepSeek and most models; best for **multi-month** stable usage after the test plan is hashed and spend is predictable.
- Operational: purchase in the console when M8 wall period is firm; no repo change required.

## 4. Peak / off-peak pricing (UTC+8)

| Window | Input / M | Output / M |
| --- | --- | --- |
| **Peak** 08:00–22:00 | $0.44 | $1.32 |
| **Off-peak** 22:00–08:00 | $0.22 | $0.66 |

Schedule **deferrable** jobs in off-peak:

```bash
export M7_OFF_PEAK_ONLY=1   # m7_finish_then_incremental.sh waits until 22:00 CST if started in peak
```

Incremental seed extends and pilot **resume** are deferrable when not blocking a deadline.

## Observed effective rate (M7 pilot on nics, Dec 2025)

Use these for **decisions and marginal costs**, not the older \$0.15/M planning placeholder.

| Measurement | Tokens | Billed (USD) | Effective |
| --- | ---: | ---: | --- |
| Full M7 S=3 pilot (Fold 1, completed 4 Dec) | **221M** | **~\$85** | **~\$0.38/M** total tokens |
| One incremental seed on pilot footprint (`seed_extend`) | **~74M** | **~\$28** | **~\$0.38/M** |
| Gateway log `m7-*` cumulative (includes mistaken reruns) | **~514M** | order **~\$200** | same blend |

Scale **search** (B.6 target **R=8**, **I=10**, **S** seeds) by L1 token share **∝ S**:

| Search S | L1 tokens (vs S=3) | API at **~\$0.38/M** (observed) |
| ---: | --- | ---: |
| 3 | 1.00× (~1.47B planning tokens) | **~\$560** |
| 4 | 4/3× | **~\$750** |
| 5 | 5/3× | **~\$940** |
| **+1 seed** (4→5 or 3→4) | +1/3 of S=3 search tokens | **~\$190** |

**Pilot to choose S=4 vs S=5 (incremental only, after archive exists):** **~\$28** per `seed_extend` (404, then 505 if needed) on top of the **\$85** S=3 already spent — not another **\$85** full pilot.

Off-peak and cache discounts apply **on top** of these baselines; measure with `python -m pilot.summarize_gateway_usage`.

## Planning numbers (methodology B.6)

- The LaTeX-style **~\$220 / 1.47B** row remains a pre-M7 **planning** anchor; **observed Singapore spend** for the same shape is closer to the table above until we re-fit after M8.
- Apply **off-peak** and **cached input** when scheduling; document measured cache % in `milestones.md`.