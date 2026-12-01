"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { errorMessage, post, type Preview, type SimulationDesign } from "../lib/api";
import { guidedCohorts, guidedMethod, guidedQuestion, type GuidedCohort } from "../lib/guided-example";
import { CohortPreview } from "./simulation";

const steps = ["Question", "Training data", "Review and run"] as const;
type Step = 0 | 1 | 2;
type Cohort = GuidedCohort;

export function Guided({ onRun, submitting, initialCohort, startWithData }: {
  onRun: (design: SimulationDesign) => void; submitting: boolean; initialCohort: Cohort; startWithData: boolean;
}) {
  const [step, setStep] = useState<Step>(startWithData ? 1 : 0);
  const [cohort, setCohort] = useState<Cohort>(initialCohort);
  const [response, setResponse] = useState<{ cohort: Cohort; preview?: Preview; error?: string }>();
  const [retry, setRetry] = useState(0);
  const title = useRef<HTMLHeadingElement>(null);
  const { design } = guidedCohorts[cohort];
  const current = response?.cohort === cohort ? response : undefined;
  const preview = current?.preview ?? null;
  const needsPreview = step > 0;
  const canRun = !!preview?.methods.options.find(option => option.id === guidedMethod)?.available
    && preview?.methods.selected.includes(guidedMethod);

  useEffect(() => {
    if (!needsPreview) return;
    const controller = new AbortController();
    post<Preview>("preview", design, controller.signal).then(
      result => { if (!controller.signal.aborted) setResponse({ cohort, preview: result }); },
      error => { if (!controller.signal.aborted) setResponse({ cohort, error: errorMessage(error) }); },
    );
    return () => controller.abort();
  }, [cohort, design, needsPreview, retry]);

  function moveTo(next: Step) {
    setStep(next);
    requestAnimationFrame(() => title.current?.focus());
  }

  return <>
    <ol className="guided-progress" aria-label="Guided example steps">
      {steps.map((name, index) => <li key={name}>
        <button type="button" disabled={index > step || submitting} onClick={() => moveTo(index as Step)}
          aria-current={index === step ? "step" : undefined}><span aria-hidden="true">{index + 1}</span>{name}</button>
      </li>)}
    </ol>
    <div className={step === 0 ? "guide-first" : "workspace-grid"}>
      <section className="panel guide-panel">
        <div className="panel-heading">
          <h2 tabIndex={-1} ref={title}>{step === 0 ? guidedQuestion : step === 1 ? "Choose the starting mix" : "Review what you’ll compare"}</h2>
          {step === 0 && <p>In this example, a model flags simulated Ghanaian junior high students who might need help staying in school.</p>}
          {step === 1 && <p>Choose what percentage of students in each group did not continue in school by the check-in next school year.</p>}
          {step === 2 && <p>Both methods use the same training data and are checked on the same separate test group.</p>}
        </div>
        <div className="panel-body">
          {step === 0 && <>
            <h3>Why start here?</h3>
            <p>Look only at students who did not continue. If the model flagged a much smaller share in one group, it may have missed more students in that group.</p>
            <p className="hint">Comparing those flagging rates is called <strong>equality of opportunity</strong>.</p>
          </>}
          {step === 1 && <><fieldset className="cohort-choices">
            <legend>Training data preset</legend>
            {(Object.entries(guidedCohorts) as [Cohort, typeof guidedCohorts[Cohort]][]).map(([id, option]) => (
              <label className="cohort-choice" key={id}>
                <input type="radio" name="guided-cohort" checked={cohort === id} onChange={() => { setResponse(undefined); setCohort(id); }} />
                <span><strong>{option.title}</strong><small>{option.design.female_rate}% did not continue in the female group, {option.design.male_rate}% in the male group.</small></span>
              </label>
            ))}
          </fieldset>
            <p className="hint"><Link href={`/explore?dataset=${cohort}`}>Explore this example dataset</Link></p>
          </>}
          {step === 2 && <dl className="guide-plan">
            <div><dt>Without an adjustment</dt><dd>A logistic regression model flags students using one cutoff for both groups.</dd></div>
            <div><dt>With the adjustment</dt><dd>The model can use different cutoffs by recorded sex to try to find a similar share of students who did not continue in each group.</dd></div>
            <div><dt>What to look for</dt><dd>Check whether the gap narrowed and whether more students who continued were also flagged.</dd></div>
          </dl>}
          {step !== 0 && current?.error && <div className="callout connection" role="alert">
            <span>{current.error}</span><button className="button secondary" type="button" onClick={() => { setResponse(undefined); setRetry(value => value + 1); }}>Retry data check</button>
          </div>}
          {step !== 0 && preview && !canRun && <p className="callout" role="alert">
            This example’s adjustment is unavailable with these settings. Choose another training preset or use the custom experiment.
          </p>}
        </div>
        <div className="panel-footer">
          {step > 0 && <button className="button secondary" type="button" disabled={submitting} onClick={() => moveTo((step - 1) as Step)}>Back</button>}
          {step < 2
            ? <button className="button primary" type="button" disabled={step === 1 && !canRun} onClick={() => moveTo((step + 1) as Step)}>
              {step === 0 ? "Choose training data" : "Review experiment"}
            </button>
            : <button className="button primary" type="button" disabled={submitting || !canRun} onClick={() => onRun(design)}>
              {submitting ? "Starting…" : "Run guided example"}
            </button>}
        </div>
      </section>
      {step !== 0 && <CohortPreview beginner preview={preview} pending={!current} message={current?.error ? "Preview unavailable." : ""} />}
    </div>
  </>;
}
