# L0-L1 agent notes

Use Singapore until the China account finishes identity verification. The model id stays `deepseek-v4-flash-0731`.

`DASHSCOPE_API_KEY` is the Singapore key. `DASHSCOPE_BASE_URL` is `https://dashscope-intl.aliyuncs.com/compatible-mode/v1`. `DASHSCOPE_API_KEY_CHINA` is the Beijing key. Do not send a key to the other region's host.

On the container both live in `/share/timotheethibault-local/l0l1/.env`, with no spaces around `=`. Source the whole file with `set -a; source "$ROOT/.env"; set +a` before starting the gateway. Do not print a key. Restart a gateway that is already listening on port 8787. The laptop `.env` is not the file the run reads.

Off-peak, cache, and what not to switch on are in `AGENT_GPU_GUIDE.md`, section 2a. A Singapore chat call on 3 Dec 2026 returned 400 `Arrearage` (overdue payment). That is a billing hold, not a wrong host.
