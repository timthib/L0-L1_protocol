import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { COLORS, fitCamera, glow, lerp, solid, type Stage } from "./engine";
import type { BuiltScene, Hotspot, Label } from "./ScenePlayer";

/**
 * The protocol as a graph, after the study lead's drawing: context -> L0 -> 4 L1 frameworks ->
 * L1 loop on T_train -> eval + checks -> report, back to context while loop < 5; at loop 5 the top
 * 4 go to one L1 loop each on T_eval, the best is L1*, and L1* is tested on T_test. Under the L1
 * loop: tasks -> seeds -> models -> checks -> report, Kₘₐₓ times. Under eval: checkpoints, best so far,
 * score, J_sel. Hover (tap) a node for its explanation. The arm toggle shows what the other two arms
 * change, with guided search as the reference.
 */

export type Arm = "l0" | "no_feedback" | "independent";
type State = "same" | "changed" | "removed";
type Tone = "l0" | "fw" | "l1" | "model" | "harness" | "test" | "sealed" | "plain";

type NodeDef = {
  id: string;
  label: string;
  short?: string;
  tone: Tone;
  wide: [number, number];
  narrow: [number, number];
  size?: [number, number];
  title: string;
  text: string;
  arms?: Partial<Record<Arm, { state: State; label?: string; short?: string; title?: string; text?: string }>>;
};

const NODES: NodeDef[] = [
  {
    id: "ctx", label: "Starting\ncontext", tone: "plain", wide: [-11.3, 2], narrow: [-1.7, 14], size: [2.2, 1.1],
    title: "Starting context",
    text: "The objective, the task type, how a framework is scored, the budget, the libraries and the framework format. No forecasting hints. The same text in every arm.",
  },
  {
    id: "l0", label: "L0", tone: "l0", wide: [-8.7, 2], narrow: [-1.7, 12.5], size: [1.5, 1.1],
    title: "L0: a search over frameworks",
    text: "An LLM agent. Each outer iteration it writes 4 L1 frameworks. In this arm it reads the report on its earlier frameworks, scores included.",
    arms: {
      no_feedback: { state: "changed", label: "L0", title: "L0, without scores", text: "The same agent and prompt. It sees its earlier frameworks but none of their scores." },
      independent: { state: "changed", label: "LLM", title: "The same LLM, fresh each time", text: "Each framework is drawn from the starting context alone: no history, no scores, no loop." },
    },
  },
  {
    id: "fw", label: "4 L1\nframeworks", short: "4 L1\nframeworks", tone: "fw", wide: [-6.1, 2], narrow: [-1.7, 11], size: [2.2, 1.1],
    title: "4 L1 frameworks per outer iteration",
    text: "Each is code, prompts and a configuration: L1's context, its search method over models, its training method, and Kₘₐₓ, the number of iterations L1 gets (6 to 20).",
    arms: { independent: { state: "changed", label: "4 frameworks,\ndrawn apart", short: "4 drawn\napart", text: "Four independent draws per batch. Batches continue until this arm has spent what its paired guided run spent, on any one resource." } },
  },
  {
    id: "loop", label: "L1 loop\non T_train", tone: "l1", wide: [-3.0, 2], narrow: [-1.7, 9.5], size: [2.3, 1.1],
    title: "L1 loop on the training tasks",
    text: "Each framework runs on the 5 training tasks with 3 seeds: 15 separate L1 runs. Each run is an LLM agent that writes a model per iteration, for Kₘₐₓ iterations, inside fixed token, CPU and time caps.",
  },
  {
    id: "eval", label: "Eval +\nchecks", tone: "harness", wide: [0.6, 2], narrow: [-1.7, 8], size: [2.1, 1.1],
    title: "Eval and checks, by the harness",
    text: "The harness, never an agent, checks every model (valid output, rebuild within 5% on D1_sel, no leakage) and scores each framework: one number, J_sel. The steps are below.",
  },
  {
    id: "report", label: "Report", tone: "l0", wide: [3.6, 2], narrow: [-1.7, 6.5], size: [2.1, 1.0],
    title: "Report to L0",
    text: "Its frameworks, their J_sel, and per framework the share of valid models, the commonest errors and the stop reasons. Training tasks only.",
    arms: {
      no_feedback: { state: "changed", label: "Report,\nno scores", short: "Report,\nno scores", title: "Report without scores", text: "Only L0's earlier frameworks. Every score, valid-model share and error summary is removed." },
      independent: { state: "removed", title: "No report", text: "Nothing goes back. Each draw starts from scratch." },
    },
  },
  {
    id: "select", label: "Select\ntop 4", tone: "harness", wide: [6.6, 2], narrow: [-1.7, 5], size: [2.1, 1.1],
    title: "Hand-over: the top 4",
    text: "After 5 outer iterations (20 frameworks), the 4 with the best J_sel on the training tasks, over all outer iterations. The same rule in every arm.",
    arms: { independent: { state: "same", text: "The 4 best by J_sel on the training tasks, among every batch it drew. The same rule as the other arms." } },
  },
  {
    id: "teval", label: "1 L1 loop each\non T_eval", short: "L1 loop\non T_eval", tone: "l1", wide: [6.6, -0.4], narrow: [-1.7, 3.5], size: [2.8, 1.1],
    title: "Election on T_eval",
    text: "The 4 run in full, frozen, on the 5 election tasks with 3 seeds, and are scored the same way. No agent sees these scores.",
  },
  {
    id: "star", label: "L1*", tone: "fw", wide: [9.4, -0.4], narrow: [-1.7, 2], size: [1.5, 1.0],
    title: "L1*: the elected framework",
    text: "The one of the 4 with the best J_sel on the election tasks. This is what the protocol would hand to a researcher.",
  },
  {
    id: "test", label: "Test on T_test\nsealed year D0", short: "Test on T_test\nsealed D0", tone: "test", wide: [12.2, -0.4], narrow: [-1.7, 0.4], size: [2.9, 1.1],
    title: "The sealed test",
    text: "L1* runs fresh on 5 test tasks the search never saw, and its models are scored once on the sealed year (1 Jul 2025 to 30 Jun 2026). That score is J₀: how good the whole process really is.",
  },
  // Inside the L1 loop.
  {
    id: "tasks", label: "5 tasks", tone: "plain", wide: [-4.6, -0.1], narrow: [2.3, 11.2], size: [2.1, 0.85],
    title: "5 training tasks", text: "One real series each, from independent public sources. The same 5 for every framework of the run.",
  },
  {
    id: "seeds", label: "× 3 seeds", tone: "l1", wide: [-4.6, -1.4], narrow: [2.3, 10.1], size: [2.1, 0.85],
    title: "3 seeds per task", text: "Three separate L1 runs per task. They share nothing, so the spread between them measures the luck of one run.",
  },
  {
    id: "model", label: "Model m_t\ntrained on D1_train", short: "Model m_t\non D1_train", tone: "model", wide: [-4.6, -2.8], narrow: [2.3, 8.9], size: [2.6, 1.05],
    title: "A model per iteration", text: "Plain fit and predict code that L1 writes in iteration t, trained on the D1_train window (the first 50% of the series' history).",
  },
  {
    id: "check", label: "Eval + checks\non D1_eval", short: "Checks\non D1_eval", tone: "harness", wide: [-1.6, -2.8], narrow: [2.3, 7.6], size: [2.3, 1.05],
    title: "Checked by the harness", text: "The model is fitted and predicts on D1_eval (the next 20%), within 60 s on 2 cores. Errors and scores go into L1's report.",
  },
  {
    id: "l1report", label: "Report\nto L1", tone: "l1", wide: [-1.6, -1.4], narrow: [2.3, 6.4], size: [2.1, 0.95],
    title: "Report to L1", text: "How the model did. L1 reads it and writes the next model: each iteration is built on the previous one. This repeats Kₘₐₓ times.",
  },
  // Inside eval.
  {
    id: "ckpt", label: "5 checkpoints:\nbest so far on D1_sel", short: "5 checkpoints\nbest on D1_sel", tone: "harness", wide: [2.6, -0.1], narrow: [2.3, 4.8], size: [4.0, 1.05],
    title: "Best so far at 5 checkpoints",
    text: "At iterations 1, Kₘₐₓ and 3 evenly between, the harness takes every model the seed has built so far and picks the best on D1_sel (the next 15%).",
  },
  {
    id: "score", label: "Score it\non D1_score", tone: "harness", wide: [2.6, -1.45], narrow: [2.3, 3.6], size: [4.0, 0.95],
    title: "Scored on a window nobody chose on",
    text: "The picked model is scored on D1_score (the last 15%), a window no agent and no choice ever used. A failure scores −log 2.",
  },
  {
    id: "jsel", label: "J_sel = mean over tasks\nmedian over seeds\nmean over checkpoints", short: "J_sel\ntasks·seeds·checkpoints", tone: "fw", wide: [2.6, -2.95], narrow: [2.3, 2.2], size: [4.0, 1.4],
    title: "One number per framework",
    text: "Average the 5 checkpoints of a seed, take the median of the 3 seeds of a task, then the mean over the 5 tasks. The section below builds it step by step.",
  },
  {
    id: "mscore", label: "Model score\ns = −log(MASE / MASE naive)", short: "s = −log(MASE /\nMASE naive)", tone: "model", wide: [7.4, -2.95], narrow: [2.3, 0.5], size: [4.0, 1.05],
    title: "Model score",
    text: "MASE is the mean absolute error, scaled. 0 means as good as seasonal naive, positive means better. A model that fails scores −log 2, as if its error were twice the naive one.",
  },
];

type EdgeDef = { a: string; b: string; label?: string; lo?: { wide: [number, number]; narrow: [number, number] }; armLabel?: Partial<Record<Arm, string>>; bend?: number; kind?: "main" | "inner" | "loop"; arms?: Partial<Record<Arm, State>>; via?: (n: Record<string, THREE.Vector3>, narrow: boolean) => THREE.Vector3[] };

const EDGES: EdgeDef[] = [
  { a: "ctx", b: "l0" },
  { a: "l0", b: "fw" },
  { a: "fw", b: "loop" },
  { a: "loop", b: "eval" },
  { a: "eval", b: "report", arms: { independent: "removed" } },
  {
    a: "report", b: "ctx", kind: "loop", label: "if t < 5", arms: { independent: "changed" }, armLabel: { independent: "next batch, until equal spend" }, lo: { wide: [0, 0.3], narrow: [0.3, 0] },
    via: (n, narrow) =>
      narrow
        ? [n.report.clone().add(new THREE.Vector3(-1.1, 0, 0)), new THREE.Vector3(-3.55, n.report.y, 0), new THREE.Vector3(-3.55, n.ctx.y, 0), n.ctx.clone().add(new THREE.Vector3(-1.15, 0, 0))]
        : [n.report.clone().add(new THREE.Vector3(0, 0.55, 0)), new THREE.Vector3(n.report.x, 4.3, 0), new THREE.Vector3(n.ctx.x, 4.3, 0), n.ctx.clone().add(new THREE.Vector3(0, 0.6, 0))],
  },
  { a: "report", b: "select", label: "if t = 5", arms: { independent: "changed" }, armLabel: { independent: "at equal spend" }, lo: { wide: [0, 0.42], narrow: [0.95, 0] } },
  { a: "select", b: "teval" },
  { a: "teval", b: "star" },
  { a: "star", b: "test" },
  { a: "loop", b: "tasks", kind: "inner" },
  { a: "tasks", b: "seeds", kind: "inner" },
  { a: "seeds", b: "model", kind: "inner" },
  { a: "model", b: "check", kind: "inner" },
  { a: "check", b: "l1report", kind: "inner" },
  {
    a: "l1report", b: "model", kind: "loop", label: "× Kₘₐₓ", lo: { wide: [-0.45, 0], narrow: [-0.05, 0] },
    via: (n, narrow) =>
      narrow
        ? [n.l1report.clone().add(new THREE.Vector3(1.1, 0, 0)), new THREE.Vector3(3.95, n.l1report.y, 0), new THREE.Vector3(3.95, n.model.y, 0), n.model.clone().add(new THREE.Vector3(1.25, 0, 0))]
        : [n.l1report.clone().add(new THREE.Vector3(-1.1, 0, 0)), new THREE.Vector3(-3.1, n.l1report.y, 0), new THREE.Vector3(-3.1, n.model.y, 0), n.model.clone().add(new THREE.Vector3(1.25, 0, 0))],
  },
  { a: "eval", b: "ckpt", kind: "inner" },
  { a: "ckpt", b: "score", kind: "inner" },
  { a: "score", b: "jsel", kind: "inner" },
  { a: "mscore", b: "jsel", kind: "inner" },
];

const TONE_COLOR: Record<Tone, number> = {
  l0: COLORS.l0, fw: COLORS.framework, l1: COLORS.l1, model: COLORS.model, harness: COLORS.harness, test: 0x6fdc8c, sealed: COLORS.sealed, plain: 0x9aa6b5,
};

/** Path between two node centres, leaving and entering at the node edges. */
function route(a: THREE.Vector3, b: THREE.Vector3, sa: [number, number], sb: [number, number]): THREE.Vector3[] {
  const d = b.clone().sub(a);
  const ex = (s: [number, number], dir: THREE.Vector3) => {
    const kx = Math.abs(dir.x) > 1e-6 ? s[0] / 2 / Math.abs(dir.x) : Infinity;
    const ky = Math.abs(dir.y) > 1e-6 ? s[1] / 2 / Math.abs(dir.y) : Infinity;
    return Math.min(kx, ky) + 0.06;
  };
  const len = d.length();
  const u = d.clone().normalize();
  const ka = ex(sa, u);
  const kb = ex(sb, u);
  if (ka + kb >= len) return [a, b];
  return [a.clone().add(u.clone().multiplyScalar(ka)), b.clone().sub(u.clone().multiplyScalar(kb))];
}

export function buildProtocolScene(stage: Stage): BuiltScene {
  const { scene } = stage;
  scene.fog = null;
  const root = new THREE.Group();
  scene.add(root);

  const nodeObj: Record<string, THREE.Group> = {};
  const nodeMats: Record<string, THREE.MeshStandardMaterial> = {};
  const labels: Label[] = [];
  const hotspots: Hotspot[] = [];

  NODES.forEach((n) => {
    const g = new THREE.Group();
    const [w, h] = n.size ?? [2.3, 1.15];
    const mat = solid(TONE_COLOR[n.tone], { emissive: 0.25, opacity: 0.22 });
    const slab = new THREE.Mesh(new RoundedBoxGeometry(w, h, 0.18, 3, 0.12), mat);
    const edge = new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.BoxGeometry(w - 0.06, h - 0.06, 0.2)),
      new THREE.LineBasicMaterial({ color: TONE_COLOR[n.tone], transparent: true, opacity: 0.0 }),
    );
    g.add(slab, edge);
    if (n.id === "l0") {
      g.add(glow(COLORS.l0, 2.6));
    }
    if (n.id === "fw") {
      // Four stacked cards, as in the drawing: L1₁ … L1₄.
      slab.visible = false;
      for (let i = 0; i < 4; i++) {
        const c = new THREE.Mesh(new RoundedBoxGeometry(w, h, 0.1, 3, 0.08), solid(COLORS.framework, { emissive: 0.3, opacity: 0.3 }));
        c.position.set(0.42 - i * 0.14, 0.42 - i * 0.14, -0.6 + i * 0.15);
        g.add(c);
      }
    }
    if (n.id === "test") {
      g.add(glow(0x6fdc8c, 3.2));
    }
    g.userData.size = [w, h];
    root.add(g);
    nodeObj[n.id] = g;
    nodeMats[n.id] = mat;
    const anchor = new THREE.Object3D();
    anchor.position.z = 0.09;
    g.add(anchor);
    hotspots.push({ object: g, title: n.title, text: n.text, tone: n.tone });
    labels.push({ anchor, text: n.label, tone: n.tone, show: () => 1, center: true, hotspot: hotspots.length - 1, cls: "node", fit: [w, h] });
  });

  // Edge labels.
  const edgeLabelIdx: Record<number, number> = {};
  const edgeAnchors: THREE.Object3D[] = [];
  EDGES.forEach((e, i) => {
    if (!e.label) return;
    const o = new THREE.Object3D();
    root.add(o);
    edgeAnchors[i] = o;
    edgeLabelIdx[i] = labels.length;
    labels.push({ anchor: o, text: e.label, tone: "plain", show: () => 1, center: true, cls: "edge" });
  });

  // Inner frames: the dashed areas that group the inside of the L1 loop and of eval.
  const frameMat = new THREE.LineDashedMaterial({ color: 0x4a5566, dashSize: 0.18, gapSize: 0.12, transparent: true, opacity: 0.7 });
  const frames = [new THREE.Line(new THREE.BufferGeometry(), frameMat), new THREE.Line(new THREE.BufferGeometry(), frameMat)];
  frames.forEach((f) => root.add(f));

  const edgeGroup = new THREE.Group();
  root.add(edgeGroup);
  type Built = { line: THREE.Mesh; head: THREE.Mesh; curve: THREE.CurvePath<THREE.Vector3>; mat: THREE.MeshBasicMaterial; dot: THREE.Sprite };
  let built: Built[] = [];
  let layout: "wide" | "narrow" | null = null;

  const layoutNodes = (narrow: boolean) => {
    const pos: Record<string, THREE.Vector3> = {};
    NODES.forEach((n) => {
      const [x, y] = narrow ? n.narrow : n.wide;
      nodeObj[n.id].position.set(x, y, 0);
      pos[n.id] = new THREE.Vector3(x, y, 0);
    });
    // Rebuild edges.
    built.forEach((b) => {
      b.line.geometry.dispose();
      edgeGroup.remove(b.line, b.head, b.dot);
    });
    built = EDGES.map((e, i) => {
      const sa = nodeObj[e.a].userData.size as [number, number];
      const sb = nodeObj[e.b].userData.size as [number, number];
      const pts = e.via ? e.via(pos, narrow) : route(pos[e.a], pos[e.b], sa, sb);
      const curve = new THREE.CurvePath<THREE.Vector3>();
      for (let k = 0; k < pts.length - 1; k++) curve.add(new THREE.LineCurve3(pts[k], pts[k + 1]));
      const color = e.kind === "inner" ? 0x6b7686 : e.kind === "loop" ? COLORS.l0 : 0xc9cfd8;
      const mat = new THREE.MeshBasicMaterial({ color, transparent: true, opacity: e.kind === "inner" ? 0.7 : 0.9 });
      const r = e.kind === "inner" ? 0.022 : 0.032;
      const line = new THREE.Mesh(new THREE.TubeGeometry(curve as unknown as THREE.Curve<THREE.Vector3>, 24 * (pts.length - 1), r, 8, false), mat);
      const end = pts[pts.length - 1];
      const dir = end.clone().sub(pts[pts.length - 2]).normalize();
      const head = new THREE.Mesh(new THREE.ConeGeometry(r * 3.6, r * 9, 16), mat);
      head.position.copy(end).sub(dir.clone().multiplyScalar(r * 4));
      head.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir);
      const dot = glow(e.kind === "loop" ? COLORS.l0 : 0xffffff, e.kind === "inner" ? 0.28 : 0.42);
      edgeGroup.add(line, head, dot);
      if (edgeAnchors[i]) {
        const mid = curve.getPoint(0.5);
        const o = e.lo ? (narrow ? e.lo.narrow : e.lo.wide) : narrow ? [0.75, 0] : [0, 0.32];
        edgeAnchors[i].position.copy(mid).add(new THREE.Vector3(o[0], o[1], 0.3));
      }
      return { line, head, curve, mat, dot };
    });
    // Frames around the two inner groups.
    const box = (ids: string[], pad: number) => {
      let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
      ids.forEach((id) => {
        const p = pos[id];
        const [w, h] = nodeObj[id].userData.size as [number, number];
        x0 = Math.min(x0, p.x - w / 2); x1 = Math.max(x1, p.x + w / 2);
        y0 = Math.min(y0, p.y - h / 2); y1 = Math.max(y1, p.y + h / 2);
      });
      x0 -= pad; x1 += pad; y0 -= pad; y1 += pad;
      return [new THREE.Vector3(x0, y0, -0.2), new THREE.Vector3(x1, y0, -0.2), new THREE.Vector3(x1, y1, -0.2), new THREE.Vector3(x0, y1, -0.2), new THREE.Vector3(x0, y0, -0.2)];
    };
    frames[0].geometry.dispose();
    frames[0].geometry = new THREE.BufferGeometry().setFromPoints(box(["tasks", "seeds", "model", "check", "l1report"], narrow ? 0.25 : 0.45));
    frames[0].computeLineDistances();
    frames[1].geometry.dispose();
    frames[1].geometry = new THREE.BufferGeometry().setFromPoints(box(["ckpt", "score", "jsel"], narrow ? 0.25 : 0.4));
    frames[1].computeLineDistances();
  };

  // Variants.
  let arm: Arm = "l0";
  const cur: Record<string, number> = {};
  const target = (id: string): number => {
    const st = NODES.find((n) => n.id === id)?.arms?.[arm]?.state ?? "same";
    return st === "removed" ? 0.12 : 1;
  };
  const edgeTarget = (e: EdgeDef) => (e.arms?.[arm] === "removed" ? 0.06 : 1);
  let anim = 0;

  const setVariant = (v: string) => {
    arm = v as Arm;
    anim = performance.now();
    NODES.forEach((n, i) => {
      const o = n.arms?.[arm];
      hotspots[i].title = o?.title ?? n.title;
      hotspots[i].text = o?.text ?? n.text;
    });
  };

  let narrowNow = false;
  const update = (_t: number, st: Stage, portrait: boolean) => {
    const narrow = st.camera.aspect < 1.05 || portrait;
    narrowNow = narrow;
    if ((narrow ? "narrow" : "wide") !== layout) {
      layout = narrow ? "narrow" : "wide";
      layoutNodes(narrow);
    }
    const now = performance.now();
    const k = Math.min(1, (now - anim) / 450);
    NODES.forEach((n) => {
      const goal = target(n.id);
      const c = (cur[n.id] = lerp(cur[n.id] ?? goal, goal, k));
      nodeObj[n.id].traverse((o) => {
        const m = (o as THREE.Mesh).material as THREE.Material | undefined;
        if (!m) return;
        const base = (m.userData.base as number | undefined) ?? (m.userData.base = m.opacity);
        m.opacity = base * c;
      });
      const state = n.arms?.[arm]?.state ?? "same";
      nodeMats[n.id].emissiveIntensity = state === "changed" ? 0.9 : 0.25;
      nodeObj[n.id].scale.setScalar(state === "changed" ? 1 + 0.04 * Math.sin(now / 300) : 1);
    });
    EDGES.forEach((e, i) => {
      const b = built[i];
      if (!b) return;
      const goal = edgeTarget(e);
      const key = `e${i}`;
      const c = (cur[key] = lerp(cur[key] ?? goal, goal, k));
      b.mat.opacity = (e.kind === "inner" ? 0.7 : 0.9) * c;
      b.mat.color.set(e.arms?.[arm] === "changed" ? 0xffc46b : e.kind === "inner" ? 0x6b7686 : e.kind === "loop" ? COLORS.l0 : 0xc9cfd8);
      // A light runs along each edge, so the direction of flow reads at a glance.
      const speed = e.kind === "inner" ? 0.00028 : 0.00022;
      const u = ((now * speed + i * 0.137) % 1 + 1) % 1;
      b.dot.position.copy(b.curve.getPoint(u));
      b.dot.position.z += 0.05;
      (b.dot.material as THREE.SpriteMaterial).opacity = c * Math.sin(u * Math.PI) * 0.9;
    });
    // Camera: frame the whole graph, looking slightly from below-left for depth.
    st.camera.fov = 30;
    st.camera.updateProjectionMatrix();
    if (narrow) fitCamera(st.camera, new THREE.Vector3(0.2, 7.2, 0), 8.6, 15.2, new THREE.Vector3(0.03, -0.05, 1), 1.0);
    else fitCamera(st.camera, new THREE.Vector3(0.75, 0.45, 0), 27.8, 8.8, new THREE.Vector3(0.04, -0.06, 1), 1.0);
  };

  return {
    duration: 0,
    chapters: [],
    labels,
    hotspots,
    update,
    setVariant,
    busy: () => true,
    labelText: (i) => {
      const n = NODES[i];
      if (!n) {
        const ei = Object.keys(edgeLabelIdx).find((k) => edgeLabelIdx[Number(k)] === i);
        const e = ei != null ? EDGES[Number(ei)] : undefined;
        return e ? (e.armLabel?.[arm] ?? e.label ?? null) : null;
      }
      const o = n.arms?.[arm];
      const base = narrowNow ? (o?.short ?? n.short ?? o?.label ?? n.label) : (o?.label ?? n.label);
      return base;
    },
    labelClass: (i) => {
      if (i >= NODES.length) {
        const ei = Object.keys(edgeLabelIdx).find((k) => edgeLabelIdx[Number(k)] === i);
        const e = ei != null ? EDGES[Number(ei)] : undefined;
        if (e && e.arms?.[arm] === "removed") return "removed";
        return "";
      }
      const st = NODES[i].arms?.[arm]?.state ?? "same";
      return st === "same" ? "" : st;
    },
  };
}
