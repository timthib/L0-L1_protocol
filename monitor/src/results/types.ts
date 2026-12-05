export interface Interval {
  low?: number | null;
  high?: number | null;
}

export interface MainRow {
  arm?: string;
  j0?: number | null;
  failure_rate?: number | null;
  p?: number | null;
  log_gap_ratio?: number | null;
  log_gap_note?: string | null;
}

export interface MainTable {
  gbm_s?: number | null;
  rows?: MainRow[];
}

export interface ClusterDiff {
  cluster?: string;
  d?: number | null;
}

export interface FoldMean {
  fold?: string;
  mean?: number | null;
}

export interface Rq1 {
  clusters?: ClusterDiff[];
  mean?: number | null;
  cluster_bootstrap_95?: Interval;
  clusters_above_zero?: number | null;
  sign_flip_p?: number | null;
  two_level_bootstrap_95?: Interval;
  fold_means?: FoldMean[];
  unsettled?: boolean;
  reading?: string | null;
  secondary?: {
    comparison?: string;
    p_holm?: number | null;
  } | null;
}

export interface UpperRow {
  comparison?: string;
  mean?: number | null;
  upper_95?: number | null;
}

export interface TaskOverstatement {
  arm?: string;
  election_minus_sealed?: number | null;
  search_minus_sealed?: number | null;
}

export interface PeriodGap {
  arm?: string;
  net_of_gbm?: number | null;
}

export interface B7Overstatement {
  from_tasks?: TaskOverstatement[];
  arm_gap?: { naive?: number | null; sealed?: number | null };
  period_gap?: PeriodGap[];
}

export interface CurvePoint {
  c?: string;
  l0?: number | null;
  no_feedback?: number | null;
}

export interface Rq4 {
  points?: CurvePoint[];
  runs_fewer_than_5?: number | null;
}

export interface Rq2 {
  pi?: number | null;
  optimism_mean?: number | null;
  optimism_spread?: number | null;
  optimism_interval?: Interval;
  election_gap_diff?: number[];
}

export interface Rq3 {
  overfit_train?: number | null;
  overfit_election?: number | null;
  feedback_gap?: CurvePoint[];
}

export interface DistanceRow {
  arm?: string;
  mean_pairwise?: number | null;
}

export interface DistanceByIteration {
  arm?: string;
  iteration?: string;
  mean_pairwise?: number | null;
}

export interface FamilyRow {
  arm?: string;
  count?: number | null;
}

export interface Diversity {
  distance?: DistanceRow[];
  distance_by_iteration?: DistanceByIteration[];
  families?: FamilyRow[];
}

export interface ResultsFile {
  main?: MainTable;
  rq1?: Rq1;
  b7_upper?: { rows?: UpperRow[] };
  b7_overstatement?: B7Overstatement;
  rq4?: Rq4;
  rq2?: Rq2;
  rq3?: Rq3;
  diversity?: Diversity;
  sensitivity_1_5?: MainTable;
  sensitivity_4?: MainTable;
}

export function asResults(value: unknown): ResultsFile | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return null;
  }
  return value as ResultsFile;
}
