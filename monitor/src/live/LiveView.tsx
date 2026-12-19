import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { loadLive } from "../data/loadFeed";
import { ArmDiffs } from "../protocol/ArmDiffs";
import { Legend, Shape } from "../protocol/marks";
import {
  ARMS,
  FOLDS,
  PLAN,
  STATE_LABEL,
  armById,
  clusters,
  directoryState,
  groupOf,
  type ArmId,
  type DirectoryState,
  type FoldId,
  type NodeState,
} from "../protocol/plan";
import { num } from "../results/format";
import {
  cellFor,
  detailFor,
  handoverOf,
  paintFeed,
  type BoardModel,
  type CellPaint,
  type FrameworkPaint,
  type SlotPaint,
} from "./paint";
import { asLive, type Caps, type LiveFile, type LiveRun, type Spend } from "./types";

type Load =
  | { kind: "loading" }
  | { kind: "absent" }
  | { kind: "unreadable" }
  | { kind: "ready"; file: LiveFile };

function recorded(value: number | null | undefined, digits = 4): string {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "not recorded";
  }
  return value.toLocaleString("en-US", { maximumFractionDigits: digits });
}

function against(spent: number | null | undefined, cap: number | null | undefined, digits = 4): string {
  const spendText = recorded(spent, digits);
  if (spendText === "not recorded") {
    return spendText;
  }
  if (typeof cap !== "number" || !Number.isFinite(cap)) {
    return spendText;
  }
  return `${spendText} of ${recorded(cap, digits)}`;
}

function place(run: { fold?: string | null; arm?: string; run?: string | null }): string {
  const parts = [run.fold, run.arm, run.run].filter((part) => part);
  return parts.join(" / ") || "unnamed directory";
}

function checkState(value: string | undefined): NodeState {
  if (value === "pass") {
    return "finished";
  }
  if (value === "fail") {
    return "failed";
  }
  return "not_recorded";
}

function RangeTrack({
  label,
  low,
  high,
  note,
  ticks,
}: {
  label: string;
  low: number;
  high: number;
  note: string;
  ticks: number[];
}) {
  const span = high - low;
  const inside = ticks.filter((tick) => tick >= low && tick <= high);
  const outside = ticks.filter((tick) => tick < low || tick > high);
  return (
    <div className="range">
      <span className="range-name">{label}</span>
      <div className="range-track" aria-hidden="true">
        <span className="range-end">{low}</span>
        <span className="range-bar">
          {inside.map((tick) => (
            <i
              key={`${tick}`}
              className="tick"
              style={{ left: `${((tick - low) / span) * 100}%` }}
              title={`recorded ${tick}`}
            />
          ))}
        </span>
        <span className="range-end">{high}</span>
      </div>
      <span className="range-note">{note}</span>
      {outside.length > 0 ? (
        <span className="range-note">Recorded outside {low}..{high}: {outside.join(", ")}</span>
      ) : null}
    </div>
  );
}

function PlanningBar() {
  return (
    <section className="planning" aria-label="Planning values">
      <p className="planning-tag">
        Planning values <span>Not a hashed plan</span>
      </p>
      <dl>
        <div>
          <dt>Arms</dt>
          <dd>3</dd>
        </div>
        <div>
          <dt>Folds</dt>
          <dd>3</dd>
        </div>
        <div>
          <dt>R</dt>
          <dd>8 meta-runs</dd>
        </div>
        <div>
          <dt>I</dt>
          <dd>10 outer</dd>
        </div>
        <div>
          <dt>S</dt>
          <dd>3 seeds</dd>
        </div>
        <div>
          <dt>n_E</dt>
          <dd>4 handed over</dd>
        </div>
        <div>
          <dt>Bank</dt>
          <dd>5 clusters</dd>
        </div>
        <div className="plan-slot">
          <dt>n</dt>
          <dd>2..6</dd>
        </div>
        <div className="plan-slot">
          <dt>T_1</dt>
          <dd>6..20</dd>
        </div>
      </dl>
    </section>
  );
}

function NodeBox({
  state,
  title,
  lines,
  locked = false,
}: {
  state: NodeState;
  title: string;
  lines?: string[];
  locked?: boolean;
}) {
  return (
    <div className="node" data-state={locked ? "locked" : state}>
      <span className="node-marks">
        {locked ? <Shape state="locked" /> : null}
        <Shape state={state} />
      </span>
      <strong>{title}</strong>
      {lines?.map((line, index) => (
        <span key={`${index}-${line}`}>{line}</span>
      ))}
    </div>
  );
}

function Banks({ fold }: { fold: FoldId }) {
  const rows: { bank: "train" | "eval" | "test"; label: string; locked: boolean }[] = [
    { bank: "train", label: "T_train", locked: false },
    { bank: "eval", label: "T_eval", locked: true },
    { bank: "test", label: "T_test", locked: true },
  ];
  return (
    <div className="banks">
      {rows.map((row) => {
        const group = groupOf(fold, row.bank);
        return (
          <div className="bank" key={row.bank} data-locked={row.locked}>
            <span className="bank-role">
              {row.locked ? <Shape state="locked" /> : <Shape state="not_started" />}
              {row.label} · {group}
              {row.bank === "test" ? " · no score" : ""}
              {row.bank === "eval" ? " · no score here" : ""}
            </span>
            {clusters(fold, row.bank).map((name) => (
              <span key={name} className={`name-chip group-${group}`}>
                {name}
              </span>
            ))}
            {row.bank === "test" ? <span className="empty-box" aria-label="T_test score empty" /> : null}
          </div>
        );
      })}
    </div>
  );
}

function Returns({ arm }: { arm: ArmId | null }) {
  const on = (id: ArmId) => arm == null || arm === id;
  return (
    <div className="returns" aria-label="What returns to L0">
      <div className="return-card" data-active={on("l0")}>
        <svg viewBox="0 0 180 36" aria-hidden="true">
          <path d="M168 10 H16" className="flow" markerEnd="url(#ret-arrow)" />
          <text x="90" y="28" textAnchor="middle">
            J_sel back to L0
          </text>
        </svg>
        <span>history and scores</span>
      </div>
      <div className="return-card" data-active={on("no_feedback")}>
        <svg viewBox="0 0 180 36" aria-hidden="true">
          <path d="M168 8 H16" className="flow" markerEnd="url(#ret-arrow)" />
          <path d="M168 20 H110" className="flow cut" />
          <path d="M96 20 H16" className="flow cut" markerEnd="url(#ret-arrow)" />
          <text x="90" y="34" textAnchor="middle">
            history kept · scores cut
          </text>
        </svg>
        <span>scores dropped</span>
      </div>
      <div className="return-card" data-active={on("independent")}>
        <svg viewBox="0 0 180 36" aria-hidden="true">
          <rect x="16" y="4" width="28" height="16" className="slot-box" />
          <rect x="56" y="4" width="28" height="16" className="slot-box" />
          <rect x="96" y="4" width="28" height="16" className="slot-box" />
          <text x="90" y="34" textAnchor="middle">
            fresh draws
          </text>
        </svg>
        <span>no history, no scores, until paired L0 spend</span>
      </div>
      <svg className="marker-def" aria-hidden="true">
        <defs>
          <marker id="ret-arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
            <path d="M0 0 L8 4 L0 8 Z" fill="#1c1915" />
          </marker>
        </defs>
      </svg>
    </div>
  );
}

function Machine({ slot }: { slot: SlotPaint | null }) {
  const fold = slot?.fold ?? 1;
  const train = clusters(fold, "train");
  const [pick, setPick] = useState<{ id: string; framework: string | null; cell: string | null }>({
    id: "sketch",
    framework: null,
    cell: null,
  });
  const slotId = slot?.key ?? "sketch";
  const chosen = pick.id === slotId ? pick : { id: slotId, framework: null, cell: null };
  const names = slot?.frameworks.map((framework) => framework.name) ?? [];
  const framework = chosen.framework && names.includes(chosen.framework) ? chosen.framework : (names[0] ?? null);
  const recordedCell = slot?.cells.find((item) => item.framework === framework) ?? null;
  const pickedTask = chosen.cell ? chosen.cell.split("\0")[0] : (recordedCell?.task ?? null);
  const pickedSeed = chosen.cell ? Number(chosen.cell.split("\0")[1]) : (recordedCell?.seed ?? null);
  const cell: CellPaint | null =
    pickedTask && pickedSeed ? cellFor(slot, framework, pickedTask, pickedSeed) : null;
  const scoreState: NodeState =
    slot && slot.frameworks.some((item) => item.jSel != null) ? slot.state : "not_recorded";
  const handed = handoverOf(slot?.frameworks ?? []);
  const l0State: NodeState = slot && slot.l0Calls > 0 ? slot.state : "not_started";
  const iterations = cell?.iterations ?? [];
  const checkpointIds = cell?.checkpoints ?? [];

  function chooseFramework(name: string) {
    setPick({ id: slotId, framework: name, cell: null });
  }

  function chooseCell(task: string, seed: number) {
    setPick({ id: slotId, framework, cell: `${task}\0${seed}` });
  }

  const bit = cell?.bitIdentical ?? null;
  const checks = [
    ["Valid output", slot?.checks.valid_output],
    ["5% re-run", slot?.checks.rerun_5pct],
    ["Leakage", slot?.checks.leakage],
    [
      "Bit-identical",
      bit == null ? slot?.checks.bit_identical : bit ? "pass" : "fail",
    ],
  ] as const;

  return (
    <section className="machine" aria-label="One meta-run">
      <header className="machine-head">
        <h2>One meta-run</h2>
        {slot ? (
          <p>
            <Shape state={slot.state} /> Fold {slot.fold} · {armById(slot.arm).label} · R{slot.run} ·{" "}
            {STATE_LABEL[slot.state]}
            {slot.runId ? ` · ${slot.runId}` : ""}
          </p>
        ) : (
          <p>
            <Shape state="not_started" /> Sketch. No slot opened. Every node is not started.
          </p>
        )}
      </header>
      <div className="machine-flow">
        <div className="flow-row">
          <NodeBox state="not_started" title="Context" lines={["objective, task, caps"]} />
          <NodeBox
            state={l0State}
            title="L0"
            lines={[slot && slot.l0Calls > 0 ? `${slot.l0Calls} calls recorded` : "calls not recorded"]}
          />
          <div className="iters">
            {Array.from({ length: PLAN.outerIterations }, (_, index) => (
              <div key={index} className="mini" data-state="not_started">
                <Shape state="not_started" />
                <span>I{index + 1}</span>
              </div>
            ))}
          </div>
          <NodeBox locked state="not_recorded" title="D1_sel" lines={["select", "not recorded"]} />
          <NodeBox
            locked
            state={scoreState}
            title="D1_score"
            lines={["T_train J_sel", scoreState === "not_recorded" ? "not recorded" : "recorded"]}
          />
        </div>
        <p className="caption">
          {slot && slot.steps.length > 0
            ? `Recorded step ids ${slot.steps.join(", ")}. They are not painted onto I1–I${PLAN.outerIterations}.`
            : `I1–I${PLAN.outerIterations} stay not started. The feed does not name an outer iteration.`}
        </p>
        <div className="loop-back" aria-hidden="true">
          <span>back to L0</span>
        </div>
        <Returns arm={slot?.arm ?? null} />
        <div className="exit-row">
          <div className="node" data-state="not_started">
            <strong>Hand-over n_E = 4</strong>
            <span>top by T_train J_sel</span>
            <div className="four">
              {handed.map((item, index) => (
                <div key={index} className="mini" data-state={item ? slot?.state ?? "not_started" : "not_started"}>
                  <Shape state={item ? slot?.state ?? "not_started" : "not_started"} />
                  <span>{item ? item.name : "not recorded"}</span>
                  {item && item.jSel != null ? <span className="j">J_sel {num(item.jSel)}</span> : null}
                </div>
              ))}
            </div>
          </div>
          <div className="node" data-state="locked">
            <span className="node-marks">
              <Shape state="locked" />
            </span>
            <strong>T_eval election</strong>
            <span>locked · no score</span>
            <div className="four">
              {Array.from({ length: PLAN.handover }, (_, index) => (
                <div key={index} className="mini" data-state="locked">
                  <Shape state="locked" />
                  <span className="empty-box" aria-label="T_eval score empty" />
                </div>
              ))}
            </div>
          </div>
          <NodeBox
            state={slot?.elected ? slot.state : "not_started"}
            title="L1*"
            lines={[slot?.elected ?? "not elected"]}
          />
          <div className="node" data-state="locked">
            <span className="node-marks">
              <Shape state="locked" />
            </span>
            <strong>T_test / D0</strong>
            <span>score locked</span>
            <span className="empty-box" aria-label="Sealed score empty" />
          </div>
        </div>
      </div>
      <aside className="inside">
        <h3>Each outer iteration</h3>
        <p className="range-note">
          n = {PLAN.frameworksPerIteration} frameworks in every outer iteration, every arm (D-4).
        </p>
        <div className="fw-row">
          {slot && slot.frameworks.length > 0 ? (
            slot.frameworks.map((item) => (
              <button
                key={item.name}
                type="button"
                className="fw"
                data-state={slot.state}
                aria-pressed={item.name === framework}
                onClick={() => chooseFramework(item.name)}
              >
                <Shape state={slot.state} />
                <span>{item.name}</span>
                {item.jSel != null ? <span className="j">J_sel {num(item.jSel)}</span> : null}
              </button>
            ))
          ) : (
            <span className="empty-range">n is a slot. No framework is named.</span>
          )}
        </div>
        <h3>Each framework · T_train{slot ? ` · fold ${fold}` : " · fold 1 drawing"}</h3>
        <div className="l1-grid">
          <span />
          {Array.from({ length: PLAN.seeds }, (_, index) => (
            <span key={index} className="seed-label">
              S{index + 1}
            </span>
          ))}
          {train.map((task) => (
            <ClusterRow
              key={task}
              task={task}
              slot={slot}
              framework={framework}
              picked={pickedTask && pickedSeed ? `${pickedTask}\0${pickedSeed}` : null}
              onPick={chooseCell}
            />
          ))}
        </div>
        <h3>
          One L1 run
          {pickedTask && pickedSeed ? ` · ${pickedTask} · S${pickedSeed}` : ""}
        </h3>
        <RangeTrack
          label="T_1"
          low={PLAN.inner.low}
          high={PLAN.inner.high}
          note="chosen by L0"
          ticks={iterations}
        />
        <div className="node" data-state={cell && cell.models.length > 0 ? slot?.state ?? "not_recorded" : "not_recorded"}>
          <strong>Models submitted</strong>
          <span>{cell && cell.models.length > 0 ? cell.models.join(", ") : "not recorded"}</span>
        </div>
        <div className="checkpoints">
          {["first", "between", "between", "between", "last"].map((label, index) => {
            const hit = checkpointIds.includes(index + 1);
            const state: NodeState = hit ? (slot?.state ?? "not_started") : "not_started";
            return (
              <div key={`${label}-${index}`} className="mini" data-state={state}>
                <Shape state={state} />
                <span>
                  {index + 1} {label}
                </span>
              </div>
            );
          })}
        </div>
        {checkpointIds.some((id) => id < 1 || id > 5) ? (
          <p className="caption">
            Recorded checkpoint ids outside 1..5: {checkpointIds.filter((id) => id < 1 || id > 5).join(", ")}
          </p>
        ) : null}
        <p className="caption">
          The four checks stay visible. They say not recorded until the feed writes pass or fail.
          Bit-identical uses the opened cell when that cell has a boolean.
        </p>
        <div className="check-row">
          {checks.map(([label, value]) => {
            const text = value ?? "not recorded";
            const state = checkState(text);
            return (
              <div key={label} className="node" data-state={state}>
                <Shape state={state} />
                <strong>{label}</strong>
                <span>{text}</span>
              </div>
            );
          })}
        </div>
      </aside>
    </section>
  );
}

function ClusterRow({
  task,
  slot,
  framework,
  picked,
  onPick,
}: {
  task: string;
  slot: SlotPaint | null;
  framework: string | null;
  picked: string | null;
  onPick: (task: string, seed: number) => void;
}) {
  return (
    <>
      <span className="task-name">{task}</span>
      {Array.from({ length: PLAN.seeds }, (_, index) => {
        const seed = index + 1;
        const painted = cellFor(slot, framework, task, seed);
        const state: DirectoryState | "not_started" = painted && slot ? slot.state : "not_started";
        const key = `${task}\0${seed}`;
        return (
          <button
            key={seed}
            type="button"
            className="cell"
            data-state={state}
            aria-pressed={picked === key}
            aria-label={`${task} seed ${seed}, ${STATE_LABEL[state]}`}
            onClick={() => onPick(task, seed)}
          >
            <Shape state={state} />
          </button>
        );
      })}
    </>
  );
}

function SearchMatrix({
  model,
  selected,
  onSelect,
}: {
  model: BoardModel;
  selected: string | null;
  onSelect: (key: string) => void;
}) {
  return (
    <section className="search" aria-label="Search, three arms by three folds">
      <div className="head-row">
        <div className="corner">Search</div>
        {FOLDS.map((fold) => (
          <div key={fold.id} className="fold-head">
            Fold {fold.id}
          </div>
        ))}
      </div>
      {ARMS.map((arm) => (
        <div className="arm-row" key={arm.id} data-arm={arm.id}>
          <div className="arm-label">
            <h2>{arm.label}</h2>
            <p>{arm.id === "independent" ? arm.drops : `${arm.keeps}${arm.drops ? ` · ${arm.drops}` : ""}`}</p>
          </div>
          {FOLDS.map((fold) => (
            <div key={fold.id} className="fold-cell">
              <Banks fold={fold.id} />
              <div className="slot-row">
                {model.slots
                  .filter((slot) => slot.arm === arm.id && slot.fold === fold.id)
                  .map((slot) => (
                    <button
                      key={slot.key}
                      type="button"
                      className="slot"
                      data-state={slot.state}
                      aria-pressed={selected === slot.key}
                      aria-label={`Fold ${slot.fold} ${arm.label} meta-run ${slot.run}, ${STATE_LABEL[slot.state]}`}
                      onClick={() => onSelect(slot.key)}
                    >
                      <Shape state={slot.state} />
                      <span>R{slot.run}</span>
                      {slot.entries.length > 1 ? <span className="badge">{slot.entries.length}</span> : null}
                    </button>
                  ))}
              </div>
            </div>
          ))}
        </div>
      ))}
    </section>
  );
}

function RecordStrip({ slot }: { slot: SlotPaint }) {
  const spend: Spend | null = slot.spend;
  const caps: Caps | null = slot.caps;
  return (
    <div className="record-strip" aria-label="Recorded with this directory">
      <span>Tokens {against(spend?.tokens, caps?.tokens, 0)}</span>
      <span>
        GPU-hours{" "}
        {against(spend?.gpu_hours, caps?.gpu_seconds == null ? null : caps.gpu_seconds / 3600)}
      </span>
      <span>
        CPU-minutes{" "}
        {against(spend?.cpu_minutes, caps?.cpu_core_seconds == null ? null : caps.cpu_core_seconds / 60)}
      </span>
      <span>Gateway tokens {recorded(slot.gatewayTokens, 0)}</span>
      <span>LLM calls {recorded(slot.llmCalls, 0)}</span>
      <span>
        Failed submits {slot.failedSubmits.length > 0 ? slot.failedSubmits.join(", ") : "0"}
      </span>
      <span>
        Gateway errors{" "}
        {slot.gatewayErrors.length > 0
          ? slot.gatewayErrors.map((error) => `${error.status ?? "?"}×${error.count ?? "?"}`).join(", ")
          : "0"}
      </span>
    </div>
  );
}

function ScoreTable({ frameworks }: { frameworks: FrameworkPaint[] }) {
  const rows = frameworks.filter(
    (framework) => framework.jSel != null || framework.overfitGap != null || framework.selectionGap != null,
  );
  if (rows.length === 0) {
    return <p className="caption">T_train scores: not recorded.</p>;
  }
  return (
    <table>
      <caption>T_train scores in the feed</caption>
      <thead>
        <tr>
          <th>Framework</th>
          <th className="num">J_sel</th>
          <th className="num">Overfit gap</th>
          <th className="num">Selection gap</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.name}>
            <td>{row.name}</td>
            <td className="num">{num(row.jSel)}</td>
            <td className="num">{num(row.overfitGap)}</td>
            <td className="num">{num(row.selectionGap)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Files({ run }: { run: LiveRun | null }) {
  const drill = run?.drilldown;
  const frameworks = drill?.frameworks ?? [];
  return (
    <div className="files">
      <h3>Recorded files</h3>
      {frameworks.length === 0 ? <p className="caption">Framework files: not recorded.</p> : null}
      {frameworks.map((framework) => (
        <details key={framework.name ?? "framework"}>
          <summary>
            {framework.name ?? "framework"}{" "}
            <span className="caption">{framework.content_hash ?? "no content hash"}</span>
          </summary>
          {framework.source ? <p>Source: {framework.source}</p> : null}
          <h4>framework.py</h4>
          <pre>{framework.framework_py ?? "not recorded"}</pre>
          <h4>prompts.md</h4>
          <pre>{framework.prompts_md ?? "not recorded"}</pre>
          <h4>config.yaml</h4>
          <pre>{framework.config_yaml ?? "not recorded"}</pre>
        </details>
      ))}
      <details>
        <summary>L0 calls</summary>
        {(drill?.completions ?? []).length === 0 ? <p>not recorded</p> : null}
        {(drill?.completions ?? []).map((call) => (
          <details key={call.name} open>
            <summary>{call.name}</summary>
            <pre>{call.text}</pre>
          </details>
        ))}
      </details>
      <details>
        <summary>agent_report.txt</summary>
        <pre>{drill?.agent_report ?? "not recorded"}</pre>
      </details>
      <details>
        <summary>final_report.txt</summary>
        <pre>{drill?.final_report ?? "not recorded"}</pre>
      </details>
    </div>
  );
}

function statusLine(load: Load, model: BoardModel): string {
  if (load.kind === "loading") {
    return "Looking for the feed. The board is not started.";
  }
  if (load.kind === "absent") {
    return "No feed. Every node is not started.";
  }
  if (load.kind === "unreadable") {
    return "The feed could not be read. Nothing was painted.";
  }
  const painted = model.slots.filter((slot) => slot.entries.length > 0).length;
  return `Feed names ${model.feedRuns} directories. ${painted} planned slots are painted. Anything unnamed stays not started.`;
}

export function LiveView() {
  const [load, setLoad] = useState<Load>({ kind: "loading" });
  const [params, setParams] = useSearchParams();
  const [entryAt, setEntryAt] = useState<{ key: string; index: number }>({ key: "", index: 0 });

  useEffect(() => {
    let cancelled = false;
    loadLive().then((value) => {
      if (cancelled) {
        return;
      }
      if (value == null) {
        setLoad({ kind: "absent" });
        return;
      }
      const file = asLive(value);
      setLoad(file ? { kind: "ready", file } : { kind: "unreadable" });
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const file = load.kind === "ready" ? load.file : null;
  const model = useMemo(() => paintFeed(file), [file]);
  const requested = params.get("slot");
  const selected = model.slots.some((item) => item.key === requested) ? requested : null;
  const slot = model.slots.find((item) => item.key === selected) ?? null;
  const activeIndex = slot?.active ? slot.entries.indexOf(slot.active) : 0;
  const entryIndex = slot && entryAt.key === slot.key ? entryAt.index : Math.max(0, activeIndex);
  const entry = slot?.entries[entryIndex] ?? slot?.active ?? null;
  const shown = slot && entry ? detailFor(entry, slot.arm, slot.fold, slot.run) : null;

  function openSlot(key: string) {
    const nextParams = new URLSearchParams(params);
    if (selected === key) {
      nextParams.delete("slot");
    } else {
      nextParams.set("slot", key);
    }
    setParams(nextParams, { replace: true });
    const next = model.slots.find((item) => item.key === key);
    const index = next?.active ? next.entries.indexOf(next.active) : 0;
    setEntryAt({ key, index: index < 0 ? 0 : index });
  }

  return (
    <div className="live-board">
      <header className="page-head">
        <h1>Live run</h1>
        <p className="status">{statusLine(load, model)}</p>
        <Legend />
      </header>
      <PlanningBar />
      <ArmDiffs active={shown?.arm ?? null} />
      <Machine slot={shown} />
      {slot && slot.entries.length > 1 ? (
        <div className="entry-switch" aria-label="Feed entries that name this slot">
          {slot.entries.map((run, index) => {
            const state = directoryState(run.state);
            return (
              <button
                key={`${place(run)}-${index}`}
                type="button"
                data-state={state}
                aria-pressed={index === entryIndex}
                onClick={() => setEntryAt({ key: slot.key, index })}
              >
                <Shape state={state} />
                {place(run)} · {STATE_LABEL[state]}
              </button>
            );
          })}
        </div>
      ) : null}
      {shown ? <RecordStrip slot={shown} /> : null}
      {shown ? <ScoreTable frameworks={shown.frameworks} /> : null}
      {shown && shown.extras.length > 0 ? (
        <p className="caption">Recorded outside this fold’s T_train seeds: {shown.extras.join(" · ")}</p>
      ) : null}
      <SearchMatrix model={model} selected={selected} onSelect={openSlot} />
      {model.unmatched.length > 0 ? (
        <section className="unmatched" aria-label="Feed entries outside the planned slots">
          <h2>Outside the planned slots</h2>
          <div className="slot-row">
            {model.unmatched.map((run, index) => {
              const state = directoryState(run.state);
              return (
                <div key={`${place(run)}-${index}`} className="slot static" data-state={state}>
                  <Shape state={state} />
                  <span>{place(run)}</span>
                  <span>{STATE_LABEL[state]}</span>
                </div>
              );
            })}
          </div>
        </section>
      ) : null}
      {shown ? <Files run={entry} /> : null}
    </div>
  );
}
