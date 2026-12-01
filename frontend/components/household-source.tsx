import type { HouseholdProvenance, SurveySource } from "../lib/api";

export function HouseholdSource({ context, member }: { context: HouseholdProvenance; member?: SurveySource }) {
  return <details className="details technical-details">
    <summary>Data sources and provenance</summary>
    <p>Household records were matched within the Ghana MICS 2017/18 release using the survey cluster and household number.
      The file fingerprints identify the exact copies used.</p>
    <dl className="guide-plan source-fingerprints">
      {member && <div>
        <dt><a href={member.url}>MICS household-member source</a></dt>
        <dd><code>{member.sha256}</code></dd>
      </div>}
      <div>
        <dt><a href={context.source.url}>MICS household data dictionary</a></dt>
        <dd><code>{context.source.sha256}</code></dd>
      </div>
    </dl>
    <ul className="profile-notes">
      {context.fields.map(field => <li key={field.key}><strong>{field.name}</strong> · {field.source_field}. {field.description}</li>)}
      <li>{context.timing}</li>
    </ul>
  </details>;
}
