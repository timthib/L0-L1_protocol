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

## Planning numbers (methodology B.6)

- Update blended planning rate with **off-peak** when scheduling nights; apply **~10% input** reduction where cache hit rate is high (measure from logs).
- **Batch** and **savings plan** are multipliers on top — document actuals in `milestones.md` after each milestone.