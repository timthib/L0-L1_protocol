import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { COLORS, clamp01, easeOutBack, fitPath, glow, solid, span, type FitKey, type Stage } from "./engine";
import type { BuiltScene, Chapter, Hotspot, Label } from "./ScenePlayer";

/**
 * How one framework gets one number, J_sel, built up on one schema: the framework, its 5 tasks,
 * 3 seeds per task, 8 rounds of models per seed. Each step adds to the same picture: checkpoints,
 * best so far, mean over checkpoints, median over seeds, mean over tasks. Values are illustrative.
 */

const ROUNDS = 8;
/** t_j = 1 + round(j (K − 1) / 4), j = 0..4, with K = 8 (Python rounds 3.5 to 4). */
const CPS = [1, 3, 5, 6, 8];
const FAIL = -Math.log(2);
const DX = 0.36;
const ROW = 0.56;

function rnd(a: number, b = 0, c = 0) {
  const x = Math.sin(a * 127.1 + b * 311.7 + c * 74.7) * 43758.5453;
  return x - Math.floor(x);
}

type Run = { sel: (number | null)[]; sc: (number | null)[]; pick: number[]; cp: number[]; mean: number };
type TaskData = { runs: Run[]; median: number; medianSeed: number };

/** Illustrative values: each task has its own level, each seed its own luck, rounds improve a little. */
function data(): { tasks: TaskData[]; jsel: number } {
  const tasks: TaskData[] = [];
  for (let k = 0; k < 5; k++) {
    const level = [0.32, 0.12, 0.45, -0.05, 0.22][k];
    const runs: Run[] = [];
    for (let s = 0; s < 3; s++) {
      const luck = (rnd(k, s, 9) - 0.5) * 0.3 - (k === 1 && s === 2 ? 0.35 : 0);
      const sel: (number | null)[] = [];
      const sc: (number | null)[] = [];
      for (let r = 0; r < ROUNDS; r++) {
        const fail = rnd(k, s, r) < (r === 0 ? 0.35 : 0.17);
        const v = level + luck + r * 0.025 + (rnd(k + 3, s + 5, r + 7) - 0.5) * 0.28;
        sel.push(fail ? null : v);
        sc.push(fail ? null : v - 0.04 + (rnd(k + 11, s, r) - 0.5) * 0.12);
      }
      const pick: number[] = [];
      const cp: number[] = [];
      for (const c of CPS) {
        let best = -1;
        for (let r = 0; r < c; r++) if (sel[r] != null && (best < 0 || (sel[r] as number) > (sel[best] as number))) best = r;
        pick.push(best);
        cp.push(best < 0 ? FAIL : (sc[best] as number));
      }
      runs.push({ sel, sc, pick, cp, mean: cp.reduce((a, b) => a + b, 0) / cp.length });
    }
    const order = [0, 1, 2].sort((a, b) => runs[a].mean - runs[b].mean);
    tasks.push({ runs, median: runs[order[1]].mean, medianSeed: order[1] });
  }
  return { tasks, jsel: tasks.reduce((a, t) => a + t.median, 0) / tasks.length };
}

const fmt = (v: number) => (v < 0 ? `−${Math.abs(v).toFixed(2)}` : v.toFixed(2));

const BLOCKS = {
  wide: [-8.2, -4.1, 0, 4.1, 8.2].map((x) => [x, 0] as [number, number]),
  narrow: [
    [-1.75, 0],
    [1.75, 0],
    [-1.75, -3.1],
    [1.75, -3.1],
    [0, -6.2],
  ] as [number, number][],
};

export function buildScoringScene(stage: Stage): BuiltScene {
  const { scene } = stage;
  scene.fog = null;
  const D = data();
  const root = new THREE.Group();
  scene.add(root);

  const fw = new THREE.Mesh(new RoundedBoxGeometry(2.6, 0.8, 0.16, 3, 0.08), solid(COLORS.framework, { emissive: 0.3 }));
  root.add(fw);
  const fwGlow = glow(COLORS.framework, 3);
  fw.add(fwGlow);

  type Block = {
    g: THREE.Group;
    panel: THREE.Mesh;
    seeds: THREE.Mesh[];
    cubes: THREE.Mesh[][];
    rings: THREE.Mesh[];
    bars: THREE.Mesh[];
    seedA: THREE.Object3D[];
    cpA: THREE.Object3D[];
    medA: THREE.Object3D;
    link: THREE.Line;
  };
  const panelGeo = new RoundedBoxGeometry(2.9, 0.5, 0.06, 2, 0.04);
  const cubeGeo = new RoundedBoxGeometry(0.24, 0.24, 0.24, 2, 0.04);
  const seedGeo = new THREE.SphereGeometry(0.12, 20, 14);
  const ringGeo = new THREE.TorusGeometry(0.2, 0.025, 8, 40);
  const barGeo = new THREE.BoxGeometry(0.3, ROW * 3 + 0.2, 0.02);

  const blocks: Block[] = D.tasks.map((t, k) => {
    const g = new THREE.Group();
    root.add(g);
    const panel = new THREE.Mesh(panelGeo, solid(0x1b2430, { emissive: 0.06 }));
    panel.position.set(0, 0.95, 0);
    g.add(panel);
    // A small series on the panel.
    const pts: THREE.Vector3[] = [];
    for (let i = 0; i < 40; i++) {
      const y = Math.sin(i * (0.35 + k * 0.17) + k) * 0.12 + Math.sin(i * 1.3 + k * 2) * 0.04;
      pts.push(new THREE.Vector3(-1.3 + (i / 39) * 2.6, 0.95 + y, 0.04));
    }
    g.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineBasicMaterial({ color: 0xdfe6ee, transparent: true, opacity: 0.85 })));
    const seeds: THREE.Mesh[] = [];
    const cubes: THREE.Mesh[][] = [];
    const rings: THREE.Mesh[] = [];
    const seedA: THREE.Object3D[] = [];
    const cpA: THREE.Object3D[] = [];
    for (let s = 0; s < 3; s++) {
      const y = 0.3 - s * ROW;
      const sd = new THREE.Mesh(seedGeo, solid(COLORS.l1, { emissive: 0.4 }));
      sd.position.set(-1.62, y, 0);
      g.add(sd);
      seeds.push(sd);
      const row: THREE.Mesh[] = [];
      for (let r = 0; r < ROUNDS; r++) {
        const ok = t.runs[s].sel[r] != null;
        const c = new THREE.Mesh(cubeGeo, solid(ok ? COLORS.model : COLORS.fail, { emissive: 0.25 }));
        c.position.set(-1.26 + r * DX, y, 0);
        g.add(c);
        row.push(c);
      }
      cubes.push(row);
      const ring = new THREE.Mesh(ringGeo, solid(0xffd27a, { emissive: 1 }));
      ring.visible = false;
      g.add(ring);
      rings.push(ring);
      const a = new THREE.Object3D();
      a.position.set(1.72, y, 0.2);
      g.add(a);
      seedA.push(a);
    }
    const bars = CPS.map((c) => {
      const b = new THREE.Mesh(barGeo, new THREE.MeshBasicMaterial({ color: COLORS.harness, transparent: true, opacity: 0.18, depthWrite: false }));
      b.position.set(-1.26 + (c - 1) * DX, 0.3 - ROW, -0.15);
      g.add(b);
      return b;
    });
    CPS.forEach((c) => {
      const a = new THREE.Object3D();
      a.position.set(-1.26 + (c - 1) * DX, 0.3 + 0.3, 0.2);
      g.add(a);
      cpA.push(a);
    });
    const medA = new THREE.Object3D();
    medA.position.set(0, 0.3 - ROW * 3 - 0.02, 0.2);
    g.add(medA);
    const link = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]), new THREE.LineBasicMaterial({ color: COLORS.framework, transparent: true, opacity: 0.7 }));
    root.add(link);
    return { g, panel, seeds, cubes, rings, bars, seedA, cpA, medA, link };
  });

  const jA = new THREE.Object3D();
  root.add(jA);
  const fwA = new THREE.Object3D();
  root.add(fwA);

  // Time line.
  const T = { fw: [0.3, 2.5], seeds: [5, 7.5], cubes: [10, 15], cp: [18, 26], mean: [29, 32], med: [35, 38.5], jsel: [41.5, 45] };
  const DUR = 49;
  const chapters: Chapter[] = [
    { t: 0, title: "One framework, five tasks", text: "We want to know how well a framework works across different series, not on one. So it is run on every task of the task set: five tasks, each its own series." },
    { t: 4, title: "Each task, three seeds", text: "One run of an LLM agent is noisy. We want the framework's typical outcome on a task, not one lucky or broken run. So each task gets 3 separate L1 runs that share nothing." },
    { t: 8.5, title: "Each run, rounds of models", text: "We want to judge what the framework makes L1 do with a fixed budget. So L1 works for T₁ rounds (here 8) inside fixed caps and writes a model each round. Red: a model that does not run or gives invalid output." },
    { t: 16.5, title: "Five checkpoints, best so far", text: "We want to reward a framework that gets good early and stays good, without being fooled by luck. So at rounds 1, 3, 5, 6 and 8 the harness picks the best model so far on D1_sel (gold ring) and scores that pick on D1_score, a window no choice used. No valid model yet: −log 2." },
    { t: 27.5, title: "Mean over checkpoints", text: "We want efficiency throughout the run, so that one lucky last round cannot decide the score. So the five checkpoint scores are averaged: one number per run." },
    { t: 33.5, title: "Median over seeds", text: "We want one lucky or one broken seed not to move the result. So each task keeps the median of its 3 runs." },
    { t: 40, title: "Mean over tasks: J_sel", text: "We want one number per framework that treats every task alike, on series with very different scales. So the five task scores are averaged. That number is J_sel: L0's feedback, and the score that elects frameworks." },
  ];

  const labels: Label[] = [];
  const hot: Hotspot[] = [];
  const push = (l: Label) => labels.push(l) - 1;
  push({ anchor: fwA, text: "L1 framework", tone: "fw", show: (t) => span(t, T.fw[1] - 1, T.fw[1]) * (1 - span(t, T.jsel[0] - 0.5, T.jsel[0])) });
  push({ anchor: blocks[0].panel, text: "Task 1", tone: "src", show: (t) => span(t, 2.5, 3.5) * (1 - span(t, 8, 9)) });
  push({ anchor: blocks[0].seeds[0], text: "Seed 1", tone: "l1", show: (t) => span(t, T.seeds[1] - 0.5, T.seeds[1]) * (1 - span(t, 10, 11)) });
  // Checkpoint values: task 1, seed 1.
  const cpIdx: number[] = [];
  CPS.forEach((_, j) =>
    cpIdx.push(push({ anchor: blocks[0].cpA[j], text: fmt(D.tasks[0].runs[0].cp[j]), tone: "plain", cls: "num", show: (t) => span(t, T.cp[0] + 1 + j * 1.4, T.cp[0] + 1.6 + j * 1.4) * (1 - span(t, T.mean[1], T.mean[1] + 1)) })),
  );
  const seedIdx: number[][] = [];
  const medIdx: number[] = [];
  blocks.forEach((b, k) => {
    seedIdx.push(
      [0, 1, 2].map((s) =>
        push({
          anchor: b.seedA[s],
          text: fmt(D.tasks[k].runs[s].mean),
          tone: s === D.tasks[k].medianSeed ? "plain" : "plain",
          cls: "num",
          center: true,
          show: (t) => span(t, T.mean[0] + k * 0.3, T.mean[0] + 0.6 + k * 0.3) * (s === D.tasks[k].medianSeed ? 1 : 1 - 0.7 * span(t, T.med[0], T.med[0] + 1)) * (1 - span(t, T.jsel[1] + 1, T.jsel[1] + 2) * 0.5),
        }),
      ),
    );
    medIdx.push(push({ anchor: b.medA, text: `median ${fmt(D.tasks[k].median)}`, tone: "fw", cls: "num", center: true, show: (t) => span(t, T.med[0] + 0.8 + k * 0.3, T.med[0] + 1.4 + k * 0.3) }));
  });
  push({ anchor: jA, text: `J_sel = ${fmt(D.jsel)}`, tone: "fw", cls: "big", show: (t) => span(t, T.jsel[1] - 1, T.jsel[1]) });
  void cpIdx;
  void seedIdx;
  void medIdx;

  hot.push({ object: fw, tone: "fw", title: "The framework being scored", text: "One framework, run on the 5 tasks of its task set. Its score, J_sel, is L0's feedback and elects frameworks." });

  let layout: "wide" | "narrow" | null = null;
  const place = (narrow: boolean) => {
    const B = narrow ? BLOCKS.narrow : BLOCKS.wide;
    blocks.forEach((b, k) => b.g.position.set(B[k][0], B[k][1], 0));
    fw.position.set(0, narrow ? 2.5 : 2.55, 0);
    fwA.position.set(0, fw.position.y + 0.45, 0.2);
    jA.position.set(0, fw.position.y + 0.5, 0.3);
    blocks.forEach((b) => {
      const g = b.link.geometry as THREE.BufferGeometry;
      const p = g.getAttribute("position") as THREE.BufferAttribute;
      const m = b.g.position.clone().add(new THREE.Vector3(0, 1.22, 0));
      p.setXYZ(0, m.x, m.y, m.z);
      p.setXYZ(1, fw.position.x, fw.position.y - 0.4, 0);
      p.needsUpdate = true;
    });
  };

  const update = (t: number, st: Stage, portrait: boolean) => {
    const narrow = st.camera.aspect < 1.05 || portrait;
    if ((narrow ? "narrow" : "wide") !== layout) {
      layout = narrow ? "narrow" : "wide";
      place(narrow);
    }
    fw.scale.setScalar(Math.max(0.001, easeOutBack(clamp01((t - T.fw[0]) / 1.2))));
    fw.rotation.y = Math.sin(t * 0.5) * 0.06;
    blocks.forEach((b, k) => {
      const pk = clamp01((t - 1 - k * 0.3) / 1.2);
      b.panel.scale.setScalar(Math.max(0.001, easeOutBack(pk)));
      b.g.children[1].visible = pk > 0.9;
      for (let s = 0; s < 3; s++) {
        const sk = clamp01((t - T.seeds[0] - k * 0.25 - s * 0.2) / 0.8);
        b.seeds[s].scale.setScalar(Math.max(0.001, easeOutBack(sk)));
        for (let r = 0; r < ROUNDS; r++) {
          const ck = clamp01((t - T.cubes[0] - r * 0.55 - k * 0.08 - s * 0.05) / 0.5);
          const c = b.cubes[s][r];
          c.scale.setScalar(Math.max(0.001, easeOutBack(ck)));
          c.rotation.set(0, (1 - ck) * 1.5, 0);
          const failed = D.tasks[k].runs[s].sel[r] == null;
          c.position.z = failed ? -0.12 * ck : 0;
        }
        // Best-so-far ring: walks through the checkpoints.
        const ring = b.rings[s];
        let j = -1;
        for (let q = 0; q < CPS.length; q++) if (t >= T.cp[0] + 1 + q * 1.4) j = q;
        const pick = j >= 0 ? D.tasks[k].runs[s].pick[j] : -1;
        ring.visible = j >= 0 && pick >= 0 && t < T.mean[1] + 0.5;
        if (ring.visible) {
          const target = b.cubes[s][pick].position;
          ring.position.set(target.x, target.y, 0.16);
          ring.rotation.z = t * 2;
        }
      }
      b.bars.forEach((bar, q) => {
        const k2 = span(t, T.cp[0] + q * 0.3, T.cp[0] + 0.5 + q * 0.3) * (1 - span(t, T.mean[1] + 1, T.mean[1] + 2) * 0.6);
        bar.visible = k2 > 0.01;
        (bar.material as THREE.MeshBasicMaterial).opacity = 0.2 * k2;
      });
      // Cubes dim once the run has its number.
      const dim = 1 - span(t, T.mean[0], T.mean[1]) * 0.6;
      b.cubes.forEach((row) => row.forEach((c) => (((c.material as THREE.MeshStandardMaterial).opacity = dim), ((c.material as THREE.MeshStandardMaterial).transparent = true))));
      const lk = span(t, T.jsel[0] + k * 0.2, T.jsel[0] + 1 + k * 0.2);
      b.link.visible = lk > 0.01;
      (b.link.material as THREE.LineBasicMaterial).opacity = 0.75 * lk;
    });
    (fwGlow.material as THREE.SpriteMaterial).opacity = 0.5 + 0.5 * span(t, T.jsel[1] - 1, T.jsel[1]);
    st.camera.fov = 36;
    st.camera.updateProjectionMatrix();
    fitPath(narrow ? CAM_NARROW : CAM_WIDE, t, st.camera);
  };

  return { duration: DUR, chapters, labels, hotspots: hot, update };
}

const CAM_WIDE: FitKey[] = [
  { t: 0, at: [0, 1.2, 0], dir: [0, 0.1, 1], w: 20.6, h: 4.7 },
  { t: 16, at: [0, 1.0, 0], dir: [0, 0.1, 1], w: 20.6, h: 4.7 },
  { t: 18.5, at: [-8.0, 0.12, 0], dir: [0.02, 0.1, 1], w: 4.6, h: 2.25 },
  { t: 27.5, at: [-8.0, 0.12, 0], dir: [0.02, 0.1, 1], w: 4.6, h: 2.25 },
  { t: 29.5, at: [0, 0.9, 0], dir: [0, 0.1, 1], w: 20.6, h: 4.9 },
  { t: 49, at: [0, 0.9, 0], dir: [0.04, 0.12, 1], w: 20.6, h: 4.9 },
];

const CAM_NARROW: FitKey[] = [
  { t: 0, at: [0, -2.35, 0], dir: [0, 0.08, 1], w: 7.6, h: 11.6 },
  { t: 16, at: [0, -2.35, 0], dir: [0, 0.08, 1], w: 7.6, h: 11.6 },
  { t: 18.5, at: [-1.75, 0.3, 0], dir: [0.12, 0.1, 1], w: 3.8, h: 3.2 },
  { t: 27.5, at: [-1.75, 0.3, 0], dir: [0.12, 0.1, 1], w: 3.8, h: 3.2 },
  { t: 29.5, at: [0, -2.35, 0], dir: [0, 0.08, 1], w: 7.6, h: 11.6 },
  { t: 49, at: [0, -2.35, 0], dir: [0.03, 0.1, 1], w: 7.6, h: 11.6 },
];

