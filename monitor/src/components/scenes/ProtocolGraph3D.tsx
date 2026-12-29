import { useState } from "react";
import { ScenePlayer } from "./ScenePlayer";
import { buildProtocolScene, type Arm } from "./ProtocolScene";

const ARM_LABEL: Record<Arm, string> = {
  l0: "Guided search",
  no_feedback: "Without feedback",
  independent: "Independent sampling",
};

const ARM_NOTE: Record<Arm, string> = {
  l0: "The method under test. Switch arms to see what each control changes: changed steps glow, removed steps fade.",
  no_feedback: "Only the report changes: L0 still sees what it wrote before, but not how it scored. If guided search improves over outer iterations and this arm does not, the feedback is what helps, not the extra tries.",
  independent: "No feedback loop: each framework is a fresh draw. It spends the same budget as its paired guided run. Any search method has to beat this to be worth its loop. The harness still scores every draw, only to pick the 4 handed over.",
};

export default function ProtocolGraph3D() {
  const [arm, setArm] = useState<Arm>("l0");
  return (
    <ScenePlayer
      build={buildProtocolScene}
      still
      variant={arm}
      title="The protocol as a graph: context, L0, four L1 frameworks, the L1 loop on training tasks, evaluation, report, election on T_eval, and the sealed test"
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
