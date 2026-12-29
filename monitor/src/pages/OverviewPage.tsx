import { Link } from "react-router-dom";
import { ArmCards, ProtocolLoop } from "../components/Figures";
import {
  HEADLINE_FACTS,
  LIT,
  MODEL,
  SEALED_WINDOW,
  STATUS_DATE,
} from "../content/study";

export function OverviewPage() {
  return (
    <>
      <section className="hero">
        <p className="status-pill">
          <span className="pulse" aria-hidden="true" />
          Sealed test complete · results not yet public
        </p>
        <h1>
          Does feedback make an LLM better at designing forecasting systems?
        </h1>
        <p className="lede">
          An LLM agent writes forecasting frameworks, sees how they scored, and
          writes better ones. Or so the story goes. This study puts that story
          to a sealed, pre-registered test: equal budgets, tasks the search
          never saw, and a test year that starts after the model's training data
          ends.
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
          <h2>
            Is guided search worth more than its budget spent on independent
            tries?
          </h2>
        </div>
        <div className="prose">
          <p>
            LLM-driven search over agent designs is often reported to beat
            hand-written baselines. Two things make those reports hard to trust.
            The comparison rarely holds the budget fixed, so a search that tries
            more often looks better for that reason alone. And the benchmarks
            may sit in the model's training data, so no held-out split is truly
            held out.
          </p>
          <p>
            Forecasting fixes the second problem: a time series keeps going
            after the model's training cutoff. Scoring on a year that starts
            after that cutoff, on tasks with no competition or benchmark
            history, gives a test that neither the search nor the model can have
            seen. The question itself is about automated design, not about
            forecasting.
          </p>
        </div>
      </section>

      <section className="section" id="positioning">
        <header className="section-head">
          <p className="eyebrow">Where it sits</p>
          <h2>What recent work has found, and what is still open</h2>
          <p className="section-lede">
            Several 2026 studies asked whether an LLM that searches with
            feedback beats simpler searches that spend the same. Their answers
            point in different directions.
          </p>
        </header>
        <div className="lit">
          {LIT.map((l) => (
            <div key={l.head} className="lit-item">
              <h3>{l.head}</h3>
              <p>{l.body}</p>
              <p className="lit-refs">
                {l.refs.map((r, i) => (
                  <span key={r.id}>
                    {i > 0 && " · "}
                    <a
                      href={`https://arxiv.org/abs/${r.id}`}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {r.label}
                    </a>
                  </span>
                ))}
              </p>
            </div>
          ))}
        </div>

        <h3 className="lit-sub">What this study adds</h3>
        <p className="lit-intro">
          Each part below exists somewhere in the work above. None of those
          studies has all five.
        </p>
        <ol className="argue">
          <li>
            <strong>
              Two comparisons that separate the loop from the scores.
            </strong>{" "}
            One arm on its own shows nothing; only the gap between two arms
            does. Guided search minus independent sampling is what the loop adds
            when both spend the same. Guided search minus the same loop without
            scores is what the scores add, with the same number of frameworks.
            With only the first gap, a gain could come from the scores or just
            from trying several times in a row; the second gap tells them apart.
            Yang &amp; Shi also hide the scores in one arm, on prompt and code
            tasks.
          </li>
          <li>
            <strong>The same level as ADAS.</strong> AIDE and most
            code-evolution systems search for the solution to one task. ADAS,
            like this study, searches for an agent: here L0 writes the
            instructions another agent, L1, follows to write the forecasting
            models. Our search space is narrower than ADAS's: only L1's
            instructions and its number of iterations, not its code.
          </li>
          <li>
            <strong>A test protected three ways.</strong> Each protection closes
            a known way for a search to look better than it is.
            <ul className="argue-sub">
              <li>
                Electing and testing on the same tasks overstates the winner: by
                13 to 20 points with 16 selection items in Hu &amp; Tang, and
                Gideoni et al. saw drops of over 10% from validation to test.
                Here the winner is elected on one group of tasks and tested on
                another.
              </li>
              <li>
                Test data older than the model's training cutoff may be in its
                training data, a known problem for evaluating forecasters
                (Paleka et al.). Here every test score comes from the year after
                the cutoff: forecasting allows it because the series keep going.
              </li>
              <li>
                An analysis chosen after seeing the results can find an effect
                that is not there. Here the plan was hashed before the search.
              </li>
            </ul>
            Xu et al. come closest: a pre-registered batch, with ten contests
            held after the model's cutoff. Yang &amp; Shi and Hu &amp; Tang
            pre-register and keep a test set apart from the search, without a
            time cutoff.
          </li>
          <li>
            <strong>A plan that can say no.</strong> The decision rule fixes
            three outcomes in advance. One of them, "no gain of 5% or more", is
            a negative answer with a bound, so a null result still says
            something.
          </li>
          <li>
            <strong>The cost of skipping the protections, measured.</strong> The
            same runs are also scored the usual way: on the tasks used for the
            election and on data from before the cutoff. The difference shows
            how far the usual evaluation would have moved the gap between arms.
          </li>
        </ol>
      </section>

      <section className="band">
        <div className="band-text">
          <p className="eyebrow">Why either answer counts</p>
          <h2>The study was built so that every outcome is worth reporting</h2>
        </div>
        <div className="prose">
          <p>
            <strong>If guided search passes the pre-registered test</strong>,
            its gain over independent sampling cannot come from extra spend,
            from test data seen in training, or from an analysis chosen
            afterwards. The comparison with the loop without scores then says
            whether the scores carry that gain.
          </p>
          <p>
            <strong>If the answer is "no gain of 5% or more"</strong>, it adds
            to the simple-baseline findings above with a test that rules out the
            usual explanations: unequal budgets, leaked test data and selection
            on the test. For anyone building such systems, it says the budget is
            better spent on independent tries.
          </p>
          <p>
            <strong>If it stays unresolved</strong>, the study still reports the
            smallest gain it rules out, and the spread across tasks and runs
            that a larger study needs to choose its size.
          </p>
          <p>
            In all three cases the other questions are reported the same way:
            what the scores add, how much the election overstates the winner,
            and what each protection changes. They do not depend on the main
            answer.
          </p>
        </div>
      </section>

      <section className="section">
        <header className="section-head">
          <p className="eyebrow">Three arms, one budget</p>
          <h2>The same agent, with and without what it learns</h2>
          <p className="section-lede">
            Every arm gets the same caps on tokens, CPU and wall time. The three
            arms of a run share their seeds, so each comparison is paired.
          </p>
        </header>
        <ArmCards />
      </section>

      <section className="section">
        <header className="section-head">
          <p className="eyebrow">The protocol</p>
          <h2>Agents write, a sealed harness judges</h2>
          <p className="section-lede">
            The agents never grade themselves. Every score comes from a harness
            they cannot see into, on windows they never touch.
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
            <h3>A seal on tasks</h3>
            <p>
              Fifteen tasks in three groups. In each fold one group is searched
              on, one elects the winner, and one is kept back for the test. The
              tested tasks played no part in the search.
            </p>
          </div>
          <div className="seal">
            <h3>A seal in time</h3>
            <p>
              The pinned model, <code>{MODEL.id}</code>, states a training
              cutoff of about May 2025. The test year runs {SEALED_WINDOW}, and
              it was scored once, in one batch, after every test run had
              finished.
            </p>
          </div>
          <div className="seal">
            <h3>A seal on the plan</h3>
            <p>
              Metrics, the test, the decision rules and the analysis code were
              hashed before the search started. Every departure since is logged
              as a numbered deviation.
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
