const byId = id => document.getElementById(id);
const form = byId("experiment-form");
const methods = {
  none: "Baseline", group_label_reweighting: "Reweighted", group_label_resampling: "Resampled",
  post_demographic_parity: "Demographic parity",
  post_equal_opportunity: "Equality of opportunity",
  post_equalized_odds: "Equalized odds",
  observed: "Observed only", reweighted: "Observed + reweighting",
  resampling: "Observed + resampling", copula: "Observed + copula", ctgan: "Observed + CTGAN",
};
const arms = {
  mics_counts_as_reference: "MICS reference counts",
  hypothetical_higher_prevalence: "Higher prevalence",
};
const percent = value => value == null ? "—" : `${(100 * value).toFixed(1)}%`;
const score = value => value == null ? "—" : value.toFixed(3);
const gap = value => value == null ? "—" : `${value > 0 ? "+" : ""}${(100 * value).toFixed(1)} pp`;
const number = value => value.toLocaleString("en");
let matchingRequest = 0;
let active = false;
let observedEnabled = false;
let modelLabels = {};

function view(name) {
  for (const item of ["design", "results", "observed"]) byId(item).hidden = item !== name;
  document.querySelectorAll("[data-view]").forEach(button => {
    if (button.dataset.view === name) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
}
document.querySelectorAll("[data-view]").forEach(button => button.addEventListener("click", () => view(button.dataset.view)));

async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) {
    const detail = typeof data.detail === "string" ? data.detail : "Check the experiment settings and try again.";
    throw new Error(detail);
  }
  return data;
}

function design() {
  return {
    rows: byId("rows").valueAsNumber, female_share: byId("female-share").valueAsNumber,
    female_rate: byId("female-rate").valueAsNumber, male_rate: byId("male-rate").valueAsNumber,
    estimator: byId("estimator").value, fairness_objective: byId("objective").value,
    group_at_prediction: byId("group-at-prediction").checked, method: byId("method").value,
  };
}

function tableCells(container, values) {
  const row = container.insertRow();
  values.forEach(value => { row.insertCell().textContent = value; });
}

function displayMethods(advice) {
  const select = byId("method");
  const prior = select.value;
  select.replaceChildren(new Option("Recommended method", "recommend"),
                         new Option("All eligible methods", "all_eligible"));
  const list = byId("method-options");
  list.replaceChildren();
  for (const data of advice.options) {
    const option = new Option(data.id === "none" ? "Baseline only" : data.label, data.id);
    option.disabled = !data.available;
    select.append(option);
    const item = document.createElement("li");
    item.textContent = `${data.label} · ${data.stage}. ${data.blocker || data.description}`;
    list.append(item);
  }
  select.value = [...select.options].some(option => option.value === prior) ? prior : "recommend";
  const chosen = advice.options.find(item => item.id === select.value);
  const automatic = advice.options.find(item => item.id === advice.recommended);
  const explanation = chosen
    ? (chosen.blocker || chosen.description)
    : (automatic ? `Suggested: ${automatic.label}. ${advice.reason}` : advice.reason);
  byId("method-recommendation").textContent = explanation;
}

async function preview() {
  const marker = ++matchingRequest;
  if (!form.checkValidity()) return;
  try {
    const { cells, methods: advice } = await api("/api/preview", design());
    if (marker !== matchingRequest) return;
    displayMethods(advice);
    const listing = byId("cells");
    const bars = byId("preview-bars");
    listing.replaceChildren();
    bars.replaceChildren();
    let positives = 0;
    let population = 0;
    for (const [group, counts] of Object.entries(cells)) {
      const label = group === "female" ? "Female" : "Male";
      const total = counts["0"] + counts["1"];
      const rate = counts["1"] / total;
      population += total;
      positives += counts["1"];
      const row = document.createElement("div");
      const name = document.createElement("span");
      const bar = document.createElement("div");
      const extendsBars = [["negative", 1 - rate], ["positive", rate]];
      name.textContent = label;
      row.className = "bar-row";
      bar.className = "bar";
      bar.setAttribute("aria-hidden", "true");
      for (const [kind, fraction] of extendsBars) {
        const fill = document.createElement("span");
        fill.className = kind;
        fill.style.width = `${fraction * 100}%`;
        bar.append(fill);
      }
      row.append(name, bar);
      bars.append(row);
      tableCells(listing, [label, number(total), `${number(counts["1"])} · ${percent(rate)}`]);
    }
    byId("preview-note").textContent = `${number(positives)} of ${number(population)} simulated students are assigned non-continuation (${percent(positives / population)}).`;
  } catch (error) {
    if (marker === matchingRequest) byId("preview-note").textContent = error.message;
  }
}

function selectPreset() {
  const shift = byId("scenario").value === "shift";
  byId("rows").value = shift ? 3000 : 1542;
  byId("female-share").value = shift ? 50 : 50.4;
  byId("female-rate").value = shift ? 2 : 10;
  byId("male-rate").value = shift ? 18 : 10;
  preview();
}
form.addEventListener("input", preview);
byId("scenario").addEventListener("change", selectPreset);
byId("reset").addEventListener("click", () => { form.reset(); byId("method").value = "recommend"; selectPreset(); });

function comparisonTable(container, rows, fullGaps = false) {
  const table = document.createElement("table");
  table.className = "metrics-table";
  const header = table.createTHead().insertRow();
  const columns = fullGaps
    ? ["Training method", "Score AP", "Balanced accuracy", "DP gap", "Opportunity gap", "Odds gap"]
    : ["Training method", "Avg. precision", "Balanced accuracy", "TPR gap (M − F)"];
  columns.forEach(label => {
    const cell = document.createElement("th");
    cell.scope = "col";
    cell.textContent = label;
    header.append(cell);
  });
  const body = table.createTBody();
  rows.forEach(values => tableCells(body, values));
  container.className = "table-scroll";
  container.replaceChildren(table);
}

function baselineTable(result) {
  const all = new Map();
  for (const row of result.comparisons) {
    const name = `${arms[row.training_arm]} · ${methods[row.method.mitigation]}`;
    if (!all.has(name)) all.set(name, []);
    all.get(name).push(row);
  }
  const mean = values => values.reduce((a, b) => a + b, 0) / values.length;
  comparisonTable(byId("baseline-table"), [...all].map(([name, records]) => [
    name, score(mean(records.map(r => r.overall.average_precision))),
    percent(mean(records.map(r => r.overall.balanced_accuracy))),
    percent(mean(records.map(r => Math.abs(r.signed_gaps.male.selection_rate)))),
    percent(mean(records.map(r => Math.abs(r.signed_gaps.male.true_positive_rate)))),
    percent(mean(records.map(r => Math.max(Math.abs(r.signed_gaps.male.true_positive_rate),
                                          Math.abs(r.signed_gaps.male.false_positive_rate))))),
  ]), true);
}

function showObserved(result) {
  if (!result) {
    byId("observed-note").textContent = observedEnabled
      ? "Run a comparison to see how the methods perform on held-out survey records."
      : "Start the server with a local MICS file or an aggregate MICS report to compare fitted generators.";
    return;
  }
  const c = result.cohort.counts;
  const total = Object.values(c).reduce((n, group) => n + group["0"] + group["1"], 0);
  byId("observed-note").textContent =
    `${modelLabels[result.estimator] ?? "Logistic regression"} · ${number(total)} survey records · ${c.male["1"]} male and ${c.female["1"]} female non-attendance outcomes · ${result.protocol.folds} survey-cluster folds. Group gaps are exploratory at these counts.`;
  comparisonTable(byId("observed-table"), result.comparisons.map(row => [
    methods[row.method], score(row.overall.average_precision), percent(row.overall.balanced_accuracy),
    gap(row.signed_gaps_male_minus_female.true_positive_rate),
  ]));
}

async function waitForRun(id) {
  for (let tries = 0; tries < 300; tries++) {
    const status = await api(`/api/runs/${id}`);
    if (status.status === "failed") throw new Error(status.detail);
    if (status.status === "complete") return status;
    await new Promise(resolve => setTimeout(resolve, 650));
  }
  throw new Error("The run is taking longer than expected. Check the local server log.");
}

function displayDownloads(container, id, links) {
  container.replaceChildren();
  for (const [key, label] of Object.entries(links)) {
    const a = document.createElement("a");
    a.href = `/api/runs/${id}/artifacts/${key}`;
    a.textContent = label;
    container.append(a);
  }
}

byId("observed-form").addEventListener("submit", async event => {
  event.preventDefault();
  const button = byId("run-observed");
  if (button.disabled || !event.currentTarget.reportValidity()) return;
  button.disabled = true;
  const message = byId("observed-status");
  message.textContent = "Fitting generators and scoring held-out clusters…";
  try {
    const run = await api("/api/observed-runs", {
      cohort: byId("observed-cohort").value,
      estimator: byId("observed-estimator").value,
      target_percent: byId("observed-target").valueAsNumber,
      ctgan: byId("include-ctgan").checked,
    });
    const status = await waitForRun(run.id);
    showObserved(status.results);
    displayDownloads(byId("observed-downloads"), run.id, {notebook: "Download observed notebook", metrics: "Observed metrics"});
    message.textContent = "Run complete.";
  } catch (error) {
    message.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (active || !form.reportValidity()) return;
  active = true;
  byId("run").disabled = true;
  byId("run-status").textContent = "Training and evaluating…";
  try {
    const run = await api("/api/runs", design());
    const status = await waitForRun(run.id);
    comparisonTable(byId("current-table"), status.results.comparisons.map(row => [
      `${modelLabels[row.method.estimator] ?? row.method.estimator} · ${methods[row.method.mitigation]}`, score(row.overall.average_precision),
      percent(row.overall.balanced_accuracy),
      percent(row.fairness_differences.demographic_parity_difference),
      percent(row.fairness_differences.equal_opportunity_difference),
      percent(row.fairness_differences.equalized_odds_difference),
    ]), true);
    byId("result-message").textContent = status.baseline_comparable
      ? "Completed. The test cohort matches the preserved baseline."
      : "Completed. The test cohort differs from the preserved baseline.";
    displayDownloads(byId("downloads"), run.id, {
      notebook: "Download notebook", metrics: "Metrics", audit: "Generation audit", manifest: "Manifest",
    });
    byId("run-status").textContent = "Run complete.";
    view("results");
    byId("results-title").setAttribute("tabindex", "-1");
    byId("results-title").focus();
  } catch (error) {
    byId("run-status").textContent = error.message;
  } finally {
    active = false;
    byId("run").disabled = false;
  }
});

api("/api/context").then(data => {
  modelLabels = Object.fromEntries(data.models.map(model => [model.id, model.label]));
  for (const id of ["estimator", "observed-estimator"]) {
    const select = byId(id);
    const previous = select.value;
    select.replaceChildren(...data.models.map(model => new Option(model.label, model.id, model.id === "logistic_regression")));
    if (modelLabels[previous]) select.value = previous;
  }
  baselineTable(data.baseline);
  observedEnabled = data.observed_run_enabled;
  byId("observed-form").hidden = !observedEnabled;
  showObserved(data.observed);
}).catch(error => { byId("observed-note").textContent = error.message; });
preview();
