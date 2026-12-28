import { ScenePlayer } from "./ScenePlayer";
import { buildScoringScene } from "./ScoringScene";

export default function ScoringScene3D() {
  return (
    <ScenePlayer
      build={buildScoringScene}
      title="Animation: how one framework gets one score, J_sel, step by step on one picture"
      aspect={{ wide: "2.9 / 1", narrow: "0.62 / 1" }}
    />
  );
}
