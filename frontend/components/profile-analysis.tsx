"use client";

import { useRef, useState } from "react";
import type { DistributionBin, ProfileField, StudyValue, TabularProfile } from "../lib/api";

const number = new Intl.NumberFormat("en", { maximumFractionDigits: 2 });
const rate = new Intl.NumberFormat("en", { style: "percent", maximumFractionDigits: 2 });
const groupName = (group: string) => group.charAt(0).toUpperCase() + group.slice(1);
const ratio = (count: number, total: number) => total ? rate.format(count / total) : "Unavailable";

function displayValue(field: ProfileField, value: StudyValue) {
  if (value === null) return "Missing";
  if (typeof value === "number") {
    if (field.unit === "percent") return rate.format(value);
    return field.unit ? `${number.format(value)} ${field.unit}` : number.format(value);
  }
  return field.levels?.[value] ?? groupName(value);
}

function binLabel(field: ProfileField, bin: DistributionBin) {
  if (bin.value !== undefined) return displayValue(field, bin.value);
  if (bin.lower === undefined || bin.upper === undefined) return "Unavailable";
  const lower = displayValue(field, bin.lower);
  const upper = displayValue(field, bin.upper);
  return lower === upper ? lower : `${lower}–${upper}`;
}

export function ProfileOverview({ eda, observed }: { eda: TabularProfile; observed: boolean }) {
  return <>
    <section className="panel result-panel">
      <div className="panel-heading"><h2>First five records</h2>
        <p>{observed ? "Study fields from your local survey cohort. Household, cluster, and respondent identifiers are omitted."
          : "Records in the order they appear in the generated training data."}</p>
      </div>
      {eda.first_records.length ? <div className="table-scroll" tabIndex={0} role="region" aria-label="First five dataset records">
        <table className="profile-records">
          <thead><tr><th scope="col">Row</th>{eda.fields.map(field => <th scope="col" key={field.key}>
            {field.name}{field.role !== "feature" && <small>{field.role === "group" ? "Group comparison" : "Outcome"}</small>}
          </th>)}</tr></thead>
          <tbody>{eda.first_records.map((record, index) => <tr key={index}>
            <th scope="row">{index + 1}</th>{eda.fields.map(field => {
              const value = record[field.key] ?? null;
              return <td key={field.key} className={value === null ? "missing-value" : undefined}>{displayValue(field, value)}</td>;
            })}
          </tr>)}</tbody>
        </table>
      </div> : <p className="reference-note">There are no records in this cohort.</p>}
    </section>
    <section className="panel result-panel">
      <div className="panel-heading"><h2>Data health</h2><p>Completeness across the study fields in the {observed ? "eligible model cohort" : "simulated training data"}.</p></div>
      <dl className="eda-summary">
        <div><dt>Records</dt><dd>{number.format(eda.row_count)}</dd></div>
        <div><dt>Study fields</dt><dd>{number.format(eda.fields.length)}</dd></div>
        <div><dt>Records with a missing field</dt><dd>{number.format(eda.rows_with_missing)} <small>({ratio(eda.rows_with_missing, eda.row_count)})</small></dd></div>
      </dl>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Completeness by field">
        <table>
          <thead><tr><th scope="col">Field</th><th scope="col">Present</th><th scope="col">Missing</th><th scope="col">Missing share</th><th scope="col">Distinct values</th></tr></thead>
          <tbody>{eda.fields.map(field => <tr key={field.key}>
            <th scope="row">{field.name}</th><td>{number.format(field.present)}</td>
            <td>{number.format(field.missing)}</td><td>{ratio(field.missing, eda.row_count)}</td><td>{number.format(field.distinct)}</td>
          </tr>)}</tbody>
        </table>
      </div>
    </section>
  </>;
}

function FeatureChart({ field, compare }: { field: ProfileField; compare: boolean }) {
  const groups = Object.entries(field.groups);
  if (!field.distribution.length) return <p className="reference-note">This field has no recorded values to chart.</p>;
  return <figure className="rate-chart profile-figure">
    <figcaption className="chart-caption">{compare ? "Share of recorded values within each group" : "Share of all recorded values"} · Bars show 0 to 100%</figcaption>
    <ul className="profile-bars feature-bars">
      {field.distribution.map((bin, index) => <li key={index}>
        <strong className="feature-bin-label">{binLabel(field, bin)}</strong>
        {(compare ? groups.map(([group, stats]) => ({ name: groupName(group), count: bin.by_group[group] ?? 0, total: stats.present }))
          : [{ name: "", count: bin.count, total: field.present }]).map(row => (
          <div className="feature-bar" key={row.name}>
            <div className="rate-value"><span>{row.name}</span><strong>{ratio(row.count, row.total)}</strong></div>
            <div className="rate-track" aria-hidden="true"><span style={{ width: row.total ? `${100 * row.count / row.total}%` : "0%" }} /></div>
            <small>{number.format(row.count)} of {number.format(row.total)} recorded values</small>
          </div>
        ))}
      </li>)}
    </ul>
  </figure>;
}

function largestGap(field: ProfileField) {
  let result: { bin: DistributionBin; gap: number; groups: string[] } | null = null;
  const groups = Object.entries(field.groups).filter(([, stats]) => stats.present > 0);
  if (groups.length < 2) return null;
  for (const bin of field.distribution) {
    const shares = groups.map(([name, stats]) => ({ name, share: (bin.by_group[name] ?? 0) / stats.present }));
    shares.sort((a, b) => a.share - b.share);
    const low = shares[0];
    const high = shares[shares.length - 1];
    const gap = high.share - low.share;
    if (!result || gap > result.gap) result = { bin, gap, groups: [low.name, high.name] };
  }
  return result;
}

const points = new Intl.NumberFormat("en", { maximumFractionDigits: 1 });

export function FeatureProfiles({ eda, compare, groupField }: { eda: TabularProfile; compare: boolean; groupField: string }) {
  const features = eda.fields.filter(field => field.role === "feature");
  const [selected, setSelected] = useState("");
  const chartHeading = useRef<HTMLHeadingElement>(null);
  const field = features.find(item => item.key === selected) ?? features[0];
  const ranked = compare ? features.map(field => ({ field, result: largestGap(field) }))
    .sort((a, b) => (b.result?.gap ?? -1) - (a.result?.gap ?? -1)) : [];
  if (!field) return <p className="callout">There are no model inputs to profile for this dataset.</p>;

  return <>
    {compare && <section className="panel result-panel">
      <div className="panel-heading"><h2>Which inputs differ most across groups?</h2>
        <p>For each input, the table shows the largest gap in the share of recorded values in a category or range. Use these differences to decide what to investigate. The experiment measures how the model performs across groups.</p>
      </div>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Feature distribution gaps">
        <table>
          <thead><tr><th scope="col">Model input</th><th scope="col">Category or range</th><th scope="col">Largest group gap</th></tr></thead>
          <tbody>{ranked.map(({ field, result }) => <tr key={field.key}>
            <th scope="row"><button className="link-button" type="button" onClick={() => {
              setSelected(field.key);
              requestAnimationFrame(() => { chartHeading.current?.focus(); chartHeading.current?.scrollIntoView({ block: "start" }); });
            }}>{field.name}</button></th>
            <td>{result && result.gap > 0 ? binLabel(field, result.bin) : "—"}</td>
            <td>{result ? `${points.format(result.gap * 100)} percentage points` : "Unavailable"}
              {result && result.gap > 0 && <small>{result.groups.map(groupName).join(" and ")}</small>}
            </td>
          </tr>)}</tbody>
        </table>
      </div>
    </section>}
    <section className="panel result-panel">
      <div className="panel-heading split profile-feature-heading">
        <div><h2 ref={chartHeading} tabIndex={-1}>{compare ? `Feature distribution by ${groupField.toLowerCase()}` : "Feature distributions"}</h2><p>{field.description}</p></div>
        <label className="field">Model input
          <select value={field.key} onChange={event => setSelected(event.target.value)}>{features.map(item => <option key={item.key} value={item.key}>{item.name}</option>)}</select>
        </label>
      </div>
      {field.summary && <dl className="eda-summary">
        <div><dt>Minimum</dt><dd>{displayValue(field, field.summary.minimum)}</dd></div>
        <div><dt>Median</dt><dd>{displayValue(field, field.summary.median)}</dd></div>
        <div><dt>Maximum</dt><dd>{displayValue(field, field.summary.maximum)}</dd></div>
      </dl>}
      <FeatureChart field={field} compare={compare} />
      {compare
        ? <p className="reference-note">Missing values by group · {Object.entries(field.groups).map(([group, stats]) =>
          `${groupName(group)} ${number.format(stats.missing)} of ${number.format(stats.total)} (${ratio(stats.missing, stats.total)})`).join(" · ")}</p>
        : <p className="reference-note">{number.format(field.present)} recorded values · {number.format(field.missing)} missing</p>}
    </section>
  </>;
}
