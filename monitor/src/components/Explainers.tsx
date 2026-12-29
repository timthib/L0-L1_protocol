import { useEffect, useState } from "react";
import { FOLDS, GROUPS, SEALED_WINDOW } from "../content/study";

/* ------------------------------------------------------------------------------------------------
 * The three levels: L0 searches over frameworks, a framework (run by L1) searches over models,
 * models forecast series.
 * ---------------------------------------------------------------------------------------------- */

const LEVELS = [
  {
    who: "L0",
    kind: "agent",
    is: "An LLM agent that searches over frameworks.",
    makes: "Frameworks: a recipe for how L1 should search for a model (L1's context, its search method over models, its training method, and how many iterations it gets).",
    question: "Which way of searching for models works best?",
  },
  {
    who: "L1",
    kind: "agent",
    is: "An LLM agent that follows one framework to search over models, for one series.",
    makes: "Models: Python fit and predict functions, one per iteration.",
    question: "Which model forecasts this series best?",
  },
  {
    who: "Model",
    kind: "model",
    is: "Plain code, no LLM inside.",
    makes: "Forecasts: the next H values of the series.",
    question: "What comes next?",
  },
];

export function LevelsDiagram() {
  return (
    <figure className="levels" aria-label="L0 builds frameworks, L1 follows a framework to build models, models make forecasts">
      <ol className="levels-row">
        {LEVELS.map((l, i) => (
          <li key={l.who} className={`level level-${l.kind}`}>
            <span className="level-who">{l.who}</span>
            <p className="level-is">{l.is}</p>
            <p>
              <b>Produces</b> {l.makes}
            </p>
            <p className="level-q">“{l.question}”</p>
            {i < LEVELS.length - 1 ? <span className="level-arrow" aria-hidden="true" /> : null}
          </li>
        ))}
      </ol>
      <figcaption>
        L1 is a search over models. L0 is a search one level up: over ways of searching for models. The study asks
        whether L0's search, when it sees feedback, finds better frameworks than spending the same budget on independent
        tries.
      </figcaption>
    </figure>
  );
}

/* ------------------------------------------------------------------------------------------------
 * The protocol explorer. Guided search is the reference; the other two arms show what changes.
 * ---------------------------------------------------------------------------------------------- */

type ArmKey = "l0" | "no_feedback" | "independent";
type State = "same" | "changed" | "removed";
type Node = { title: string; body: string; chips?: string[]; state?: State };

const ARM_LABEL: Record<ArmKey, string> = {
  l0: "Guided search",
  no_feedback: "Search without feedback",
  independent: "Independent sampling",
};

const BASE: Record<string, Node> = {
  ctx: {
    title: "Starting context",
    body: "The objective, the task type, how a framework is scored, the budget, the libraries and the framework format. No forecasting hints. The same text for every arm.",
  },
  write: {
    title: "L0 writes 4 frameworks",
    body: "Each framework is code, prompts and a configuration, including Kₘₐₓ, the number of iterations L1 gets (6 to 20).",
  },
  run: {
    title: "L1 runs each framework",
    body: "On each of the 5 training tasks, with 3 seeds: 15 separate L1 runs per framework, each within fixed token, CPU and time caps.",
    chips: ["T_train", "D1_train", "D1_eval"],
  },
  score: {
    title: "Harness scores each framework",
    body: "At 5 checkpoints of every L1 run: the best model so far on D1_sel, scored on D1_score. One number per framework, J_sel.",
    chips: ["D1_sel", "D1_score"],
  },
  report: {
    title: "Report to L0",
    body: "Its frameworks, their J_sel, and per framework the share of valid models, the commonest errors and the stop reasons.",
  },
  iterations: { title: "5 outer iterations", body: "L0 reads the report and writes the next 4 frameworks." },
  handover: {
    title: "Hand-over",
    body: "The top 4 frameworks of all outer iterations, by J_sel on the training tasks. Same rule in every arm.",
  },
  elect: {
    title: "Election",
    body: "The 4 run in full, frozen, on the 5 election tasks with 3 seeds. The best J_sel there is elected: L1*.",
    chips: ["T_eval", "D1 windows"],
  },
  test: {
    title: "Sealed test",
    body: "L1* is run fresh on the 5 test tasks, and its selected models are scored once on the sealed year. That score is J₀.",
    chips: ["T_test", "D0"],
  },
};

const DIFF: Record<ArmKey, Record<string, Partial<Node>>> = {
  l0: {},
  no_feedback: {
    report: {
      state: "changed",
      title: "Report to L0, without scores",
      body: "Its earlier frameworks only. Every score, valid-model share and error summary is removed.",
    },
    iterations: { state: "changed", title: "5 outer iterations", body: "L0 writes the next 4 frameworks from its history alone." },
  },
  independent: {
    write: {
      state: "changed",
      title: "4 frameworks, each drawn independently",
      body: "The same model writes each framework from the starting context alone: no history, no scores.",
    },
    report: { state: "removed", title: "Report to L0", body: "Nothing goes back. Each draw starts from scratch." },
    iterations: {
      state: "changed",
      title: "Until equal spend",
      body: "Batches of 4 continue until this arm has spent what its paired guided run spent, on any one resource.",
    },
  },
};

const ARM_NOTES: Record<ArmKey, string[]> = {
  l0: [
    "This is the method under test. The other two arms are shown as changes to it.",
    "The harness, the scoring, the hand-over, the election and the sealed test are the same in every arm.",
  ],
  no_feedback: [
    "Only the report changes: L0 still sees what it wrote before, but not how it scored.",
    "If guided search improves over outer iterations and this arm does not, the improvement comes from the feedback and not from trying more often.",
  ],
  independent: [
    "No loop: each framework is a fresh draw from the starting context.",
    "It spends the same budget as its paired guided run. Any search method has to beat this to be worth its feedback loop.",
    "The harness still scores every draw on the training tasks, only to pick the 4 handed over. Nothing is shown to the writer.",
  ],
};

function nodeFor(arm: ArmKey, key: string): Node {
  return { ...BASE[key], state: "same", ...(DIFF[arm][key] ?? {}) };
}

function Card({ node, id }: { node: Node; id: string }) {
  return (
    <div className={`px-card px-${node.state} px-id-${id}`}>
      {node.state === "changed" ? <span className="px-flag">Changed</span> : null}
      {node.state === "removed" ? <span className="px-flag">Removed</span> : null}
      <h4>{node.title}</h4>
      <p>{node.body}</p>
      {node.chips ? (
        <div className="px-chips">
          {node.chips.map((c) => (
            <span key={c} className={`chip chip-${c.startsWith("T_") ? "task" : c === "D0" ? "sealed" : "window"}`}>
              {c}
            </span>
          ))}
        </div>
      ) : null}
    </div>
  );
}

export function ProtocolExplorer() {
  const [arm, setArm] = useState<ArmKey>("l0");
  const n = (k: string) => nodeFor(arm, k);
  const iterations = n("iterations");
  return (
    <figure className="px" aria-label="The protocol, step by step, for each arm">
      <div className="px-controls">
        <span className="px-controls-label">Show the protocol for</span>
        <div className="toggle" role="group" aria-label="Arm">
          {(Object.keys(ARM_LABEL) as ArmKey[]).map((k) => (
            <button key={k} type="button" aria-pressed={arm === k} onClick={() => setArm(k)}>
              {ARM_LABEL[k]}
            </button>
          ))}
        </div>
      </div>

      <div className="px-grid">
        <section className="px-zone px-zone-protocol" aria-label="The protocol">
          <header>
            <p className="eyebrow">The protocol</p>
            <h3>What a researcher looking for the best framework would run</h3>
          </header>
          <Card node={n("ctx")} id="ctx" />
          <span className="px-arrow" aria-hidden="true" />
          <div className={`px-loop px-loop-${iterations.state}`}>
            <div className="px-loop-tag">
              <b>{iterations.title}</b> {iterations.body}
            </div>
            <div className="px-loop-row">
              <Card node={n("write")} id="write" />
              <Card node={n("run")} id="run" />
              <Card node={n("score")} id="score" />
              <Card node={n("report")} id="report" />
            </div>
            <div className={`px-return px-return-${n("report").state}`} aria-hidden="true">
              <span>{arm === "independent" ? "no way back to the writer" : "back to L0 for the next outer iteration"}</span>
            </div>
          </div>
          <span className="px-arrow" aria-hidden="true" />
          <div className="px-pair">
            <Card node={n("handover")} id="handover" />
            <Card node={n("elect")} id="elect" />
          </div>
          <p className="px-out">
            Output of the protocol: <b>one elected framework, L1*</b>, the one the researcher would use.
          </p>
        </section>

        <section className="px-zone px-zone-test" aria-label="The experiment">
          <header>
            <p className="eyebrow">The experiment</p>
            <h3>How good is that process, really?</h3>
          </header>
          <Card node={n("test")} id="test" />
          <p className="px-out">
            A researcher never has this step: it needs tasks and a year that nobody touched. The study adds it to measure
            what the protocol above actually delivers.
          </p>
        </section>
      </div>

      <ul className="px-notes">
        {ARM_NOTES[arm].map((t) => (
          <li key={t}>{t}</li>
        ))}
      </ul>
      <figcaption>
        <span className="key key-changed" /> changed compared with guided search
        <span className="key key-removed" /> removed
        <span className="chip chip-task">T_…</span> task set (which sources)
        <span className="chip chip-window">D1_…</span> time window (which part of each series)
      </figcaption>
    </figure>
  );
}

/* ------------------------------------------------------------------------------------------------
 * Task sets and time windows: which part of which task is used, by whom, for what.
 * ---------------------------------------------------------------------------------------------- */

type Use = { who: "l1" | "harness" | "sealed" | "none"; text: string };

const WIN_COLS = ["D1_train", "D1_eval", "D1_sel", "D1_score", "D0"] as const;

const ROLE_ROWS: { key: "train" | "elect" | "test"; set: string; title: string; judges: string; cells: Use[] }[] = [
  {
    key: "train",
    set: "T_train",
    title: "Search tasks",
    judges: "Scores every framework the search writes",
    cells: [
      { who: "l1", text: "L1 fits its models" },
      { who: "l1", text: "L1 checks and improves them" },
      { who: "harness", text: "Harness picks the best model so far" },
      { who: "harness", text: "Harness scores it: J_sel, the feedback to L0" },
      { who: "none", text: "Not used" },
    ],
  },
  {
    key: "elect",
    set: "T_eval",
    title: "Election tasks",
    judges: "Elects one framework among the 4 handed over",
    cells: [
      { who: "l1", text: "L1 fits its models" },
      { who: "l1", text: "L1 checks and improves them" },
      { who: "harness", text: "Harness picks the best model so far" },
      { who: "harness", text: "Harness scores it: J_sel, which elects L1*" },
      { who: "none", text: "Not used" },
    ],
  },
  {
    key: "test",
    set: "T_test",
    title: "Test tasks",
    judges: "Measures the elected framework, once",
    cells: [
      { who: "l1", text: "L1 fits its models" },
      { who: "l1", text: "L1 checks and improves them" },
      { who: "harness", text: "Harness picks the best model so far" },
      { who: "harness", text: "Diagnostics only" },
      { who: "sealed", text: "The selected model, refit on all of D1 up to a one-horizon gap, is scored once: J₀" },
    ],
  },
];

export function DataRoles() {
  const [fold, setFold] = useState(1);
  const f = FOLDS.find((x) => x.fold === fold)!;
  return (
    <figure className="roles" aria-label="Which part of which task is used by whom">
      <div className="px-controls">
        <span className="px-controls-label">Tasks in</span>
        <div className="toggle" role="group" aria-label="Fold">
          {FOLDS.map((x) => (
            <button key={x.fold} type="button" aria-pressed={fold === x.fold} onClick={() => setFold(x.fold)}>
              Fold {x.fold}
            </button>
          ))}
        </div>
      </div>
      <div className="table-wrap">
        <table className="roles-table">
          <thead>
            <tr>
              <th scope="col" className="roles-corner">
                <span>Task set ↓ judges frameworks</span>
                <span>Time window → judges models</span>
              </th>
              {WIN_COLS.map((w) => (
                <th key={w} scope="col" className={`rw rw-${w === "D0" ? "sealed" : w === "D1_sel" || w === "D1_score" ? "harness" : "agent"}`}>
                  {w}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ROLE_ROWS.map((r) => (
              <tr key={r.key} className={`role-row role-${r.key}`}>
                <th scope="row">
                  <span className="chip chip-task">{r.set}</span> <b>{r.title}</b>
                  <small className={`grp-${f[r.key]}`}>
                    Group {f[r.key]}: {GROUPS[f[r.key]].join(", ")}
                  </small>
                  <em>{r.judges}</em>
                </th>
                {r.cells.map((c, i) => (
                  <td key={i} className={`use use-${c.who}`}>
                    {c.text}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <figcaption>
        Two different cuts. <b>Time windows</b> split every series into parts, so that a model is never judged on data
        used to build or pick it: they evaluate <b>models</b>, the output of L1. <b>Task sets</b> split the tasks, so
        that a framework is never judged on tasks used to search for it or elect it: they evaluate <b>frameworks</b>,
        the output of the protocol. The fold decides which group of five tasks plays which role. D0 is {SEALED_WINDOW},
        the same dates for every task.
      </figcaption>
    </figure>
  );
}

/* ------------------------------------------------------------------------------------------------
 * How one framework gets one number. A walk-through with illustrative values.
 * ---------------------------------------------------------------------------------------------- */

const T1 = 8;
const CHECKPOINTS = [0, 1, 2, 3, 4].map((j) => 1 + Math.floor((j * (T1 - 1)) / 4 + 0.5)); // 1, 3, 5, 6, 8
const TASKS = ["Task 1", "Task 2", "Task 3", "Task 4", "Task 5"];
const SEEDS = ["Seed 1", "Seed 2", "Seed 3"];

// Illustrative per-iteration model values for the focused run (task 1, seed 1): null = failed model.
const SEL = [null, 0.05, 0.12, 0.09, null, 0.18, 0.15, 0.21];
const SCORE = [null, 0.03, 0.1, 0.11, null, 0.14, 0.12, 0.17];
const FAIL = -Math.log(2);

function bestSoFar(t: number): number | null {
  let best: number | null = null;
  for (let i = 0; i < t; i++) {
    const v = SEL[i];
    if (v != null && (best == null || v > (SEL[best] as number))) best = i;
  }
  return best;
}

const CP_SCORES = CHECKPOINTS.map((t) => {
  const b = bestSoFar(t);
  return b == null ? FAIL : (SCORE[b] as number);
});
const RUN_MEAN = CP_SCORES.reduce((a, b) => a + b, 0) / CP_SCORES.length;
const SEED_MEANS = [RUN_MEAN, 0.16, -0.02];
const TASK_MEDIANS = [[...SEED_MEANS].sort((a, b) => a - b)[1], 0.08, 0.21, -0.05, 0.12];
const J_SEL = TASK_MEDIANS.reduce((a, b) => a + b, 0) / TASK_MEDIANS.length;

const f2 = (v: number) => (v >= 0 ? "+" : "−") + Math.abs(v).toFixed(2);

const STEPS: { title: string; want: string; so: string }[] = [
  {
    title: "One framework, five tasks",
    want: "A framework is a recipe for searching for models. We want to know how well it works across different series, not on one.",
    so: "So it is run on every task of the task set: five tasks, each its own series.",
  },
  {
    title: "Each task, three seeds",
    want: "One run of an LLM agent is noisy. We want the framework's typical outcome on a task, not one lucky or broken run.",
    so: "So each task gets 3 separate L1 runs with different seeds. They never share anything, as in real use, where a researcher has one run and not the others.",
  },
  {
    title: "Each run, iterations of models",
    want: "We want to judge what the framework makes L1 do with a fixed budget.",
    so: "So L1 works for up to Kₘₐₓ iterations (here 8) inside fixed token, CPU and time caps, and submits a model each iteration. Iterations whose model does not run or gives invalid output are marked ✕.",
  },
  {
    title: "Five checkpoints, best so far",
    want: "We want to reward a framework that gets good early and stays good, under the same budget for everyone, without being fooled by luck.",
    so: "So at 5 checkpoints (the first iteration, the last, and 3 evenly spaced: here 1, 3, 5, 6, 8) the harness takes every model built so far, picks the best on D1_sel, and scores that pick on D1_score, a window that played no part in the choice. Best so far is what a practitioner would hold at that point: a bad later iteration does not erase a good earlier model. A checkpoint with no valid model yet scores the failure value, −log 2.",
  },
  {
    title: "Mean over checkpoints",
    want: "We want efficiency throughout the run, so that one lucky last iteration cannot decide the score.",
    so: "So the five checkpoint scores are averaged: one number per run.",
  },
  {
    title: "Median over seeds",
    want: "We want one lucky or one broken seed not to move the result.",
    so: "So each task takes the median of its 3 runs.",
  },
  {
    title: "Mean over tasks",
    want: "We want one number per framework that treats every task alike, on series with very different scales.",
    so: "So the five task scores are averaged. Each score is a log ratio to seasonal naive, so this mean is the log of the geometric mean of the error ratios, the usual way to average relative errors. That number is J_sel.",
  },
];

export function ScoringWalkthrough() {
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  useEffect(() => {
    if (!playing) return;
    if (step >= STEPS.length - 1) {
      setPlaying(false);
      return;
    }
    const id = window.setTimeout(() => setStep((s) => s + 1), 3200);
    return () => window.clearTimeout(id);
  }, [playing, step]);

  const s = STEPS[step];
  const show = (k: number) => step >= k;
  return (
    <figure className="walk" aria-label="How one framework gets one score">
      <div className="walk-controls">
        <button type="button" className="button ghost small" onClick={() => setStep((x) => Math.max(0, x - 1))} disabled={step === 0}>
          ← Back
        </button>
        <button
          type="button"
          className="button small"
          onClick={() => {
            if (step >= STEPS.length - 1) setStep(0);
            setPlaying((p) => !p);
          }}
        >
          {playing ? "Pause" : step >= STEPS.length - 1 ? "Replay" : "Play"}
        </button>
        <button type="button" className="button ghost small" onClick={() => setStep((x) => Math.min(STEPS.length - 1, x + 1))} disabled={step === STEPS.length - 1}>
          Next →
        </button>
        <ol className="walk-dots" aria-label="Steps">
          {STEPS.map((x, i) => (
            <li key={x.title}>
              <button type="button" aria-current={i === step} aria-label={`Step ${i + 1}: ${x.title}`} onClick={() => setStep(i)} />
            </li>
          ))}
        </ol>
      </div>

      <div className="walk-body">
        <div className="walk-text" aria-live="polite">
          <p className="eyebrow">
            Step {step + 1} of {STEPS.length}
          </p>
          <h3>{s.title}</h3>
          <p className="walk-want">{s.want}</p>
          <p className="walk-so">{s.so}</p>
        </div>

        <div className="walk-vis">
          <div className="wv-fw">Framework</div>
          <div className="wv-tasks">
            {TASKS.map((t, ti) => (
              <div key={t} className={`wv-task ${ti === 0 ? "focus" : ""}`}>
                <span className="wv-label">{t}</span>
                {show(1) && ti === 0 ? (
                  <div className="wv-seeds">
                    {SEEDS.map((sd, si) => (
                      <div key={sd} className={`wv-seed ${si === 0 ? "focus" : ""}`}>
                        <span className="wv-label">{sd}</span>
                        {show(2) && si === 0 ? (
                          <div className="wv-iters">
                            {SEL.map((v, i) => {
                              const it = i + 1;
                              const isCp = show(3) && CHECKPOINTS.includes(it);
                              return (
                                <span key={it} className={`wv-it ${v == null ? "fail" : ""} ${isCp ? "cp" : ""}`} title={`Iteration ${it}`}>
                                  {v == null ? "✕" : "●"}
                                  <small>{it}</small>
                                </span>
                              );
                            })}
                          </div>
                        ) : null}
                        {show(3) && si === 0 ? (
                          <div className="wv-cps">
                            {CHECKPOINTS.map((t, ci) => {
                              const b = bestSoFar(t);
                              return (
                                <span key={t} className="wv-cp">
                                  <b>cp {ci + 1}</b> iterations 1–{t}: pick iteration {b == null ? "—" : b + 1}, score {f2(CP_SCORES[ci])}
                                </span>
                              );
                            })}
                          </div>
                        ) : null}
                        {show(4) ? <span className="wv-val">{f2(SEED_MEANS[si])}</span> : null}
                      </div>
                    ))}
                  </div>
                ) : null}
                {show(5) ? <span className="wv-val strong">{f2(TASK_MEDIANS[ti])}</span> : null}
              </div>
            ))}
          </div>
          {show(6) ? (
            <div className="wv-j">
              J_sel = mean over tasks = <b>{f2(J_SEL)}</b>
            </div>
          ) : null}
          <p className="wv-note">Illustrative values, not study data. 0 = seasonal naive; higher is better.</p>
        </div>
      </div>
    </figure>
  );
}
