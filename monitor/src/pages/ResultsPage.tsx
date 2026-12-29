import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { GBM_FAILURES, RQS, SEALED_WINDOW } from "../content/study";
import { RqCard } from "../components/RQ";
import { useResults, type Arm, type Comparison, type Measure, type ResultsFile, type Version } from "../results/useResults";

const ARM: Record<string, string> = { l0: "Guided", no_feedback: "No feedback", independent: "Independent", contrast: "Contrast" };
const CMP: Record<Comparison, string> = { l0_vs_independent: "Guided − independent", l0_vs_no_feedback: "Guided − no feedback" };
const FOLD_CLASS = ["", "f1", "f2", "f3"];
const FAILURE_S = -Math.log(2);
const isFailure = (v: number | null | undefined) => v != null && Math.abs(v - FAILURE_S) < 1e-6;

/** What each group of measures is, in plain words. Definitions only, no reading. */
const GROUPS: { group: string; title: string; text: string }[] = [
  { group: "J0", title: "Sealed score", text: "J₀ averaged over each fold's test tasks. P is the same score taken at the last round only. The log gap to gradient boosting compares J₀ with the reference, only on the tasks where the reference beats seasonal naive by at least 5% in MASE on the sealed year." },
  { group: "failure", title: "Failures", text: "The share of sealed-year scores that are failures (no valid forecast), each counted at −log 2." },
  { group: "b7", title: "How much an unsealed evaluation overstates", text: "From the tasks: the elected framework's score on the election (or training) tasks during the search, minus its sealed score on the test tasks. From the period: on the test tasks, its score on the last D1 window minus its sealed score, minus the same difference for gradient boosting (so the 6 boosting failures enter this row). The arm-gap rows: the difference between two arms read on election tasks (the naive gap) minus the same difference on the sealed year. Positive means the unsealed number is higher." },
  { group: "rq2", title: "Model election inside a run", text: "At the last round of each test unit. π: the share of the other models built there that the picked model beats on the sealed year. Optimism: the picked model's drop from its D1_score score to its sealed score, minus the average drop of the models not picked. Election gap: for each run, the elected framework's election score minus its sealed score; shown as independent minus guided." },
  { group: "rq3", title: "Overfitting across the fold rotation", text: "Each task is a training task in one fold, an election task in another and a test task in the third. The sealed score of the arm's elected frameworks on a task in its training (or election) role, minus the same in its test role." },
  { group: "rq4", title: "Rounds", text: "How the sealed score of the elected framework moves from round 1 to round 5, guided minus no feedback, and how many runs stopped before round 5." },
  { group: "handover", title: "Hand-over", text: "The 4 frameworks a run hands over to the election step: how much their score drops from training to election tasks, and which round they came from." },
  { group: "diversity", title: "Diversity", text: "How different a run's frameworks are from each other (1 − Jaccard similarity of their components) and how many model families a run uses." },
];

const f3 = (v: number | null | undefined) => (v == null ? "—" : v.toFixed(3));
const fp = (v: number | null | undefined) => (v == null ? "—" : v < 1e-4 ? "<0.0001" : v.toFixed(4));
const ci = (v?: [number, number] | null) => (v ? `[${f3(v[0])}, ${f3(v[1])}]` : "—");

function Toggle<T extends string>({ value, options, onChange, label }: { value: T; options: Record<T, string>; onChange: (v: T) => void; label: string }) {
  return (
    <div className="toggle" role="group" aria-label={label}>
      {(Object.keys(options) as T[]).map((k) => (
        <button key={k} type="button" aria-pressed={value === k} onClick={() => onChange(k)}>
          {options[k]}
        </button>
      ))}
    </div>
  );
}

/** Horizontal dot plot: one row per task, a zero line and a δ line. */
function SourcePlot({ rows }: { rows: { source: string; fold: number; D: number; naive_N: number | null }[] }) {
  const W = 640;
  const rowH = 26;
  const left = 130;
  const right = 20;
  const top = 10;
  const H = top + rows.length * rowH + 36;
  const vals = rows.flatMap((r) => [r.D, r.naive_N ?? r.D]).concat([0, Math.log(1.05)]);
  const lo = Math.min(...vals);
  const hi = Math.max(...vals);
  const pad = (hi - lo) * 0.08 || 0.1;
  const x = (v: number) => left + ((v - (lo - pad)) / (hi - lo + 2 * pad)) * (W - left - right);
  const ticks = niceTicks(lo - pad, hi + pad, 6);
  return (
    <svg className="plot" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Mean difference per test task, with the naive gap">
      {ticks.map((t) => (
        <g key={t}>
          <line x1={x(t)} x2={x(t)} y1={top} y2={H - 30} className="grid" />
          <text x={x(t)} y={H - 14} textAnchor="middle" className="tick">
            {t.toFixed(2)}
          </text>
        </g>
      ))}
      <line x1={x(0)} x2={x(0)} y1={top} y2={H - 30} className="zero" />
      <line x1={x(Math.log(1.05))} x2={x(Math.log(1.05))} y1={top} y2={H - 30} className="delta" />
      {rows.map((r, i) => {
        const y = top + i * rowH + rowH / 2;
        return (
          <g key={r.source} className={FOLD_CLASS[r.fold]}>
            <text x={left - 10} y={y} dy="0.32em" textAnchor="end" className="label">
              {r.source}
            </text>
            {r.naive_N != null ? <line x1={x(r.naive_N)} x2={x(r.D)} y1={y} y2={y} className="link" /> : null}
            {r.naive_N != null ? (
              <circle cx={x(r.naive_N)} cy={y} r={4.5} className="hollow">
                <title>{`${r.source}: naive gap ${f3(r.naive_N)}`}</title>
              </circle>
            ) : null}
            <circle cx={x(r.D)} cy={y} r={5.5} className="solid">
              <title>{`${r.source}: D(g) ${f3(r.D)}`}</title>
            </circle>
          </g>
        );
      })}
    </svg>
  );
}

function niceTicks(lo: number, hi: number, n: number): number[] {
  const step0 = (hi - lo) / n;
  const mag = Math.pow(10, Math.floor(Math.log10(step0)));
  const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= step0) ?? step0;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-12; v += step) out.push(Math.round(v / step) * step);
  return out;
}

function CurvePlot({ data, version }: { data: ResultsFile; version: Version }) {
  const pts = data.curves.filter((c) => c.version === version);
  const W = 640;
  const H = 240;
  const m = { l: 56, r: 110, t: 14, b: 32 };
  const ys = pts.map((p) => p.j0);
  const lo = Math.min(...ys);
  const hi = Math.max(...ys);
  const pad = (hi - lo) * 0.15 || 0.05;
  const x = (t: number) => m.l + ((t - 1) / 4) * (W - m.l - m.r);
  const y = (v: number) => H - m.b - ((v - (lo - pad)) / (hi - lo + 2 * pad)) * (H - m.t - m.b);
  const ticks = niceTicks(lo - pad, hi + pad, 4);
  return (
    <svg className="plot" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Sealed score of the framework elected after each round">
      {ticks.map((t) => (
        <g key={t}>
          <line x1={m.l} x2={W - m.r} y1={y(t)} y2={y(t)} className="grid" />
          <text x={m.l - 8} y={y(t)} dy="0.32em" textAnchor="end" className="tick">
            {t.toFixed(2)}
          </text>
        </g>
      ))}
      {[1, 2, 3, 4, 5].map((t) => (
        <text key={t} x={x(t)} y={H - 10} textAnchor="middle" className="tick">
          {`loop ${t}`}
        </text>
      ))}
      {(["l0", "no_feedback"] as Arm[]).map((a) => {
        const line = pts.filter((p) => p.arm === a).sort((p, q) => p.t - q.t);
        if (!line.length) return null;
        const last = line[line.length - 1];
        return (
          <g key={a} className={`arm-line arm-${a}`}>
            <polyline points={line.map((p) => `${x(p.t)},${y(p.j0)}`).join(" ")} />
            {line.map((p) => (
              <circle key={p.t} cx={x(p.t)} cy={y(p.j0)} r={4}>
                <title>{`${ARM[a]}, round ${p.t}: ${f3(p.j0)}`}</title>
              </circle>
            ))}
            <text x={x(last.t) + 10} y={y(last.j0)} dy="0.32em" className="label">
              {ARM[a]}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

const tidy = (t: string) => t.replace(/sources/g, "tasks").replace(/rounds/g, "loops").replace(/\bsource\b/g, "task");

/** Forest plot: one row per measure and arm, the mean as a dot and the 95% interval as a bar. */
function Forest({ rows, ref0 = 0 }: { rows: Measure[]; ref0?: number }) {
  if (!rows.length) return null;
  const W = 480;
  const rowH = 46;
  const left = 14;
  const right = 62;
  const top = 6;
  const H = top + rows.length * rowH + 28;
  const vals = rows.flatMap((r) => [r.lo ?? r.mean ?? 0, r.hi ?? r.mean ?? 0]).concat([ref0]);
  const lo = Math.min(...vals);
  const hi = Math.max(...vals);
  const pad = (hi - lo) * 0.08 || 0.05;
  const x = (v: number) => left + ((v - (lo - pad)) / (hi - lo + 2 * pad)) * (W - left - right);
  const ticks = niceTicks(lo - pad, hi + pad, 4);
  return (
    <svg className="plot forest" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Means with 95% intervals">
      {ticks.map((t) => (
        <g key={t}>
          <line x1={x(t)} x2={x(t)} y1={top} y2={H - 24} className="grid" />
          <text x={x(t)} y={H - 8} textAnchor="middle" className="tick">
            {t.toFixed(2)}
          </text>
        </g>
      ))}
      <line x1={x(ref0)} x2={x(ref0)} y1={top} y2={H - 24} className="zero" />
      {rows.map((r, i) => {
        const y0 = top + i * rowH;
        const y = y0 + 31;
        const name = tidy(r.measure);
        return (
          <g key={`${r.measure}-${r.arm}`} className={`arm-${r.arm}`}>
            <text x={left} y={y0 + 13} className="flabel">
              {name}
              <tspan className="farm"> · {ARM[r.arm] ?? r.arm}</tspan>
            </text>
            {r.lo != null && r.hi != null ? <line x1={x(r.lo)} x2={x(r.hi)} y1={y} y2={y} className="fbar" /> : null}
            {r.mean != null ? (
              <circle cx={x(r.mean)} cy={y} r={5.5} className="fdot">
                <title>{`${f3(r.mean)} [${f3(r.lo)}, ${f3(r.hi)}]`}</title>
              </circle>
            ) : null}
            <text x={W - right + 10} y={y} dy="0.32em" className="fval">
              {f3(r.mean)}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

/** A small table for measures without an interval. */
function Plain({ rows }: { rows: Measure[] }) {
  if (!rows.length) return null;
  return (
    <div className="table-wrap">
      <table className="data">
        <thead>
          <tr>
            <th>Measure</th>
            <th>Arm</th>
            <th className="num">Value</th>
            <th>Note</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((m) => (
            <tr key={`${m.group}-${m.measure}-${m.arm}`}>
              <td>{tidy(m.measure)}</td>
              <td>{ARM[m.arm] ?? m.arm}</td>
              <td className="num">
                {m.mean == null ? "—" : m.group === "failure" ? `${(m.mean * 100).toFixed(1)}%` : Number.isInteger(m.mean) ? String(m.mean) : m.mean.toFixed(4)}
              </td>
              <td className="muted-cell">{m.note ? tidy(m.note) : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** One dot per value on a line, with 0 marked. */
function Strip({ values, label }: { values: number[]; label: string }) {
  if (!values.length) return null;
  const W = 640;
  const H = 86;
  const lo = Math.min(0, ...values);
  const hi = Math.max(0, ...values);
  const pad = (hi - lo) * 0.08 || 0.05;
  const x = (v: number) => 30 + ((v - (lo - pad)) / (hi - lo + 2 * pad)) * (W - 60);
  const ticks = niceTicks(lo - pad, hi + pad, 6);
  return (
    <figure className="strip">
      <svg className="plot" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={10} y2={H - 26} className="grid" />
            <text x={x(t)} y={H - 10} textAnchor="middle" className="tick">
              {t.toFixed(2)}
            </text>
          </g>
        ))}
        <line x1={x(0)} x2={x(0)} y1={6} y2={H - 26} className="zero" />
        {values.map((v, i) => (
          <circle key={i} cx={x(v)} cy={22 + (i % 4) * 9} r={4} className="sdot">
            <title>{f3(v)}</title>
          </circle>
        ))}
      </svg>
      <figcaption>{label}</figcaption>
    </figure>
  );
}

/** RQ3 feedback gap over the five loop points, guided and without feedback. */
function GapPlot({ data, version }: { data: ResultsFile; version: Version }) {
  const pts = (data.feedback_gap ?? []).filter((c) => c.version === version);
  if (!pts.length) return null;
  const W = 640;
  const H = 230;
  const m = { l: 56, r: 110, t: 14, b: 32 };
  const ys = pts.map((p) => p.gap).concat([0]);
  const lo = Math.min(...ys);
  const hi = Math.max(...ys);
  const pad = (hi - lo) * 0.15 || 0.05;
  const x = (t: number) => m.l + ((t - 1) / 4) * (W - m.l - m.r);
  const y = (v: number) => H - m.b - ((v - (lo - pad)) / (hi - lo + 2 * pad)) * (H - m.t - m.b);
  const ticks = niceTicks(lo - pad, hi + pad, 4);
  return (
    <figure className="strip">
      <svg className="plot" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Feedback gap over loops">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={m.l} x2={W - m.r} y1={y(t)} y2={y(t)} className="grid" />
            <text x={m.l - 8} y={y(t)} dy="0.32em" textAnchor="end" className="tick">
              {t.toFixed(2)}
            </text>
          </g>
        ))}
        <line x1={m.l} x2={W - m.r} y1={y(0)} y2={y(0)} className="zero" />
        {[1, 2, 3, 4, 5].map((t) => (
          <text key={t} x={x(t)} y={H - 10} textAnchor="middle" className="tick">
            {`point ${t}`}
          </text>
        ))}
        {(["l0", "no_feedback"] as Arm[]).map((a) => {
          const line = pts.filter((p) => p.arm === a).sort((p, q) => p.t - q.t);
          if (!line.length) return null;
          const last = line[line.length - 1];
          return (
            <g key={a} className={`arm-line arm-${a}`}>
              <polyline points={line.map((p) => `${x(p.t)},${y(p.gap)}`).join(" ")} />
              {line.map((p) => (
                <circle key={p.t} cx={x(p.t)} cy={y(p.gap)} r={4}>
                  <title>{`${ARM[a]}, point ${p.t}: ${f3(p.gap)}`}</title>
                </circle>
              ))}
              <text x={x(last.t) + 10} y={y(last.gap)} dy="0.32em" className="label">
                {ARM[a]}
              </text>
            </g>
          );
        })}
      </svg>
      <figcaption>Feedback gap: J_sel on training tasks − J_sel on election tasks of the framework elected at each of the five points, mean over runs.</figcaption>
    </figure>
  );
}

function Embargo() {
  return (
    <>
      <header className="page-head">
        <p className="eyebrow">Results</p>
        <h1>Not public yet</h1>
        <p className="lede">
          The sealed scores exist and the analysis has run exactly as hashed. The numbers will appear on this page, all of
          them, with both versions of the analysis.
        </p>
      </header>
      <Link to="/status" className="button ghost">
        Where the study stands
      </Link>
    </>
  );
}

export function ResultsPage() {
  const res = useResults();
  if (res.state === "loading") return <p className="loading">Loading…</p>;
  if (res.state === "absent") return <Embargo />;
  return <Results data={res.data} />;
}

function Results({ data }: { data: ResultsFile }) {
  const version: Version = "main";
  const [cmp, setCmp] = useState<Comparison>("l0_vs_independent");
  const [fold, setFold] = useState<string>("all");
  const [arm, setArm] = useState<string>("all");

  const headline = data.tests.filter((t) => t.failure_value === "-log 2" && t.version === version);
  const sens = data.tests.filter((t) => t.failure_value !== "-log 2" && t.version === version);
  const tasks = useMemo(
    () => data.sources.filter((s) => s.version === version && s.comparison === cmp).sort((a, b) => a.fold - b.fold || b.D - a.D),
    [data, version, cmp],
  );
  const armSources = data.arm_sources.filter((r) => r.version === version);
  const sourceNames = [...new Set(armSources.map((r) => r.source))].sort();
  const measures = data.measures.filter((m) => m.version === version);
  const runs = data.runs.filter((r) => (fold === "all" || String(r.fold) === fold) && (arm === "all" || r.arm === arm));

  return (
    <>
      <header className="page-head">
        <p className="eyebrow">Results</p>
        <h1>Raw results</h1>
        <p className="lede">
          The numbers from the pre-registered analysis, as computed and without interpretation. The plan's decision rules
          are on the <Link to="/plan">plan page</Link>; the readings and the discussion come with the write-up.
        </p>
        <p className="note">
          Source: the analysis output archive (SHA-256 <code className="hash inline">{data.source.archive_sha256}</code>).{" "}
          {data.source.note}
        </p>
      </header>

      <section className="section">
        <header className="section-head">
          <h2>How to read these numbers</h2>
          <p className="section-lede">Definitions only. What the numbers mean for the research questions is left to the write-up.</p>
        </header>
        <dl className="glossary">
          <dt>Score s</dt>
          <dd>
            −log(MASE of the model ÷ MASE of seasonal naive) on one task. 0 means as good as seasonal naive; higher is
            better. A score of 0.1 is about a 10% lower error than seasonal naive, −0.1 about 10% higher.
          </dd>
          <dt>Failure</dt>
          <dd>
            A model that returns no valid forecast, or fails the checks, scores −log 2 ≈ −0.693, as if its error were
            twice that of seasonal naive. The sensitivity table replaces this value with −log 1.5 and −log 4.
          </dd>
          <dt>J₀, the sealed score</dt>
          <dd>
            The score on the sealed year ({SEALED_WINDOW}), on test tasks no agent saw during the
            search, of the framework a run elected. Scored once, in one batch.
          </dd>
          <dt>Arms</dt>
          <dd>
            Guided: the outer agent sees feedback on its frameworks. No feedback: it does not. Independent: frameworks
            drawn independently at matched cost. 24 runs per arm, 8 per fold.
          </dd>
          <dt>D(g) and D̄</dt>
          <dd>
            On one test task g, the guided arm's J₀ minus the other arm's J₀, averaged over the 8 paired runs of the fold.
            D̄ is the mean over the 15 test tasks. Positive favours guided search.
          </dd>
          <dt>Intervals and tests</dt>
          <dd>
            Sign-flip p: the pre-registered exact one-sided test over the 15 tasks. Task bootstrap: 10,000 draws over
            tasks; U is its 95th percentile. Two-level: runs resampled within each fold, then tasks. Holm p: the
            adjusted p of the secondary comparison; its family has one member, so the adjustment changes nothing. δ =
            log 1.05 is the threshold the plan uses for its "no gain of δ or more" reading. The plan's decision rules
            are on the <Link to="/plan">plan page</Link>.
          </dd>
          <dt>One result set</dt>
          <dd>
            Every number here is the main analysis, the version locked as primary: all 4,365 test units, with the 32
            units hit by a sandbox permission fault counted as their normal rerun (deviation D-14). The pre-registered
            sensitivity that counts those 32 as failures is kept with the analysis archive and the D-14 record.
          </dd>
          <dt>Gradient boosting</dt>
          <dd>
            A fixed reference model (LightGBM), not part of any test. It shows the failure score on 6 tasks; see the
            note under the sealed-score table.
          </dd>
        </dl>
      </section>

      <nav className="rq-nav" aria-label="Questions">
        {RQS.map((q) => (
          <a key={q.id} href={`#res-${q.id.toLowerCase().replace(".", "")}`}>
            {q.id} · {q.short}
          </a>
        ))}
      </nav>

      <section className="section rq-band" id="res-rq1">
        <RqCard rq={RQS[0]} compact />
      </section>

      <section className="section">
        <header className="section-head">
          <h2>The primary test and the secondary comparison</h2>
          <p className="section-lede">
            Mean over test tasks of D(g), the difference in sealed score J<sub>0</sub> between the two arms' elected
            frameworks, averaged over the 8 paired runs. Positive favours guided search. Log units of MASE ratio.
          </p>
        </header>
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th>Comparison</th>
                <th className="num">Mean D̄</th>
                <th>Task bootstrap 95%</th>
                <th>Two-level 95%</th>
                <th className="num">Sign-flip p</th>
                <th className="num">Holm p</th>
                <th className="num">Tasks &gt; 0</th>
                <th className="num">Fold 1</th>
                <th className="num">Fold 2</th>
                <th className="num">Fold 3</th>
                <th className="num">U</th>
                <th className="num">U two-level</th>
              </tr>
            </thead>
            <tbody>
              {headline.map((t) => (
                <tr key={`${t.version}-${t.comparison}`}>
                  <td>{CMP[t.comparison]}</td>
                  <td className="num strong">{f3(t.mean)}</td>
                  <td>{ci(t.ci95)}</td>
                  <td>{ci(t.two_level_ci95)}</td>
                  <td className="num">{fp(t.sign_flip_p)}</td>
                  <td className="num">{fp(t.holm_p)}</td>
                  <td className="num">{t.n_above_0 != null ? `${t.n_above_0} / ${t.n_sources}` : "—"}</td>
                  {(t.fold_means ?? [null, null, null]).map((v, i) => (
                    <td key={i} className="num">
                      {f3(v)}
                    </td>
                  ))}
                  <td className="num">{f3(t.upper95)}</td>
                  <td className="num">{f3(t.upper95_two_level)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="note">
          U is the one-sided 95% upper bound; e<sup>U</sup> − 1 is the smallest gain in MASE the design rules out. δ =
          log 1.05 ≈ 0.049.
        </p>
        <details className="more">
          <summary>Failure-score sensitivity (−log 1.5 and −log 4 in place of −log 2)</summary>
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th>Comparison</th>
                  <th>Failure score</th>
                  <th className="num">Mean D̄</th>
                  <th className="num">Sign-flip p</th>
                  <th className="num">U</th>
                  <th className="num">U two-level</th>
                </tr>
              </thead>
              <tbody>
                {sens.map((t) => (
                  <tr key={`${t.version}-${t.comparison}-${t.failure_value}`}>
                    <td>{CMP[t.comparison]}</td>
                    <td>{t.failure_value}</td>
                    <td className="num">{f3(t.mean)}</td>
                    <td className="num">{fp(t.sign_flip_p)}</td>
                    <td className="num">{f3(t.upper95)}</td>
                    <td className="num">{f3(t.upper95_two_level)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </section>

      <section className="section">
        <header className="section-head">
          <h2>Per test task</h2>
          <p className="section-lede">
            Solid dot: D(g) on the sealed year, the task in its test role. Hollow dot: the naive gap, the same
            difference read on the task in its election role during the search. Solid line at 0, dashed at δ.
          </p>
        </header>
        <Toggle label="Comparison" value={cmp} options={CMP} onChange={setCmp} />
        <div className="legend">
          <span className="f1">Fold 1</span>
          <span className="f2">Fold 2</span>
          <span className="f3">Fold 3</span>
        </div>
        <SourcePlot rows={tasks.map((s) => ({ source: s.source, fold: s.fold, D: s.D, naive_N: s.naive_N }))} />
      </section>

      <section className="section">
        <header className="section-head">
          <h2>Sealed score by arm</h2>
          <p className="section-lede">
            J<sub>0</sub> of each arm's elected frameworks, mean over runs, per test task; gradient boosting on the
            sealed year for reference. 0 = seasonal naive.
          </p>
        </header>
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th>Task</th>
                <th className="num">Guided</th>
                <th className="num">No feedback</th>
                <th className="num">Independent</th>
                <th className="num">Gradient boosting</th>
              </tr>
            </thead>
            <tbody>
              {sourceNames.map((s) => {
                const get = (a: Arm) => armSources.find((r) => r.source === s && r.arm === a);
                return (
                  <tr key={s}>
                    <td>{s}</td>
                    <td className="num">{f3(get("l0")?.j0)}</td>
                    <td className="num">{f3(get("no_feedback")?.j0)}</td>
                    <td className="num">{f3(get("independent")?.j0)}</td>
                    <td className="num">
                      {isFailure(get("l0")?.gbm_d0) ? (
                        <span title="Failure score: see the note below">
                          {f3(get("l0")?.gbm_d0)}
                          <sup>*</sup>
                        </span>
                      ) : (
                        f3(get("l0")?.gbm_d0)
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="section" id="gbm-note">
        <header className="section-head">
          <h2>
            <sup>*</sup> Why gradient boosting shows the failure score on 6 tasks
          </h2>
          <p className="section-lede">
            These are real failures in the records, not a display error. The test-phase records give two causes. The
            pinned analysis was not changed.
          </p>
        </header>
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th>Task</th>
                <th>Cause</th>
                <th>What happened</th>
              </tr>
            </thead>
            <tbody>
              {GBM_FAILURES.map((g) => (
                <tr key={g.source}>
                  <td>{g.source}</td>
                  <td>{g.cause === "gap" ? "Missing values" : "Time limit"}</td>
                  <td className="muted-cell wrap">{g.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="note">
          Missing values: the reference builds each forecast from past values at fixed lags and, as written in the hashed
          code, stops when one of them is missing. This is deterministic and was reproduced off the server. Time limit:
          the job ran out of time on a loaded machine; it is a failure of our run, not of the model. In both cases the
          reference failed the checks on D1_score, and the test-phase code then records the failure score on the sealed
          year as well, even where its sealed-year run itself was valid (ENERGINET and FLUNET).
        </p>
      </section>

      <section className="section rq-band" id="res-rq4">
        <RqCard rq={RQS[1]} compact />
      </section>
      <section className="section">
        <header className="section-head">
          <h2>Over loops</h2>
          <p className="section-lede">
            Sealed score J₀ of the framework that would have been elected after loops 1 to t, guided and without
            feedback, mean over runs.
          </p>
        </header>
        <CurvePlot data={data} version={version} />
        <Forest rows={measures.filter((m) => m.group === "rq4" && m.lo != null)} />
        <Plain rows={measures.filter((m) => m.group === "rq4" && m.lo == null)} />
      </section>

      <section className="section rq-band" id="res-rq2">
        <RqCard rq={RQS[2]} compact />
      </section>
      <section className="section">
        <header className="section-head">
          <h2>Election quality</h2>
          <p className="section-lede">Means with task-bootstrap 95% intervals. π: 0.5 is chance, 1 a perfect pick.</p>
        </header>
        <Forest rows={measures.filter((m) => m.group === "rq2" && m.measure.startsWith("Model-election"))} ref0={0.5} />
        <Forest rows={measures.filter((m) => m.group === "rq2" && !m.measure.startsWith("Model-election"))} />
        <Strip values={(data.election_gap_diff ?? []).filter((v) => v.version === version).map((v) => v.value)} label="G(independent) − G(guided), one dot per paired run" />
      </section>

      <section className="section rq-band" id="res-rq3">
        <RqCard rq={RQS[3]} compact />
      </section>
      <section className="section">
        <header className="section-head">
          <h2>Overfitting to tasks</h2>
          <p className="section-lede">Means with task-bootstrap 95% intervals. Positive: better on the tasks it was chosen on.</p>
        </header>
        <Forest rows={measures.filter((m) => m.group === "rq3")} />
        <GapPlot data={data} version={version} />
      </section>

      <section className="section rq-band" id="res-b7">
        <RqCard rq={RQS[4]} compact />
      </section>
      <section className="section">
        <header className="section-head">
          <h2>Overstatement of an unsealed evaluation</h2>
          <p className="section-lede">Means with task-bootstrap 95% intervals. Positive: the unsealed number is higher.</p>
        </header>
        <Forest rows={measures.filter((m) => m.group === "b7")} />
      </section>

      <section className="section">
        <header className="section-head">
          <h2>Descriptions</h2>
          <p className="section-lede">Reported beside the tests, as the plan requires. Not tests.</p>
        </header>
        <dl className="glossary compact">
          {GROUPS.filter((g) => ["J0", "failure", "handover", "diversity"].includes(g.group)).map((g) => (
            <div key={g.group}>
              <dt>{g.title}</dt>
              <dd>{g.text}</dd>
            </div>
          ))}
        </dl>
        <Plain rows={measures.filter((m) => ["J0", "failure", "handover", "diversity"].includes(m.group))} />
      </section>

      <section className="section">
        <header className="section-head">
          <h2>All 72 runs</h2>
          <p className="section-lede">
            The elected framework of each run, its search scores on training and election tasks, and its sealed score
            (mean over the fold's test tasks). For guided runs, d is the paired difference with the same run index of
            the other arm. Values as recorded.
          </p>
        </header>
        <div className="filters">
          <Toggle label="Fold" value={fold} options={{ all: "All folds", "1": "Fold 1", "2": "Fold 2", "3": "Fold 3" }} onChange={setFold} />
          <Toggle label="Arm" value={arm} options={{ all: "All arms", l0: "Guided", no_feedback: "No feedback", independent: "Independent" }} onChange={setArm} />
        </div>
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th>Run</th>
                <th>Arm</th>
                <th>Elected</th>
                <th className="num">From round</th>
                <th className="num">Frameworks</th>
                <th className="num">J_sel train</th>
                <th className="num">J_sel election</th>
                <th className="num">J₀ sealed</th>
                <th className="num">d vs indep.</th>
                <th className="num">d vs no fb.</th>
                <th className="num">Rerun units (D-14)</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.run_id}>
                  <td>
                    <code>{r.run_id}</code>
                  </td>
                  <td>{ARM[r.arm]}</td>
                  <td>{r.elected}</td>
                  <td className="num">{r.elected_iteration}</td>
                  <td className="num">{r.n_frameworks}</td>
                  <td className="num">{f3(r.jsel_train)}</td>
                  <td className="num">{f3(r.jsel_eval)}</td>
                  <td className="num strong">{f3(r.j0_mean)}</td>
                  <td className="num">{r.d_vs_independent == null ? "" : f3(r.d_vs_independent)}</td>
                  <td className="num">{r.d_vs_no_feedback == null ? "" : f3(r.d_vs_no_feedback)}</td>
                  <td className="num">{r.d14_units || ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
