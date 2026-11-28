# M2 data snapshot — blocked

**No series was downloaded.** The locked task bank v8_v4 is not readable from this container, so none of the 15 tasks is kept or dropped. There is no snapshot, no `windows.json`, no `drop_list.json`, no `manifest.json`, and no manifest SHA-256. Inventing an endpoint, station, variable, unit, or counting rule would be a different series, and the contamination grade would no longer apply.

Tim: this needs a readable copy of `experiment_design/` from `timthib/Report_Tsinghua` (the locked task bank v8_v4, also referenced as PR 15). Once that tree is on this machine, the fetchers can be written against those definitions. Do not treat the cluster names in `clusters_assigment/` as a substitute source definition.

## 15 tasks

Status for every task is **blocked**. Origin counts, missing rates, and the MASE scale were not computed. Expected origin counts are the methodology table (D1_eval / D1_sel / D1_score). Season length `m` is the locked value from the cluster assignment; it was not applied to a series. D0 is 2025-07-01 to 2026-06-30; no D0 value, range, or sample is reported because no D0 file exists.

| Task | Status | Origins eval / sel / score (got / expected) | D0 origins | Missing rate D1 | Missing rate D0 | MASE scale | m | Source | Download date |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ENERGINET | blocked | — / about 37 / 27 / 27 | — / 12 | — | — | — | 24 | unread | — |
| BFE | blocked | — / 26 / 19 / 19 | — / 12 | — | — | — | 52 | unread | — |
| IRCEL | blocked | — / about 37 / 27 / 27 | — / 12 | — | — | — | 24 | unread | — |
| RIVM | blocked | — / about 37 / 27 / 27 | — / 12 | — | — | — | 24 | unread | — |
| GIOS | blocked | — / about 37 / 27 / 27 | — / 12 | — | — | — | 24 | unread | — |
| XVPCA | blocked | — / about 37 / 27 / 27 | — / 12 | — | — | — | 24 | unread | — |
| TREASURY | blocked | — / 22 / 16–17 / 16–17 | — / 12 | — | — | — | 5 | unread | — |
| STACKEX | blocked | — / 35 / 26 / 26 | — / 12 | — | — | — | 7 | unread | — |
| ARXIV | blocked | — / 35 / 26 / 26 | — / 12 | — | — | — | 7 | unread | — |
| ZENODO | blocked | — / 35 / 26 / 26 | — / 12 | — | — | — | 7 | unread | — |
| TOR | blocked | — / 35 / 26 / 26 | — / 12 | — | — | — | 7 | unread | — |
| LYFT | blocked | — / 35 / 26 / 26 | — / 12 | — | — | — | 7 | unread | — |
| MUENCHEN_RAD | blocked | — / 35 / 26 / 26 | — / 12 | — | — | — | 7 | unread | — |
| WATERINFO_VL | blocked | — / 35 / 26 / 26 | — / 12 | — | — | — | 7 | unread | — |
| FLUNET | blocked | — / about 30 / 29 / 29 | — / 12 | — | — | — | 52 | unread | — |

Hourly tasks are ENERGINET, IRCEL, RIVM, GIOS, XVPCA. Daily tasks are STACKEX, ARXIV, ZENODO, TOR, LYFT, MUENCHEN_RAD, WATERINFO_VL. TREASURY is business-daily. BFE and FLUNET are weekly. Those frequencies and `m` values come from `clusters_assigment/cluster_assignment.json` and methodology B.2a. They do not include the endpoint, sensor, variable, unit, or aggregation.

## Decisions for Tim

1. **Access to the locked bank.** This container cannot read `https://github.com/timthib/Report_Tsinghua`. Unauthenticated GitHub API calls return HTTP 404 for the repository, for `experiment_design`, for pull request 15, and for the codeload zip of `main`. The same 404 is what a private repository returns without a token. `timthib` exists (14 public repositories); `Report_Tsinghua` is not one of them. A name search for `Report_Tsinghua` returns six unrelated public repositories and not this one. There is no GitHub token, no `gh`, no `~/.git-credentials`, no `~/.ssh`, and no credential helper. `git ls-remote` to `github.com:443` times out (exit 124) for this URL and for the public repository `timthib/autoresearch`. Direct TCP to `github.com:443` (20.205.243.166) times out; `api.github.com` answers. Alternative: put a read-only checkout of `experiment_design/` on `/share/timotheethibault-local`, or a token that can read the private repository, and rerun M2. I did not guess a public data portal in its place.

2. **Window gap of H.** Not applied, because no series was built. Recommended reading, to use on the rerun: the gap sits at the start of the following window. Boundaries stay at 50 / 70 / 85% of D1, and each window’s first scored origin is at least H steps after the previous window’s end. Alternative: put the gap at the end of the previous window. That shifts which timestamps fall inside the scored set.

3. **Time zone of hourly series and of 00:00.** Not applied. Recommended reading: store timestamps in UTC, record the source time zone, and record how DST was handled. Alternative: keep the publisher’s local civil time as the index. That moves which hours are 00:00 and how DST days are counted.

4. **TREASURY index.** Not applied. Recommended reading: the published reporting days as a business-day sequence, holidays absent rather than missing. Alternative: a Monday–Friday calendar with unpublished holidays stored as missing values.

5. **D0 origin dates.** Not applied. Recommended reading: for each frequency, the first timestamp of each month that still leaves a complete horizon inside 2025-07-01 to 2026-06-30, 12 origins. Alternative: the last eligible timestamp of each month, or a fixed day-of-month. The choice changes which 12 windows are scored.

6. **Provisional versus validated.** Not applied. No publisher file was read, so no period is marked provisional or validated. On the rerun, record which release each period uses, especially for the air-quality series.

7. **Empty directories only.** Created `/share/timotheethibault-local/l0l1/data/raw/`, `data/build/`, and `snapshot/agent_visible/` (mode 755), and `snapshot/harness_only/` (mode 700, owner `timotheethibault`). No files inside them. Ownership of existing snapshot directories was not changed. No users and no firewall rules were touched.

## What was searched

Local, before any download:

- `/share/timotheethibault-local` (depth 4) for `Report_Tsinghua`, `experiment_design`, `v8_v4`, `task_bank`
- `/home/timotheethibault` (depth 6) for `tsinghua`, `experiment_design`, `task_bank`, `taskbank`, `v8_v4`
- `/share/timotheethibault-nfs` and `/share/public-nfs` (depth 4) and `/share/public-local`, `/opt`, `/tmp` (depth 3) for the same names
- Git history of this worktree: the only tracked files are the methodology, milestones, prompts, cluster assignment, README, and `.gitignore`. No `experiment_design/` tree.
- Text search under `/share/timotheethibault-local/l0l1`, `~/.cursor`, `~/.claude`, and `~/.local/state/cursor` for `v8_v4`, `experiment_design`, and `Wekerom`. Hits are the methodology and the M2 prompt, not a task-bank file.

Remote:

- `https://api.github.com/repos/timthib/Report_Tsinghua` and `.../contents/experiment_design` and `.../pulls/15`: HTTP 404
- `https://codeload.github.com/timthib/Report_Tsinghua/zip/refs/heads/main`: HTTP 404
- Name variants `Report-Tsinghua`, `report_tsinghua`, `ReportTsinghua`: HTTP 404
- `https://api.github.com/users/timthib/repos`: 14 public repositories, none is the report
- `https://api.github.com/users/timthib/gists`: empty
- `git ls-remote https://github.com/timthib/Report_Tsinghua.git`: timed out after 15s (`github.com:443` does not connect)
- `curl` is not installed; `wget` is installed but was not needed once the API answered
- `gh` is not installed

`clusters_assigment/cluster_assignment.json` and methodology B.2a name the series (for example DK1 consumption, Arts-Loi 41B001, Wekerom-Riemterdijk NL10738, FluNet France). They do not state the endpoint, the variable code, the unit field, or the aggregation. Those are the locked definitions. They were not inferred.

## Surprises

- `api.github.com` and `codeload.github.com` answer from this container, and `github.com:443` does not. A later `git clone` will fail until that path works or the files are copied onto `/share/timotheethibault-local`.
- The protocol repository itself (`timthib/L0-L1_protocol`) also returns HTTP 404 to an unauthenticated API call, while a full checkout is already on disk. A 404 here is therefore consistent with a private repository, not proof that `Report_Tsinghua` was never created.
- No credential material is configured for git, so the private protocol remote could not be used as a pattern for reading another private repository.

## Not produced

- `data/sources/` fetchers
- `data/build_snapshot.py`
- `data/spec/windows.json`
- `data/tests/`
- `$ROOT/snapshot/agent_visible/<TASK>.parquet`
- `$ROOT/snapshot/harness_only/<TASK>.parquet`
- `$ROOT/snapshot/drop_list.json`
- `$ROOT/snapshot/manifest.json`
- manifest SHA-256
