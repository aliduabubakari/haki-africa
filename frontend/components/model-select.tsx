"use client";

import { useId } from "react";
import type { ModelOption } from "../lib/api";

export function ModelSelect({ models, value, onChange }: { models: ModelOption[]; value: string; onChange: (value: string) => void }) {
  const hintId = useId();
  const model = models.find(item => item.id === value);
  return <div className="model-select">
    <label className="field">Model
      <select value={value} onChange={event => onChange(event.target.value)} aria-describedby={model ? hintId : undefined}>
        {models.map(item => <option value={item.id} key={item.id}>{item.label}</option>)}
      </select>
    </label>
    {model && <p className="hint" id={hintId}>{model.description}</p>}
  </div>;
}
