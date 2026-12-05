export interface Spend {
  tokens?: number | null;
  gpu_seconds?: number | null;
  cpu_core_seconds?: number | null;
  gpu_hours?: number | null;
  cpu_minutes?: number | null;
}

export interface Caps {
  tokens?: number | null;
  gpu_seconds?: number | null;
  cpu_core_seconds?: number | null;
}

export interface Checks {
  valid_output?: string;
  rerun_5pct?: string;
  leakage?: string;
  bit_identical?: string;
}

export interface TrainRow {
  name?: string | null;
  j_sel?: number | null;
  overfit_gap?: number | null;
  selection_gap?: number | null;
}

export interface FrameworkView {
  name?: string;
  content_hash?: string | null;
  source?: string;
  framework_py?: string | null;
  prompts_md?: string | null;
  config_yaml?: string | null;
}

export interface RegistryView {
  identity?: Record<string, unknown>;
  payload?: unknown;
}

export interface LiveRun {
  fold?: string | null;
  arm?: string;
  run?: string | null;
  state?: string;
  run_id?: string | null;
  task?: string | null;
  elected?: string | null;
  llm_calls?: number | null;
  spend?: Spend | null;
  caps?: Caps | null;
  gateway_tokens?: number | null;
  train?: TrainRow[];
  checks?: Checks;
  failed_submit_indexes?: number[];
  gateway_api_errors?: { status?: number; count?: number }[];
  drilldown?: {
    frameworks?: FrameworkView[];
    completions?: { name?: string; text?: string }[];
    agent_report?: string | null;
    final_report?: string | null;
    registry?: RegistryView[];
  };
}

export interface LiveFile {
  feed?: string;
  runs?: LiveRun[];
  errors?: {
    failed_submits?: { fold?: string | null; arm?: string; run?: string | null; index?: number }[];
    gateway_api_errors?: { fold?: string | null; arm?: string; run?: string | null; status?: number; count?: number }[];
    runs_without_summary?: { fold?: string | null; arm?: string; run?: string | null }[];
  };
}

export function asLive(value: unknown): LiveFile | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return null;
  }
  const record = value as LiveFile;
  if (!Array.isArray(record.runs)) {
    return null;
  }
  return record;
}
