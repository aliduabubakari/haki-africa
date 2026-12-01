import Link from "next/link";
import { redirect } from "next/navigation";
import { Shell } from "../components/shell";
import { exampleResult } from "../lib/example-result";

export default async function Page({ searchParams }: { searchParams: Promise<{ run?: string | string[] }> }) {
  const { run } = await searchParams;
  if (typeof run === "string" && run) redirect(`/playground?run=${encodeURIComponent(run)}`);
  const [original, adjusted] = exampleResult.comparisons;
  const comparison = [original, adjusted].map(row => (100 * row.fairness_differences.equal_opportunity_difference).toFixed(1));

  const scale = Math.max(5, Math.ceil(Math.max(...comparison.map(Number))));

  return <Shell active="home">
    <section className="home-hero">
      <div>
        <p className="section-label">Ghana · Junior high school</p>
        <h1>Explore fairness in school support.</h1>
        <p className="hero-description">Try a what-if experiment to see which students a model flags for support, and how changing its decisions affects different groups.</p>
        <div className="action-row">
          <Link className="button primary" href="/playground">Try a guided example</Link>
          <Link className="button secondary" href="/playground?view=example">View example results</Link>
        </div>
      </div>
      <figure className="home-preview">
        <figcaption>
          <p className="section-label">From the guided example · Simulated data</p>
          <h2>How far apart were the groups?</h2>
          <p>Gap in the share flagged among students who did not continue.</p>
        </figcaption>
        <div className="home-preview-values">
          {comparison.map((value, index) => <div key={index}>
            <span>{index === 0 ? "Before adjustment" : "After adjustment"}</span>
            <strong>{value} <small>points</small></strong>
            <div className="home-meter" aria-hidden="true"><span style={{ width: `${100 * Number(value) / scale}%` }} /></div>
          </div>)}
        </div>
        <p className="chart-caption">Scale: 0 to {scale} percentage points</p>
        <p className="home-preview-note">A smaller gap can still come with more flags for students who continued.</p>
      </figure>
    </section>
    <section className="home-paths" aria-label="Other ways to explore">
      <Link href="/playground?view=custom">
        <h2>Design your own experiment</h2>
        <p>Choose the student mix, model, and fairness methods you want to compare.</p>
      </Link>
      <Link href="/playground?view=observed">
        <h2>Explore the Ghana MICS survey</h2>
        <p>Compare ways of training on real survey data when a local MICS file is configured.</p>
      </Link>
    </section>
  </Shell>;
}
