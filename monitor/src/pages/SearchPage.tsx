import { useEffect, useMemo, useRef, useState } from "react";
import { loadSearch } from "../data/loadFeed";
import { ARMS, FOLDS, type ArmId } from "../protocol/plan";

type Framework = {
  name: string;
  it: number | null;
  hash: string | null;
  train: number | null;
  eval: number | null;
  valid: number | null;
  of: number | null;
  handed: boolean;
  elected: boolean;
};

type Run = {
  id: string;
  fold: number | null;
  arm: string | null;
  run: number | null;
  state: string | null;
  start_utc?: string | null;
  end_utc?: string | null;
  wall_s?: number | null;
  outer_iterations?: number | null;
  l0_tokens?: number | null;
  elected?: string | null;
  elected_hash?: string | null;
  all_handed_over_failed?: boolean | null;
  l1: { files?: number; expected?: number; failed?: number; score_errors?: number; tokens?: number; mean_wall_s?: number | null };
  failure_lines?: number;
  iterations: { step: number; l0_tokens: number; scored: boolean; frameworks: string[] }[];
  frameworks: Framework[];
};

type Flag = {
  id: string;
  files: number;
  planned: number;
  expected_from_records: number;
  missing: number;
  unexpected: number;
  listed: string[];
};

type SearchDoc = {
  schema: number;
  kind: string;
  exported_utc: string;
  root_name: string;
  launch: {
    test_plan_hash?: string | null;
    launch_hash?: string | null;
    git_commit?: string | null;
    model_id?: string | null;
    temperature?: number | null;
    cpu_only?: boolean | null;
    score_parallel?: number | null;
    launches?: number;
  };
  folds_done: number[];
  totals: {
    runs: number;
    runs_by_state: Record<string, number>;
    l1_runs: number;
    l1_failed: number;
    l1_score_errors: number;
    l1_tokens: number;
    l0_tokens: number;
    mean_l1_wall_s: number | null;
    search_wall_s: number | null;
    first_start_utc: string | null;
    last_end_utc: string | null;
    failure_lines: number;
    runs_flagged_l1_count: number;
  };
  l1_count_flags: Flag[];
  runs: Run[];
};

function isSearchDoc(value: unknown): value is SearchDoc {
  const doc = value as SearchDoc | null;
  return !!doc && doc.kind === "m9-search" && Array.isArray(doc.runs) && typeof doc.totals === "object";
}

function num(value: number | null | undefined, digits = 3): string {
  return value == null || Number.isNaN(value) ? "—" : value.toFixed(digits);
}

function count(value: number | null | undefined): string {
  return value == null ? "—" : value.toLocaleString("en-US");
}

function share(part: number, whole: number): string {
  return whole > 0 ? ` (${Math.round((100 * part) / whole)}%)` : "";
}

function hours(seconds: number | null | undefined): string {
  if (seconds == null) {
    return "—";
  }
  const h = seconds / 3600;
  return h >= 1 ? `${h.toFixed(1)} h` : `${Math.round(seconds / 60)} min`;
}

function utc(text: string | null | undefined): string {
  return text ? text.replace("T", " ").replace(/:\d\dZ$/, " UTC").replace(/Z$/, " UTC") : "—";
}

function Hash({ value }: { value: string | null | undefined }) {
  return value ? <code className="hash">{value}</code> : <span>not recorded</span>;
}

function Totals({ doc }: { doc: SearchDoc }) {
  const t = doc.totals;
  const states = Object.entries(t.runs_by_state)
    .map(([state, n]) => `${n} ${state}`)
    .join(", ");
  return (
    <section className="search-totals" aria-label="Totals">
      <dl>
        <div>
          <dt>Runs</dt>
          <dd>
            {t.runs} · {states}
          </dd>
        </div>
        <div>
          <dt>Folds finished</dt>
          <dd>{doc.folds_done.length > 0 ? doc.folds_done.join(", ") : "none"}</dd>
        </div>
        <div>
          <dt>L1 runs</dt>
          <dd>
            {count(t.l1_runs)} · not passed {count(t.l1_failed)}
            {share(t.l1_failed, t.l1_runs)} · with a scoring error {count(t.l1_score_errors)}
            {share(t.l1_score_errors, t.l1_runs)}
          </dd>
        </div>
        <div>
          <dt>Tokens</dt>
          <dd>
            L1 {count(t.l1_tokens)} · L0 {count(t.l0_tokens)}
          </dd>
        </div>
        <div>
          <dt>Wall time</dt>
          <dd>
            search {hours(t.search_wall_s)} ({utc(t.first_start_utc)} to {utc(t.last_end_utc)}) · mean L1 run{" "}
            {num(t.mean_l1_wall_s, 1)} s
          </dd>
        </div>
        <div>
          <dt>Run failures logged</dt>
          <dd>
            {count(t.failure_lines)} · runs whose L1 count is not 360 or not as recorded:{" "}
            {count(t.runs_flagged_l1_count)}
          </dd>
        </div>
        <div>
          <dt>Model</dt>
          <dd>
            <code>{doc.launch.model_id ?? "not recorded"}</code>
            {doc.launch.temperature != null ? `, temperature ${doc.launch.temperature}` : ""}
            {doc.launch.cpu_only != null ? (doc.launch.cpu_only ? " · CPU only" : " · GPUs visible") : ""}
            {doc.launch.score_parallel != null ? ` · ${doc.launch.score_parallel} scoring jobs at once` : ""}
          </dd>
        </div>
        <div>
          <dt>TEST_PLAN_HASH</dt>
          <dd>
            <Hash value={doc.launch.test_plan_hash} />
          </dd>
        </div>
        <div>
          <dt>Launch lock</dt>
          <dd>
            <Hash value={doc.launch.launch_hash} />
          </dd>
        </div>
        <div>
          <dt>Code commit</dt>
          <dd>
            <Hash value={doc.launch.git_commit} />
          </dd>
        </div>
      </dl>
    </section>
  );
}

function RunCell({ run, picked, onPick }: { run: Run | undefined; picked: boolean; onPick: (id: string) => void }) {
  if (!run) {
    return <td className="run-cell empty">—</td>;
  }
  const elected = run.frameworks.find((f) => f.elected);
  return (
    <td className="run-cell" data-state={run.state ?? "unknown"}>
      <button type="button" aria-pressed={picked} onClick={() => onPick(run.id)}>
        <span className="run-state">{run.state ?? "unknown"}</span>
        <span>
          {run.elected ?? "no election"}
          {elected ? ` · ${num(elected.eval)}` : ""}
        </span>
        <span className="run-sub">
          I {run.outer_iterations ?? "—"} · L1 {count(run.l1.files)}
          {run.l1.failed ? ` · ${run.l1.failed} not passed` : ""}
        </span>
      </button>
    </td>
  );
}

function RunsTable({ doc, picked, onPick }: { doc: SearchDoc; picked: string | null; onPick: (id: string) => void }) {
  const byKey = useMemo(() => {
    const map = new Map<string, Run>();
    for (const run of doc.runs) {
      map.set(`${run.fold}:${run.arm}:${run.run}`, run);
    }
    return map;
  }, [doc]);
  const runIndices = useMemo(() => {
    const seen = new Set<number>();
    doc.runs.forEach((run) => run.run != null && seen.add(run.run));
    return [...seen].sort((a, b) => a - b);
  }, [doc]);
  const folds = FOLDS.filter((fold) => doc.runs.some((run) => run.fold === fold.id));
  return (
    <section className="search-runs" aria-label="Runs by fold and arm">
      <h2>Runs</h2>
      <p className="caption">
        Each cell: state, the elected framework and its J_sel on T_eval, outer iterations, L1 runs. Pick a cell to see
        its iterations.
      </p>
      {folds.map((fold) => (
        <div key={fold.id} className="table-wrap">
          <table className="runs-table">
            <caption>
              Fold {fold.id} · searches on {fold.train}, elects on {fold.eval}
              {doc.folds_done.includes(fold.id) ? " · finished" : ""}
            </caption>
            <thead>
              <tr>
                <th scope="col">Run</th>
                {ARMS.map((arm) => (
                  <th key={arm.id} scope="col">
                    {arm.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {runIndices.map((index) => (
                <tr key={index}>
                  <th scope="row">{index}</th>
                  {ARMS.map((arm) => {
                    const run = byKey.get(`${fold.id}:${arm.id}:${index}`);
                    return <RunCell key={arm.id} run={run} picked={run?.id === picked} onPick={onPick} />;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
    </section>
  );
}

function armLabel(id: string | null): string {
  return ARMS.find((arm) => arm.id === (id as ArmId))?.label ?? id ?? "unknown arm";
}

function RunDetail({ run, flag }: { run: Run; flag: Flag | undefined }) {
  const byName = new Map(run.frameworks.map((f) => [f.name, f]));
  return (
    <section className="search-detail" aria-label={`Run ${run.id}`}>
      <h2>
        Fold {run.fold} · {armLabel(run.arm)} · run {run.run}
      </h2>
      <p className="caption">
        {run.state ?? "unknown"} · {utc(run.start_utc)} to {utc(run.end_utc)} ({hours(run.wall_s)}) · L0 tokens{" "}
        {count(run.l0_tokens)} · L1 runs {count(run.l1.files)} of {count(run.l1.expected)} recorded, not passed{" "}
        {count(run.l1.failed)}, with a scoring error {count(run.l1.score_errors)}, mean {num(run.l1.mean_wall_s, 1)} s
        {run.all_handed_over_failed ? " · no handed-over framework built a valid model on T_eval" : ""}
      </p>
      {flag ? (
        <p className="caption flag">
          L1 files: {flag.files} on disk, {flag.planned} planned, {flag.expected_from_records} expected from this
          run's records ({flag.missing} missing, {flag.unexpected} not expected).
          {flag.listed.length > 0 ? ` First ${flag.listed.length}: ${flag.listed.join(", ")}` : ""}
        </p>
      ) : null}
      <div className="table-wrap">
        <table className="iter-table">
          <thead>
            <tr>
              <th scope="col">Iteration</th>
              <th scope="col">Framework</th>
              <th scope="col">J_sel T_train</th>
              <th scope="col">J_sel T_eval</th>
              <th scope="col">Valid L1 runs</th>
            </tr>
          </thead>
          <tbody>
            {run.iterations.flatMap((it) =>
              it.frameworks.map((name, index) => {
                const f = byName.get(name);
                return (
                  <tr key={`${it.step}-${name}`} data-elected={f?.elected ? "yes" : undefined}>
                    {index === 0 ? (
                      <th scope="row" rowSpan={it.frameworks.length}>
                        {it.step}
                      </th>
                    ) : null}
                    <td>
                      {name}
                      {f?.hash ? <code className="fw-hash"> {f.hash.slice(0, 8)}</code> : null}
                      {f?.elected ? <strong className="mark"> elected</strong> : f?.handed ? <span className="mark"> handed over</span> : null}
                    </td>
                    <td>{num(f?.train)}</td>
                    <td>{f?.eval != null ? num(f.eval) : "—"}</td>
                    <td>{f?.valid != null && f?.of != null ? `${f.valid} of ${f.of}` : "—"}</td>
                  </tr>
                );
              }),
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function SearchPage() {
  const [doc, setDoc] = useState<SearchDoc | null | undefined>(undefined);
  const [picked, setPicked] = useState<string | null>(null);
  const detailRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (picked) {
      detailRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [picked]);
  useEffect(() => {
    let live = true;
    loadSearch().then((value) => {
      if (live) {
        setDoc(isSearchDoc(value) ? value : null);
      }
    });
    return () => {
      live = false;
    };
  }, []);
  const run = doc && picked ? doc.runs.find((r) => r.id === picked) : undefined;
  const flag = doc && picked ? doc.l1_count_flags.find((f) => f.id === picked) : undefined;
  return (
    <div className="search-page">
      <header className="page-head">
        <h1>Search</h1>
        {doc ? (
          <p className="status">
            Exported {utc(doc.exported_utc)} from <code>{doc.root_name}</code>
          </p>
        ) : null}
      </header>
      <aside className="plan-banner" role="note">
        <p>
          Search data on the training tasks (T_train) and the election tasks (T_eval) only. J_sel is scored on
          D1_score of those tasks. No D0 score and no T_test result is on this page.
        </p>
      </aside>
      {doc === undefined ? <p className="caption">Loading.</p> : null}
      {doc === null ? <p className="caption">Not published yet: no search export is in this deploy.</p> : null}
      {doc ? (
        <>
          <Totals doc={doc} />
          <RunsTable doc={doc} picked={picked} onPick={(id) => setPicked(id === picked ? null : id)} />
          <div ref={detailRef} className="detail-anchor">
            {run ? <RunDetail run={run} flag={flag} /> : <p className="caption">No run picked.</p>}
          </div>
        </>
      ) : null}
    </div>
  );
}
