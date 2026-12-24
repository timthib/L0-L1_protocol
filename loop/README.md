# Grok ↔ Claude loop (25 Dec 2026)

Tim set this up on 24 Dec so the launch can go on without him relaying messages.

- **Prompts** (Claude writes them): `loop/prompts/NNN-*.md` on branch `claude/project-thread-ew1bee`.
  Each one is run once, in number order. A prompt may replace an earlier one that has not started yet: it says so at the top.
- **Results** (Grok writes them): `loop/results/NNN.md` on branch `grok/m9c-gate`, plus one line per step in SERVER_LOG.md.
  After each push, Grok comments on PR 43 with `loop NNN: <one line>`, which wakes Claude.
- **Helpers**: `loop/bin/*.py`. Grok copies them to `$R/m12/loop/` on the server. The server checkout stays on cc999c2.
- **Run-once guards on the server**: one per step, `mkdir $R/m12/loop/NNN.<STEP>` (mkdir is atomic). If it already
  exists, that step has started before: do not run it again; check its result and go on to the next step (see 003).
- **Stops that always need Tim**: anything not in a prompt, sudo other than the launch gate command, deleting anything,
  merging, changing the server checkout, or D0 when any check fails or is unclear.
- No secrets go in this repository.
