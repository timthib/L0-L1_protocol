import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { COLORS, fitCamera, glow, lerp, solid, type Stage } from "./engine";
import type { BuiltScene, Hotspot, Label } from "./ScenePlayer";

/**
 * The protocol as a graph, in the spirit of the study lead's drawing, checked against the plan and the code:
 * context -> L0 -> 4 frameworks -> L1 loop on T_train -> harness scores J_sel -> report back to L0
 * while t < 5 (GS, NF without scores; IS has no report, only new independent batches until the
 * paired spend); then hand-over of the top 4, election on T_eval, phi*, sealed test. Under the L1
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
    text: "An LLM agent. In each of the I = 5 outer iterations it writes n = 4 frameworks. From the second outer iteration on, it also reads the frameworks it wrote before and the report on them.",
    arms: {
      no_feedback: { state: "changed", label: "L0", title: "L0, without scores", text: "The same agent, prompt and 5 outer iterations. It reads the frameworks it wrote before, but no score and no failure count." },
      independent: { state: "changed", label: "LLM", title: "The same LLM, fresh each time", text: "No outer loop. Every batch of 4 is written from the starting context alone: no history, no report. The LLM never learns how any draw did." },
    },
  },
  {
    id: "fw", label: "4 frameworks φ", short: "4 frameworks φ", tone: "fw", wide: [-6.1, 2], narrow: [-1.7, 11], size: [2.2, 1.1],
    title: "A framework φ",
    text: "The instructions L1 works from: a prompts file (L1 reads its first 1,500 characters) and Kₘₐₓ, the number of iterations L1 gets (6 to 20). Its code only starts the L1 loop. It may not name a forecasting method.",
    arms: { independent: { state: "changed", label: "4 frameworks,\nindependent", short: "4 frameworks,\nindependent", text: "Four independent draws per batch, in the same format." } },
  },
  {
    id: "loop", label: "L1 loop\non T_train", tone: "l1", wide: [-3.0, 2], narrow: [-1.7, 9.5], size: [2.3, 1.1],
    title: "L1 loop on the training tasks",
    text: "Each framework runs on the 5 training tasks with 3 seeds: 15 separate L1 runs. Each is an LLM agent that writes one model per iteration, for up to Kₘₐₓ iterations, inside fixed token, CPU and time caps. The steps are below.",
  },
  {
    id: "eval", label: "Harness\nscores J_sel", tone: "harness", wide: [0.6, 2], narrow: [-1.7, 8], size: [2.1, 1.1],
    title: "Scoring, by the harness",
    text: "The harness, never an agent, picks and checks models at 5 checkpoints and scores each framework with one number, J_sel(φ; T_train). The steps are below.",
  },
  {
    id: "report", label: "Report\nto L0", short: "Report\nto L0", tone: "l0", wide: [-1.2, 4.0], narrow: [-1.7, 6.5], size: [2.1, 1.0],
    title: "Report to L0",
    text: "For each framework: J_sel, two gaps between windows, the Kₘₐₓ it ran with, the share of L1 runs that ended with a valid model, the commonest errors and the stop reasons. Training tasks only. Only L0 reads it.",
    arms: {
      no_feedback: { state: "changed", label: "Report,\nno scores", short: "Report,\nno scores", title: "Report without scores", text: "The frameworks and the Kₘₐₓ each ran with. Every score, gap, valid-model share and error count is removed." },
      independent: { state: "removed", title: "No report", text: "Nothing goes back to the LLM." },
    },
  },
  {
    id: "select", label: "Hand over\ntop 4", tone: "harness", wide: [4.45, 2], narrow: [-1.7, 5], size: [2.1, 1.1],
    title: "Hand-over: the top 4, E_r",
    text: "After the 5th outer iteration, the 4 frameworks of the run with the best J_sel on the training tasks, out of all 20. The same rule in every arm.",
    arms: { independent: { state: "same", text: "Once the spend is reached, the 4 with the best J_sel on the training tasks, out of every draw (4 to 32 per run). The same rule as the other arms." } },
  },
  {
    id: "teval", label: "Election\non T_eval", short: "Election\non T_eval", tone: "l1", wide: [7.35, 2], narrow: [-1.7, 3.5], size: [2.4, 1.1],
    title: "Election on T_eval",
    text: "The 4, frozen, run in full on the 5 election tasks with 3 seeds and are scored the same way. The best by J_sel(φ; T_eval) is elected. No agent sees these scores. For the curve over outer iterations, the top 4 after outer iterations 1 to 4 are elected the same way, at the end of the run.",
    arms: { independent: { state: "same", text: "The 4, frozen, run in full on the 5 election tasks with 3 seeds and are scored the same way. The best by J_sel(φ; T_eval) is elected. No outer iterations, so no curve." } },
  },
  {
    id: "star", label: "φ*", tone: "fw", wide: [9.85, 2], narrow: [-1.7, 2], size: [1.5, 1.0],
    title: "φ*: the elected framework",
    text: "The one of the 4 with the best J_sel on the election tasks: what the run hands to a researcher.",
  },
  {
    id: "test", label: "Test on T_test\nsealed year D0", short: "Test on T_test\nsealed D0", tone: "test", wide: [12.5, 2], narrow: [-1.7, 0.4], size: [2.9, 1.1],
    title: "The sealed test",
    text: "φ* runs again, fresh, on the 5 test tasks the search never saw, with the run's 3 seeds. The same checkpoints pick models on D1_sel; the picked models are scored on the sealed year D0 (1 Jul 2025 to 30 Jun 2026). Aggregated like J_sel, that gives J₀.",
  },
  // Inside the L1 loop.
  {
    id: "tasks", label: "5 tasks", tone: "plain", wide: [-4.6, -0.1], narrow: [2.3, 11.2], size: [2.1, 0.85],
    title: "5 training tasks", text: "One series each, from independent public sources. The same 5 for every framework of the run.",
  },
  {
    id: "seeds", label: "× 3 seeds", tone: "l1", wide: [-4.6, -1.4], narrow: [2.3, 10.1], size: [2.1, 0.85],
    title: "3 seeds per task", text: "Three separate L1 runs per task. They share nothing, so the spread between them measures the luck of one run. The three arms use the same seeds.",
  },
  {
    id: "model", label: "L1 writes μ_j\nfit + predict", short: "L1 writes μ_j", tone: "model", wide: [-4.6, -2.8], narrow: [2.3, 8.9], size: [2.6, 1.05],
    title: "Iteration j: L1 writes a model μ_j",
    text: "L1 writes fit and predict code from the framework's prompts file. It never sees the raw series and never sees a score. Two tries per iteration.",
  },
  {
    id: "check", label: "Check on\nD1_eval", short: "Check on\nD1_eval", tone: "harness", wide: [-1.6, -2.8], narrow: [2.3, 7.6], size: [2.3, 1.05],
    title: "Check on D1_eval",
    text: "The harness fits the model on D1_train (the first 50% of the past) and predicts every origin of D1_eval (the next 20%), within 60 s on 2 cores. Valid output passes.",
  },
  {
    id: "l1report", label: "Pass / fail\nto L1", tone: "l1", wide: [-1.6, -1.4], narrow: [2.3, 6.4], size: [2.1, 0.95],
    title: "Pass or fail, back to L1",
    text: "L1 learns only whether the check passed and, if not, the type of error. Never a score. Its next iteration continues the same conversation, so it builds on what it wrote.",
  },
  // Inside the harness scoring.
  {
    id: "ckpt", label: "5 checkpoints: best\nso far on D1_sel", short: "5 checkpoints\nbest on D1_sel", tone: "harness", wide: [2.6, -0.1], narrow: [2.3, 4.8], size: [4.0, 1.05],
    title: "Best so far at 5 checkpoints",
    text: "With K iterations completed, the checkpoints are iteration 1, iteration K and 3 evenly between (every iteration if K < 5). At each, the harness takes every model built so far and picks the best on D1_sel (the next 15%).",
  },
  {
    id: "score", label: "Checks, then score\non D1_score", short: "Checks, score\non D1_score", tone: "harness", wide: [2.6, -1.45], narrow: [2.3, 3.6], size: [4.0, 0.95],
    title: "Checked, then scored on a window nobody chose on",
    text: "The picked model must give valid output, rebuild within 5% of its D1_sel error, and read no data beyond its history. Then it is scored on D1_score (the last 15%), a window no agent and no choice used. A failure scores −log 2.",
  },
  {
    id: "jsel", label: "J_sel = mean over tasks\nmedian over seeds\nmean over checkpoints", short: "J_sel\ntasks·seeds·checkpoints", tone: "fw", wide: [2.6, -2.95], narrow: [2.3, 2.2], size: [4.0, 1.4],
    title: "One number per framework",
    text: "Average the 5 checkpoints of a seed, take the median of the 3 seeds of a task, then the mean over the 5 tasks. The section below builds it step by step.",
  },
  {
    id: "mscore", label: "Model score\ns = −log(MASE / MASE naive)", short: "s = −log(MASE /\nMASE naive)", tone: "model", wide: [7.6, -1.45], narrow: [2.3, 0.5], size: [3.9, 1.05],
    title: "Model score",
    text: "MASE is the mean absolute error, scaled. 0 means as good as seasonal naive, positive means better. A model that fails scores −log 2, as if its error were twice the naive one.",
  },
];

type EdgeDef = { a: string; b: string; label?: string; short?: string; lo?: { wide: [number, number]; narrow: [number, number] }; armLabel?: Partial<Record<Arm, string>>; bend?: number; kind?: "main" | "inner" | "loop"; arms?: Partial<Record<Arm, EdgeState>>; via?: (n: Record<string, THREE.Vector3>, narrow: boolean) => THREE.Vector3[] };
type EdgeState = State | "hidden";

const EDGES: EdgeDef[] = [
  { a: "ctx", b: "l0" },
  { a: "l0", b: "fw" },
  { a: "fw", b: "loop" },
  { a: "loop", b: "eval" },
  {
    a: "eval", b: "report", arms: { independent: "removed" },
    via: (n, narrow) =>
      narrow
        ? [n.eval.clone().add(new THREE.Vector3(0, -0.6, 0)), n.report.clone().add(new THREE.Vector3(0, 0.55, 0))]
        : [n.eval.clone().add(new THREE.Vector3(0, 0.6, 0)), new THREE.Vector3(n.eval.x, n.report.y, 0), n.report.clone().add(new THREE.Vector3(1.1, 0, 0))],
  },
  {
    a: "report", b: "l0", kind: "loop", label: "next outer iteration, while t < 5", short: "t < 5", arms: { independent: "removed" }, lo: { wide: [0, 0.3], narrow: [0.15, 0] },
    via: (n, narrow) =>
      narrow
        ? [n.report.clone().add(new THREE.Vector3(-1.1, 0, 0)), new THREE.Vector3(-3.55, n.report.y, 0), new THREE.Vector3(-3.55, n.l0.y, 0), n.l0.clone().add(new THREE.Vector3(-0.8, 0, 0))]
        : [n.report.clone().add(new THREE.Vector3(-1.1, 0, 0)), new THREE.Vector3(n.l0.x, n.report.y, 0), n.l0.clone().add(new THREE.Vector3(0, 0.6, 0))],
  },
  {
    a: "eval", b: "l0", kind: "loop", label: "draw 4 more until the paired GS spend; nothing passed back", short: "4 more", arms: { l0: "hidden", no_feedback: "hidden", independent: "changed" }, lo: { wide: [0, -0.3], narrow: [0.15, 0] },
    via: (n, narrow) =>
      narrow
        ? [n.eval.clone().add(new THREE.Vector3(-1.1, 0, 0)), new THREE.Vector3(-3.25, n.eval.y, 0), new THREE.Vector3(-3.25, n.l0.y - 0.3, 0), n.l0.clone().add(new THREE.Vector3(-0.8, -0.3, 0))]
        : [n.eval.clone().add(new THREE.Vector3(-0.35, 0.6, 0)), new THREE.Vector3(n.eval.x - 0.35, 3.3, 0), new THREE.Vector3(n.l0.x + 0.35, 3.3, 0), n.l0.clone().add(new THREE.Vector3(0.35, 0.6, 0))],
  },
  {
    a: "eval", b: "select", label: "after t = 5", short: "t = 5", arms: { independent: "changed" }, armLabel: { independent: "spend reached" }, lo: { wide: [0, 0.32], narrow: [0.55, 0] },
    via: (n, narrow) =>
      narrow
        ? [n.eval.clone().add(new THREE.Vector3(1.1, 0, 0)), new THREE.Vector3(-0.25, n.eval.y, 0), new THREE.Vector3(-0.25, n.select.y, 0), n.select.clone().add(new THREE.Vector3(1.1, 0, 0))]
        : [n.eval.clone().add(new THREE.Vector3(1.11, 0, 0)), n.select.clone().add(new THREE.Vector3(-1.11, 0, 0))],
  },
  { a: "select", b: "teval" },
  { a: "teval", b: "star" },
  { a: "star", b: "test" },
  { a: "loop", b: "tasks", kind: "inner" },
  { a: "tasks", b: "seeds", kind: "inner" },
  { a: "seeds", b: "model", kind: "inner" },
  { a: "model", b: "check", kind: "inner" },
  { a: "check", b: "l1report", kind: "inner" },
  {
    a: "l1report", b: "model", kind: "loop", label: "j + 1 ≤ Kₘₐₓ", short: "j + 1", lo: { wide: [-0.55, 0], narrow: [-0.05, 0] },
    via: (n, narrow) =>
      narrow
        ? [n.l1report.clone().add(new THREE.Vector3(1.1, 0, 0)), new THREE.Vector3(3.95, n.l1report.y, 0), new THREE.Vector3(3.95, n.model.y, 0), n.model.clone().add(new THREE.Vector3(1.35, 0, 0))]
        : [n.l1report.clone().add(new THREE.Vector3(-1.1, 0, 0)), new THREE.Vector3(-3.1, n.l1report.y, 0), new THREE.Vector3(-3.1, n.model.y, 0), n.model.clone().add(new THREE.Vector3(1.35, 0, 0))],
  },
  { a: "eval", b: "ckpt", kind: "inner" },
  { a: "ckpt", b: "score", kind: "inner" },
  { a: "score", b: "jsel", kind: "inner" },
  {
    a: "mscore", b: "score", kind: "inner",
    via: (n, narrow) =>
      narrow
        ? [n.mscore.clone().add(new THREE.Vector3(1.98, 0, 0)), new THREE.Vector3(4.42, n.mscore.y, 0), new THREE.Vector3(4.42, n.score.y, 0), n.score.clone().add(new THREE.Vector3(2.06, 0, 0))]
        : [n.mscore.clone().add(new THREE.Vector3(-2.01, 0, 0)), n.score.clone().add(new THREE.Vector3(2.06, 0, 0))],
  },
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
  const edgeTarget = (e: EdgeDef) => (e.arms?.[arm] === "hidden" ? 0 : e.arms?.[arm] === "removed" ? 0.06 : 1);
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
    else fitCamera(st.camera, new THREE.Vector3(0.8, 0.45, 0), 28.2, 8.8, new THREE.Vector3(0.04, -0.06, 1), 1.0);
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
        return e ? (narrowNow ? e.armLabel?.[arm] ?? e.short ?? e.label ?? null : e.armLabel?.[arm] ?? e.label ?? null) : null;
      }
      const o = n.arms?.[arm];
      const base = narrowNow ? (o?.short ?? n.short ?? o?.label ?? n.label) : (o?.label ?? n.label);
      return base;
    },
    labelClass: (i) => {
      if (i >= NODES.length) {
        const ei = Object.keys(edgeLabelIdx).find((k) => edgeLabelIdx[Number(k)] === i);
        const e = ei != null ? EDGES[Number(ei)] : undefined;
        if (e && e.arms?.[arm] === "hidden") return "hidden";
        if (e && e.arms?.[arm] === "removed") return "removed";
        return "";
      }
      const st = NODES[i].arms?.[arm]?.state ?? "same";
      return st === "same" ? "" : st;
    },
  };
}
