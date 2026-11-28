You are building milestone M2 ("Data snapshot") of a research study. Read `milestones.md` (M2) and, in `methodology.md`, the sections "Objects, notation, task sets and data windows" (windows, horizons and origins, how a model is fit and scored, series rules), "Step 4" (the MASE scale and season lengths m), and "B.2a The 15 clusters". The methodology is validated: do not change it. Your job is to turn its rules into code and a hashed snapshot. Every score in the study will depend on these files.

## Where you are

You work inside the lab's LXC container, as Tim's user. Another agent is running milestone M1 (risk probes, sandbox users, firewall) on the same machine at the same time. Do not create users, change firewall rules or change ownership; M1 handles permissions afterwards.

Shared layout (`<USERNAME>` is Tim's lab username, `whoami`; verify the exact name of the private local disk under `/share/`):

```
ROOT=/share/<USERNAME>-local/l0l1
$ROOT/repo/                     this git repository: your code goes in $ROOT/repo/data/
$ROOT/data/raw/                 raw downloads, exactly as served
$ROOT/data/build/               intermediate files
$ROOT/snapshot/agent_visible/   final: what the agents may read
$ROOT/snapshot/harness_only/    final: the full series, only the harness may read (create with mode 700)
```

Keep everything on the private local disk, never on NFS or `/share/public-local`. Never commit data files to git; commit code, specs and the report only. No API keys or credentials in the repository.

## The seal: how to handle D0

D0 (1 Jul 2025 to 30 Jun 2026) is the sealed test period. You will download and store it, but you must never print, plot, summarise or describe its values: no means, no ranges, no "looks like" comments, no samples in logs or in this conversation. For D0 you may report only timestamps, counts, missingness and hashes. Treat D1_sel and D1_score the same way in anything you write for humans: counts and hashes, not values.

## The 15 series

One series per cluster: ENERGINET, BFE, IRCEL, RIVM, GIOS, XVPCA, TREASURY, STACKEX, ARXIV, ZENODO, TOR, LYFT, MUENCHEN_RAD, WATERINFO_VL, FLUNET. Their series descriptions, frequencies and m are in `clusters_assigment/cluster_assignment.json` and in methodology B.2a.

The exact source of each series (endpoint, station or sensor ID, variable, unit, aggregation) is defined in the locked task bank v8_v4, in `experiment_design/` of the repository `timthib/Report_Tsinghua`. Use those definitions. If you cannot access that repository, stop and ask Tim for it. Do not invent a definition: a different station, variable or counting rule is a different series, and the contamination grade no longer applies. For the series counted from events (STACKEX, ARXIV), the count is per UTC day, and ARXIV includes cross-lists, by submission date.

## Rules to implement (from the methodology)

- **D1** runs from the start date to 2025-06-30. Start dates by frequency:
  - hourly: 2023-01-01;
  - daily: 2022-01-01;
  - TREASURY: 2023-02-14;
  - BFE: 2015-01-01;
  - FLUNET: 2010-01-01.
- **D1 windows** are cut chronologically into D1_train 50%, D1_eval 20%, D1_sel 15%, D1_score 15%, with a gap of one horizon H between consecutive windows. No shuffling.
- **D0** runs from 2025-07-01 to 2026-06-30 for every task.
- **Horizons and strides:**

  | Series | H | Origin stride |
  | --- | --- | --- |
  | hourly | 24 | 120 hours, origins at 00:00 |
  | daily | 7 | 7 days |
  | TREASURY (business-daily) | 5 | 5 business days |
  | weekly (BFE, FLUNET) | 4 | 4 weeks |

  Forecast windows do not overlap.
- **D0 origins:** 12 per task, spread evenly from 2025-07-01 to 2026-06-30 (about one a month), each with a complete horizon inside D0.
- **Fits:** the harness refits once per window, on all data before the window minus the gap. Record for each window the last timestamp a fit may use.
- **Origin floor and target:** at least 10 origins in D1_sel; target 20. Expected counts (D1_eval / D1_sel / D1_score):

  | Series | Expected counts |
  | --- | --- |
  | hourly | about 37 / 27 / 27 |
  | daily | 35 / 26 / 26 |
  | TREASURY | 22 / 16–17 / 16–17 |
  | BFE | 26 / 19 / 19 |
  | FLUNET | about 30 / 29 / 29 |

  Report any count that differs from these, and explain why.
- **Structural gaps** (values the publisher does not report, for example FluNet France outside the flu season before 2021) stay missing (NaN) and are flagged. They are never filled with zeros.
- **Declared disruption period:** FLUNET 2020-W10 to 2021-W26. It is kept as history; any origin whose forecast window falls inside it is marked not scored.
- **MASE scale:** the in-sample MAE of seasonal naive on D1_train, ignoring missing pairs.
  - m by frequency: hourly 24, daily 7, business-daily 5, weekly 52.
  - For weekly series, use m = 1 if the training history is shorter than 3 × 52.
  - If the scale is below 1e-8, recompute with m = 1. If it is still below 1e-8, the task goes on the drop list.
- **Drop rule:** a task with fewer than 10 origins in D1_sel, or without 12 complete D0 origins, is dropped. It is written to the drop list with its reason. Report it to Tim immediately: losing a cluster changes the experiment.

## Decisions the methodology leaves open

Make the simplest reading, implement it, and list it in the report under "Decisions for Tim" with the alternative. Do not decide silently. Expected ones:
- **Where each gap of H sits:** recommended reading, at the start of the following window. The window boundaries stay at 50 / 70 / 85% of D1, and each window's first scored origin is at least H steps after the previous window's end.
- **The time zone of hourly series and of "00:00":** recommended UTC, with the source's own time zone recorded, and how DST was handled.
- **The index of TREASURY:** recommended the published reporting days as a business-day sequence, with holidays absent rather than missing.
- **The exact D0 origin dates** per frequency, for example the first timestamp of each month that leaves a full horizon.
- **Provisional versus validated data** where a publisher has both (air quality especially). Record which one each period uses.

## What to build

1. `data/sources/`: one fetcher per series, reading the v8_v4 definition. Save raw responses unchanged in `$ROOT/data/raw/<TASK>/`, with the URL, query parameters, download time (UTC) and SHA-256 of each file.
   - If a source is unreachable from the container, try again later and then report it. Tim can download it from his laptop and copy it over.
   - Respect each source's rate limits and terms. Use a plain, generic User-Agent, with no personal details in it.
2. `data/build_snapshot.py`: a deterministic build from raw files to the snapshot, run with one command. Running it twice must give identical hashes.
3. `data/spec/windows.json`: for every task, the frequency, H, stride, m, the boundaries of every window, the fit-end timestamp per window, and the list of origins per window, with each origin flagged as scored or not scored.
4. `$ROOT/snapshot/harness_only/<TASK>.parquet`: the full series, from the D1 start to 2026-06-30. Columns: timestamp, value, is_structural_gap, in_disruption_period, source_status (provisional or validated).
5. `$ROOT/snapshot/agent_visible/<TASK>.parquet`: the same series, cut after the last timestamp of D1_eval. Nothing later.
6. `$ROOT/snapshot/drop_list.json`, and `$ROOT/snapshot/manifest.json` with the SHA-256 of every snapshot file, `windows.json`, the drop list and the build script. Also the SHA-256 of the manifest itself, printed in the report.
7. `data/tests/`: tests showing that
   - agent-visible files end at D1_eval's end;
   - no origin's forecast window crosses its window's end;
   - gaps are respected;
   - D0 has 12 complete origins;
   - the disruption origins are flagged;
   - no structural gap was filled;
   - the build is deterministic.
8. `data/data_report.md`, written for Tim, conclusion first:
   - a table of the 15 tasks: kept or dropped, origin counts per window against the expected counts, missing rate in D1 and D0 (counts only for D0), MASE scale and m used, raw source and download date;
   - then "Decisions for Tim";
   - then anything that surprised you.

Commit the code, specs, tests and report on a new branch `m2-data-snapshot`. Do not push and do not merge. Never commit anything from `$ROOT/data/` or `$ROOT/snapshot/`, apart from `windows.json` and the manifest's hash, which belong in the report.

## When to stop and ask Tim

- The v8_v4 source definitions are not accessible.
- A series cannot be obtained, or does not match its description (wrong unit, frequency or station).
- A task would be dropped.
- A rule in the methodology cannot be applied as written to a series.
