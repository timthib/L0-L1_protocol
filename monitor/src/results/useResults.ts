import { useEffect, useState } from "react";

/**
 * The raw-results file, written by monitor/scripts/build_results.py into monitor/public/data/
 * (committed since 27 Dec 2026). It holds numbers only: no reading, no "settled" flag, no interpretation.
 * When the file is absent, the site says the results are not public.
 */

export type Version = "main" | "d14";
export type Comparison = "l0_vs_independent" | "l0_vs_no_feedback";
export type Arm = "l0" | "no_feedback" | "independent";

export type TestRow = {
  version: Version;
  comparison: Comparison;
  failure_value: string;
  mean: number;
  ci95?: [number, number];
  two_level_ci95?: [number, number];
  sign_flip_p: number;
  holm_p?: number | null;
  n_above_0?: number;
  n_sources?: number;
  fold_means?: [number, number, number];
  upper95: number;
  upper95_two_level: number;
};

export type SourceRow = { version: Version; comparison: Comparison; source: string; fold: number; D: number; naive_N: number | null };
export type ArmSourceRow = { version: Version; arm: Arm; source: string; j0: number; p: number; gbm_d0: number | null; fail_d0: number | null };
export type CurvePoint = { version: Version; arm: Arm; t: number; j0: number };
export type Measure = { version: Version; group: string; measure: string; arm: string; mean: number | null; lo: number | null; hi: number | null; note: string | null };
export type RunRow = {
  run_id: string;
  fold: number;
  arm: Arm;
  run: number;
  elected: string;
  elected_iteration: number;
  n_frameworks: number;
  jsel_train: number | null;
  jsel_eval: number | null;
  j0_mean: number;
  d_vs_independent?: number;
  d_vs_no_feedback?: number;
  d14_units: number;
};

export type ResultsFile = {
  schema: 1;
  source: { archive_sha256: string; analysis_commit: string; note: string };
  tests: TestRow[];
  sources: SourceRow[];
  arm_sources: ArmSourceRow[];
  curves: CurvePoint[];
  measures: Measure[];
  runs: RunRow[];
  feedback_gap?: { version: Version; arm: Arm; t: number; gap: number }[];
  election_gap_diff?: { version: Version; value: number }[];
};

type State = { state: "loading" } | { state: "absent" } | { state: "ok"; data: ResultsFile };

let cache: Promise<State> | null = null;

function load(): Promise<State> {
  if (!cache) {
    cache = fetch("/data/results.json", { cache: "no-store" })
      .then(async (res) => {
        if (!res.ok) return { state: "absent" } as State;
        const data = (await res.json()) as ResultsFile;
        if (!data || data.schema !== 1 || !Array.isArray(data.tests)) return { state: "absent" } as State;
        return { state: "ok", data } as State;
      })
      .catch(() => ({ state: "absent" }) as State);
  }
  return cache;
}

export function useResults(): State {
  const [s, setS] = useState<State>({ state: "loading" });
  useEffect(() => {
    let live = true;
    load().then((v) => live && setS(v));
    return () => {
      live = false;
    };
  }, []);
  return s;
}
