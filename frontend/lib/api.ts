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

export type ModelOption = { id: string; label: string; description: string };
export type ObservedDesign = {
  cohort: string; estimator: string; target_percent: number; ctgan: boolean;
  profile_sha256?: string; household_context?: boolean; household_profile_sha256?: string;
};
export type Counts = Record<string, { "0": number; "1": number }>;

export type StudyValue = number | string | null;
export type DistributionBin = {
  value?: string;
  lower?: number;
  upper?: number;
  count: number;
  by_group: Record<string, number>;
};
export type ProfileField = {
  key: string;
  name: string;
  kind: "numeric" | "categorical";
  role: "group" | "outcome" | "feature";
  description?: string;
  unit?: string;
  levels?: Record<string, string>;
  present: number;
  missing: number;
  distinct: number;
  summary: { minimum: number; median: number; maximum: number } | null;
  distribution: DistributionBin[];
  groups: Record<string, { total: number; present: number; missing: number }>;
};
export type TabularProfile = {
  row_count: number;
  rows_with_missing: number;
  first_records: Record<string, StudyValue>[];
  fields: ProfileField[];
};
export type SurveySource = { id: string; url: string; sha256: string };
export type HouseholdProvenance = {
  source: SurveySource & { name: string; row_origin: "observed_survey" };
  join: { keys: string[]; matched: number; total: number; missing: Record<string, number> };
  fields: { key: string; name: string; description: string; source_field: string }[];
  timing: string;
};

export type DatasetProfile = {
  source: { name: string; version: string; url?: string; sha256?: string; profile_basis?: "local_audit" | "bundled_audit" };
  row_origin: "simulated" | "observed_survey";
  population: string;
  outcome: string;
  outcome_labels: { "0": string; "1": string };
  group_field: string;
  group_use: string;
  counts: Counts;
  quality: { unknown_group: number; unknown_outcome: number; excluded: number };
  predictors: { name: string; description: string }[];
  notes: string[];
  weighted_rates?: Record<string, number | null>;
  splits: { description: string; parts: { name: string; role: "fit" | "validation" | "test"; counts: Counts }[] } | null;
  experiment_available: boolean;
  eda?: TabularProfile | null;
  household_context?: (HouseholdProvenance & { eda: TabularProfile }) | null;
  household_context_error?: string | null;
};

export type Preview = {
  cells: Counts;
  profile: DatasetProfile;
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
export type GroupMetrics = Rates & { rows: number; positives: number; tp?: number };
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
export type ObservedComparison = {
  method: string;
  added_row_origin: string | null;
  overall: Overall;
  by_group: Record<string, GroupMetrics>;
  by_attribute?: Record<"residence" | "wealth_quintile", Record<string, GroupMetrics>>;
  signed_gaps_male_minus_female: Rates;
};
export type ObservedResults = {
  row_origin: string;
  estimator: string;
  outcome: string;
  cohort: { prior_jhs_grades: number[]; counts: Counts };
  protocol: { folds: number; target_positive_rate: number; min_audit_cases?: number };
  interpretation: string[];
  source?: SurveySource;
  comparisons: ObservedComparison[];
  household_context?: HouseholdProvenance & { comparisons: ObservedComparison[] };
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
  observed_household_enabled?: boolean;
  models: ModelOption[];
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
