import type { RQ } from "../content/study";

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
        </div>
      </header>
      {compact ? (
        <ul className="rq-metrics">
          {rq.metrics.map((m) => (
            <li key={m}>{m}</li>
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
              <li key={m}>{m}</li>
            ))}
          </ul>
        </section>
        <section>
          <h4>
            <span>2</span> How we measure
          </h4>
          <ul>
            {rq.how.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </section>
        <section>
          <h4>
            <span>3</span> How it is read
          </h4>
          <ul>
            {rq.read.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </section>
      </div>
      )}
    </article>
  );
}
