import {
  ARMS,
  FOLDS,
  PLAN,
  clusters,
  directoryState,
  matchArm,
  matchFold,
  matchRun,
  slotKey,
  type ArmId,
  type DirectoryState,
  type FoldId,
} from "../protocol/plan";
import type { Caps, Checks, LiveFile, LiveRun, Spend, TrainRow } from "./types";

export interface FrameworkPaint {
  name: string;
  jSel: number | null;
  overfitGap: number | null;
  selectionGap: number | null;
}

export interface CellPaint {
  framework: string;
  task: string;
  seed: number;
  checkpoints: number[];
  models: string[];
  iterations: number[];
  steps: number[];
  bitIdentical: boolean | null;
}

export interface SlotPaint {
  key: string;
  arm: ArmId;
  fold: FoldId;
  run: number;
  state: DirectoryState;
  entries: LiveRun[];
  active: LiveRun | null;
  frameworks: FrameworkPaint[];
  cells: CellPaint[];
  checks: Checks;
  elected: string | null;
  l0Calls: number;
  steps: number[];
  spend: Spend | null;
  caps: Caps | null;
  gatewayTokens: number | null;
  llmCalls: number | null;
  failedSubmits: number[];
  gatewayErrors: { status?: number; count?: number }[];
  extras: string[];
  runId: string | null;
}

export interface BoardModel {
  slots: SlotPaint[];
  unmatched: LiveRun[];
  feedRuns: number;
}

const CHECK_KEYS = ["valid_output", "rerun_5pct", "leakage", "bit_identical"] as const;

export function blankChecks(): Checks {
  return {
    valid_output: "not recorded",
    rerun_5pct: "not recorded",
    leakage: "not recorded",
    bit_identical: "not recorded",
  };
}

function finite(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value;
  }
  return null;
}

function text(value: unknown): string | null {
  if (typeof value === "string" && value.trim()) {
    return value.trim();
  }
  return null;
}

function flag(value: unknown): boolean | null {
  if (typeof value === "boolean") {
    return value;
  }
  return null;
}

function seedNumber(value: unknown): number | null {
  if (typeof value === "number" && Number.isInteger(value)) {
    return value;
  }
  if (typeof value === "string" && /^\d+$/.test(value.trim())) {
    return Number(value.trim());
  }
  return null;
}

export function readChecks(checks: Checks | undefined): Checks {
  const out = blankChecks();
  if (!checks) {
    return out;
  }
  for (const key of CHECK_KEYS) {
    const value = checks[key];
    if (value === "pass" || value === "fail" || value === "not recorded") {
      out[key] = value;
    }
  }
  return out;
}

function blankSlot(arm: ArmId, fold: FoldId, run: number): SlotPaint {
  return {
    key: slotKey(arm, fold, run),
    arm,
    fold,
    run,
    state: "not_started",
    entries: [],
    active: null,
    frameworks: [],
    cells: [],
    checks: blankChecks(),
    elected: null,
    l0Calls: 0,
    steps: [],
    spend: null,
    caps: null,
    gatewayTokens: null,
    llmCalls: null,
    failedSubmits: [],
    gatewayErrors: [],
    extras: [],
    runId: null,
  };
}

function severity(state: DirectoryState): number {
  if (state === "running") {
    return 3;
  }
  if (state === "failed") {
    return 2;
  }
  if (state === "finished") {
    return 1;
  }
  return 0;
}

function uniqueNumbers(values: number[]): number[] {
  return [...new Set(values)].sort((a, b) => a - b);
}

function trainIndex(rows: TrainRow[]): Map<string, TrainRow> {
  const map = new Map<string, TrainRow>();
  for (const row of rows) {
    const name = text(row.name);
    if (!name || map.has(name)) {
      continue;
    }
    map.set(name, row);
  }
  return map;
}

function paintEntry(slot: SlotPaint, run: LiveRun): void {
  const state = directoryState(run.state);
    const scores = trainIndex(
      (Array.isArray(run.train) ? run.train : []).filter((row) => {
        const bank = text((row as { bank?: unknown }).bank);
        return bank == null || bank.toLowerCase() === "t_train";
      }),
    );
  const names: string[] = [];
  const seen = new Set<string>();
  const pushName = (name: string | null) => {
    if (!name || seen.has(name)) {
      return;
    }
    seen.add(name);
    names.push(name);
  };
  for (const framework of run.drilldown?.frameworks ?? []) {
    pushName(text(framework.name));
  }
  for (const name of scores.keys()) {
    pushName(name);
  }

  const trainNames = new Map(clusters(slot.fold, "train").map((name) => [name.toLowerCase(), name]));
  const cells = new Map<string, CellPaint>();
  const extras: string[] = [];
  const steps: number[] = [];

  for (const row of run.drilldown?.registry ?? []) {
    const identity = row.identity;
    if (!identity) {
      continue;
    }
    const bank = text(identity.bank);
    const framework = text(identity.framework);
    const taskRaw = text(identity.task);
    const seed = seedNumber(identity.seed);
    if (bank?.toLowerCase() !== "t_train") {
      extras.push(`${framework ?? "registry row"} · ${bank ?? "no bank"}`);
      continue;
    }
    pushName(framework);
    const step = finite(identity.step);
    if (step != null) {
      steps.push(step);
    }
    if (!framework || !taskRaw || seed == null) {
      extras.push("registry row missing framework, task, or seed");
      continue;
    }
    const task = trainNames.get(taskRaw.toLowerCase());
    if (!task || seed < 1 || seed > PLAN.seeds) {
      extras.push(`${framework} · ${taskRaw} · seed ${seed}`);
      continue;
    }
    const key = `${framework}\0${task}\0${seed}`;
    let cell = cells.get(key);
    if (!cell) {
      cell = {
        framework,
        task,
        seed,
        checkpoints: [],
        models: [],
        iterations: [],
        steps: [],
        bitIdentical: null,
      };
      cells.set(key, cell);
    }
    const checkpoint = finite(identity.checkpoint);
    if (checkpoint != null) {
      cell.checkpoints.push(checkpoint);
    }
    const iteration = finite(identity.iteration_built);
    if (iteration != null) {
      cell.iterations.push(iteration);
    }
    if (step != null) {
      cell.steps.push(step);
    }
    const model = text(identity.model);
    if (model && !cell.models.includes(model)) {
      cell.models.push(model);
    }
    const bit = flag(identity.bit_identical);
    if (bit === false) {
      cell.bitIdentical = false;
    } else if (bit === true && cell.bitIdentical == null) {
      cell.bitIdentical = true;
    }
  }

  slot.state = state;
  slot.active = run;
  slot.checks = readChecks(run.checks);
  slot.elected = text(run.elected);
  slot.l0Calls = run.drilldown?.completions?.length ?? 0;
  slot.steps = uniqueNumbers(steps);
  slot.spend = run.spend ?? null;
  slot.caps = run.caps ?? null;
  slot.gatewayTokens = finite(run.gateway_tokens);
  slot.llmCalls = finite(run.llm_calls);
  slot.failedSubmits = (run.failed_submit_indexes ?? []).filter((index) => Number.isInteger(index));
  slot.gatewayErrors = run.gateway_api_errors ?? [];
  slot.extras = extras;
  slot.runId = text(run.run_id);
  slot.frameworks = names.map((name) => {
    const row = scores.get(name);
    return {
      name,
      jSel: finite(row?.j_sel),
      overfitGap: finite(row?.overfit_gap),
      selectionGap: finite(row?.selection_gap),
    };
  });
  slot.cells = [...cells.values()].map((cell) => ({
    ...cell,
    checkpoints: uniqueNumbers(cell.checkpoints),
    iterations: uniqueNumbers(cell.iterations),
    steps: uniqueNumbers(cell.steps),
  }));
}

function chooseActive(entries: LiveRun[]): LiveRun | null {
  if (entries.length === 0) {
    return null;
  }
  return [...entries].sort((a, b) => severity(directoryState(b.state)) - severity(directoryState(a.state)))[0];
}

export function detailFor(run: LiveRun, arm: ArmId, fold: FoldId, meta: number): SlotPaint {
  const slot = blankSlot(arm, fold, meta);
  paintEntry(slot, run);
  slot.entries = [run];
  return slot;
}

export function paintFeed(file: LiveFile | null): BoardModel {
  const slots = ARMS.flatMap((arm) =>
    FOLDS.flatMap((fold) =>
      Array.from({ length: PLAN.metaRuns }, (_, index) => blankSlot(arm.id, fold.id, index + 1)),
    ),
  );
  const byKey = new Map(slots.map((slot) => [slot.key, slot]));
  const unmatched: LiveRun[] = [];
  const runs = file?.runs ?? [];
  for (const run of runs) {
    const arm = matchArm(run.arm);
    const fold = matchFold(run.fold);
    const meta = matchRun(run.run);
    if (!arm || !fold || !meta) {
      unmatched.push(run);
      continue;
    }
    const slot = byKey.get(slotKey(arm, fold, meta));
    if (!slot) {
      unmatched.push(run);
      continue;
    }
    slot.entries.push(run);
  }
  for (const slot of slots) {
    const active = chooseActive(slot.entries);
    if (active) {
      paintEntry(slot, active);
    }
  }
  return { slots, unmatched, feedRuns: runs.length };
}

export function handoverOf(frameworks: FrameworkPaint[]): (FrameworkPaint | null)[] {
  const ranked = frameworks
    .filter((framework) => typeof framework.jSel === "number")
    .sort((a, b) => (b.jSel ?? 0) - (a.jSel ?? 0) || a.name.localeCompare(b.name))
    .slice(0, PLAN.handover);
  const slots: (FrameworkPaint | null)[] = Array.from({ length: PLAN.handover }, () => null);
  ranked.forEach((framework, index) => {
    slots[index] = framework;
  });
  return slots;
}

export function cellFor(
  slot: SlotPaint | null,
  framework: string | null,
  task: string,
  seed: number,
): CellPaint | null {
  if (!slot || !framework) {
    return null;
  }
  return (
    slot.cells.find((cell) => cell.framework === framework && cell.task === task && cell.seed === seed) ??
    null
  );
}
