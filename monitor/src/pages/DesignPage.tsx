import { lazy, Suspense } from "react";
import { ArmCards, FoldGrid, WindowBar } from "../components/Figures";
import { DataRoles } from "../components/Explainers";
import { ENFORCED, HOW_WE_DIFFER, MODEL, MODEL_DECISIONS, RELATED_SYSTEMS, SOURCES_COMPARATOR } from "../content/study";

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
            <h3>Why five checkpoints</h3>
            <p>
              Scoring every round would cost far more and would reward chasing L1's own check window. Five snapshots give
              every run the same number of points, at a small fixed cost. They are counted in rounds, so they never
              coincide and need no accounting of when spend crossed a threshold.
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
        <div className="callout muted">
          <h3>T₁ is a ceiling, not a promise</h3>
          <p>
            L0 sets T₁, the rounds L1 gets, between 6 and 20; the runner moves any value outside that range to the nearest
            end. The lower bound makes sure a completed run has five distinct checkpoints. Every L1 run has the same tokens,
            CPU and time whatever T₁ is, so a run ends at T₁ or at the first cap it reaches. Across the 1,320 frameworks of
            the search, L0 used the whole range, most often 6 to 12, median 8. Runs with T₁ up to 10 almost always finished
            their rounds; from 12 upwards a growing share stopped at a cap first, and every run with T₁ of 17 or more did. In
            the test phase, 296 of 4,365 L1 runs stopped early: 295 at the token cap, 1 at the time limit.
          </p>
        </div>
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
    </>
  );
}
