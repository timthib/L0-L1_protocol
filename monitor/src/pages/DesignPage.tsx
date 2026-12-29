import { lazy, Suspense } from "react";
import { ArmCards, FoldGrid, WindowBar } from "../components/Figures";
import { DataRoles } from "../components/Explainers";
import { ENFORCED, HOW_WE_DIFFER, L1_STOPS, MODEL, MODEL_DECISIONS, RELATED_SYSTEMS, SOURCES_COMPARATOR, T1_HIST } from "../content/study";
import { CORE, SYMBOLS } from "../content/notation";
import { MathText, TeX } from "../components/Math";

const LevelsScene3D = lazy(() => import("../components/scenes/LevelsScene3D"));
const ProtocolGraph3D = lazy(() => import("../components/scenes/ProtocolGraph3D"));
const ScoringScene3D = lazy(() => import("../components/scenes/ScoringScene3D"));

export function DesignPage() {
  return (
    <>
      <header className="page-head">
        <p className="eyebrow">Design</p>
        <h1>How the study works</h1>
        <p className="lede">
          A search process a researcher could really use, and a sealed test that measures how good that process is. Every
          number that decides an outcome is computed by a harness the agents cannot see into.
        </p>
      </header>

      <nav className="toc" aria-label="On this page">
        <a href="#purpose">Purpose</a>
        <a href="#levels">L0, L1, models</a>
        <a href="#protocol">Protocol</a>
        <a href="#data">Tasks and windows</a>
        <a href="#framework-score">Scoring a framework</a>
        <a href="#model-score">Scoring a model</a>
        <a href="#arms">Why these arms</a>
        <a href="#related">ADAS, AIDE</a>
        <a href="#budget">Budget</a>
        <a href="#model">LLM</a>
        <a href="#notation">Notation</a>
      </nav>

      <section className="section" id="purpose">
        <header className="section-head">
          <h2>Two parts, two jobs</h2>
        </header>
        <div className="cols">
          <div>
            <h3>The protocol: a researcher's search</h3>
            <p>
              Search on some tasks, then elect the best framework on other tasks the search never used. This is what a
              careful researcher looking for the most efficient framework would do. Its output is one framework.
            </p>
          </div>
          <div>
            <h3>The test: is that search any good?</h3>
            <p>
              The elected framework is run fresh on tasks nobody used, and scored on a year no one could see, after the
              LLM's training cutoff. The test does not pick anything. It measures how good the search process really is.
            </p>
          </div>
          <div>
            <h3>The question</h3>
            <p>
              Does a search that learns from feedback find better frameworks than spending the same budget on independent
              tries? Each arm runs the same protocol; the sealed test compares what each delivers.
            </p>
          </div>
        </div>
      </section>

      <section className="section" id="levels">
        <header className="section-head">
          <h2>L0 builds L1 frameworks; L1 builds models</h2>
          <p className="section-lede">Three levels, each searching over the level below it.</p>
        </header>
        <Suspense fallback={<div className="scene scene-loading" />}>
          <LevelsScene3D />
        </Suspense>
      </section>

      <section className="section" id="protocol">
        <header className="section-head">
          <h2>The protocol, arm by arm</h2>
          <p className="section-lede">
            Guided search is the starting point. Switch arms to see what changes: changed steps are coloured, removed ones
            fade.
          </p>
        </header>
        <Suspense fallback={<div className="scene scene-loading" />}>
          <ProtocolGraph3D />
        </Suspense>
      </section>

      <section className="section" id="data">
        <header className="section-head">
          <h2>Tasks and time windows</h2>
          <p className="section-lede">
            Fifteen univariate series from fifteen independent public sources, one series per task. Each series is cut
            in time; the tasks are split into three groups that rotate through three roles.
          </p>
        </header>
        <WindowBar />
        <DataRoles />
        <FoldGrid />
        <p className="note">
          The tasks were screened before any run under a written contamination rule: no forecasting competition, no
          benchmark, no published forecasting work on the series. The rule and the screening record are in the repository.
        </p>
      </section>

      <section className="section" id="framework-score">
        <header className="section-head">
          <h2>How a framework is scored</h2>
          <p className="section-lede">
            The framework score, J<sub>sel</sub>, is where every decision of the search is made: it is L0's feedback and it
            elects the framework. Each step below starts from what we want to measure, then the rule that measures it.
          </p>
        </header>
        <Suspense fallback={<div className="scene scene-loading" />}>
          <ScoringScene3D />
        </Suspense>
        <div className="formula-set">
          {CORE.slice(1, 4).map((c) => (
            <div key={c.name} className="metric-item">
              <p className="metric-name">{c.name}</p>
              <TeX tex={c.tex} block />
              <p className="metric-how">
                <MathText text={c.how} />
              </p>
            </div>
          ))}
        </div>
        <div className="cols">
          <div>
            <h3>Why seeds sit inside tasks</h3>
            <p>
              An L1 run is one framework on one task with one seed. Seed 1 on one task and seed 1 on another are separate
              runs that share nothing, so the seed-to-seed spread exists only within a task. It is settled there, by the
              median, before tasks are averaged.
            </p>
          </div>
          <div>
            <h3>Why three seeds</h3>
            <p>
              Three is what the budget and the schedule allowed. The pilot's check on seed noise would have needed about 20
              seeds to pass. It failed at three, and the search ran at three anyway: declared before the plan was hashed, as
              deviation D-2.
            </p>
          </div>
        </div>
        <p className="note">
          The sealed score J<sub>0</sub> uses the same rule with the sealed year as the scoring window, on the test
          tasks.
        </p>
      </section>

      <section className="section" id="model-score">
        <header className="section-head">
          <h2>How a model is scored</h2>
          <p className="section-lede">What we want from a model score, and the rule that gives it.</p>
        </header>
        <ol className="goals">
          {MODEL_DECISIONS.map((d) => (
            <li key={d.decision}>
              <p className="goal-want">{d.want}</p>
              <p className="goal-so">{d.decision}</p>
              {d.detail ? <p className="goal-detail">{d.detail}</p> : null}
            </li>
          ))}
        </ol>
        <div className="callout muted" id="rebuild-check">
          <h3>The 5% rebuild check</h3>
          <p>
            Before a picked model is scored, the harness builds it again from scratch, with the seed stored when L1 wrote
            it, and measures its error on D1_sel once more. With e the MASE on D1_sel, the model passes if
          </p>
          <TeX tex={String.raw`\frac{\lvert e_{\text{rebuild}}-e_{\text{logged}}\rvert}{e_{\text{logged}}}\le 0.05`} block />
          <p>
            and otherwise scores −log 2. What it catches: a model whose good score came from one lucky draw of its own
            randomness, for example an unseeded generator or a result that depends on thread timing. Such a model could
            not be used again with the same result, so its score would not describe the model. What it allows: models
            that use randomness by design, as long as their error stays within 5%. Bit-identical predictions are recorded
            but not required, so no one has to decide case by case which models may vary. The 5% value was fixed with the
            rule, before the study; the record gives no separate reason for that number.
          </p>
        </div>
      </section>

      <section className="section" id="arms">
        <header className="section-head">
          <h2>Why these three arms</h2>
          <p className="section-lede">
            8 runs per arm in each of 3 folds: 72 search runs. Each run has its own seeds, shared by the three arms, so the
            comparison inside a run is paired.
          </p>
        </header>
        <ArmCards />
        <div className="callout">
          <h3>Why independent sampling is the comparator that matters</h3>
          <p>
            A search method that learns from feedback has to beat the same budget spent on independent tries, or its loop
            adds nothing. That bar is not a formality. Gideoni, Risi and Gal (2026) compared code-evolution and agent-design
            systems with simple baselines, including independent random sampling from one prompt, on mathematical bounds,
            agent scaffold design for maths questions and machine-learning competitions, and found that the simple baselines
            matched or beat the more sophisticated methods in all three.
          </p>
          <ul className="sources">
            {SOURCES_COMPARATOR.map((s) => (
              <li key={s.href}>
                <a href={s.href}>{s.label}</a> {s.note}
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="section" id="related">
        <header className="section-head">
          <h2>ADAS, AIDE and other agentic search systems</h2>
          <p className="section-lede">
            Where this study sits next to the systems it is most often compared with, and why it does not race them.
          </p>
        </header>
        <div className="table-wrap">
          <table className="data related">
            <thead>
              <tr>
                <th>System</th>
                <th>What it searches over</th>
                <th>How it is judged</th>
                <th>Relation to this study</th>
              </tr>
            </thead>
            <tbody>
              {RELATED_SYSTEMS.map((r) => (
                <tr key={r.name}>
                  <th scope="row">
                    <a href={r.href}>{r.name}</a>
                  </th>
                  <td className="wrap">{r.searches}</td>
                  <td className="wrap">{r.judged}</td>
                  <td className="wrap">{r.here}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="grid-cards">
          {HOW_WE_DIFFER.map((d) => (
            <div key={d.title} className="mini-card">
              <h3>{d.title}</h3>
              <p>{d.body}</p>
            </div>
          ))}
        </div>
        <div className="callout">
          <h3>Why they are not arms of the experiment</h3>
          <p>
            The study does not ask which system is best. It asks whether an LLM search guided by feedback beats the same
            budget spent on independent tries. The design records two reasons for leaving ADAS, AIDE, evolutionary top-k
            search and BOHB out: the budget carries three arms, and the comparison of ADAS with independent sampling has
            already been made (Gideoni, Risi and Gal 2026, who also compared AIDE and ShinkaEvolve with simple baselines).
          </p>
          <h4 className="callout-sub">The fuller argument</h4>
          <p className="note">These points expand the two recorded reasons. They were written for this page, after the study.</p>
          <ol className="argue">
            <li>
              <strong>A mechanism, not a leaderboard.</strong> The study tests one step all these systems share: feeding
              scores back to the writer of the next candidate. ADAS adds an archive of past designs, AIDE a tree of debug
              and improve steps, AlphaEvolve and ShinkaEvolve parent selection and evolution. A win of one whole system
              over another mixes all of these. The no-feedback arm keeps the loop and removes only the scores, which
              isolates that one step.
            </li>
            <li>
              <strong>The system comparison exists.</strong> Gideoni, Risi and Gal (2026) compare simple baselines,
              independent sampling among them, with ADAS, AIDE and ShinkaEvolve in several domains. This study asks the
              matching question for score feedback, under a sealed test.
            </li>
            <li>
              <strong>They search over other objects.</strong> ADAS writes agent code and AIDE searches solution code for
              one task, which is closer to one L1 run here than to L0. Porting either into a two-level, budget-matched,
              sealed harness would change it enough that it would no longer be the published system.
            </li>
            <li>
              <strong>A narrow design space, on purpose.</strong> A framework here is L1's instructions and Kₘₐₓ, and the
              instructions may not name a forecasting method. ADAS's main strength, rewriting code freely, has no room
              in this space, and the conclusions are limited to it.
            </li>
            <li>
              <strong>Budget and power.</strong> Each arm costs 24 search runs of about 9 million tokens, plus its
              test-phase runs. The unit of inference is the task, and there are 15: a fourth arm adds cost and one more
              test, not tasks.
            </li>
          </ol>
          <ul className="sources">
            {RELATED_SYSTEMS.map((r) => (
              <li key={r.href}>
                <a href={r.href}>{r.cite}</a>
              </li>
            ))}
            <li>
              <a href="https://arxiv.org/abs/2602.16805">
                Gideoni, Risi and Gal, Simple Baselines are Competitive with Code Evolution, arXiv:2602.16805 (2026)
              </a>
            </li>
          </ul>
        </div>
      </section>

      <section className="section" id="budget">
        <header className="section-head">
          <h2>Budget: what was enforced</h2>
          <p className="section-lede">
            Every arm runs under the same caps. The caps are enforced by the harness, outside the LLM: telling an agent its
            budget is only information.
          </p>
        </header>
        <div className="table-wrap">
          <table className="data enforced">
            <thead>
              <tr>
                <th>Limit</th>
                <th>Value</th>
                <th>How it is enforced</th>
                <th>Told to</th>
              </tr>
            </thead>
            <tbody>
              {ENFORCED.map((e) => (
                <tr key={e.limit}>
                  <td>{e.limit}</td>
                  <td>{e.value}</td>
                  <td className="wrap">{e.how}</td>
                  <td>{e.told}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="cols two">
          <div className="callout muted">
            <h3>What the 380 s limit covers</h3>
            <p>
              It is the wall clock of one L1 run: one framework, on one task, with one seed. That covers every iteration of
              the run: L1's calls to the LLM, and the fit and check of each model it writes (at most 60 s per fit and its
              predictions). The iterations of one run are sequential, since each iteration reads the result of the one before.
              Scoring the picked models on D1_sel, D1_score and D0 happens afterwards, in separate jobs, each with its
              own 380 s limit.
            </p>
          </div>
          <div className="callout muted">
            <h3>What ran in parallel</h3>
            <p>
              Separate L1 runs, yes: different tasks, seeds and frameworks ran side by side, up to 35 L1 runs at once,
              each pinned to 2 cores and 4 GB, with up to 24 search runs active and 32 scoring jobs. Inside one L1 run,
              no: its iterations follow each other. Every limit is enforced by the harness, outside the LLM; telling an
              agent its budget is only information.
            </p>
          </div>
        </div>
        <div className="callout muted">
          <h3>Kₘₐₓ (T₁ in the plan): hard limits of 6 and 20</h3>
          <p>
            L0 sets Kₘₐₓ, the iterations L1 gets, and the runner moves any value outside 6 to 20 to the nearest end. Both
            bounds are hard limits, set by hand without a measured basis. Every L1 run has the same tokens, CPU and time
            whatever Kₘₐₓ is, so a run ends at Kₘₐₓ or at the first cap it reaches. The chart shows how L0 used the range in
            each arm, and so how often the bounds were reached. In the test phase, 296 of 4,365 L1 runs stopped early:
            295 at the token cap, 1 at the time limit.
          </p>
        </div>
        <T1Chart />

      </section>

      <section className="section" id="model">
        <header className="section-head">
          <h2>One pinned, older LLM</h2>
          <p className="section-lede">
            A sealed test needs a model whose training data ends before the test window. Current frontier models overlap any
            test window long enough to score. The price of an honest test is an older model.
          </p>
        </header>
        <dl className="specs">
          <div>
            <dt>Model</dt>
            <dd>
              <code>{MODEL.id}</code>, for L0 and L1 in every arm, temperature {MODEL.temperature}
            </dd>
          </div>
          <div>
            <dt>Served by</dt>
            <dd>{MODEL.host}</dd>
          </div>
          <div>
            <dt>Stated cutoff</dt>
            <dd>"{MODEL.cutoff}", checked with a cutoff probe on events from May to September 2025</dd>
          </div>
          <div>
            <dt>Tools</dt>
            <dd>No browsing, no search. The sandbox's only network route is the model endpoint.</dd>
          </div>
        </dl>
      </section>

      <section className="section" id="notation">
        <header className="section-head">
          <h2>Notation</h2>
          <p className="section-lede">
            One set of symbols for the whole site and the write-up, chosen for readability. Where the hashed plan and
            the locked code use another symbol, the last column gives it, so every formula can be checked against the
            hash. Each result on the results page gives its own formula beside it.
          </p>
        </header>
        <div className="formula-set">
          {CORE.map((c) => (
            <div key={c.name} className="metric-item">
              <p className="metric-name">{c.name}</p>
              <TeX tex={c.tex} block />
              <p className="metric-how">
                <MathText text={c.how} />
              </p>
            </div>
          ))}
        </div>
        <div className="table-wrap">
          <table className="data notation">
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Meaning</th>
                <th>In the hashed plan</th>
              </tr>
            </thead>
            <tbody>
              {SYMBOLS.map((x) => (
                <tr key={x.sym}>
                  <td>
                    <TeX tex={x.sym} />
                  </td>
                  <td className="wrap">
                    <MathText text={x.meaning} />
                  </td>
                  <td className="muted-cell">{x.plan ? <MathText text={x.plan} /> : "same"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

const ARM_LABEL = { l0: "Guided", no_feedback: "No feedback", independent: "Independent" } as const;

/** Kₘₐₓ chosen by L0, per arm, as a share of the arm's frameworks; and how the search's L1 runs ended. */
function T1Chart() {
  const arms = ["l0", "no_feedback", "independent"] as const;
  const values = Array.from({ length: 15 }, (_, i) => i + 6);
  const W = 520;
  const H = 190;
  const pad = { l: 34, r: 8, t: 12, b: 30 };
  const bw = (W - pad.l - pad.r) / values.length;
  const share = (a: (typeof arms)[number], v: number) => {
    const h = T1_HIST[a];
    const n = Object.values(h).reduce((x, y) => x + y, 0);
    return (h[v] ?? 0) / n;
  };
  const maxS = 0.4;
  const y = (s: number) => pad.t + (1 - s / maxS) * (H - pad.t - pad.b);
  return (
    <figure className="t1-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Share of frameworks by T1, per arm">
        {[0, 0.1, 0.2, 0.3, 0.4].map((s) => (
          <g key={s}>
            <line x1={pad.l} x2={W - pad.r} y1={y(s)} y2={y(s)} className="grid" />
            <text x={pad.l - 5} y={y(s) + 3} textAnchor="end" className="tick">
              {Math.round(s * 100)}%
            </text>
          </g>
        ))}
        {values.map((v, i) => (
          <g key={v}>
            {arms.map((a, j) => {
              const s = share(a, v);
              const x = pad.l + i * bw + 2 + j * ((bw - 4) / 3);
              return s > 0 ? <rect key={a} x={x} y={y(s)} width={(bw - 4) / 3 - 0.6} height={y(0) - y(s)} className={`bar arm-${a}`} /> : null;
            })}
            <text x={pad.l + i * bw + bw / 2} y={H - pad.b + 13} textAnchor="middle" className={`tick${v === 6 || v === 20 ? " strong" : ""}`}>
              {v}
            </text>
          </g>
        ))}
        <text x={(W + pad.l) / 2} y={H - 3} textAnchor="middle" className="axis">
          Kₘₐₓ set by L0 (6 and 20 are the hard limits)
        </text>
      </svg>
      <figcaption>
        <span className="legend-inline">
          {arms.map((a) => (
            <span key={a} className={`t1-key arm-${a}`}>
              {ARM_LABEL[a]} ({Object.values(T1_HIST[a]).reduce((x, y) => x + y, 0)} frameworks)
            </span>
          ))}
        </span>
      </figcaption>
      <div className="table-wrap">
        <table className="data compact">
          <thead>
            <tr>
              <th>How each L1 run of the search ended</th>
              <th className="num">At Kₘₐₓ</th>
              <th className="num">At the token cap</th>
              <th className="num">At the time limit</th>
              <th className="num">At Kₘₐₓ = 6</th>
              <th className="num">At Kₘₐₓ = 20</th>
            </tr>
          </thead>
          <tbody>
            {arms.map((a) => {
              const st = L1_STOPS[a];
              const n = st.completed + st.tokens + st.time;
              const pc = (x: number) => `${((100 * x) / n).toFixed(1)}%`;
              const nf = Object.values(T1_HIST[a]).reduce((x, y) => x + y, 0);
              return (
                <tr key={a}>
                  <td>
                    {ARM_LABEL[a]} ({n.toLocaleString("en-US")} runs)
                  </td>
                  <td className="num">{pc(st.completed)}</td>
                  <td className="num">{pc(st.tokens)}</td>
                  <td className="num">{pc(st.time)}</td>
                  <td className="num">{`${((100 * (T1_HIST[a][6] ?? 0)) / nf).toFixed(0)}% of frameworks`}</td>
                  <td className="num">{`${((100 * (T1_HIST[a][20] ?? 0)) / nf).toFixed(0)}% of frameworks`}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="note">
        Runs on training and election tasks during the search. A run stops at the first of Kₘₐₓ iterations, the token cap and
        the 380 s limit.
      </p>
    </figure>
  );
}
