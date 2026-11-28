# deepseek-v4-flash (V4, not V4.1): pinned-provider survey (2026-11-14, ~16:10 UTC+8)
Research only. No sign-ups, no chat calls, no data fetched. Rule files untouched.
Only listing endpoints called: DeepSeek GET /models (existing key, 16:05 UTC+8, saved to probe_logs/models_list_recheck_20261114_1605.json),
OpenRouter /api/v1/models + /endpoints (public), Hugging Face /api/models (public).

## Two V4-Flash checkpoints exist (decide which one "deepseek-v4-flash" means)
- V4-Flash Preview "0423": HF deepseek-ai/DeepSeek-V4-Flash, sha 60d8d70770c6776ff598c94bb586a859a38244f1 (last commit 2026-06-22, README/tech-report edits after release), ~160 GB, MIT.
- V4-Flash GA "0731": HF deepseek-ai/DeepSeek-V4-Flash-0731, sha 7872f01b1d1fe23eabc4c98b48bffcef5a386062 (created 2026-07-31), ~167 GB, MIT. Same architecture, re-post-trained only.
- DeepSeek API alias deepseek-v4-flash: 0423 preview (2026-04-24) -> 0731 (2026-07-31) -> retired, routed to V4.1-Flash (2026-09-10) -> V4.1-Flash-1017 (2026-10-17).
- Cutoff: DeepSeek EU public training-content summaries: V4 (Pro+Flash) and V4.1(Flash) both "some data collected approximately no later than May 2025". Not in API docs.

See final report for the provider table and ranking.

## Follow-up 2026-11-14 ~16:40 UTC+8: Alibaba deepseek-v4-flash-0731 (Beijing) status
- Class: by Alibaba's own definition it counts as STABLE (正式版), because there is no preview/beta/experimental in the ID and no docs page labels it 预览版/Preview.
  Caveats: the console could not be rendered (it needs JS and login), and the ID's -0731 suffix is not the 年-月-日 dated format the policy uses as its example.
- Notice: stable = notice ≥3 months before EoS; EoM 7 days after retirement starts; EoS 3 months after.
- Retirement: none announced for 0731. The only scheduled batch (2027-01-19, notice 118728 dated 2026-10-19) is titled "部分Qwen3.5系列旧版本模型下线通知".
  The undated deepseek-v4-flash was retired on 2026-10-10 (third-party trackers quote Alibaba's notice; I couldn't render the primary notice).
- Immutability: no explicit guarantee that a dated ID's weights never change.
- Beijing: activating Model Studio requires real-name verification; on the China site that is mandatory before purchase or use (Alipay or ID card + face scan).
- Logging: OpenAI-compatible response has model ("本次请求使用的模型"), id, created; system_fingerprint is fixed null (per the generic schema on the Qwen-MT page, not a DeepSeek page). DashScope native returns request_id.
