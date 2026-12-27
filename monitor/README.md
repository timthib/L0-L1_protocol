# L0-L1 site

The public site of the study, deployed by Vercel from `main` (project root `monitor/`). A static Vite and
React build with five pages: Overview, Design, Plan, Status and, once published, Results.

- Every fact the pages state lives in `src/content/study.ts`. Update the status there (`STATUS_DATE`,
  `TIMELINE`) when the study moves on.
- `/plan` shows the hashed test plan v3, copied into `src/plan/` by `scripts/sync_plan.py` (see below).
- `/results` shows the raw results from `public/data/results.json`, with explanations of how to read
  them and no interpretation. The study's lead approved publishing them on 27 Dec 2026, so the file is
  committed. `scripts/build_results.py` writes it from the analysis output archive (numbers only, no
  readings) and refuses unless the recomputed report equals the official one. Without the file, the site
  says the results are not public and hides the Results link.
- The old live-run board and the empty result frames were retired once the search ended. The reader below
  is kept as a record and is no longer used by the site.

## Localhost

```bash
cd monitor
npm ci
npm run dev        # http://127.0.0.1:5173
npm run build && npm run preview   # http://127.0.0.1:4173
```

To rebuild the results file from the analysis output archive:

```bash
PYTHONPATH=. python3 monitor/scripts/build_results.py --m11c <extracted F_final>/m11c \
    --archive-sha256 <sha256 of F_final.tgz>
```

## Reader (retired from the site)

The reader walks a monitor root on a laptop. It accepts `<root>/<arm>/summary.json` and, later, `<root>/<fold>/<arm>/<run>/`. It writes the live feed only.

```bash
python3 monitor/reader/export.py --root "$MONITOR_ROOT" --out /tmp/l0l1-live.json
```

`--out` has to be outside this repo. If `data/raw` or `data/snapshot` under the repo can be opened, or if `--snapshot` points at a readable fixture, the reader exits and writes nothing.

```bash
python3 monitor/reader/publish.py --root "$MONITOR_ROOT"
```

Publish is the only command that writes `monitor/data/live.json`. It refuses when `monitor/data/live.json` or `monitor/data/results.json` is staged. It still does not write `results.json`.

```bash
python3 -m unittest discover -s monitor/reader/tests -v
```

The harness check cells say "not recorded" unless a `harness_checks.json` sidecar is in the run directory. That sidecar is not written by the arm driver today.

## Test plan page

`/plan` shows a copy of the test plan kept in `src/plan/test_plan.md`, with its source path, git commit and SHA-256 in `src/plan/plan_source.json`. The build reads nothing outside `monitor/`. Refresh the copy with `scripts/sync_plan.py`, which reads the plan through `git show` at a ref:

```bash
git fetch origin
# Stage 1: the draft Tim validated on 18 Dec 2026
python3 monitor/scripts/sync_plan.py --ref origin/main --source m8/test_plan.DRAFT.md
# Stage 2: the hashed plan, after the launch lock (v3 is the plan in force)
python3 monitor/scripts/sync_plan.py --ref origin/grok/test-plan-v3 \
    --source m8/test_plan.v3.md --lock m8/test_plan.v3.lock.json
```

With `--lock`, the script refuses unless the copy's SHA-256 equals the plan hash recorded in the lock (`body.plan.sha256`, the same hash `m8/hash_plan.py` takes), and it records `TEST_PLAN_HASH`. The page then drops the draft banner and shows that hash.

## Vercel

Project `l0-l1-protocol-fj9h`, root directory `monitor/`, linked to this repository: production follows
`main`, and every other branch gets a preview URL. `vercel.json` here is the Vite build. It sets no
environment variables, and the site has no API key and no server path.

A second Vercel project, `l0-l1-protocol` (root `setup/probes`), fails on every commit and does not serve
this site. It can be disconnected in the Vercel dashboard.
