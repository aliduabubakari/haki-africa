"use client";

import { useState } from "react";
import type { GroupMetrics, Rates } from "../lib/api";

type Measure = keyof Rates;
export type ExplainedMethod = {
  id: string;
  name: string;
  accuracy: number | null;
  groups: Record<string, GroupMetrics>;
};

const formats = {
  simulation: { enough: "continued", outcome: "did not continue", origin: "Simulated test records" },
  observed: { enough: "were attending", outcome: "were not attending", origin: "Ghana MICS survey records" },
};
const asPercent = (value: number) => `${(value * 100).toFixed(1)}%`;
const asPoints = (value: number) => (value * 100).toFixed(1);
const recordCount = new Intl.NumberFormat("en");

const groupName = (group: string) => group === "female" ? "Female" : group === "male" ? "Male" : group;

function groupGap(groups: Record<string, GroupMetrics>, measure: Measure) {
  const values = Object.values(groups).map(row => row[measure]);
  return values.length >= 2 && values.every(value => value != null) ? Math.max(...values) - Math.min(...values) : null;
}

function gapSentence(before: number | null, after: number | null) {
  if (before == null || after == null) return "There aren’t enough examples in every group to compare this gap.";
  if (asPoints(before) === asPoints(after)) return `The group gap stayed at ${asPoints(before)} percentage points to one decimal place.`;
  return `The group gap ${after < before ? "narrowed" : "widened"} from ${asPoints(before)} to ${asPoints(after)} percentage points.`;
}

function largestChange(before: ExplainedMethod, after: ExplainedMethod, measure: Measure) {
  let biggest: { group: string; first: number; last: number; size: number } | undefined;
  for (const [group, metrics] of Object.entries(before.groups)) {
    const first = metrics[measure];
    const last = after.groups[group]?.[measure];
    if (first == null || last == null || asPercent(first) === asPercent(last)) continue;
    const size = Math.abs(last - first);
    if (!biggest || size > biggest.size) biggest = { group, first, last, size };
  }
  return biggest;
}

function rowCount(metrics: GroupMetrics, measure: Measure) {
  if (measure === "true_positive_rate") return metrics.positives;
  if (measure === "false_positive_rate") return metrics.rows - metrics.positives;
  return metrics.rows;
}

export function ResultExplanation({ baseline, alternatives, kind = "simulation" }: {
  baseline: ExplainedMethod;
  alternatives: ExplainedMethod[];
  kind?: keyof typeof formats;
}) {
  const [selectedId, setSelectedId] = useState(alternatives[0]?.id ?? "");
  const selected = alternatives.find(method => method.id === selectedId);
  const defaultMeasure = selected?.id === "post_demographic_parity" ? "selection_rate" : "true_positive_rate";
  const [choice, setChoice] = useState<Measure | null>(null);
  const measure = choice ?? defaultMeasure;
  const { enough, outcome, origin } = formats[kind];
  const metrics = {
    true_positive_rate: `Students who ${outcome}`,
    false_positive_rate: `Students who ${enough}`,
    selection_rate: "All students",
  };
  const names = [baseline, ...(selected ? [selected] : [])];
  const before = groupGap(baseline.groups, measure);
  const after = selected ? groupGap(selected.groups, measure) : null;
  const firstAccuracy = baseline.accuracy;
  const nextAccuracy = selected?.accuracy;
  const hasAccuracy = firstAccuracy != null && nextAccuracy != null;
  const otherMeasure = measure === "false_positive_rate" ? "true_positive_rate" : "false_positive_rate";
  const otherBefore = groupGap(baseline.groups, otherMeasure);
  const otherAfter = selected ? groupGap(selected.groups, otherMeasure) : null;
  const tradeoffGroup = selected ? largestChange(baseline, selected, otherMeasure) : undefined;
  const changedOther = otherBefore != null && otherAfter != null && asPoints(otherBefore) !== asPoints(otherAfter);

  return <section className="result-story" aria-label="Results explained">
    <div className="story-heading">
      <p className="section-label">{origin}</p>
      <h3>Who did the model flag?</h3>
      <p>A flag marks a student the model would identify for follow-up in this experiment.</p>
    </div>
    <div className="story-controls">
      {alternatives.length > 1 && <label className="field">Compare with
        <select value={selectedId} onChange={event => { setSelectedId(event.target.value); setChoice(null); }}>
          {alternatives.map(method => <option value={method.id} key={method.id}>{method.name}</option>)}
        </select>
      </label>}
      <label className="field">Look at flags among
        <select value={measure} onChange={event => setChoice(event.target.value as Measure)}>
          {Object.entries(metrics).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </label>
    </div>
    <figure className="rate-chart">
      <figcaption className="chart-caption">Share flagged by recorded sex · bars show 0 to 100%</figcaption>
      <div className="rate-columns">
        {names.map(method => <section key={method.id} className="rate-method" aria-label={method.name}>
          <h4>{method.name}</h4>
          <ul>{Object.entries(method.groups).map(([group, values]) => {
            const rate = values[measure];
            const rows = rowCount(values, measure);
            return <li key={group}>
              <div className="rate-value"><span>{groupName(group)}</span><strong>{rate == null ? "Unavailable" : asPercent(rate)}</strong></div>
              <div className="rate-track" aria-hidden="true">{rate != null && <span style={{ width: asPercent(rate) }} />}</div>
              <small>{recordCount.format(rows)} students in this group{rate == null && " · rate unavailable"}</small>
            </li>;
          })}</ul>
        </section>)}
      </div>
    </figure>
    <div className="story-takeaway" aria-live="polite">
      <h4>What this shows</h4>
      {selected ? <>
        <p><strong>{gapSentence(before, after)}</strong></p>
        {changedOther && <p>Among students who {otherMeasure === "false_positive_rate" ? enough : outcome}, the gap went from {asPoints(otherBefore)} to {asPoints(otherAfter)} percentage points.
          {tradeoffGroup && <> The share flagged in the {groupName(tradeoffGroup.group).toLowerCase()} group {tradeoffGroup.last > tradeoffGroup.first ? "rose" : "fell"} from {asPercent(tradeoffGroup.first)} to {asPercent(tradeoffGroup.last)}.</>}
        </p>}
        {hasAccuracy && <p>Balanced accuracy went from {asPercent(firstAccuracy)} to {asPercent(nextAccuracy)}. This score gives equal weight to getting each outcome right.</p>}
      </> : <p>{before == null ? "There aren’t enough examples in every group to calculate a gap." : `The flagging rates differ by ${asPoints(before)} percentage points.`} Add another method in a new run to see what changes.</p>}
      {kind === "observed" && <p>Look at the counts under each bar. A few students can noticeably change a rate when the group has few cases.</p>}
    </div>
  </section>;
}
