import { Suspense } from "react";
import { Playground } from "../../components/playground";

export default function PlaygroundPage() {
  return <Suspense fallback={<main className="loading-page"><p role="status">Opening the Playground…</p></main>}><Playground /></Suspense>;
}
