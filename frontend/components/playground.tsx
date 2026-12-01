"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, errorMessage, post, type BackendContext, type ObservedDesign, type Run, type RunKind, type RunSummary, type SimulationDesign } from "../lib/api";
import { Baseline, Downloads, ObservedTable, SimulationTable } from "./results";
import { Simulation } from "./simulation";
import { Guided } from "./guided";
import { Shell } from "./shell";
import { exampleResult } from "../lib/example-result";

type View = "guide" | "example" | "custom" | "observed" | "history" | "baseline" | "results";
const views: Record<View, { title: string; description: string }> = {
  guide: { title: "Guided example", description: "Follow a school support experiment from question to results." },
  example: { title: "Example results", description: "A completed run of the guided example using simulated records." },
  custom: { title: "Custom experiment", description: "Choose your training data, model, and the methods you want to compare." },
  observed: { title: "Ghana MICS survey", description: "Compare training methods using real survey records from Ghana." },
  history: { title: "Run history", description: "Reopen your experiments and download their results." },
  baseline: { title: "Original reference results", description: "View the preserved results from the first synthetic experiment." },
  results: { title: "Experiment results", description: "See who was flagged and what changed when you compared methods." },
};
const experimentPaths = [
  { href: "/playground", view: "guide", label: "Guided example" },
  { href: "/playground?view=custom", view: "custom", label: "Custom experiment" },
  { href: "/playground?view=observed", view: "observed", label: "Ghana MICS survey" },
] as const;

const runIdPattern = /^(?:[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})$/;
const historySize = 20;
const kindLabel = { simulation: "Synthetic experiment", observed: "Observed MICS comparison" };
const statusLabel = { queued: "Queued", running: "Running", complete: "Complete", failed: "Failed" };
const shortId = (id: string) => id.slice(0, 8);

function ObservedForm({ context, submitting, onRun }: {
  context: BackendContext | null; submitting: boolean; onRun: (design: ObservedDesign) => void;
}) {
  const [cohort, setCohort] = useState("jhs1");
  const [target, setTarget] = useState("10");
  const [ctgan, setCtgan] = useState(false);
  const enabled = !!context?.observed_run_enabled;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (enabled && !submitting) onRun({ cohort, target_percent: Number(target), ctgan: ctgan && !!context?.observed_ctgan_enabled });
  }

  return <>
    <form className="panel result-panel" onSubmit={submit}>
      <div className="panel-heading"><h2>Observed survey benchmark</h2>
        <p>See how different ways of training the model perform on a separate set of survey records.</p>
      </div>
      {enabled ? <>
        <div className="panel-body">
          <div className="field-grid">
            <label className="field">Prior junior high school grade
              <select value={cohort} onChange={event => setCohort(event.target.value)}><option value="jhs1">JHS 1</option><option value="jhs12">JHS 1–2</option></select>
            </label>
            <label className="field">Target share of non-attendance in training (%)
              <input type="number" min={5} max={40} step={0.1} required value={target} onChange={event => setTarget(event.target.value)} />
            </label>
          </div>
          <label className="check"><input type="checkbox" checked={ctgan && !!context?.observed_ctgan_enabled}
            disabled={!context?.observed_ctgan_enabled} onChange={event => setCtgan(event.target.checked)} />
            Include CTGAN
          </label>
          {!context?.observed_ctgan_enabled && <p className="hint">CTGAN is unavailable in this installation. You can still compare the other training methods.</p>}
        </div>
        <div className="panel-footer">
          <button type="submit" className="button primary" disabled={submitting}>{submitting ? "Submitting…" : "Run observed benchmark"}</button>
        </div>
      </> : <p className="callout panel-body">
        {context ? "Configure a local Ghana MICS file to enable new observed runs." : "Waiting for backend configuration."}
      </p>}
    </form>
    {context?.observed && <section className="panel result-panel">
      <div className="panel-heading"><h2>Saved observed reference</h2></div>
      <ObservedTable results={context.observed} />
    </section>}
  </>;
}

function RunHistory({ onOpen }: { onOpen: (id: string) => void }) {
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [page, setPage] = useState<{ runs?: RunSummary[]; error?: string; offset: number; revision: number }>();
  const current = page?.offset === offset && page?.revision === revision ? page : null;

  useEffect(() => {
    const controller = new AbortController();
    api<{ runs: RunSummary[] }>(`runs?limit=${historySize + 1}&offset=${offset}`, { signal: controller.signal }).then(
      result => { if (!controller.signal.aborted) setPage({ runs: result.runs, offset, revision }); },
      error => { if (!controller.signal.aborted) setPage({ error: errorMessage(error), offset, revision }); },
    );
    return () => controller.abort();
  }, [offset, revision]);

  return <section className="panel result-panel">
    <div className="panel-heading split"><div><h2>Saved runs</h2><p>Open a completed experiment or check a run in progress.</p></div>
      <button type="button" className="button secondary" onClick={() => setRevision(value => value + 1)}>Refresh</button></div>
    {!current && <p className="callout" role="status">Loading runs…</p>}
    {current?.error && <p className="callout" role="alert">{current.error}</p>}
    {current?.runs?.length === 0 && <p className="callout">No runs on this page.</p>}
    {!!current?.runs?.length && <div className="table-scroll" tabIndex={0} role="region" aria-label="Saved runs">
      <table>
        <thead><tr><th scope="col">Run</th><th scope="col">Created</th><th scope="col">Status</th></tr></thead>
        <tbody>{current.runs.slice(0, historySize).map(run => <tr key={run.id}>
          <th scope="row"><button className="link-button" type="button" onClick={() => onOpen(run.id)}>{kindLabel[run.kind]} · {shortId(run.id)}</button></th>
          <td>{new Date(run.created * 1000).toLocaleString()}</td>
          <td>{statusLabel[run.status]}</td>
        </tr>)}</tbody>
      </table>
    </div>}
    {(offset > 0 || (current?.runs?.length ?? 0) > historySize) && <div className="panel-footer">
      <button type="button" className="button secondary" disabled={offset === 0} onClick={() => setOffset(value => value - historySize)}>Previous page</button>
      <button type="button" className="button secondary" disabled={(current?.runs?.length ?? 0) <= historySize}
        onClick={() => setOffset(value => value + historySize)}>Next page</button>
    </div>}
  </section>;
}

function CompareRun({ run }: { run: Extract<Run, { status: "complete"; kind: "simulation" }> }) {
  const [comparisonId, setComparisonId] = useState("");
  const [others, setOthers] = useState<RunSummary[]>([]);
  const [error, setError] = useState("");
  const [result, setResult] = useState<{ id: string; run: Run }>();
  const [lookupError, setLookupError] = useState<{ id: string; detail: string }>();
  const other = result?.id === comparisonId ? result.run : null;
  const fingerprint = run.results.comparisons[0]?.test_fingerprint;
  const comparable = !!fingerprint && other?.status === "complete" && other.kind === "simulation"
    && other.results.comparisons.length > 0
    && [...run.results.comparisons, ...other.results.comparisons].every(row => row.test_fingerprint === fingerprint);

  useEffect(() => {
    const controller = new AbortController();
    api<{ runs: RunSummary[] }>("runs?limit=100", { signal: controller.signal }).then(
      data => { if (!controller.signal.aborted) setOthers(data.runs.filter(item => item.kind === "simulation" && item.status === "complete" && item.id !== run.id)); },
      failure => { if (!controller.signal.aborted) setError(errorMessage(failure)); },
    );
    return () => controller.abort();
  }, [run.id]);

  useEffect(() => {
    if (!comparisonId) return;
    const controller = new AbortController();
    api<Run>(`runs/${comparisonId}`, { signal: controller.signal }).then(
      data => { if (!controller.signal.aborted) setResult({ id: comparisonId, run: data }); },
      failure => { if (!controller.signal.aborted) setLookupError({ id: comparisonId, detail: errorMessage(failure) }); },
    );
    return () => controller.abort();
  }, [comparisonId]);

  return <section className="panel result-panel">
    <div className="panel-heading"><h2>Compare a saved experiment</h2>
      <p>Use a second run to compare models or training designs on a matching test cohort.</p></div>
    {error ? <p className="callout" role="alert">{error}</p> : others.length ? <>
      <label className="field">Recent completed runs
        <select value={comparisonId} onChange={event => {
          setResult(undefined);
          setLookupError(undefined);
          setComparisonId(event.target.value);
        }}>
          <option value="">Select a run</option>
          {others.map(item => <option value={item.id} key={item.id}>{shortId(item.id)} · {new Date(item.created * 1000).toLocaleString()}</option>)}
        </select>
      </label>
      {comparisonId && !other && (lookupError?.id === comparisonId
        ? <p role="alert" className="callout">{lookupError.detail}</p>
        : <p role="status" className="callout">Loading comparison…</p>)}
      {other && (!comparable
        ? <p className="callout">These runs use different test cohorts. Open each run separately to review its results.</p>
        : <><p className="callout">Matched held-out synthetic test cohort · {shortId(other.id)}</p>
          <SimulationTable title="Saved comparison results" results={other.results} /></>)}
    </> : <p className="callout">Complete a second synthetic experiment to compare runs.</p>}
  </section>;
}

export function Playground() {
  const params = useSearchParams();
  const rawId = params.get("run");
  const runId = rawId && runIdPattern.test(rawId) ? rawId.replaceAll("-", "") : null;
  const requestedView = params.get("view");
  const view: View = runId ? "results"
    : requestedView === "example" || requestedView === "custom" || requestedView === "observed"
      || requestedView === "history" || requestedView === "baseline" ? requestedView : "guide";
  const [step, setStep] = useState<1 | 2>(1);
  const [context, setContext] = useState<BackendContext | null>(null);
  const [contextError, setContextError] = useState("");
  const [contextRevision, setContextRevision] = useState(0);
  const [loadedRun, setLoadedRun] = useState<Run>();
  const [lookupError, setLookupError] = useState<{ id: string; message: string }>();
  const [pollRevision, setPollRevision] = useState(0);
  const [submission, setSubmission] = useState<{ view: View; state: "pending" | "failed"; message?: string }>();
  const submissionLock = useRef(false);
  const heading = useRef<HTMLHeadingElement>(null);

  const run = loadedRun?.id === runId ? loadedRun : undefined;
  const issue = lookupError?.id === runId ? lookupError.message : null;
  const needsContext = view === "custom" || view === "observed" || view === "baseline";
  const submitting = submission?.state === "pending";

  useEffect(() => {
    if (!needsContext) return;
    const controller = new AbortController();
    api<BackendContext>("context", { signal: controller.signal }).then(
      data => { if (!controller.signal.aborted) { setContext(data); setContextError(""); } },
      error => { if (!controller.signal.aborted) setContextError(errorMessage(error)); },
    );
    return () => controller.abort();
  }, [needsContext, contextRevision]);

  useEffect(() => {
    if (!runId) return;
    const id = runId;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function check() {
      try {
        const data = await api<Run>(`runs/${id}`, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setLoadedRun(data);
        setLookupError(undefined);
        if (data.status === "queued" || data.status === "running") timer = setTimeout(check, 1100);
      } catch (error) {
        if (!controller.signal.aborted) setLookupError({ id, message: errorMessage(error) });
      }
    }
    void check();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [runId, pollRevision]);

  function openRun(id: string) {
    window.history.pushState(null, "", `/playground?run=${id}`);
    requestAnimationFrame(() => { heading.current?.focus(); window.scrollTo({ top: 0 }); });
  }

  async function submit(kind: RunKind, design: SimulationDesign | ObservedDesign) {
    if (submissionLock.current) return;
    submissionLock.current = true;
    setSubmission({ view, state: "pending" });
    try {
      const queued = await post<{ id: string; status: "queued" }>(kind === "simulation" ? "runs" : "observed-runs", design);
      setSubmission(undefined);
      openRun(queued.id);
    } catch (error) {
      setSubmission({ view, state: "failed", message: errorMessage(error) });
    } finally {
      submissionLock.current = false;
    }
  }

  function goToStep(next: 1 | 2) {
    setStep(next);
    requestAnimationFrame(() => { heading.current?.focus(); window.scrollTo({ top: 0 }); });
  }

  return <Shell active={view === "history" ? "history" : "playground"}>
    <div className="intro">
      <h1 ref={heading} tabIndex={-1}>{views[view].title}</h1>
      <p>{views[view].description}</p>
    </div>
    {(view === "guide" || view === "custom" || view === "observed") && <nav className="experiment-nav" aria-label="Ways to experiment">
      {experimentPaths.map(item => <Link key={item.view} href={item.href} aria-current={view === item.view ? "page" : undefined}>{item.label}</Link>)}
    </nav>}
    {needsContext && contextError && <div className="callout connection" role="alert">
      <span>{contextError}</span>
      <button type="button" className="button secondary" onClick={() => { setContextError(""); setContextRevision(value => value + 1); }}>Retry connection</button>
    </div>}
    {view === "history" && <RunHistory onOpen={openRun} />}
    {view === "guide" && <Guided submitting={submitting} onRun={design => void submit("simulation", design)} />}
    {view === "example" && <>
      <section className="panel result-panel">
        <div className="panel-heading"><h2>Finding students who might need support</h2>
          <p>Logistic regression · 3,000 simulated training records · Different starting rates</p>
        </div>
        <SimulationTable title="Example experiment results" results={exampleResult} explain />
      </section>
      <Link href="/playground" className="button primary">Try the guided example</Link>
    </>}
    {view === "custom" && <nav className="steps" aria-label="Experiment steps">
      {(["Training data", "Model and methods"] as const).map((text, index) => {
        const target = (index + 1) as 1 | 2;
        return <button type="button" key={text} aria-current={step === target ? "step" : undefined} onClick={() => goToStep(target)}>
          <span>{target}</span>{text}</button>;
      })}
    </nav>}
    <div hidden={view !== "custom"}>
      <Simulation step={step} context={view === "custom" ? context : null} onStep={goToStep}
        submitting={submitting} onRun={design => void submit("simulation", design)} />
    </div>
    <div hidden={view !== "observed"}>
      <ObservedForm context={context} submitting={submitting} onRun={design => void submit("observed", design)} />
    </div>
    {submission?.view === view && submission.state === "failed" && <p className="callout" role="alert">{submission.message}</p>}
    {view === "baseline" && (context ? <Baseline results={context.baseline} /> : !contextError && <p role="status">Loading reference results…</p>)}
    {view === "results" && runId && <>
      <section className="panel result-panel">
        <div className="panel-heading"><h2>{run ? kindLabel[run.kind] : "Saved run"}</h2><p>Run {shortId(runId)}</p></div>
        {issue ? <div className="callout connection" role="alert">
          <span>{issue}</span><button type="button" className="button secondary" onClick={() => {
            setLookupError(undefined); setPollRevision(value => value + 1);
          }}>Retry status</button>
        </div> : run?.status === "failed" ? <p className="callout" role="alert">{run.detail ?? "This run failed."}</p>
          : run?.status !== "complete" ? <p className="callout" role="status">
            {run?.status === "running" ? "Running · training the model and checking its results…" : run?.status === "queued" ? "Queued · waiting for a worker…" : "Loading saved run…"}
          </p> : run.kind === "simulation"
            ? <><SimulationTable key={run.id} title="Current experiment results" results={run.results} explain />
              <p className="reference-note">{run.baseline_comparable
                ? "This run uses the same simulated test records as the original reference."
                : "This run uses different simulated test records from the original reference."}
                {" "}<Link href="/playground?view=baseline">View original reference results</Link>.
              </p></>
            : <ObservedTable key={run.id} results={run.results} />}
      </section>
      {run?.status === "complete" && <Downloads run={run} />}
      {run?.status === "complete" && run.kind === "simulation" && <CompareRun run={run} key={run.id} />}
      <div className="action-row">
        <Link className="button secondary" href="/playground">Start a guided example</Link>
        <Link className="button secondary" href="/playground?view=history">Open run history</Link>
      </div>
    </>}
    {view === "custom" && <p className="reference-note"><Link href="/playground?view=baseline">View the original synthetic reference results</Link></p>}
  </Shell>;
}
