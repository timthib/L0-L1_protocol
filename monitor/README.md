# L0-L1 monitor

A static site: the explainer, the live run view, and the pre-registered result frames. Localhost is where it is built. Vercel is where it will be published later. This tree does not deploy.

The cluster is not reachable from Vercel. A feed reaches the site only when a later laptop deploy copies a file into this project and builds again. There is no switch that turns sealed figures on.

## Localhost

```bash
cd monitor
npm install
npm run dev
```

The dev server listens on `http://127.0.0.1:5173`.

```bash
npm run build
npm run preview
```

`npm run preview` serves the production build on `http://127.0.0.1:4173`. That build does not include `fixtures/results.sample.json`. With neither data file present, the live page draws the search with every node not started, and each result frame says it is waiting for the sealed batch.

## Two files, both gitignored

| File | When it exists | What the site does without it |
| --- | --- | --- |
| `monitor/data/live.json` | During the search, written by `monitor/reader` on a laptop | The live board is drawn. Every node is not started |
| `monitor/data/results.json` | After the test phase, written by the hashed analysis program | Each frame says the figure is waiting for the sealed batch |

Neither file is in the first git deploy. Do not commit them. The reader refuses to publish while either path is staged, and it never writes `results.json`.

## Reader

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

In development only, when `results.json` is absent, the result frames may fill from `fixtures/results.sample.json`. Those numbers are a layout sample. They are not the sealed batch.

## Test plan page

`/plan` shows a copy of the test plan kept in `src/plan/test_plan.md`, with its source path, git commit and SHA-256 in `src/plan/plan_source.json`. The build reads nothing outside `monitor/`. Refresh the copy with `scripts/sync_plan.py`, which reads the plan through `git show` at a ref:

```bash
git fetch origin
# Stage 1: the draft Tim validated on 18 Dec 2026
python3 monitor/scripts/sync_plan.py --ref origin/main --source m8/test_plan.DRAFT.md
# Stage 2: the hashed plan, after the launch lock
python3 monitor/scripts/sync_plan.py --ref origin/grok/test-plan-lock \
    --source m8/test_plan.md --lock m8/test_plan.lock.json
```

With `--lock`, the script refuses unless the copy's SHA-256 equals the plan hash recorded in the lock (`body.plan.sha256`, the same hash `m8/hash_plan.py` takes), and it records `TEST_PLAN_HASH`. The page then drops the draft banner and shows that hash.

## Vercel

Set the project root directory to `monitor/`. `vercel.json` in this folder is the Vite build. It sets no environment variables.

The rewrite sends every path except `/data/` and `/assets/` to `index.html`, so `/live` and `/results` open directly. A missing `/data/*.json` still answers 404, which the pages read as "not published".

Git-linked setup (dashboard): Add New → Project → import `timthib/L0-L1_protocol` → Root Directory `monitor` → Deploy. Production follows `main`; other branches get preview URLs.

`vercel link`, and the first deploy, need Tim's Vercel login. This session stops at the project files and that command. It does not deploy, and it does not log in.

```bash
cd monitor
vercel link
vercel deploy
```

Do not add Vercel environment variables. The site has no API key and no server path.
