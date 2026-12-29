import { useState } from "react";
import { ScenePlayer } from "./ScenePlayer";
import { buildProtocolScene, type Arm } from "./ProtocolScene";

const ARM_LABEL: Record<Arm, string> = {
  l0: "Guided search",
  no_feedback: "Without feedback",
  independent: "Independent sampling",
};

const ARM_NOTE: Record<Arm, string> = {
  l0: "The method under test: 5 outer iterations of 4 frameworks, each written after reading the report on the earlier ones. Switch arms to see what each control changes: changed steps glow, removed steps fade.",
  no_feedback: "Only the report changes: L0 still sees the frameworks it wrote before, but no score. Same 5 outer iterations, same 20 frameworks. If guided search beats this arm, the scores are what helps, not the iterating.",
  independent: "No outer loop and no report: every batch of 4 is drawn from the starting context alone. Batches continue until the run has spent what its paired guided run spent on tokens or CPU, whichever comes first (4 to 32 frameworks per run). The harness still scores every draw, only to pick the 4 handed over.",
};

export default function ProtocolGraph3D() {
  const [arm, setArm] = useState<Arm>("l0");
  return (
    <ScenePlayer
      build={buildProtocolScene}
      still
      variant={arm}
      title="The protocol as a graph: context, L0, four frameworks, the L1 loop on the training tasks, scoring by the harness, report to L0, hand-over, election on T_eval, and the sealed test"
      aspect={{ wide: "2.7 / 1", narrow: "0.56 / 1" }}
      controls={
        <>
          <span className="scene-controls-label">Show the protocol for</span>
          <div className="toggle" role="group" aria-label="Arm">
            {(Object.keys(ARM_LABEL) as Arm[]).map((k) => (
              <button key={k} type="button" aria-pressed={arm === k} onClick={() => setArm(k)}>
                {ARM_LABEL[k]}
              </button>
            ))}
          </div>
        </>
      }
      note={
        <>
          <b>{ARM_LABEL[arm]}.</b> {ARM_NOTE[arm]} Point at any step (tap on a phone) for what it does.
        </>
      }
    />
  );
}
