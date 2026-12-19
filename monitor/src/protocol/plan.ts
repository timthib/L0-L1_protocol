export type ArmId = "l0" | "no_feedback" | "independent";
export type FoldId = 1 | 2 | 3;
export type GroupId = "A" | "B" | "C";
export type Bank = "train" | "eval" | "test";
export type DirectoryState = "not_started" | "running" | "finished" | "failed";
export type NodeState = DirectoryState | "locked" | "not_recorded";

export const GROUPS: Record<GroupId, readonly string[]> = {
  A: ["ARXIV", "ENERGINET", "GIOS", "TREASURY", "ZENODO"],
  B: ["BFE", "MUENCHEN_RAD", "STACKEX", "WATERINFO_VL", "XVPCA"],
  C: ["FLUNET", "IRCEL", "LYFT", "RIVM", "TOR"],
};

export const FOLDS: readonly { id: FoldId; train: GroupId; eval: GroupId; test: GroupId }[] = [
  { id: 1, train: "A", eval: "B", test: "C" },
  { id: 2, train: "B", eval: "C", test: "A" },
  { id: 3, train: "C", eval: "A", test: "B" },
];

export const ARMS: readonly {
  id: ArmId;
  label: string;
  keeps: string;
  drops: string;
}[] = [
  {
    id: "l0",
    label: "L0 with feedback",
    keeps: "history and scores",
    drops: "",
  },
  {
    id: "no_feedback",
    label: "No-feedback",
    keeps: "history",
    drops: "scores dropped",
  },
  {
    id: "independent",
    label: "Independent sampling",
    keeps: "fresh frameworks",
    drops: "no history, no scores, until the paired L0 spend",
  },
];

/** Values from the test plan (m8/test_plan.DRAFT.md, validated 18 Dec 2026) and D-2, D-4. */
export const PLAN = {
  metaRuns: 8,
  outerIterations: 5,
  seeds: 3,
  handover: 4,
  clusters: 5,
  frameworksPerIteration: 4,
  inner: { low: 6, high: 20 },
} as const;

export const STATE_LABEL: Record<NodeState, string> = {
  not_started: "not started",
  running: "running",
  finished: "finished",
  failed: "failed",
  locked: "locked",
  not_recorded: "not recorded",
};

export function armById(id: ArmId): (typeof ARMS)[number] {
  const found = ARMS.find((arm) => arm.id === id);
  if (!found) {
    return ARMS[0];
  }
  return found;
}

export function foldById(id: FoldId): (typeof FOLDS)[number] {
  const found = FOLDS.find((fold) => fold.id === id);
  if (!found) {
    return FOLDS[0];
  }
  return found;
}

export function clusters(fold: FoldId, bank: Bank): readonly string[] {
  const spec = foldById(fold);
  return GROUPS[spec[bank]];
}

export function groupOf(fold: FoldId, bank: Bank): GroupId {
  return foldById(fold)[bank];
}

function compact(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]/g, "");
}

const ARM_ALIASES: Record<string, ArmId> = {
  l0: "l0",
  l0feedback: "l0",
  l0withfeedback: "l0",
  feedback: "l0",
  guided: "l0",
  nofeedback: "no_feedback",
  l0nofeedback: "no_feedback",
  nofeedbackarm: "no_feedback",
  independent: "independent",
  independentsampling: "independent",
  sampling: "independent",
};

export function matchArm(value: string | null | undefined): ArmId | null {
  if (!value) {
    return null;
  }
  return ARM_ALIASES[compact(value)] ?? null;
}

export function matchFold(value: string | null | undefined): FoldId | null {
  if (value == null) {
    return null;
  }
  const stripped = value.trim().toLowerCase().replace(/^fold[\s_-]*/, "");
  if (stripped === "1" || stripped === "2" || stripped === "3") {
    return Number(stripped) as FoldId;
  }
  return null;
}

export function matchRun(value: string | null | undefined): number | null {
  if (value == null) {
    return null;
  }
  const trimmed = value.trim().toLowerCase();
  const named = trimmed.match(/^(?:meta[\s_-]?run|run|meta|r)[\s_-]*(\d+)$/);
  const digits = named?.[1] ?? (/^\d+$/.test(trimmed) ? trimmed : null);
  if (digits == null) {
    return null;
  }
  const n = Number(digits);
  if (n >= 1 && n <= PLAN.metaRuns) {
    return n;
  }
  return null;
}

export function directoryState(value: string | null | undefined): DirectoryState {
  if (value === "in_progress" || value === "running") {
    return "running";
  }
  if (value === "finished") {
    return "finished";
  }
  if (value === "failed") {
    return "failed";
  }
  return "not_started";
}

export function slotKey(arm: ArmId, fold: FoldId, run: number): string {
  return `${arm}:${fold}:${run}`;
}
