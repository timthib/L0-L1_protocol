import * as THREE from "three";

/** Small helpers shared by the 3D scenes: easing, glow sprites, timed lines, a resize-aware renderer. */

export const clamp01 = (x: number) => Math.min(1, Math.max(0, x));
export const ease = (x: number) => {
  const t = clamp01(x);
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
};
export const easeOutBack = (x: number) => {
  const t = clamp01(x);
  const c1 = 1.70158;
  const c3 = c1 + 1;
  return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
};
/** Progress of t through [a, b], eased. */
export const span = (t: number, a: number, b: number) => ease((t - a) / (b - a));
export const lerp = (a: number, b: number, k: number) => a + (b - a) * k;

export const COLORS = {
  bg: 0x0d1117,
  l0: 0xf2a541,
  l1: 0xe8794a,
  framework: 0x5cc8c0,
  model: 0x8fd694,
  fail: 0xe5484d,
  harness: 0x8ea8ff,
  ink: 0xe9e6df,
  dim: 0x3a4250,
  sealed: 0xc9a27a,
};

let glowTex: THREE.Texture | null = null;
function glowTexture(): THREE.Texture {
  if (glowTex) return glowTex;
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d")!;
  const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  grd.addColorStop(0, "rgba(255,255,255,1)");
  grd.addColorStop(0.25, "rgba(255,255,255,0.45)");
  grd.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = grd;
  g.fillRect(0, 0, 128, 128);
  glowTex = new THREE.CanvasTexture(c);
  return glowTex;
}

export function glow(color: number, size: number): THREE.Sprite {
  const m = new THREE.SpriteMaterial({
    map: glowTexture(),
    color,
    transparent: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const s = new THREE.Sprite(m);
  s.scale.setScalar(size);
  return s;
}

/** A polyline whose visible length is set with setDrawRange. */
export function polyline(points: THREE.Vector3[], color: number, opacity = 1): THREE.Line {
  const g = new THREE.BufferGeometry().setFromPoints(points);
  const m = new THREE.LineBasicMaterial({ color, transparent: true, opacity });
  return new THREE.Line(g, m);
}

export function drawFraction(line: THREE.Line, k: number) {
  const n = line.geometry.getAttribute("position").count;
  line.geometry.setDrawRange(0, Math.max(0, Math.round(n * clamp01(k))));
}

/** A curved arc between two points, lifted by `lift`. */
export function arc(a: THREE.Vector3, b: THREE.Vector3, lift: number, n = 40): THREE.Vector3[] {
  const mid = a.clone().add(b).multiplyScalar(0.5);
  mid.y += lift;
  const curve = new THREE.QuadraticBezierCurve3(a, mid, b);
  return curve.getPoints(n);
}

export function setOpacity(obj: THREE.Object3D, k: number) {
  obj.visible = k > 0.002;
  obj.traverse((o) => {
    const mat = (o as THREE.Mesh).material as THREE.Material | THREE.Material[] | undefined;
    if (!mat) return;
    const list = Array.isArray(mat) ? mat : [mat];
    for (const m of list) {
      const base = (m.userData.baseOpacity as number | undefined) ?? (m.userData.baseOpacity = m.opacity);
      m.transparent = true;
      m.opacity = base * k;
    }
  });
}

export type Stage = {
  renderer: THREE.WebGLRenderer;
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  resize: () => void;
  dispose: () => void;
};

export function makeStage(host: HTMLElement): Stage {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(COLORS.bg, 1);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  host.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(COLORS.bg, 14, 30);
  const camera = new THREE.PerspectiveCamera(40, 16 / 9, 0.1, 100);
  scene.add(new THREE.AmbientLight(0xffffff, 0.55));
  const key = new THREE.DirectionalLight(0xffffff, 1.4);
  key.position.set(4, 8, 6);
  scene.add(key);
  const rim = new THREE.DirectionalLight(0x6fa8ff, 0.8);
  rim.position.set(-6, 2, -6);
  scene.add(rim);

  const resize = () => {
    const w = host.clientWidth || 1;
    const h = host.clientHeight || 1;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  };
  resize();
  const dispose = () => {
    scene.traverse((o) => {
      const mesh = o as THREE.Mesh;
      mesh.geometry?.dispose?.();
      const mat = mesh.material as THREE.Material | THREE.Material[] | undefined;
      if (mat) (Array.isArray(mat) ? mat : [mat]).forEach((m) => m.dispose());
    });
    renderer.dispose();
    renderer.domElement.remove();
  };
  return { renderer, scene, camera, resize, dispose };
}

/** Camera path through keyframes (time, position, target), eased between them. */
export type CamKey = { t: number; pos: [number, number, number]; at: [number, number, number] };

export function cameraAt(keys: CamKey[], t: number, camera: THREE.PerspectiveCamera, _portrait: boolean) {
  let i = 0;
  while (i < keys.length - 1 && t > keys[i + 1].t) i++;
  const a = keys[i];
  const b = keys[Math.min(i + 1, keys.length - 1)];
  const k = a === b ? 1 : ease((t - a.t) / (b.t - a.t));
  const pos = a.pos.map((v, j) => lerp(v, b.pos[j], k));
  const at = a.at.map((v, j) => lerp(v, b.at[j], k));
  // On a tall screen, step back so the scene's width still fits.
  const back = Math.min(2, Math.max(1, 1.7 / camera.aspect));
  const dir = new THREE.Vector3(pos[0] - at[0], pos[1] - at[1], pos[2] - at[2]).multiplyScalar(back);
  camera.position.set(at[0] + dir.x, at[1] + dir.y, at[2] + dir.z);
  camera.lookAt(at[0], at[1], at[2]);
}

/**
 * Place the camera so a box of world size (w, h) around `at` fills the view, looking from the
 * direction `dir` (need not be normalised). `margin` > 1 leaves room around it.
 */
export function fitCamera(
  camera: THREE.PerspectiveCamera,
  at: THREE.Vector3,
  w: number,
  h: number,
  dir: THREE.Vector3,
  margin = 1.1,
) {
  const vfov = (camera.fov * Math.PI) / 180;
  const dh = (h * margin) / 2 / Math.tan(vfov / 2);
  const dw = (w * margin) / 2 / (Math.tan(vfov / 2) * camera.aspect);
  const d = Math.max(dh, dw);
  const n = dir.clone().normalize().multiplyScalar(d);
  camera.position.copy(at).add(n);
  camera.lookAt(at);
}

/** Camera keyframes given as a look-at point, a view direction and the world box to frame. */
export type FitKey = { t: number; at: [number, number, number]; dir: [number, number, number]; w: number; h: number };

export function fitPath(keys: FitKey[], t: number, camera: THREE.PerspectiveCamera) {
  let i = 0;
  while (i < keys.length - 1 && t > keys[i + 1].t) i++;
  const a = keys[i];
  const b = keys[Math.min(i + 1, keys.length - 1)];
  const k = a === b ? 1 : ease((t - a.t) / (b.t - a.t));
  const at = new THREE.Vector3(lerp(a.at[0], b.at[0], k), lerp(a.at[1], b.at[1], k), lerp(a.at[2], b.at[2], k));
  const dir = new THREE.Vector3(lerp(a.dir[0], b.dir[0], k), lerp(a.dir[1], b.dir[1], k), lerp(a.dir[2], b.dir[2], k));
  fitCamera(camera, at, lerp(a.w, b.w, k), lerp(a.h, b.h, k), dir);
}

/** Standard materials, so every scene has the same look. */
export function solid(color: number, opts: { emissive?: number; opacity?: number; metal?: number } = {}) {
  return new THREE.MeshStandardMaterial({
    color,
    roughness: 0.38,
    metalness: opts.metal ?? 0.1,
    emissive: color,
    emissiveIntensity: opts.emissive ?? 0.18,
    transparent: true,
    opacity: opts.opacity ?? 1,
  });
}
