import { ScenePlayer } from "./ScenePlayer";
import { buildLevelsScene } from "./LevelsScene";

export default function LevelsScene3D() {
  return <ScenePlayer build={buildLevelsScene} title="Animation: L0 builds frameworks, L1 builds models, models forecast" />;
}
