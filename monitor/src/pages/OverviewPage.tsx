import { Link } from "react-router-dom";
import { ArmCards, ProtocolLoop } from "../components/Figures";
import { HEADLINE_FACTS, MODEL, SEALED_WINDOW, STATUS_DATE } from "../content/study";

export function OverviewPage() {
  return (
    <>
      <section className="hero">
        <p className="status-pill">
          <span className="pulse" aria-hidden="true" />
          Sealed test complete · results not yet public
        </p>
        <h1>Does feedback make an LLM better at designing forecasting systems?</h1>
        <p className="lede">
          An LLM agent writes forecasting frameworks, sees how they scored, and writes better ones. Or so the story goes.
          This study puts that story to a sealed, pre-registered test: equal budgets, sources the search never saw, and
          a test year that starts after the model's training data ends.
        </p>
        <div className="hero-actions">
          <Link className="button" to="/design">
            How the study works
          </Link>
          <Link className="button ghost" to="/status">
            Where it stands
          </Link>
        </div>
      </section>

      <section className="facts" aria-label="The study in numbers">
        {HEADLINE_FACTS.map((f) => (
          <div key={f.label} className="fact">
            <span className="fact-value">{f.value}</span>
            <span className="fact-label">{f.label}</span>
          </div>
        ))}
      </section>

      <section className="band">
        <div className="band-text">
          <p className="eyebrow">The question</p>
          <h2>Is guided search worth more than its budget spent on independent tries?</h2>
        </div>
        <div className="prose">
          <p>
            LLM-driven search over agent designs is often reported to beat hand-written baselines. Two things make those
            reports hard to trust. The comparison rarely holds the budget fixed, so a search that tries more often looks
            better for that reason alone. And the benchmarks may sit in the model's training data, so no held-out split
            is truly held out.
          </p>
          <p>
            Forecasting fixes the second problem: a time series keeps going after the model's training cutoff. Scoring on
            a year that starts after that cutoff, on sources with no competition or benchmark history, gives a test that
            neither the search nor the model can have seen. The question itself is about automated design, not about
            forecasting.
          </p>
        </div>
      </section>

      <section className="section">
        <header className="section-head">
          <p className="eyebrow">Three arms, one budget</p>
          <h2>The same agent, with and without what it learns</h2>
          <p className="section-lede">
            Every arm gets the same caps on tokens, CPU and wall time. The three arms of a run share their seeds, so each
            comparison is paired.
          </p>
        </header>
        <ArmCards />
      </section>

      <section className="section">
        <header className="section-head">
          <p className="eyebrow">The protocol</p>
          <h2>Agents write, a sealed harness judges</h2>
          <p className="section-lede">
            The agents never grade themselves. Every score comes from a harness they cannot see into, on windows they
            never touch.
          </p>
        </header>
        <ProtocolLoop />
      </section>

      <section className="band band-dark">
        <div className="band-text">
          <p className="eyebrow">Three seals</p>
          <h2>Nothing the search touched counts as a test</h2>
        </div>
        <div className="seals">
          <div className="seal">
            <h3>A seal on sources</h3>
            <p>
              Fifteen sources in three groups. In each fold one group is searched on, one elects the winner, and one is
              kept back for the test. The tested sources played no part in the search.
            </p>
          </div>
          <div className="seal">
            <h3>A seal in time</h3>
            <p>
              The pinned model, <code>{MODEL.id}</code>, states a training cutoff of about May 2025. The test year runs{" "}
              {SEALED_WINDOW}, and it was scored once, in one batch, after every test run had finished.
            </p>
          </div>
          <div className="seal">
            <h3>A seal on the plan</h3>
            <p>
              Metrics, the test, the decision rules and the analysis code were hashed before the search started. Every
              departure since is logged as a numbered deviation.
            </p>
          </div>
        </div>
      </section>

      <section className="section next-links">
        <Link to="/design" className="next">
          <span className="eyebrow">Design</span>
          <strong>Folds, windows, scoring and budget</strong>
          <span>The study in detail, step by step.</span>
        </Link>
        <Link to="/plan" className="next">
          <span className="eyebrow">Plan</span>
          <strong>What was fixed in advance</strong>
          <span>The one test, its decision rules and every deviation.</span>
        </Link>
        <Link to="/status" className="next">
          <span className="eyebrow">Status · {STATUS_DATE}</span>
          <strong>Where the study stands</strong>
          <span>From the pilot to the sealed batch.</span>
        </Link>
      </section>
    </>
  );
}
