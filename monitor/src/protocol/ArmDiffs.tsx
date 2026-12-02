import { ARMS, type ArmId } from "./plan";
import { Shape } from "./marks";

export function ArmDiffs({ active = null }: { active?: ArmId | null }) {
  return (
    <div className="arm-diffs" aria-label="How the three arms differ">
      {ARMS.map((arm) => (
        <article key={arm.id} data-arm={arm.id} data-active={active == null || active === arm.id}>
          <h2>{arm.label}</h2>
          {arm.id === "l0" ? (
            <div className="diff-line">
              <span className="diff on">
                <Shape state="finished" /> history
              </span>
              <span className="diff on">
                <Shape state="finished" /> scores
              </span>
            </div>
          ) : null}
          {arm.id === "no_feedback" ? (
            <div className="diff-line">
              <span className="diff on">
                <Shape state="finished" /> history
              </span>
              <span className="diff off">
                <Shape state="not_started" /> scores dropped
              </span>
            </div>
          ) : null}
          {arm.id === "independent" ? (
            <div className="diff-line">
              <span className="diff off">
                <Shape state="not_started" /> no history
              </span>
              <span className="diff off">
                <Shape state="not_started" /> no scores
              </span>
              <span className="diff fresh">fresh framework</span>
              <span className="diff fresh">until paired L0 spend</span>
            </div>
          ) : null}
        </article>
      ))}
    </div>
  );
}
