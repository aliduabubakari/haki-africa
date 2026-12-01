"use client";

import { useEffect, useState, type FormEvent } from "react";
import { errorMessage, post, type BackendContext, type Preview, type SimulationDesign } from "../lib/api";
import { count, percent } from "./results";

type Draft = Omit<SimulationDesign, "rows" | "female_share" | "female_rate" | "male_rate"> & {
  rows: string; female_share: string; female_rate: string; male_rate: string;
};
type NumericField = "rows" | "female_share" | "female_rate" | "male_rate";
const numberFields: { key: NumericField; label: string; min: number; max: number; step: number }[] = [
  { key: "rows", label: "Training records", min: 200, max: 5000, step: 1 },
  { key: "female_share", label: "Female share (%)", min: 5, max: 95, step: 0.1 },
  { key: "female_rate", label: "Female non-continuation (%)", min: 0, max: 80, step: 0.1 },
  { key: "male_rate", label: "Male non-continuation (%)", min: 0, max: 80, step: 0.1 },
];
const presets = {
  balanced: { rows: "1542", female_share: "50.4", female_rate: "10", male_rate: "10" },
  shift: { rows: "3000", female_share: "50", female_rate: "2", male_rate: "18" },
};
const initialDraft: Draft = {
  ...presets.balanced, estimator: "logistic_regression", fairness_objective: "explore",
  group_at_prediction: false, method: "recommend",
};

function designFrom(draft: Draft): SimulationDesign | null {
  for (const { key, min, max, step } of numberFields) {
    const value = Number(draft[key]);
    if (draft[key] === "" || !Number.isFinite(value) || value < min || value > max || (step === 1 && !Number.isInteger(value))) return null;
  }
  return {
    ...draft, rows: Number(draft.rows), female_share: Number(draft.female_share),
    female_rate: Number(draft.female_rate), male_rate: Number(draft.male_rate),
  };
}

export function CohortPreview({ preview, pending, message, beginner = false }: { preview: Preview | null; pending: boolean; message: string; beginner?: boolean }) {
  const groups = Object.entries(preview?.cells ?? {});
  const total = groups.reduce((sum, [, group]) => sum + group["0"] + group["1"], 0);
  const positives = groups.reduce((sum, [, group]) => sum + group["1"], 0);
  return (
    <aside className="panel preview">
      <div className="panel-heading"><h2>{beginner ? "Who is in the training data?" : "Cohort preview"}</h2><p aria-live="polite">
        {pending ? "Updating counts…" : message || (beginner ? "Simulated Ghana JHS 1 records" : "Simulated training rows")}
      </p></div>
      {preview && <>
        <div className="preview-total"><strong>{count(total)}</strong><span>training records</span></div>
        <div className="distribution">
          {groups.map(([group, values]) => {
            const size = values["0"] + values["1"];
            const rate = values["1"] / size;
            return <div key={group} className="distribution-row">
              <div><strong className="capitalize">{group}</strong><span>{count(size)} records</span></div>
              <div className="track" aria-hidden="true"><div style={{ width: percent(rate) }} /></div>
              <small>{count(values["1"])} {beginner ? "did not continue" : "non-continuation"} · {percent(rate)}</small>
            </div>;
          })}
        </div>
        <p className="preview-note">{count(positives)} {beginner ? "students did not continue" : "positive outcomes overall"} · {percent(positives / total)}</p>
      </>}
    </aside>
  );
}

export function Simulation({ step, context, submitting, onStep, onRun }: {
  step: 1 | 2;
  context: BackendContext | null;
  submitting: boolean;
  onStep: (step: 1 | 2) => void;
  onRun: (design: SimulationDesign) => void;
}) {
  const [draft, setDraft] = useState(initialDraft);
  const [preset, setPreset] = useState<keyof typeof presets | "custom">("balanced");
  const [review, setReview] = useState<{ key: string; data?: Preview; error?: string }>();
  const design = designFrom(draft);
  // A backend preview corresponds to exactly one design, including the method selection.
  const key = design ? JSON.stringify(design) : "";
  const preview = review?.data ?? null;
  const fresh = key !== "" && key === review?.key;
  const pending = key !== "" && !fresh;

  useEffect(() => {
    if (!key || !context) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const data = await post<Preview>("preview", JSON.parse(key), controller.signal);
        if (!controller.signal.aborted) setReview({ key, data });
      } catch (error) {
        if (!controller.signal.aborted) setReview(old => ({ key, data: old?.data, error: errorMessage(error) }));
      }
    }, 220);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [key, context]);

  const selected = preview?.methods.options.find(option => option.id === draft.method);
  const recommended = preview?.methods.options.find(option => option.id === preview.methods.recommended);
  const canRun = fresh && !!context && !review?.error && !!preview?.methods.selected.length && selected?.available !== false;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (step === 1 && design) onStep(2);
    if (step === 2 && design && canRun && !submitting) onRun(design);
  }

  return (
    <div className="workspace-grid">
      <form className="panel design-panel" onSubmit={submit}>
        {step === 1 ? <>
          <div className="panel-heading"><h2>Training cohort</h2>
            <p>{context?.scenario.title ?? "Ghana junior high school continuation"}</p>
          </div>
          <div className="panel-body">
            <label className="field">Cohort preset
              <select value={preset} onChange={event => {
                const value = event.target.value as typeof preset;
                setPreset(value);
                if (value !== "custom") setDraft(previous => ({ ...previous, ...presets[value] }));
              }}>
                <option value="balanced">Equal outcome rates</option>
                <option value="shift">Unequal outcome rates</option>
                <option value="custom">Custom</option>
              </select>
            </label>
            <div className="field-grid">
              {numberFields.map(({ key, label: title, min, max, step: increment }) => (
                <label key={key} className="field">{title}
                  <input type="number" min={min} max={max} step={increment} required value={draft[key]} onChange={event => {
                    setPreset("custom");
                    setDraft({ ...draft, [key]: event.target.value });
                  }} />
                </label>
              ))}
            </div>
            <p className="hint">{context?.scenario.outcome_definition ?? "The cohort defines the outcome and recorded-sex mix used for training."}</p>
          </div>
          <div className="panel-footer">
            <button type="button" className="button secondary" onClick={() => { setPreset("balanced"); setDraft(initialDraft); }}>Reset</button>
            <button type="submit" className="button primary" disabled={!design || !context}>Choose methods</button>
          </div>
        </> : <>
          <div className="panel-heading"><h2>Model and fairness methods</h2><p>Compare mitigation methods on the same held-out synthetic cohort.</p></div>
          <div className="panel-body">
            <div className="field-grid">
              <label className="field">Model
                <select value={draft.estimator} onChange={event => setDraft({ ...draft, estimator: event.target.value })}>
                  <option value="logistic_regression">Logistic regression</option><option value="random_forest">Random forest</option>
                </select>
              </label>
              <label className="field">Fairness objective
                <select value={draft.fairness_objective} onChange={event => setDraft({ ...draft, fairness_objective: event.target.value })}>
                  <option value="explore">Explore trade-offs</option><option value="demographic_parity">Demographic parity</option>
                  <option value="equal_opportunity">Equality of opportunity</option><option value="equalized_odds">Equalized odds</option>
                </select>
              </label>
            </div>
            <label className="check"><input type="checkbox" checked={draft.group_at_prediction}
              onChange={event => setDraft({ ...draft, group_at_prediction: event.target.checked })} />
              Recorded sex is available at prediction time
            </label>
            <label className="field">Methods to compare
              <select value={draft.method} onChange={event => setDraft({ ...draft, method: event.target.value })}>
                <option value="recommend">Recommended method + baseline</option><option value="all_eligible">All eligible methods</option>
                {preview?.methods.options.map(option => <option value={option.id} key={option.id} disabled={!option.available}>
                  {option.id === "none" ? "Baseline only" : option.label}
                </option>)}
              </select>
            </label>
            <div className="callout" aria-live="polite">
              {pending ? "Checking method requirements…" : review?.error ?? (preview
                ? <>{selected ? <strong>{selected.label}. </strong> : recommended && <strong>Suggested method · {recommended.label}. </strong>}
                  {selected ? selected.blocker ?? selected.description : preview.methods.reason}</>
                : "Confirm your cohort to check method requirements.")}
            </div>
            {preview && <details className="details">
              <summary>Method eligibility</summary>
              <ul className="method-list">{preview.methods.options.map(option => (
                <li key={option.id}><strong>{option.label}</strong><small>{option.stage} · {option.available ? "Eligible" : "Unavailable"}</small>
                  <span>{option.blocker ?? option.description}</span></li>
              ))}</ul>
            </details>}
          </div>
          <div className="panel-footer">
            <button type="button" className="button secondary" onClick={() => onStep(1)}>Back to cohort</button>
            <button type="submit" className="button primary" disabled={!canRun || submitting}>
              {submitting ? "Submitting…" : "Run experiment"}
            </button>
          </div>
        </>}
      </form>
      <CohortPreview preview={preview} pending={pending && !!context} message={review?.error ?? (key ? "" : "Enter valid cohort settings to see counts.")} />
    </div>
  );
}
