import * as THREE from "three";
import type { BuiltScene, Label } from "./ScenePlayer";
import {
  COLORS,
  arc,
  cameraAt,
  clamp01,
  drawFraction,
  easeOutBack,
  glow,
  polyline,
  setOpacity,
  span,
  type CamKey,
  type Stage,
} from "./engine";

/**
 * Scene 1: L0 builds frameworks, a framework runs L1 on sources and seeds, L1 builds models,
 * a model forecasts. Timeline in seconds; update(t) sets every object from t alone, so the
 * player can scrub.
 */

const FW_X = [-3, -1, 1, 3];
const SRC_X = [-4.4, -2.2, 0, 2.2, 4.4];
const SRC_Y = -1.6;
const SRC_Z = -0.6;
const ROUNDS = 8;
const FAILED = new Set([0, 4]);
const BEST = 7;

function seriesPoints(seed: number, n: number, w: number, h: number, phase = 0): THREE.Vector3[] {
  const pts: THREE.Vector3[] = [];
  for (let i = 0; i < n; i++) {
    const x = (i / (n - 1)) * w - w / 2;
    const s =
      0.42 * Math.sin((i + phase) * 0.36 + seed) +
      0.16 * Math.sin((i + phase) * 0.93 + seed * 2.3) +
      0.035 * Math.sin((i + phase) * 2.6 + seed * 7.1) +
      (i / n) * 0.25 * Math.cos(seed);
    pts.push(new THREE.Vector3(x, s * h, 0.02));
  }
  return pts;
}

function frameworkCard(): THREE.Group {
  const g = new THREE.Group();
  const body = new THREE.Mesh(
    new THREE.BoxGeometry(1.1, 1.35, 0.12),
    new THREE.MeshStandardMaterial({ color: 0x16302f, emissive: COLORS.framework, emissiveIntensity: 0.12, metalness: 0.2, roughness: 0.5, transparent: true, opacity: 0.92 }),
  );
  g.add(body);
  const edges = new THREE.LineSegments(
    new THREE.EdgesGeometry(body.geometry),
    new THREE.LineBasicMaterial({ color: COLORS.framework, transparent: true }),
  );
  g.add(edges);
  // "code" lines on the face
  const widths = [0.7, 0.5, 0.78, 0.36, 0.62, 0.44];
  widths.forEach((w, i) => {
    const line = new THREE.Mesh(
      new THREE.PlaneGeometry(w, 0.045),
      new THREE.MeshBasicMaterial({ color: i % 3 === 0 ? COLORS.l0 : COLORS.framework, transparent: true, opacity: 0.85 }),
    );
    line.position.set(-0.4 + w / 2, 0.45 - i * 0.17, 0.065);
    g.add(line);
  });
  return g;
}

function sourcePanel(seed: number) {
  const g = new THREE.Group();
  const W = 1.8;
  const H = 1.05;
  const plate = new THREE.Mesh(
    new THREE.PlaneGeometry(W, H),
    new THREE.MeshBasicMaterial({ color: 0x151b24, transparent: true, opacity: 0.95, side: THREE.DoubleSide }),
  );
  g.add(plate);
  const border = new THREE.LineSegments(
    new THREE.EdgesGeometry(new THREE.PlaneGeometry(W, H)),
    new THREE.LineBasicMaterial({ color: COLORS.dim, transparent: true }),
  );
  g.add(border);
  const all = seriesPoints(seed, 72, W * 0.9, H * 0.55);
  const past = all.slice(0, 56);
  const fut = all.slice(55);
  const series = polyline(past, COLORS.ink, 0.95);
  const future = polyline(fut, COLORS.dim, 0.9);
  // A forecast that roughly follows the future, slightly off.
  const fc = fut.map((p, i) => new THREE.Vector3(p.x, p.y * 0.85 + 0.04 * Math.sin(i * 1.3), 0.03));
  const forecast = polyline(fc, COLORS.model, 1);
  const nowX = past[past.length - 1].x;
  const now = polyline([new THREE.Vector3(nowX, -H / 2 + 0.06, 0.03), new THREE.Vector3(nowX, H / 2 - 0.06, 0.03)], COLORS.l0, 0.7);
  g.add(series, future, forecast, now);
  const top = new THREE.Object3D();
  top.position.set(0, H / 2 + 0.05, 0);
  const fcEnd = new THREE.Object3D();
  fcEnd.position.copy(fc[Math.floor(fc.length / 2)]).add(new THREE.Vector3(0, 0.25, 0));
  g.add(top, fcEnd);
  return { group: g, series, future, forecast, now, top, fcEnd };
}

export function buildLevelsScene(stage: Stage): BuiltScene {
  const { scene } = stage;
  const labels: Label[] = [];
  const fade = (a: number, b: number, c: number, d: number) => (t: number) => Math.min(span(t, a, b), 1 - span(t, c, d));

  // Floor grid for depth
  const grid = new THREE.GridHelper(40, 40, 0x1f2733, 0x161c25);
  grid.position.y = -3.2;
  scene.add(grid);

  // L0
  const l0 = new THREE.Group();
  l0.position.set(0, 3.1, 0);
  const core = new THREE.Mesh(
    new THREE.IcosahedronGeometry(0.62, 1),
    new THREE.MeshStandardMaterial({ color: COLORS.l0, emissive: COLORS.l0, emissiveIntensity: 0.45, flatShading: true, roughness: 0.35 }),
  );
  const shell = new THREE.Mesh(
    new THREE.IcosahedronGeometry(0.92, 1),
    new THREE.MeshBasicMaterial({ color: COLORS.l0, wireframe: true, transparent: true, opacity: 0.35 }),
  );
  const l0Glow = glow(COLORS.l0, 3.2);
  l0.add(core, shell, l0Glow);
  scene.add(l0);
  labels.push({ anchor: shell, text: "L0 · searches over frameworks", tone: "l0", show: fade(0.6, 1.6, 30, 31) });

  // Frameworks
  const fws = FW_X.map((x, i) => {
    const card = frameworkCard();
    scene.add(card);
    const trail = polyline(arc(new THREE.Vector3(0, 3.1, 0), new THREE.Vector3(x, 1.2, 0), 0.6), COLORS.framework, 0.45);
    scene.add(trail);
    return { card, trail, x, i };
  });
  labels.push({ anchor: fws[0].card, text: "Framework", tone: "fw", show: fade(6.5, 7.5, 13.5, 14.5) });

  // Sources under framework 1
  const srcs = SRC_X.map((x, i) => {
    const p = sourcePanel(i * 1.7 + 0.4);
    p.group.position.set(x, SRC_Y, SRC_Z);
    p.group.rotation.x = -0.12;
    scene.add(p.group);
    const link = polyline(arc(new THREE.Vector3(FW_X[0], 0.5, 0), new THREE.Vector3(x, SRC_Y + 0.55, SRC_Z), 0.4), COLORS.framework, 0.35);
    scene.add(link);
    return { ...p, link, x, i };
  });
  labels.push({ anchor: srcs[0].top, text: "Source 1 of 5 · one series", tone: "src", show: fade(11, 12, 19, 20) });

  // L1 agents: 3 seeds above each source
  const l1s = srcs.flatMap((s) =>
    [0, 1, 2].map((k) => {
      const g = new THREE.Group();
      const m = new THREE.Mesh(
        new THREE.OctahedronGeometry(0.15, 0),
        new THREE.MeshStandardMaterial({ color: COLORS.l1, emissive: COLORS.l1, emissiveIntensity: 0.5, flatShading: true }),
      );
      g.add(m, glow(COLORS.l1, 0.55));
      const home = new THREE.Vector3(s.x - 0.45 + k * 0.45, SRC_Y + 0.85, SRC_Z + 0.15);
      scene.add(g);
      return { g, m, home, s: s.i, k };
    }),
  );
  labels.push({ anchor: l1s[0].g, text: "L1 · seed 1 · searches over models", tone: "l1", show: fade(16, 17, 29, 30) });

  // Models built by L1 (source 1, seed 1)
  const models = Array.from({ length: ROUNDS }, (_, i) => {
    const failed = FAILED.has(i);
    const m = new THREE.Mesh(
      new THREE.BoxGeometry(0.15, 0.15, 0.15),
      new THREE.MeshStandardMaterial({
        color: failed ? COLORS.fail : COLORS.model,
        emissive: failed ? COLORS.fail : COLORS.model,
        emissiveIntensity: 0.35,
        roughness: 0.4,
      }),
    );
    const g = new THREE.Group();
    g.add(m);
    if (i === BEST) g.add(glow(COLORS.model, 0.9));
    g.position.set(SRC_X[0] - 0.7 + i * 0.2, SRC_Y - 0.78, SRC_Z + 0.25);
    scene.add(g);
    return { g, m, failed, i };
  });
  labels.push({ anchor: models[BEST].g, text: "Model · fit + predict code", tone: "model", show: fade(23.5, 24.5, 33, 34) });
  labels.push({ anchor: srcs[0].fcEnd, text: "Forecast", tone: "model", show: fade(27, 28, 35.5, 36) });

  const cam: CamKey[] = [
    { t: 0, pos: [0, 3.6, 6.2], at: [0, 3, 0] },
    { t: 3.5, pos: [0, 3.2, 8.5], at: [0, 2.4, 0] },
    { t: 8.5, pos: [0, 2.2, 10.5], at: [0, 0.9, 0] },
    { t: 13, pos: [0, 1.2, 11], at: [0, -0.4, -0.3] },
    { t: 18.5, pos: [-2.6, 0, 6], at: [-3.4, -1.3, -0.5] },
    { t: 21, pos: [-3.7, -0.75, 4.4], at: [-4.4, -1.75, -0.5] },
    { t: 30, pos: [-4.0, -0.85, 4.1], at: [-4.45, -1.7, -0.6] },
    { t: 34.5, pos: [0, 2.6, 12.5], at: [0, 0.4, 0] },
    { t: 38, pos: [0.6, 2.8, 12.8], at: [0, 0.4, 0] },
  ];

  const update = (t: number, st: Stage, portrait: boolean) => {
    cameraAt(cam, t, st.camera, portrait);

    // L0 breathes and turns
    const l0in = easeOutBack(clamp01(t / 1.2));
    l0.scale.setScalar(Math.max(0.001, l0in));
    core.rotation.set(t * 0.3, t * 0.45, 0);
    shell.rotation.set(-t * 0.15, -t * 0.2, 0);
    l0Glow.material.opacity = 0.55 + 0.25 * Math.sin(t * 2.2);
    const writing = span(t, 3.5, 4) - span(t, 8, 8.5);
    (core.material as THREE.MeshStandardMaterial).emissiveIntensity = 0.45 + 0.6 * Math.max(0, writing) * (0.5 + 0.5 * Math.sin(t * 9));

    // Frameworks fly out of L0, one after another
    fws.forEach(({ card, trail, x, i }) => {
      const k = span(t, 4 + i * 0.7, 5.6 + i * 0.7);
      const p = arc(new THREE.Vector3(0, 3.1, 0), new THREE.Vector3(x, 1.2, 0), 0.6, 60);
      const at = p[Math.round(k * (p.length - 1))];
      card.position.copy(at);
      card.scale.setScalar(Math.max(0.001, 0.25 + 0.75 * easeOutBack(k)));
      card.rotation.y = (1 - k) * Math.PI + Math.sin(t * 0.6 + i) * 0.08;
      const dimOthers = i === 0 ? 1 : 1 - 0.75 * span(t, 9, 10.5) + 0.75 * span(t, 31, 33);
      setOpacity(card, k > 0 ? dimOthers : 0);
      drawFraction(trail, k);
      setOpacity(trail, (k > 0 ? 1 : 0) * dimOthers * (1 - 0.6 * span(t, 9, 11)));
    });

    // Sources fan out under framework 1
    srcs.forEach((s) => {
      const k = span(t, 9.5 + s.i * 0.35, 11 + s.i * 0.35);
      s.group.scale.setScalar(Math.max(0.001, k));
      setOpacity(s.group, k);
      drawFraction(s.link, k);
      setOpacity(s.link, k * (1 - 0.6 * span(t, 18, 20)));
      drawFraction(s.series, span(t, 10.2 + s.i * 0.35, 12.2 + s.i * 0.35));
      const isFocus = s.i === 0;
      const dim = isFocus ? 1 : 1 - 0.65 * span(t, 18.5, 20) + 0.65 * span(t, 31, 33);
      setOpacity(s.group, k * dim);
      drawFraction(s.future, isFocus ? 0 : 0);
      drawFraction(s.forecast, isFocus ? span(t, 27, 29.5) : 0);
      drawFraction(s.now, isFocus ? span(t, 26.5, 27.2) : 0);
    });

    // L1 agents travel from framework 1 to their source
    const from = new THREE.Vector3(FW_X[0], 0.6, 0);
    l1s.forEach(({ g, m, home, s, k }) => {
      const kk = span(t, 14 + s * 0.25 + k * 0.12, 15.6 + s * 0.25 + k * 0.12);
      g.position.lerpVectors(from, home, kk);
      g.position.y += Math.sin(kk * Math.PI) * 0.6 + (kk >= 1 ? Math.sin(t * 2 + s + k) * 0.04 : 0);
      m.rotation.set(t * 0.8 + k, t * 1.1 + s, 0);
      const focus = s === 0 && k === 0;
      const dim = focus ? 1 : 1 - 0.7 * span(t, 18.5, 20) + 0.7 * span(t, 31, 33);
      g.scale.setScalar(Math.max(0.001, kk) * (focus ? 1 + 0.25 * span(t, 19, 20) : 1));
      setOpacity(g, (kk > 0 ? 1 : 0) * dim);
    });

    // Models: one per round; failed ones drop and fade; the best glows
    models.forEach(({ g, m, failed, i }) => {
      const born = 20.5 + i * 0.55;
      const k = span(t, born, born + 0.45);
      g.scale.setScalar(Math.max(0.001, easeOutBack(k)));
      m.rotation.y = t * 0.7 + i;
      let op = k;
      if (failed) {
        const drop = span(t, born + 0.6, born + 1.4);
        g.position.y = SRC_Y - 0.78 - 0.35 * drop;
        op *= 1 - 0.75 * drop;
      }
      if (i === BEST) {
        const sel = span(t, 25.2, 26.2);
        g.scale.setScalar(Math.max(0.001, easeOutBack(k) * (1 + 0.5 * sel)));
      } else if (!failed) {
        op *= 1 - 0.5 * span(t, 25.2, 26.2);
      }
      op *= 1 - span(t, 33, 34.5) * 0;
      setOpacity(g, op);
    });
  };

  return {
    duration: 38,
    labels,
    chapters: [
      { t: 0, title: "L0 searches over frameworks", text: "L0 is an LLM agent. It never builds a forecaster itself. It designs the way another agent will search for one." },
      { t: 4, title: "Each round, L0 writes four frameworks", text: "A framework is code, prompts and a configuration: L1's context, its search method over models, its training method, and how many rounds it gets." },
      { t: 9.5, title: "A framework is run on five sources", text: "Each source is one real series, from its own independent public source." },
      { t: 14, title: "Three seeds per source: fifteen L1 runs", text: "L1 is an LLM agent that follows the framework to search over models. Each run is separate and sees only its own series." },
      { t: 20.5, title: "Each round, L1 writes a model", text: "A model is plain fit and predict code, no LLM inside. Some fail to run and fall away; the harness keeps every valid one." },
      { t: 26.5, title: "A model forecasts", text: "From the last observed point, the model predicts the next values. The harness, never an agent, decides what that is worth." },
      { t: 31, title: "Three levels", text: "L0 searches over frameworks. Each framework makes L1 search over models. Models make forecasts. The study asks whether L0's search, with feedback, beats the same budget spent on independent tries." },
    ],
    update,
  };
}
