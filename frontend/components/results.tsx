"use client";

import { Fragment, useState } from "react";
import { HouseholdSource } from "./household-source";
import { ResultExplanation } from "./result-explanation";
import type { Gaps, GroupMetrics, ObservedComparison, ObservedResults, Overall, Rates, Run, SimComparison, SimulationResults } from "../lib/api";

const labels: Record<string, string> = {
  none: "Unmitigated baseline",
  group_label_reweighting: "Group-by-outcome reweighting",
  group_label_resampling: "Group-by-outcome resampling",
  post_demographic_parity: "Demographic parity",
  post_equal_opportunity: "Equality of opportunity",
  post_equalized_odds: "Equalized odds",
  logistic_regression: "Logistic regression",
  random_forest: "Random forest",
  decision_tree: "Decision tree",
  gradient_boosting: "Gradient boosting",
  mics_counts_as_reference: "MICS reference counts",
  hypothetical_higher_prevalence: "Higher prevalence",
  observed: "Observed only",
  reweighted: "Observed + reweighting",
  resampling: "Observed + resampling",
  copula: "Observed + Gaussian copula",
  ctgan: "Observed + CTGAN",
  observed_resampled: "Resampled survey rows",
  synthetic_fitted: "Fitted synthetic rows",
};
export const label = (name: string) => labels[name] ?? name.replaceAll("_", " ");
export const count = (value: number) => value.toLocaleString("en");
const score = (value: number | null) => value === null ? "—" : value.toFixed(3);
export const percent = (value: number | null) => value === null ? "—" : `${(value * 100).toFixed(1)}%`;
const points = (value: number | null) => value === null ? "—" : `${(value * 100).toFixed(1)} pp`;
const absolute = (value: number | null | undefined) => value == null ? null : Math.abs(value);

function gaps(rates?: Rates): Gaps {
  const tpr = absolute(rates?.true_positive_rate);
  const fpr = absolute(rates?.false_positive_rate);
  return {
    demographic_parity_difference: absolute(rates?.selection_rate),
    equal_opportunity_difference: tpr,
    equalized_odds_difference: tpr === null || fpr === null ? null : Math.max(tpr, fpr),
  };
}

type MetricRow = {
  name: string;
  detail?: string;
  overall: Overall;
  gaps: Gaps;
  groups?: Record<string, GroupMetrics>;
  warnings?: string[];
};

export function MetricsTable({ rows, title, observed = false }: { rows: MetricRow[]; title: string; observed?: boolean }) {
  return (
    <>
      <div className="table-scroll" tabIndex={0} role="region" aria-label={title}>
        <table>
          <thead><tr>
            <th scope="col">Method</th>
            <th scope="col">Avg. precision</th>
            <th scope="col">Balanced accuracy</th>
            <th scope="col">DP gap</th>
            <th scope="col">Opportunity gap</th>
            <th scope="col">Odds gap</th>
          </tr></thead>
          <tbody>{rows.map((row, index) => (
            <tr key={index}>
              <th scope="row">{row.name}{row.detail && <small>{row.detail}</small>}</th>
              <td>{score(row.overall.average_precision)}</td>
              <td>{percent(row.overall.balanced_accuracy)}</td>
              <td>{points(row.gaps.demographic_parity_difference)}</td>
              <td>{points(row.gaps.equal_opportunity_difference)}</td>
              <td>{points(row.gaps.equalized_odds_difference)}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <details className="details">
        <summary>How to read these metrics</summary>
        <p>Average precision measures how well the scores rank positive cases. Balanced accuracy gives equal weight to correct positive and negative decisions.</p>
        <p>Demographic parity compares predicted positive rates. Equality of opportunity compares true-positive rates. Equalized odds uses the larger of the true-positive and false-positive rate gaps. Gaps are absolute differences in percentage points. A dash indicates an undefined metric.</p>
        {observed && <p>Utility is averaged over held-out folds. Group comparisons pool each person’s out-of-fold decision.</p>}
      </details>
      {rows.some(row => row.groups) && <details className="details">
        <summary>Group rates and support</summary>
        <div className="table-scroll" tabIndex={0} role="region" aria-label={`${title} group rates`}>
          <table>
            <thead><tr><th scope="col">Method / group</th><th scope="col">Test rows</th><th scope="col">Actual positives</th>
              <th scope="col">Predicted positive rate</th><th scope="col">True-positive rate</th><th scope="col">False-positive rate</th></tr></thead>
            <tbody>{rows.map((row, index) => <Fragment key={index}>
              {Object.entries(row.groups ?? {}).map(([group, metrics]) => (
                <tr key={group}>
                  <th scope="row">{row.name}<small className="capitalize">{group}</small></th>
                  <td>{count(metrics.rows)}</td><td>{count(metrics.positives)}</td>
                  <td>{percent(metrics.selection_rate)}</td><td>{percent(metrics.true_positive_rate)}</td>
                  <td>{percent(metrics.false_positive_rate)}</td>
                </tr>
              ))}
            </Fragment>)}</tbody>
          </table>
        </div>
      </details>}
      {[...new Set(rows.flatMap(row => row.warnings ?? []))].map(warning => <p className="callout" key={warning}>{warning}</p>)}
    </>
  );
}

function simulationRow(row: SimComparison): MetricRow {
  return {
    name: label(row.method.mitigation), detail: label(row.method.estimator), overall: row.overall,
    gaps: row.fairness_differences ?? gaps(row.signed_gaps?.male),
    groups: row.by_group, warnings: row.support_warnings,
  };
}

export function SimulationTable({ results, title, explain = false }: { results: SimulationResults; title: string; explain?: boolean }) {
  const baseline = results.comparisons.find(row => row.method.mitigation === "none");
  const matching = baseline && results.comparisons.filter(row => row.method.mitigation !== "none"
    && row.method.estimator === baseline.method.estimator && row.test_fingerprint === baseline.test_fingerprint
    && row.training_arm === baseline.training_arm);
  const toMethod = (row: SimComparison) => ({
    id: row.method.mitigation,
    name: row.method.mitigation === "none" ? "Without a fairness adjustment" : label(row.method.mitigation),
    accuracy: row.overall.balanced_accuracy,
    groups: row.by_group,
  });
  const table = <MetricsTable title={title} rows={results.comparisons.map(simulationRow)} />;
  return explain ? <>
    {baseline && matching && <ResultExplanation baseline={toMethod(baseline)} alternatives={matching.map(toMethod)} />}
    <details className="details technical-details"><summary>See all metrics and group counts</summary>{table}</details>
  </> : table;
}

export function Baseline({ results }: { results: SimulationResults }) {
  const grouped = new Map<string, MetricRow[]>();
  for (const comparison of results.comparisons) {
    const row = simulationRow(comparison);
    const name = `${label(comparison.training_arm)} · ${row.name}`;
    grouped.set(name, [...(grouped.get(name) ?? []), row]);
  }
  const mean = (values: (number | null)[]) => values.every(value => value !== null)
    ? values.reduce<number>((sum, value) => sum + (value ?? 0), 0) / values.length
    : null;
  const rows = [...grouped].map(([name, records]) => ({
    name, detail: `${records.length} replicates · ${records[0].detail}`,
    overall: {
      average_precision: mean(records.map(row => row.overall.average_precision)),
      balanced_accuracy: mean(records.map(row => row.overall.balanced_accuracy)),
    },
    gaps: {
      demographic_parity_difference: mean(records.map(row => row.gaps.demographic_parity_difference)),
      equal_opportunity_difference: mean(records.map(row => row.gaps.equal_opportunity_difference)),
      equalized_odds_difference: mean(records.map(row => row.gaps.equalized_odds_difference)),
    },
  }));
  return (
    <section className="panel result-panel">
      <div className="panel-heading"><h2>Original synthetic baseline</h2><p>Preserved v0.1 results, averaged across training replicates.</p></div>
      <MetricsTable title="Original synthetic baseline" rows={rows} />
    </section>
  );
}

const observedAudits = {
  recorded_sex: "Recorded sex",
  residence: "Area of residence",
  wealth_quintile: "Household wealth quintile",
} as const;
type ObservedAudit = keyof typeof observedAudits;
const observedGroupOrder: Record<ObservedAudit, string[]> = {
  recorded_sex: ["female", "male"],
  residence: ["Urban", "Rural"],
  wealth_quintile: ["Poorest", "Second", "Middle", "Fourth", "Richest"],
};

function opportunityGap(groups: Record<string, GroupMetrics>, minCases: number) {
  const rates = Object.entries(groups).flatMap(([group, metrics]) =>
    group !== "Unknown" && metrics.positives >= minCases && metrics.true_positive_rate !== null
      ? [metrics.true_positive_rate] : []);
  return rates.length >= 2 ? Math.max(...rates) - Math.min(...rates) : null;
}

function ObservedAuditPanel({ results }: { results: ObservedResults }) {
  const [method, setMethod] = useState(results.comparisons[0]?.method ?? "observed");
  const [audit, setAudit] = useState<ObservedAudit>("recorded_sex");
  const current = results.comparisons.find(row => row.method === method);
  const context = results.household_context;
  const enriched = context?.comparisons.find(row => row.method === method);
  const minCases = results.protocol.min_audit_cases ?? 5;
  if (!current) return null;

  const groups = (row: ObservedComparison) => audit === "recorded_sex" ? row.by_group : row.by_attribute?.[audit] ?? {};
  const baseGroups = groups(current);
  const ordered = observedGroupOrder[audit];
  const groupNames = [...ordered.filter(group => group in baseGroups), ...Object.keys(baseGroups).filter(group => !ordered.includes(group))];
  const inputs = [
    { name: "Current", groups: baseGroups },
    ...(enriched ? [{ name: "With context", groups: groups(enriched) }] : []),
  ];
  const found = (row: ObservedComparison) => Object.values(row.by_group).reduce((sum, group) => sum + (group.tp ?? 0), 0);
  const cases = Object.values(current.by_group).reduce((sum, group) => sum + group.positives, 0);

  return <section className="observed-audit">
    <div className="panel-heading">
      <h3>{enriched ? "What changed with household context?" : "Compare results across groups"}</h3>
      {enriched && <p>Both models used the same students, training method, and held-out survey groups.</p>}
    </div>
    <div className="field-grid">
      <label className="field">Training method
        <select value={method} onChange={event => setMethod(event.target.value)}>
          {results.comparisons.map(row => <option key={row.method} value={row.method}>{label(row.method)}</option>)}
        </select>
      </label>
      <label className="field">Compare results by
        <select value={audit} onChange={event => setAudit(event.target.value as ObservedAudit)}>
          {(Object.entries(observedAudits) as [ObservedAudit, string][]).filter(([id]) => id === "recorded_sex" || current.by_attribute?.[id])
            .map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </label>
    </div>
    {context && enriched && <>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Model results by feature set">
        <table>
          <thead><tr><th scope="col">Measure</th><th scope="col">Current inputs</th><th scope="col">With household context</th></tr></thead>
          <tbody>
            <tr><th scope="row">Non-attenders flagged</th><td>{count(found(current))} of {count(cases)}</td><td>{count(found(enriched))} of {count(cases)}</td></tr>
            <tr><th scope="row">Balanced accuracy</th><td>{percent(current.overall.balanced_accuracy)}</td><td>{percent(enriched.overall.balanced_accuracy)}</td></tr>
            <tr><th scope="row">Average precision</th><td>{score(current.overall.average_precision)}</td><td>{score(enriched.overall.average_precision)}</td></tr>
            <tr><th scope="row">Largest gap in non-attenders flagged<small>By {observedAudits[audit].toLowerCase()}</small></th>
              <td>{points(opportunityGap(baseGroups, minCases))}</td><td>{points(opportunityGap(groups(enriched), minCases))}</td></tr>
          </tbody>
        </table>
      </div>
      <p className="hint">The gap compares the highest and lowest share of non-attenders flagged across groups with at least {minCases} cases. Check the rates below to see how each group fared.</p>
    </>}
    <div className="table-scroll" tabIndex={0} role="region" aria-label={`Results by ${observedAudits[audit].toLowerCase()}`}>
      <table>
        <thead><tr><th scope="col">Group</th>{enriched && <th scope="col">Inputs</th>}
          <th scope="col">Survey records</th><th scope="col">Non-attendance cases</th>
          <th scope="col">Non-attenders flagged</th><th scope="col">False-alarm rate</th><th scope="col">Overall flag rate</th></tr></thead>
        <tbody>{groupNames.map(group => (
          <Fragment key={group}>
            {inputs.map(({ name, groups }) => {
              const stats = groups[group];
              return <tr key={name}>
                <th scope="row" className="capitalize">{group}</th>{enriched && <td>{name}</td>}
                <td>{count(stats.rows)}</td><td>{count(stats.positives)}</td>
                <td>{stats.positives < minCases ? "Too few cases" : percent(stats.true_positive_rate)}</td>
                <td>{stats.rows - stats.positives < minCases ? "Too few cases" : percent(stats.false_positive_rate)}</td>
                <td>{stats.rows < minCases ? "Too few cases" : percent(stats.selection_rate)}</td>
              </tr>;
            })}
          </Fragment>
        ))}</tbody>
      </table>
    </div>
    <p className="hint">The false-alarm rate is the share flagged among students who had attended. Rates based on fewer than {minCases} students with the relevant outcome are marked “Too few cases.” Small groups can still produce unstable rates.</p>
    {context && <HouseholdSource context={context} member={results.source} />}
  </section>;
}

export function ObservedTable({ results }: { results: ObservedResults }) {
  const baseline = results.comparisons.find(row => row.method === "observed");
  const toMethod = (row: ObservedResults["comparisons"][number]) => ({
    id: row.method, name: label(row.method), accuracy: row.overall.balanced_accuracy, groups: row.by_group,
  });
  const explanation = baseline && <ResultExplanation kind="observed" baseline={toMethod(baseline)}
    alternatives={results.comparisons.filter(row => row.method !== "observed").map(toMethod)} />;
  const positives = Object.values(results.cohort.counts).reduce((sum, group) => sum + group["1"], 0);
  return (
    <>
      <p className="reference-note">Model · {label(results.estimator ?? "logistic_regression")}</p>
      <p className="callout">The survey recorded {count(positives)} cases of non-attendance in this cohort. Each student was tested once, in a group kept apart from model training.</p>
      {results.comparisons.some(row => row.by_attribute) && <ObservedAuditPanel results={results} />}
      {!results.household_context && explanation}
      <details className="details technical-details">
        <summary>{results.household_context ? "Current-input results by training method" : "See all metrics and group counts"}</summary>
        {results.household_context && explanation}
        <p>{results.outcome}. Evaluation used {results.protocol.folds} sets of held-out survey clusters.</p>
        <ul className="cohort-counts">
          {Object.entries(results.cohort.counts).map(([group, values]) => (
            <li key={group}><strong className="capitalize">{group}</strong> {count(values["1"])} non-attending out of {count(values["0"] + values["1"])}</li>
          ))}
        </ul>
        <MetricsTable title="Observed MICS comparisons" observed rows={results.comparisons.map(row => ({
          name: label(row.method), detail: row.added_row_origin ? label(row.added_row_origin) : undefined, overall: row.overall,
          gaps: gaps(row.signed_gaps_male_minus_female), groups: row.by_group,
        }))} />
        <ul className="interpretation">{results.interpretation.map(note => <li key={note}>{note}</li>)}</ul>
      </details>
    </>
  );
}

const downloadLabels: Record<string, string> = {
  bundle: "Full run ZIP", script: "Replay script", ipynb: "Jupyter notebook", metrics: "Metrics JSON",
  audit: "Generation audit", manifest: "Provenance manifest", experiment: "Experiment settings", scenario: "Scenario card",
};
const downloadOrder = ["bundle", "notebook", "ipynb", "script", "experiment", "scenario", "metrics", "manifest", "audit"];
export function Downloads({ run }: { run: Extract<Run, { status: "complete" }> }) {
  const artifacts = run.artifacts ?? (run.kind === "simulation"
    ? { notebook: undefined, metrics: undefined, audit: undefined, manifest: undefined }
    : { notebook: undefined, metrics: undefined });
  const kinds = Object.keys(artifacts);
  const ordered = [...downloadOrder.filter(kind => kinds.includes(kind)), ...kinds.filter(kind => !downloadOrder.includes(kind))];
  return (
    <section className="panel result-panel">
      <div className="panel-heading"><h2>Downloads</h2>
        <p>{run.kind === "simulation"
          ? "The notebook bundle includes the replay script and settings for offline use."
          : run.results.household_context ? "Replay uses your authorised local MICS household-member and household files."
            : "Replay uses your authorised local MICS file."}</p>
      </div>
      <ul className="download-list">{ordered.map(kind => {
        const name = (artifacts as NonNullable<typeof run.artifacts>)[kind]?.filename;
        const title = kind === "notebook" ? (run.kind === "simulation" ? "Notebook bundle" : "Jupyter notebook") : downloadLabels[kind];
        return <li key={kind}><a href={`/api/runs/${run.id}/artifacts/${kind}`} download>{title ?? name ?? kind}</a></li>;
      })}</ul>
    </section>
  );
}
