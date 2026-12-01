import { Suspense } from "react";
import type { Metadata } from "next";
import { ExploreData } from "../../components/explore-data";
import { Shell } from "../../components/shell";

export const metadata: Metadata = { title: "Explore data · Haki Africa" };

export default function ExplorePage() {
  return <Shell active="explore">
    <div className="intro">
      <h1>Explore data</h1>
      <p>Preview records, check for missing values, and see how model inputs vary across groups.</p>
    </div>
    <Suspense fallback={<p role="status">Opening the data explorer…</p>}><ExploreData /></Suspense>
  </Shell>;
}
