export type SimulationDesign = {
  rows: number;
  female_share: number;
  female_rate: number;
  male_rate: number;
  estimator: string;
  fairness_objective: string;
  group_at_prediction: boolean;
  method: string;
};

export type ObservedDesign = { cohort: string; target_percent: number; ctgan: boolean };
export type Counts = Record<string, { "0": number; "1": number }>;

export type Preview = {
  cells: Counts;
  methods: {
    recommended: string | null;
    reason: string;
    selected: string[];
    options: {
      id: string;
      label: string;
      stage: string;
      description: string;
      available: boolean;
      blocker: string | null;
    }[];
  };
};

export type Overall = { average_precision: number | null; balanced_accuracy: number | null };
export type Rates = { selection_rate: number | null; true_positive_rate: number | null; false_positive_rate: number | null };
export type GroupMetrics = Rates & { rows: number; positives: number };
export type Gaps = {
  demographic_parity_difference: number | null;
  equal_opportunity_difference: number | null;
  equalized_odds_difference: number | null;
};
export type SimComparison = {
  training_arm: string;
  method: { estimator: string; mitigation: string };
  overall: Overall;
  by_group: Record<string, GroupMetrics>;
  fairness_differences?: Gaps;
  signed_gaps?: Record<string, Rates>;
  test_fingerprint: string;
  support_warnings?: string[];
};
export type SimulationResults = { evaluation_origin: string; comparisons: SimComparison[] };
export type ObservedResults = {
  row_origin: string;
  outcome: string;
  cohort: { prior_jhs_grades: number[]; counts: Counts };
  protocol: { folds: number; target_positive_rate: number };
  interpretation: string[];
  comparisons: {
    method: string;
    added_row_origin: string | null;
    overall: Overall;
    by_group: Record<string, GroupMetrics>;
    signed_gaps_male_minus_female: Rates;
  }[];
};
export type Artifact = { filename: string; size: number; sha256: string };
export type RunKind = "simulation" | "observed";
export type RunStatus = "queued" | "running" | "complete" | "failed";
export type RunSummary = {
  id: string;
  kind: RunKind;
  status: RunStatus;
  created: number;
  detail: string | null;
};
type CompleteRun = RunSummary & {
  status: "complete";
  artifacts?: Record<string, Artifact>;
} & (
  { kind: "simulation"; results: SimulationResults; baseline_comparable: boolean } |
  { kind: "observed"; results: ObservedResults }
);
export type Run = CompleteRun | (RunSummary & { status: Exclude<RunStatus, "complete"> });
export type BackendContext = {
  scenario: { title: string; outcome_definition: string; scenario_version: string };
  baseline: SimulationResults;
  observed: ObservedResults | null;
  observed_run_enabled: boolean;
  observed_ctgan_enabled?: boolean;
};

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/${path}`, { cache: "no-store", ...init });
  const result = await response.json().catch(() => null);
  if (!response.ok) {
    const detail: unknown = result?.detail;
    if (typeof detail === "string") throw new Error(detail);
    if (Array.isArray(detail)) {
      throw new Error(detail.map(({ loc, msg }) => `${loc?.slice(1).join(".")} · ${msg}`).join("\n"));
    }
    throw new Error(`The backend returned HTTP ${response.status}.`);
  }
  if (result === null) throw new Error("The backend returned an unexpected response.");
  return result as T;
}

export function post<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  return api<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });
}

export const errorMessage = (error: unknown) => error instanceof Error ? error.message : "The request failed.";
