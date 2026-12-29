import { ARMS, FOLDS, GROUPS, PROTOCOL_STEPS, SEALED_WINDOW, WINDOWS } from "../content/study";

/** The seven protocol steps as a loop: steps 2 to 5 repeat for five outer iterations. */
export function ProtocolLoop() {
  const loop = PROTOCOL_STEPS.filter((s) => s.n >= 2 && s.n <= 5);
  const before = PROTOCOL_STEPS.filter((s) => s.n < 2);
  const after = PROTOCOL_STEPS.filter((s) => s.n > 5);
  const card = (s: (typeof PROTOCOL_STEPS)[number]) => (
    <li key={s.n} className={`step step-${s.who}`}>
      <span className="step-n">{s.n}</span>
      <div>
        <h4>{s.title}</h4>
        <p>{s.body}</p>
      </div>
    </li>
  );
  return (
    <figure className="protocol" aria-label="The seven steps of the L0-L1 protocol">
      <ol className="protocol-row">{before.map(card)}</ol>
      <div className="protocol-loop">
        <span className="loop-tag">Repeated for 5 outer iterations</span>
        <ol className="protocol-row">{loop.map(card)}</ol>
      </div>
      <ol className="protocol-row">{after.map(card)}</ol>
      <figcaption>
        <span className="key key-agent" /> written by an LLM agent
        <span className="key key-harness" /> done by the harness, which the agents cannot change or see into
      </figcaption>
    </figure>
  );
}

export function ArmCards() {
  return (
    <div className="arms">
      {ARMS.map((arm) => (
        <article key={arm.key} className={`arm arm-${arm.key}`}>
          <p className="eyebrow">{arm.role}</p>
          <h3>{arm.name}</h3>
          <p>{arm.body}</p>
          <ul className="arm-sees" aria-label="What this arm sees">
            {arm.sees.map((s) => (
              <li key={s} className="sees">
                {s}
              </li>
            ))}
            {arm.hidden.map((s) => (
              <li key={s} className="hidden-from">
                {s}
              </li>
            ))}
            {arm.sees.length === 0 && arm.hidden.length === 0 ? <li className="hidden-from">Nothing</li> : null}
          </ul>
        </article>
      ))}
    </div>
  );
}

/** One series' timeline: the four search-era windows, then the sealed year. */
export function WindowBar() {
  const flex: Record<string, number> = { D1_train: 50, D1_eval: 20, D1_sel: 15, D1_score: 15, D0: 30 };
  return (
    <figure className="windows" aria-label="How each series is cut in time">
      <div className="windows-bar">
        {WINDOWS.map((w) => (
          <div key={w.name} className={`win win-${w.tone}`} style={{ flexGrow: flex[w.name] }}>
            <span className="win-name">{w.name}</span>
            <span className="win-share">{w.share}</span>
          </div>
        ))}
      </div>
      <div className="windows-legend">
        {WINDOWS.map((w) => (
          <p key={w.name}>
            <span className={`dot dot-${w.tone}`} />
            <strong>{w.name}</strong> {w.use}
          </p>
        ))}
      </div>
      <figcaption>
        Everything before D0 is history the search may use, cut in time order with a one-horizon gap between windows. D0
        is the sealed year, {SEALED_WINDOW}, after the model's training cutoff. No one saw a D0 number before the single
        scoring batch.
      </figcaption>
    </figure>
  );
}

const ROLE_LABEL: Record<string, string> = { train: "Search", elect: "Election", test: "Sealed test" };

export function FoldGrid() {
  return (
    <figure className="folds" aria-label="Which group of tasks plays which role in each fold">
      <div className="fold-table" role="table">
        <div className="fold-head" role="row">
          <span role="columnheader" />
          {(["train", "elect", "test"] as const).map((r) => (
            <span key={r} role="columnheader" className={`role role-${r}`}>
              {ROLE_LABEL[r]}
            </span>
          ))}
        </div>
        {FOLDS.map((f) => (
          <div key={f.fold} className="fold-row" role="row">
            <span role="rowheader" className="fold-name">
              Fold {f.fold}
            </span>
            {(["train", "elect", "test"] as const).map((r) => (
              <span key={r} role="cell" className={`grp grp-${f[r]} cell-${r}`}>
                <b>{f[r]}</b>
                <small>{GROUPS[f[r]].join(" · ")}</small>
              </span>
            ))}
          </div>
        ))}
      </div>
      <figcaption>
        Three groups of five tasks rotate through three roles. Each fold is a separate experiment: nothing passes
        between folds, and every task is a sealed test task exactly once.
      </figcaption>
    </figure>
  );
}
