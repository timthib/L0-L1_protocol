import type { NodeState } from "./plan";
import { STATE_LABEL } from "./plan";

export function Shape({ state }: { state: NodeState }) {
  if (state === "locked") {
    return (
      <svg className="shape shape-locked" viewBox="0 0 12 12" aria-hidden="true">
        <rect x="2.1" y="5.2" width="7.8" height="5.6" fill="currentColor" />
        <path
          d="M4 5.3 V3.7 a2 2 0 0 1 4 0 V5.3"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.4"
        />
      </svg>
    );
  }
  return <i className={`shape shape-${state}`} aria-hidden="true" />;
}

const LEGEND: NodeState[] = [
  "not_started",
  "running",
  "finished",
  "failed",
  "locked",
  "not_recorded",
];

export function Legend() {
  return (
    <ul className="legend-key" aria-label="State marks">
      {LEGEND.map((state) => (
        <li key={state} data-state={state}>
          <Shape state={state} />
          <span>{STATE_LABEL[state]}</span>
        </li>
      ))}
    </ul>
  );
}
