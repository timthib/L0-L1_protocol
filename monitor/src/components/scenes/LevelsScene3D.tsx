import { ScenePlayer } from "./ScenePlayer";
import { buildTreeScene } from "./TreeScene";

export default function LevelsScene3D() {
  return (
    <ScenePlayer
      build={buildTreeScene}
      title="Animation: L0 writes four L1 frameworks; each runs on five tasks with three seeds; each seed writes a model per iteration"
      aspect={{ wide: "16 / 9", narrow: "4 / 5" }}
    />
  );
}
