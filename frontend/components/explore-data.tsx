"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, errorMessage, post, type DatasetProfile } from "../lib/api";
import { guidedCohorts, isGuidedCohort, type GuidedCohort } from "../lib/guided-example";
import { HouseholdSource } from "./household-source";
import { FeatureProfiles, ProfileOverview } from "./profile-analysis";

type Dataset = GuidedCohort | "mics";
type Measure = "share" | "count";
const sections = { overview: "Overview", features: "Feature distributions", groups: "Group comparisons", household: "Household context" } as const;
type Section = keyof typeof sections;
const number = new Intl.NumberFormat("en");
const rate = new Intl.NumberFormat("en", { style: "percent", maximumFractionDigits: 2 });
const pretty = (group: string) => group.charAt(0).toUpperCase() + group.slice(1);
const ratio = (count: number, total: number) => total ? rate.format(count / total) : "Unavailable";

function GroupComposition({ profile }: { profile: DatasetProfile }) {
  const groups = Object.entries(profile.counts).map(([group, values]) => ({ group, total: values["0"] + values["1"] }));
  const total = groups.reduce((sum, group) => sum + group.total, 0);
  return <section className="panel result-panel">
    <div className="panel-heading"><h2>Who is represented?</h2><p>{profile.group_field} among {number.format(total)} eligible records.</p></div>
    <ul className="profile-bars">
      {groups.map(group => <li key={group.group}>
        <div className="rate-value"><span>{pretty(group.group)}</span><strong>{ratio(group.total, total)}</strong></div>
        <div className="rate-track" aria-hidden="true"><span style={{ width: total ? `${100 * group.total / total}%` : "0%" }} /></div>
        <small>{number.format(group.total)} of {number.format(total)} records</small>
      </li>)}
    </ul>
  </section>;
}

function OutcomeChart({ profile, measure, onMeasure }: { profile: DatasetProfile; measure: Measure; onMeasure: (measure: Measure) => void }) {
  const groups = Object.entries(profile.counts);
  const rows = groups.map(([group, values]) => ({ group, cases: values["1"], total: values["0"] + values["1"] }));
  const cases = rows.reduce((sum, group) => sum + group.cases, 0);
  const total = rows.reduce((sum, group) => sum + group.total, 0);
  const countScale = Math.max(300, Math.ceil(Math.max(...rows.map(group => group.cases)) / 100) * 100);
  const rateScale = Math.max(0.2, Math.ceil(Math.max(...rows.map(group => group.total ? group.cases / group.total : 0)) * 10) / 10);
  const observed = profile.row_origin === "observed_survey";

  return <section className="panel result-panel profile-chart">
    <div className="panel-heading split">
      <div><h2>{observed ? "Who had not attended?" : "Who did not continue?"}</h2>
        <p>{number.format(cases)} of {number.format(total)} {observed ? "respondents" : "simulated students"} · {ratio(cases, total)} overall</p>
      </div>
      <label className="field">Show
        <select value={measure} onChange={event => onMeasure(event.target.value === "count" ? "count" : "share")}>
          <option value="share">Share within each group</option>
          <option value="count">Number of cases</option>
        </select>
      </label>
    </div>
    <figure className="rate-chart profile-figure">
      <figcaption className="chart-caption">{profile.group_field} · {observed && "Unweighted · "}
        {measure === "share" ? `Bars show 0 to ${rate.format(rateScale)}` : `Bars show 0 to ${number.format(countScale)} cases`}
      </figcaption>
      <ul className="profile-bars" aria-live="polite">
        {rows.map(({ group, cases, total }) => (
          <li key={group}>
            <div className="rate-value"><span>{pretty(group)}</span><strong>{measure === "share" ? ratio(cases, total) : number.format(cases)}</strong></div>
            <div className="rate-track" aria-hidden="true">
              <span style={{ width: `${100 * (measure === "share" ? total ? cases / total / rateScale : 0 : cases / countScale)}%` }} />
            </div>
            <small>{number.format(cases)} of {number.format(total)} {observed ? "respondents" : "simulated students"}</small>
          </li>
        ))}
      </ul>
    </figure>
    {profile.weighted_rates && <details className="details technical-details">
      <summary>Survey-weighted estimates</summary>
      <p>These estimates use the survey weights to describe non-attendance. The counts above show the actual sample available to the experiment.</p>
      <ul className="profile-notes">
        {Object.entries(profile.weighted_rates).map(([group, value]) => <li key={group}>{pretty(group)} · {value === null ? "Unavailable" : rate.format(value)}</li>)}
      </ul>
    </details>}
  </section>;
}

function DatasetDetails({ profile }: { profile: DatasetProfile }) {
  const groups = Object.keys(profile.counts);
  const quality = profile.quality;
  const observed = profile.row_origin === "observed_survey";
  return <>
    <div className="workspace-grid profile-details">
      <section className="panel result-panel">
        <div className="panel-heading"><h2>Which fields are used?</h2></div>
        <dl className="guide-plan profile-plan">
          <div><dt>Possible outcomes</dt><dd>{profile.outcome_labels["0"]} / {profile.outcome_labels["1"]}</dd></div>
          <div><dt>Group comparison</dt><dd>{profile.group_field} · {groups.map(pretty).join(", ")}. {profile.group_use}</dd></div>
        </dl>
        <h3 className="profile-input-title">Model inputs</h3>
        <dl className="guide-plan">
          {profile.predictors.map(field => <div key={field.name}><dt>{field.name}</dt><dd>{field.description}</dd></div>)}
        </dl>
      </section>
      <section className="panel result-panel">
        <div className="panel-heading"><h2>Data coverage</h2><p>{observed ? "Counts for the eligible survey cohort before records are excluded." : "Coverage in this simulated training design."}</p></div>
        <dl className="profile-quality">
          <div><dt>Unknown recorded sex</dt><dd>{number.format(quality.unknown_group)}</dd></div>
          <div><dt>Unknown outcome</dt><dd>{number.format(quality.unknown_outcome)}</dd></div>
          <div><dt>Excluded from these group counts</dt><dd>{number.format(quality.excluded)}</dd></div>
        </dl>
        <ul className="profile-notes">{profile.notes.map(note => <li key={note}>{note}</li>)}</ul>
      </section>
    </div>
  </>;
}

function SplitSupport({ profile }: { profile: DatasetProfile }) {
  if (!profile.splits) return null;
  const groups = Object.keys(profile.counts);
  const test = profile.splits.parts.find(part => part.role === "test");
  return (
    <section className="panel result-panel">
      <div className="panel-heading"><h2>How many cases are available in each split?</h2><p>{profile.splits.description}</p></div>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Outcome counts by data split and recorded sex">
        <table>
          <thead><tr><th scope="col">Data split</th><th scope="col">Group</th>
            <th scope="col">{profile.outcome_labels["1"]}</th><th scope="col">{profile.outcome_labels["0"]}</th></tr></thead>
          <tbody>{profile.splits.parts.flatMap(part => groups.map(group => (
            <tr key={`${part.name}-${group}`}>
              <th scope="row">{part.name}</th><td>{pretty(group)}</td>
              <td>{part.counts[group] ? number.format(part.counts[group]["1"]) : "Unavailable"}</td>
              <td>{part.counts[group] ? number.format(part.counts[group]["0"]) : "Unavailable"}</td>
            </tr>
          )))}</tbody>
        </table>
      </div>
      {test && <p className="reference-note">
        {test.name} cases for the outcome of interest include {groups.map(group =>
          `${number.format(test.counts[group]?.["1"] ?? 0)} ${group} cases`).join(" and ")}.
        A single prediction can noticeably change a group’s rate when few cases are available.
      </p>}
    </section>
  );
}

function HouseholdProfile({ profile }: { profile: DatasetProfile }) {
  const context = profile.household_context;
  if (!context) return <section className="panel result-panel">
    <div className="panel-heading"><h2>Household context</h2>
      <p>{profile.household_context_error ?? "Connect the companion Ghana MICS household file to explore household size and internet access at home."}</p>
    </div>
  </section>;
  const { url, sha256, version } = profile.source;
  const member = url && sha256 ? { url, sha256, id: version } : undefined;
  return <>
    <section className="panel result-panel">
      <div className="panel-heading"><h2>Household context</h2>
        <p>Optional model inputs from the Ghana MICS 2017/18 household survey. {number.format(context.join.matched)} of {number.format(context.join.total)} student records matched a household.</p>
      </div>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Household field coverage">
        <table>
          <thead><tr><th scope="col">Field</th><th scope="col">Recorded</th><th scope="col">Missing</th></tr></thead>
          <tbody>{context.eda.fields.map(field => <tr key={field.key}>
            <th scope="row">{field.name}<small>{field.description}</small></th>
            <td>{number.format(field.present)}</td><td>{number.format(field.missing)}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <HouseholdSource context={context} member={member} />
    </section>
    <FeatureProfiles eda={context.eda} compare={false} groupField={profile.group_field} />
  </>;
}

export function ExploreData() {
  const params = useSearchParams();
  const choice = params.get("dataset");
  const dataset: Dataset = isGuidedCohort(choice) ? choice : "mics";
  const [request, setRequest] = useState<{ dataset: Dataset; profile?: DatasetProfile; error?: string }>();
  const [revision, retry] = useState(0);
  const selectedSection = params.get("section");
  const observed = dataset === "mics";
  const section: Section = selectedSection === "features" || selectedSection === "groups"
    || (selectedSection === "household" && observed) ? selectedSection : "overview";
  const [measure, setMeasure] = useState<Measure>("share");
  const current = request?.dataset === dataset ? request : undefined;
  const profile = current?.profile;

  useEffect(() => {
    const controller = new AbortController();
    const load = dataset === "mics"
      ? api<DatasetProfile>("datasets/mics-jhs1", { signal: controller.signal })
      : post<DatasetProfile>("datasets/simulated", guidedCohorts[dataset].design, controller.signal);
    load.then(
      profile => {
        if (!controller.signal.aborted) setRequest({
          dataset, profile, error: profile ? undefined : "Update the backend to load dataset profiles.",
        });
      },
      error => { if (!controller.signal.aborted) setRequest({ dataset, error: errorMessage(error) }); },
    );
    return () => controller.abort();
  }, [dataset, revision]);

  const example = dataset === "mics" ? null : guidedCohorts[dataset];
  const household = section === "household" ? profile?.household_context : null;
  const experiment = observed && profile?.source.sha256
    ? `/playground?view=observed&cohort=jhs1&profile=${profile.source.sha256}${household ? `&household=${household.source.sha256}` : ""}`
    : `/playground?cohort=${dataset}&step=data`;

  return <>
    <div className="profile-toolbar">
      <label className="field">Dataset
        <select value={dataset} onChange={event => {
          const value = event.target.value;
          if (value === "mics" || isGuidedCohort(value)) {
            setRequest(undefined);
            window.history.pushState(null, "", `/explore?dataset=${value}`);
          }
        }}>
          <option value="mics">Observed Ghana MICS · JHS 1</option>
          <optgroup label="Built-in simulation examples">
            {Object.entries(guidedCohorts).map(([id, option]) => <option key={id} value={id}>{option.title}</option>)}
          </optgroup>
        </select>
      </label>
      {profile?.experiment_available && (section !== "household" || household) && <Link className="button primary" href={experiment}>
        {example ? "Try this example" : household ? "Compare with household context" : "Use this dataset in an experiment"}
      </Link>}
    </div>
    {!current && <p className="callout" role="status">Loading dataset profile…</p>}
    {current?.error && <div className="callout connection" role="alert">
      <span>{current.error}</span><button type="button" className="button secondary" onClick={() => { setRequest(undefined); retry(value => value + 1); }}>Retry profile</button>
    </div>}
    {profile && <>
      <section className="panel result-panel">
        <div className="panel-heading">
          <p className="section-label">{example ? "Built-in simulation example" : "Observed survey"}</p>
          <h2>{example?.title ?? profile.source.name}</h2>
          <p>{example ? "Fictional students in their first year of junior high school in Ghana." : profile.population}</p>
        </div>
        <div className="profile-about">
          {example ? <>
            <p>In this example, we check in during the next school year to see which students are still in school.</p>
            <p className="hint">In the example’s training data, {example.design.female_rate}% of girls and {example.design.male_rate}% of boys did not continue by that date.</p>
          </> : <>
            <p>{profile.outcome}</p>
            <p className="hint">{profile.source.profile_basis === "local_audit" ? "Profile of your configured survey file." : "Bundled audit of the survey release."}
              {" "}{profile.source.url && <a href={profile.source.url}>View survey source</a>}
            </p>
          </>}
          {observed && !profile.experiment_available && <p className="hint">Configure a local Ghana MICS file to run an experiment on this dataset.</p>}
        </div>
      </section>
      <nav className="experiment-nav profile-sections" aria-label="Data exploration sections">
        {(Object.entries(sections) as [Section, string][]).filter(([name]) => observed || name !== "household").map(([name, label]) => (
          <button key={name} type="button" aria-pressed={section === name}
            onClick={() => window.history.pushState(null, "", `/explore?dataset=${dataset}&section=${name}`)}>{label}</button>
        ))}
      </nav>
      {!profile.eda && <p className="callout">
        {profile.source.profile_basis === "bundled_audit"
          ? "Connect the local survey file to view individual study records, feature distributions, and field-level completeness."
          : "This cohort has no usable records for a field-level profile."}
      </p>}
      {section === "overview" && <>
        {profile.eda && <ProfileOverview eda={profile.eda} observed={observed} />}
        <DatasetDetails profile={profile} />
      </>}
      {section === "household" && <HouseholdProfile profile={profile} />}
      {section === "features" && profile.eda && <FeatureProfiles key={dataset} eda={profile.eda} compare={false} groupField={profile.group_field} />}
      {section === "groups" && <>
        <GroupComposition profile={profile} />
        {profile.eda && <FeatureProfiles key={dataset} eda={profile.eda} compare groupField={profile.group_field} />}
        <OutcomeChart profile={profile} measure={measure} onMeasure={setMeasure} />
        <SplitSupport profile={profile} />
      </>}
    </>}
  </>;
}
