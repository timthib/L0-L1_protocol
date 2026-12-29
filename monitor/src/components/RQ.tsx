import type { RQ } from "../content/study";
import { MathText } from "./Math";

/** One research question laid out as question → metric → how it is measured → how it is read. */
export function RqCard({ rq, compact }: { rq: RQ; compact?: boolean }) {
  return (
    <article className={`rq${compact ? " compact" : ""}`} id={`rq-${rq.id.toLowerCase().replace(".", "")}`}>
      <header className="rq-head">
        <span className="rq-id">{rq.id}</span>
        <div>
          <h3>{rq.short}</h3>
          <p className="rq-q">{rq.question}</p>
          <p className="rq-role">{rq.role}</p>
          <p className="rq-locked">In the hashed plan: {rq.locked}</p>
        </div>
      </header>
      {!compact && rq.note ? <p className="rq-note">{rq.note}</p> : null}
      {compact ? (
        <ul className="rq-metrics">
          {rq.metrics.map((m) => (
            <li key={m}>
                <MathText text={m} />
              </li>
          ))}
        </ul>
      ) : (
      <div className="rq-flow">
        <section>
          <h4>
            <span>1</span> Metric
          </h4>
          <ul>
            {rq.metrics.map((m) => (
              <li key={m}>
                <MathText text={m} />
              </li>
            ))}
          </ul>
        </section>
        <section>
          <h4>
            <span>2</span> How we measure
          </h4>
          <ul>
            {rq.how.map((m) => (
              <li key={m}>
                <MathText text={m} />
              </li>
            ))}
          </ul>
        </section>
        <section>
          <h4>
            <span>3</span> How it is read
          </h4>
          <ul>
            {rq.read.map((m) => (
              <li key={m}>
                <MathText text={m} />
              </li>
            ))}
          </ul>
        </section>
      </div>
      )}
      {rq.exploratory?.length ? (
        <div className="rq-explore">
          <h4>Exploratory, not in the locked plan</h4>
          <ul>
            {rq.exploratory.map((m) => (
              <li key={m}>
                <MathText text={m} />
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </article>
  );
}
