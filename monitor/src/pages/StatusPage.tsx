import { Link } from "react-router-dom";
import { STATUS_DATE, TIMELINE } from "../content/study";
import { useResults } from "../results/useResults";

export function StatusPage() {
  const results = useResults();
  const published = results.state === "ok";
  return (
    <>
      <header className="page-head">
        <p className="eyebrow">Status · {STATUS_DATE}</p>
        <h1>Where the study stands</h1>
        <p className="lede">
          The search, the sealed test phase, the single scoring batch and the pre-registered analysis are complete.
          {published
            ? " The raw results are published, without interpretation."
            : " The results are sealed and not public yet."}
        </p>
      </header>

      <section className="section">
        <ol className="timeline">
          {TIMELINE.map((m) => (
            <li key={m.title} className={`tl tl-${m.state}`}>
              <span className="tl-date">{m.date}</span>
              <span className="tl-dot" aria-hidden="true" />
              <div className="tl-body">
                <h3>{m.title}</h3>
                <p>{m.body}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section className="section">
        <div className="callout">
          <h3>Why the first search was replaced</h3>
          <p>
            An audit of the first search found that 63.5% of inner-agent runs produced no valid model, mostly because of
            our harness: missing values arrived unannounced, the standard library was blocked without notice, and error
            feedback was cut to the exception's name. That would have tested our harness, not the agents. The whole
            search was rerun on a corrected harness under a new plan hash, before any test-phase run or sealed score
            existed. Both plans and the first search's records are kept.
          </p>
          <Link to="/plan#deviations" className="small-link">
            All deviations
          </Link>
        </div>
      </section>

      <section className="section">
        <header className="section-head">
          <h2>Results</h2>
        </header>
        {published ? (
          <div className="callout">
            <p>The raw numbers from the pre-registered analysis, as computed, are on the results page.</p>
            <Link to="/results" className="button">
              Raw results
            </Link>
          </div>
        ) : (
          <div className="callout muted">
            <p>
              The sealed scores exist and the analysis has run exactly as hashed. The numbers will appear here, all of
              them, together with both versions of the analysis and every deviation. Until then, nothing about them is
              public.
            </p>
          </div>
        )}
      </section>
    </>
  );
}
