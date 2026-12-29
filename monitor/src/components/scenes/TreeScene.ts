import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { COLORS, clamp01, easeOutBack, fitPath, glow, lerp, setOpacity, solid, span, type FitKey, type Stage } from "./engine";
import type { BuiltScene, Chapter, Hotspot, Label } from "./ScenePlayer";

/**
 * The tree: L0 -> 4 L1 frameworks -> 5 training tasks each -> 3 seeds each (one L1 run per seed)
 * -> one model per seed per iteration. Each iteration is a copy of the tree, a slice; the slices stack up,
 * and every new model is written from the report on the previous iteration's model of the same seed.
 */

const FW_X = [-5.4, -1.8, 1.8, 5.4];
const TASK_DX = 0.66;
const SEED_DX = 0.2;
const Y = { l0: 4.5, fw: 2.95, task: 1.55, seed: 0.4, model: -0.65 };
const DZ = 1.6;
const ROUNDS = 8;
/** Iterations each framework asked for (Kₘₐₓ). Framework 2 asked for 6, so it stops early. */
const T1 = [8, 6, 8, 8];

const N_TASK = 20;
const N_SEED = 60;

const taskX = (f: number, k: number) => FW_X[f] + (k - 2) * TASK_DX;
const seedX = (f: number, k: number, s: number) => taskX(f, k) + (s - 1) * SEED_DX;

/** Deterministic pseudo-random in [0, 1). */
function rnd(a: number, b = 0, c = 0) {
  const x = Math.sin(a * 127.1 + b * 311.7 + c * 74.7) * 43758.5453;
  return x - Math.floor(x);
}
const failed = (iteration: number, seedIdx: number) => rnd(iteration + 1, seedIdx) < (iteration === 0 ? 0.3 : 0.16);

/** Five series shapes, one per training task (the same five tasks for every framework). */
function series(k: number, n = 26): number[] {
  const out: number[] = [];
  for (let i = 0; i < n; i++) {
    const s =
      k === 0
        ? Math.sin(i * 0.9) * 0.8 + Math.sin(i * 0.23) * 0.2
        : k === 1
          ? Math.sin(i * 0.35) * 0.6 + (i / n) * 0.6 - 0.3
          : k === 2
            ? (i % 7 < 2 ? 0.7 : -0.3) + Math.sin(i * 1.7) * 0.15
            : k === 3
              ? Math.sin(i * 0.5) * 0.4 + Math.sin(i * 1.9) * 0.25
              : Math.cos(i * 0.28) * 0.7;
    out.push(s);
  }
  return out;
}

type Slice = {
  group: THREE.Group;
  fw: THREE.InstancedMesh;
  task: THREE.InstancedMesh;
  seed: THREE.InstancedMesh;
  model: THREE.InstancedMesh;
  lines: THREE.LineSegments;
  edges: { fwTask: THREE.LineSegments; taskSeed: THREE.LineSegments; seedModel: THREE.LineSegments };
  mats: THREE.Material[];
};

const fwGeo = new RoundedBoxGeometry(1.25, 0.66, 0.14, 3, 0.07);
const taskGeo = new RoundedBoxGeometry(0.56, 0.36, 0.05, 2, 0.03);
const seedGeo = new THREE.SphereGeometry(0.085, 20, 14);
const modelGeo = new RoundedBoxGeometry(0.15, 0.15, 0.15, 2, 0.025);

function segs(pairs: [THREE.Vector3, THREE.Vector3][], color: number, opacity: number) {
  const pos = new Float32Array(pairs.length * 6);
  pairs.forEach(([a, b], i) => {
    pos.set([a.x, a.y, a.z, b.x, b.y, b.z], i * 6);
  });
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  return new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color, transparent: true, opacity }));
}

function makeSlice(iteration: number): Slice {
  const group = new THREE.Group();
  const mFw = solid(COLORS.framework, { emissive: 0.22 });
  const mTask = solid(0x1b2430, { emissive: 0.05 });
  const mSeed = solid(COLORS.l1, { emissive: 0.35 });
  const mModel = solid(0xffffff, { emissive: 0.25 });
  const fw = new THREE.InstancedMesh(fwGeo, mFw, 4);
  const task = new THREE.InstancedMesh(taskGeo, mTask, N_TASK);
  const seed = new THREE.InstancedMesh(seedGeo, mSeed, N_SEED);
  const model = new THREE.InstancedMesh(modelGeo, mModel, N_SEED);
  const ok = new THREE.Color(COLORS.model);
  const bad = new THREE.Color(COLORS.fail);
  for (let i = 0; i < N_SEED; i++) model.setColorAt(i, failed(iteration, i) ? bad : ok);
  [fw, task, seed, model].forEach((m) => {
    m.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    m.frustumCulled = false;
  });

  // Task series, drawn on each task panel.
  const pairs: [THREE.Vector3, THREE.Vector3][] = [];
  for (let f = 0; f < 4; f++)
    for (let k = 0; k < 5; k++) {
      if (iteration >= T1[f]) continue;
      const s = series(k);
      for (let i = 0; i < s.length - 1; i++) {
        const x0 = taskX(f, k) - 0.22 + (i / (s.length - 1)) * 0.44;
        const x1 = taskX(f, k) - 0.22 + ((i + 1) / (s.length - 1)) * 0.44;
        pairs.push([new THREE.Vector3(x0, Y.task + s[i] * 0.11, 0.035), new THREE.Vector3(x1, Y.task + s[i + 1] * 0.11, 0.035)]);
      }
    }
  const lines = segs(pairs, 0xdfe6ee, 0.9);

  const fwTask: [THREE.Vector3, THREE.Vector3][] = [];
  const taskSeed: [THREE.Vector3, THREE.Vector3][] = [];
  const seedModel: [THREE.Vector3, THREE.Vector3][] = [];
  for (let f = 0; f < 4; f++)
    for (let k = 0; k < 5; k++) {
      if (iteration >= T1[f]) continue;
      fwTask.push([new THREE.Vector3(FW_X[f], Y.fw - 0.33, 0), new THREE.Vector3(taskX(f, k), Y.task + 0.18, 0)]);
      for (let s = 0; s < 3; s++) {
        taskSeed.push([new THREE.Vector3(taskX(f, k), Y.task - 0.18, 0), new THREE.Vector3(seedX(f, k, s), Y.seed + 0.08, 0)]);
        seedModel.push([new THREE.Vector3(seedX(f, k, s), Y.seed - 0.08, 0), new THREE.Vector3(seedX(f, k, s), Y.model + 0.08, 0)]);
      }
    }
  const edges = {
    fwTask: segs(fwTask, COLORS.framework, 0.45),
    taskSeed: segs(taskSeed, 0x9aa6b5, 0.35),
    seedModel: segs(seedModel, COLORS.l1, 0.45),
  };
  group.add(fw, task, seed, model, lines, edges.fwTask, edges.taskSeed, edges.seedModel);
  const mats = [mFw, mTask, mSeed, mModel, lines.material, edges.fwTask.material, edges.taskSeed.material, edges.seedModel.material] as THREE.Material[];
  mats.forEach((m) => (m.userData.base = m.opacity));
  return { group, fw, task, seed, model, lines, edges, mats };
}

function drawSegs(l: THREE.LineSegments, k: number) {
  const n = l.geometry.getAttribute("position").count / 2;
  l.geometry.setDrawRange(0, Math.round(n * clamp01(k)) * 2);
  l.visible = k > 0.001;
}

const m4 = new THREE.Matrix4();
const q = new THREE.Quaternion();
const sc = new THREE.Vector3();
const p = new THREE.Vector3();
function place(mesh: THREE.InstancedMesh, i: number, x: number, y: number, z: number, s: number) {
  p.set(x, y, z);
  sc.setScalar(Math.max(0.0001, s));
  m4.compose(p, q, sc);
  mesh.setMatrixAt(i, m4);
}

export function buildTreeScene(stage: Stage): BuiltScene {
  const { scene } = stage;
  scene.fog = new THREE.Fog(COLORS.bg, 16, 34);
  const root = new THREE.Group();
  scene.add(root);

  // Floor grid, faint.
  const grid = new THREE.GridHelper(40, 40, 0x1c2430, 0x161c25);
  grid.position.y = -1.4;
  (grid.material as THREE.Material).transparent = true;
  (grid.material as THREE.Material).opacity = 0.55;
  root.add(grid);

  // L0.
  const l0 = new THREE.Group();
  const l0Ball = new THREE.Mesh(new THREE.SphereGeometry(0.5, 48, 32), solid(COLORS.l0, { emissive: 0.35 }));
  const l0Ring = new THREE.Mesh(new THREE.TorusGeometry(0.78, 0.018, 12, 96), solid(COLORS.l0, { emissive: 0.6 }));
  l0Ring.rotation.x = Math.PI / 2.4;
  l0.add(l0Ball, l0Ring, glow(COLORS.l0, 2.6));
  l0.position.set(0, Y.l0, 0);
  root.add(l0);

  const l0Edges = segs(FW_X.map((x) => [new THREE.Vector3(0, Y.l0 - 0.45, 0), new THREE.Vector3(x, Y.fw + 0.34, 0)]), COLORS.l0, 0.55);
  root.add(l0Edges);

  const slices = Array.from({ length: ROUNDS }, (_, r) => makeSlice(r));
  slices.forEach((s) => root.add(s.group));

  // Report links: previous iteration's model -> this iteration's seed, for the newest pair of slices.
  const linkPairs: [THREE.Vector3, THREE.Vector3][] = Array.from({ length: N_SEED }, () => [new THREE.Vector3(), new THREE.Vector3()]);
  const links = segs(linkPairs, COLORS.harness, 0.6);
  root.add(links);
  const pulseGeo = new THREE.BufferGeometry();
  pulseGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(N_SEED * 3), 3));
  const pulses = new THREE.Points(
    pulseGeo,
    new THREE.PointsMaterial({ color: COLORS.harness, size: 0.12, transparent: true, opacity: 0.95, depthWrite: false }),
  );
  root.add(pulses);

  // Loop back to L0 at the end.
  const backCurve = new THREE.CubicBezierCurve3(
    new THREE.Vector3(7.4, Y.model, -6),
    new THREE.Vector3(11, 1.5, -3),
    new THREE.Vector3(6, Y.l0 + 2.4, 0),
    new THREE.Vector3(0.75, Y.l0 + 0.2, 0),
  );
  const back = new THREE.Line(
    new THREE.BufferGeometry().setFromPoints(backCurve.getPoints(80)),
    new THREE.LineBasicMaterial({ color: COLORS.l0, transparent: true, opacity: 0.85 }),
  );
  root.add(back);
  const backDot = glow(COLORS.l0, 0.7);
  root.add(backDot);

  // Anchors for labels.
  const anchor = (x: number, y: number, z = 0) => {
    const o = new THREE.Object3D();
    o.position.set(x, y, z);
    root.add(o);
    return o;
  };
  const aL0 = anchor(0, Y.l0 + 0.65);
  const aFw = anchor(FW_X[0], Y.fw + 0.4);
  const aTask = anchor(taskX(0, 0), Y.task + 0.24);
  const aSeed = anchor(seedX(0, 0, 0) - 0.15, Y.seed + 0.14);
  const aModel = anchor(seedX(0, 0, 0), Y.model - 0.1);
  aModel.userData.below = true;
  const aRound = anchor(FW_X[0] - 1.75, Y.model + 0.1, 0);
  const aLink = anchor(FW_X[1], Y.model - 0.3, -0.8);
  const aBack = anchor(9.6, 2.9, -2.4);

  // Timeline.
  const T = { fw: [3.5, 7.5], task: [8.5, 11.5], seed: [12.5, 15.5], model: [16.5, 19.5], iterations: [21, 36], back: [37.5, 41.5] };
  const D = 45;
  const roundAt = (r: number) => T.iterations[0] + ((T.iterations[1] - T.iterations[0]) * (r - 1)) / (ROUNDS - 1);

  const chapters: Chapter[] = [
    { t: 0, title: "L0 searches over frameworks", text: "L0 is an LLM agent. It does not forecast anything itself: it writes frameworks, which are ways for another agent to search for forecasting models." },
    { t: T.fw[0], title: "L0 writes four L1 frameworks", text: "A framework is code, prompts and a configuration: L1's context, its search method over models, its training method, and Kₘₐₓ, the number of iterations L1 gets." },
    { t: T.task[0], title: "Each framework runs on five training tasks", text: "A task is one real time series with its own forecast horizon. All four frameworks get the same five training tasks." },
    { t: T.seed[0], title: "Three seeds per task: sixty L1 runs", text: "Each seed is a separate L1 run: an LLM agent that follows the framework to search over models for that one series. Runs share nothing." },
    { t: T.model[0], title: "Iteration 1: each run writes a model", text: "A model is plain fit and predict code, trained on D1_train. The harness checks it on D1_eval. Some fail (red) and stay in the record as failures." },
    { t: T.iterations[0], title: "Each iteration is built on the one before", text: "The harness reports how each model did. L1 reads that report and writes its next model. Every iteration is the same tree, a new slice; the lines show each seed's report feeding its next model." },
    { t: roundAt(5) + 0.5, title: "Iterations per framework: Kₘₐₓ", text: "Each framework sets its own Kₘₐₓ (6 to 20). Here framework 2 asked for 6 iterations and stops; the others go on to 8. Every run is also bound by the same token, CPU and time caps." },
    { t: T.back[0] - 1, title: "L0 reads the report and writes the next four", text: "Every framework gets one score from its slices (see how a framework is scored). L0 sees those scores and writes four new frameworks. That is one loop; there are five." },
  ];

  const labels: Label[] = [
    { anchor: aL0, text: "L0", tone: "l0", show: (t) => span(t, 0.4, 1.4) },
    { anchor: aFw, text: "L1 framework ×4", tone: "fw", show: (t) => span(t, T.fw[1] - 1, T.fw[1]) * (1 - span(t, T.iterations[0] + 1, T.iterations[0] + 2) * 0.6) },
    { anchor: aTask, text: "Training task ×5", tone: "src", show: (t) => span(t, T.task[1] - 1, T.task[1]) * (1 - span(t, T.seed[1], T.seed[1] + 1) * 0.6) },
    { anchor: aSeed, text: "Seed ×3 = one L1 run", tone: "l1", show: (t) => span(t, T.seed[1] - 1, T.seed[1]) * (1 - span(t, T.model[1] + 0.5, T.model[1] + 1.5)) },
    { anchor: aModel, text: "Model", tone: "model", show: (t) => span(t, T.model[1] - 1, T.model[1]) * (1 - span(t, T.model[1], T.model[1] + 0.8)) },
    { anchor: aRound, text: "Iteration 1", tone: "plain", show: (t) => span(t, T.model[1], T.model[1] + 1) * (1 - span(t, T.back[0] - 1, T.back[0])) },
    { anchor: aLink, text: "Report → next model", tone: "harness", show: (t) => span(t, T.iterations[0], T.iterations[0] + 1) * (1 - span(t, T.iterations[1], T.iterations[1] + 1)) },
    { anchor: aBack, text: "Scores → L0 · outer iteration 2 of 5", tone: "l0", show: (t) => span(t, T.back[0] + 1.5, T.back[0] + 2.5) },
  ];

  const hotspots: Hotspot[] = [
    { object: l0Ball, tone: "l0", title: "L0", text: "An LLM agent that searches over frameworks. It reads the starting context and, in the guided arm, the scores of its earlier frameworks." },
    { object: slices[0].fw, tone: "fw", title: "L1 framework", text: "Written by L0: L1's context, its search method over models, its training method and Kₘₐₓ. Four per loop." },
    { object: slices[0].task, tone: "src", title: "Training task", text: "One real series from an independent public source. A framework is run on the five training tasks of its fold." },
    { object: slices[0].seed, tone: "l1", title: "Seed: one L1 run", text: "An LLM agent following the framework on one task. Three seeds per task, run separately; at most 62,000 tokens, 1,306 CPU core-seconds and 380 s each." },
    { object: slices[0].model, tone: "model", title: "Model", text: "Fit and predict code written by L1, trained on D1_train and checked on D1_eval. Green passed the checks; red failed." },
  ];

  let roundsShown = 1;
  const update = (t: number, st: Stage, portrait: boolean) => {
    // L0.
    const l0k = easeOutBack(clamp01(t / 1.4));
    l0.scale.setScalar(Math.max(0.001, l0k));
    l0Ring.rotation.z = t * 0.6;
    l0Ball.rotation.y = t * 0.3;
    // L0 steps back while the iterations stack, and returns for the loop.
    setOpacity(l0, 1 - span(t, T.iterations[0] - 1.5, T.iterations[0]) * 0.85 + span(t, T.iterations[1] + 0.5, T.back[0] + 1) * 0.85);
    drawSegs(l0Edges, span(t, T.fw[0], T.fw[1]));

    const nRounds = t < T.iterations[0] ? 1 : Math.min(ROUNDS, 1 + Math.floor((t - T.iterations[0]) / ((T.iterations[1] - T.iterations[0]) / (ROUNDS - 1)) + 1e-6));
    roundsShown = nRounds;

    slices.forEach((s, r) => {
      // Slice r appears at roundAt(r + 1) (iteration 1 is built up piece by piece).
      const birth = r === 0 ? 0 : roundAt(r + 1);
      const age = r === 0 ? 0 : span(t, birth - 0.9, birth);
      if (r > 0 && t < birth - 0.9) {
        s.group.visible = false;
        return;
      }
      s.group.visible = true;
      // Slide back as newer slices arrive: depth = number of slices born after this one.
      let depth = 0;
      for (let j = r + 1; j < ROUNDS; j++) depth += span(t, roundAt(j + 1) - 0.9, roundAt(j + 1));
      s.group.position.z = -depth * DZ + (r > 0 ? (1 - age) * 0.6 : 0);
      const fade = r === 0 ? 1 : age;
      const dim = depth > 0.01 ? lerp(1, 0.32, clamp01(depth)) * (1 - clamp01(depth - 4) * 0.25) : 1;
      // Older slices keep their models visible; their framework and task layer fades further.
      const old = clamp01(depth);
      s.mats.forEach((m, i) => {
        const upper = i === 0 || i === 1 || i === 4 || i === 5;
        const k = upper ? lerp(1, 0.14, old) : dim;
        m.opacity = (m.userData.base as number) * fade * k;
        m.transparent = true;
      });

      const fwK = r === 0 ? span(t, T.fw[0], T.fw[1]) : 1;
      const tkK = r === 0 ? span(t, T.task[0], T.task[1]) : 1;
      const sdK = r === 0 ? span(t, T.seed[0], T.seed[1]) : 1;
      const mdK = r === 0 ? span(t, T.model[0], T.model[1]) : 1;
      for (let f = 0; f < 4; f++) {
        const alive = r < T1[f] ? 1 : 0;
        // Frameworks fly out of L0 in the first slice.
        const k = r === 0 ? clamp01(fwK * 1.3 - f * 0.1) : 1;
        place(s.fw, f, lerp(0, FW_X[f], k), lerp(Y.l0, Y.fw, k), 0, easeOutBack(k) * alive);
        for (let kk = 0; kk < 5; kk++) {
          const ti = f * 5 + kk;
          const tk = clamp01(tkK * 1.6 - (ti / N_TASK) * 0.6);
          place(s.task, ti, taskX(f, kk), lerp(Y.fw, Y.task, tk), 0, easeOutBack(tk) * alive);
          for (let ss = 0; ss < 3; ss++) {
            const si = ti * 3 + ss;
            const sk = clamp01(sdK * 1.6 - (si / N_SEED) * 0.6);
            place(s.seed, si, seedX(f, kk, ss), lerp(Y.task, Y.seed, sk), 0, easeOutBack(sk) * alive);
            const mk = clamp01(mdK * 1.6 - (si / N_SEED) * 0.6);
            const fail = failed(r, si);
            // A failed model sinks a little once it has been checked.
            const drop = fail ? span(t, birth + (r === 0 ? T.model[1] : 0.2), birth + (r === 0 ? T.model[1] + 0.8 : 0.9)) * 0.12 : 0;
            place(s.model, si, seedX(f, kk, ss), lerp(Y.seed, Y.model, mk) - drop, 0, easeOutBack(mk) * alive);
          }
        }
      }
      [s.fw, s.task, s.seed, s.model].forEach((m) => (m.instanceMatrix.needsUpdate = true));
      s.lines.visible = tkK > 0.95;
      drawSegs(s.edges.fwTask, r === 0 ? span(t, T.task[0], T.task[1]) : 1);
      drawSegs(s.edges.taskSeed, r === 0 ? span(t, T.seed[0], T.seed[1]) : 1);
      drawSegs(s.edges.seedModel, r === 0 ? span(t, T.model[0], T.model[1]) : 1);
    });

    // Report links for the newest transition.
    const newest = nRounds - 1;
    const showLinks = t > T.iterations[0] - 0.9 && t < T.iterations[1] + 1.2 && newest >= 1;
    links.visible = pulses.visible = showLinks;
    if (showLinks) {
      const prev = slices[newest - 1].group.position.z;
      const cur = slices[newest].group.position.z;
      const born = roundAt(newest + 1);
      const k = span(t, born - 0.9, born);
      const pos = links.geometry.getAttribute("position") as THREE.BufferAttribute;
      const pp = pulses.geometry.getAttribute("position") as THREE.BufferAttribute;
      let n = 0;
      for (let f = 0; f < 4; f++)
        for (let kk = 0; kk < 5; kk++)
          for (let ss = 0; ss < 3; ss++) {
            const x = seedX(f, kk, ss);
            const live = newest < T1[f];
            const ay = Y.model, az = prev;
            const by = Y.seed, bz = cur;
            pos.setXYZ(n * 2, x, ay, live ? az : bz);
            pos.setXYZ(n * 2 + 1, x, live ? by : ay, bz);
            const u = clamp01(k);
            pp.setXYZ(n, x, live ? lerp(ay, by, u) : -99, live ? lerp(az, bz, u) : -99);
            n++;
          }
      pos.needsUpdate = true;
      pp.needsUpdate = true;
      (pulses.material as THREE.PointsMaterial).opacity = 0.95 * (1 - clamp01((k - 0.85) / 0.15));
    }

    // Back to L0.
    const bk = span(t, T.back[0], T.back[1]);
    back.visible = bk > 0.001;
    back.geometry.setDrawRange(0, Math.round(81 * bk));
    backDot.visible = bk > 0.001 && bk < 0.999;
    backDot.position.copy(backCurve.getPoint(bk));
    l0Ball.scale.setScalar(1 + Math.sin(clamp01((t - T.back[1]) / 0.6) * Math.PI) * 0.18);

    // Camera.
    st.camera.fov = 40;
    st.camera.updateProjectionMatrix();
    fitPath(portrait ? CAM_NARROW : CAM_WIDE, t, st.camera);
  };

  return {
    duration: D,
    chapters,
    labels,
    hotspots,
    update,
    labelText: (i) => (i === 5 ? `Iteration ${roundsShown}` : null),
  };
}

const CAM_WIDE: FitKey[] = [
  { t: 0, at: [0, 4.4, 0], dir: [0, 0.12, 1], w: 4.5, h: 3 },
  { t: 3.5, at: [0, 3.7, 0], dir: [0, 0.12, 1], w: 13.5, h: 3.4 },
  { t: 8.5, at: [0, 2.6, 0], dir: [0, 0.12, 1], w: 14, h: 4.5 },
  { t: 12.5, at: [0, 2.0, 0], dir: [0, 0.14, 1], w: 14, h: 6 },
  { t: 20.5, at: [0, 2.0, 0], dir: [0, 0.14, 1], w: 14, h: 6 },
  { t: 23.5, at: [-3.8, 0.7, -3], dir: [0.45, 0.6, 1], w: 9.5, h: 7 },
  { t: 36, at: [-3.8, 0.7, -5.6], dir: [0.45, 0.6, 1], w: 10.5, h: 8.5 },
  { t: 39.5, at: [0.3, 1.0, -5.6], dir: [0.3, 0.6, 1], w: 17.5, h: 12 },
  { t: 45, at: [0.3, 1.0, -5.6], dir: [0.3, 0.6, 1], w: 17.5, h: 12 },
];

/** On a tall screen: the whole tree first, then framework 1 up close while the iterations stack. */
const CAM_NARROW: FitKey[] = [
  { t: 0, at: [0, 4.4, 0], dir: [0, 0.12, 1], w: 3.5, h: 3 },
  { t: 3.5, at: [0, 3.7, 0], dir: [0, 0.12, 1], w: 13, h: 3.4 },
  { t: 8.5, at: [0, 2.6, 0], dir: [0, 0.12, 1], w: 13, h: 4.5 },
  { t: 12.5, at: [-5.4, 1.9, 0], dir: [0, 0.14, 1], w: 3.6, h: 4.8 },
  { t: 20.5, at: [-5.4, 1.5, 0], dir: [0, 0.14, 1], w: 3.6, h: 4.8 },
  { t: 23.5, at: [-5.2, 0.5, -3], dir: [0.45, 0.6, 1], w: 5, h: 7.5 },
  { t: 36, at: [-5.2, 0.5, -5.6], dir: [0.45, 0.6, 1], w: 5.5, h: 9.5 },
  { t: 39.5, at: [0.3, 1.0, -5.6], dir: [0.3, 0.6, 1], w: 15.5, h: 13 },
  { t: 45, at: [0.3, 1.0, -5.6], dir: [0.3, 0.6, 1], w: 15.5, h: 13 },
];
