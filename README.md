# Haki Africa

A Python toolkit for reproducible fairness experiments with synthetic tabular data. The first scenario studies how school continuation models could prioritize supportive outreach in Ghana. Scenario packages carry the local context. The experiment engine works independently of geography and domain.

The Python package supports simulation and fitted generation, model comparisons on simulated or authorised Ghana MICS records, and offline notebook export. The React and Next.js Playground guides the user through cohort design, method selection, and evaluation. FastAPI and its worker run the experiments and serve the results.

## Start the Playground

```bash
make playground-up
```

Open [Haki Africa](http://127.0.0.1:3000) to start the guided example or view a completed synthetic result. The Playground also offers custom experiments, the Ghana MICS comparison, and saved runs. The default Docker stack uses disk storage. Set `STORAGE=seaweedfs` or `STORAGE=aistor` to use an object store. The [deployment guide](docs/deployment.md) covers local development, the AIStor license, MICS input, backups, and the API contract.

## Run the first experiment

Use Python 3.10 or later. With uv, run these from the repository root.

```bash
uv sync --extra ml
uv run haki-africa validate examples/ghana-jhs-rare-outcome.json
uv run haki-africa run examples/ghana-jhs-rare-outcome.json --output runs/rare-outcome
uv run haki-africa export notebook examples/ghana-jhs-rare-outcome.json --output exports/rare-outcome
```

Use `generate` in place of `run` to skip model fitting. Output directories must be new. The run contains generated CSVs, a report with requested and achieved cell counts, model results, and a manifest with spec, scenario, reference cohort, and artifact hashes. The notebook executes locally with the package and its ML dependencies preinstalled.

In the rare-outcome example both training arms contain 1,542 simulated students. One copies the observed MICS group-by-outcome counts as a reference. The other raises simulated prevalence from about 3.6% to 10% at the same group sizes. All predictors are hypothetical and all comparisons use the same independently simulated test cohort. In the joint-shift example, the overall outcome rate stays fixed while the rates within groups change.

The versioned experiment and scenario schemas are available via `haki-africa schema experiment` and `haki-africa schema scenario`. To try another scenario card, pass its JSON path using `--scenario`.

| Document | What it specifies |
| --- | --- |
| [Fairness methods and selection](docs/fairness-methods.md) | Guided what-if comparisons, method prerequisites, and parity metrics |
| [Backend design](docs/backend-design.md) | Shared Python engine, experiment contracts, and implementation order |
| [Tooling roadmap](docs/tooling-roadmap.md) | Milestones, engine design, evaluation protocol, and release criteria |
| [Ghana MICS cohort audit](docs/mics-cohort-audit.md) | Label definition, data access, and local feasibility check |
| [Ghana pilot](docs/ghana-pilot.md) | Cohort, outcome, candidate sources, and calibration decisions |
| [Offline export and LLM guidance](docs/export-and-guidance.md) | Reproducible notebook bundles and the future wizard's boundaries |
| [Paper plan](docs/paper-plan.md) | Research questions, baselines, evaluation, and claim limits |
| [Rare-outcome example](examples/ghana-jhs-rare-outcome.json) | A simulated experiment anchored to the observed MICS group-by-outcome counts |
| [Joint-distribution example](examples/ghana-jhs-joint-shift.json) | A paired fairness stress test with equal overall non-continuation prevalence |

## Observed Ghana MICS benchmark

The downloaded survey file remains local. Mount it read-only to enable the **Ghana MICS survey** view in the Playground.

```bash
MICS_FILE="/path/to/hl.sav" make playground-up
```

You can also run the benchmark directly from Python. The `gan` extra enables CTGAN.

```bash
uv sync --extra ml --extra observed --extra gan
uv run haki-africa observe "/path/to/hl.sav" --output runs/mics-jhs1 \
  --method observed --method reweighted --method resampling --method copula --method ctgan --ctgan-epochs 60
```

The [bundled synthetic baseline](src/haki_africa/playground/baseline/README.md) is available in the Results step. Its held-out test cohort is shared by new Playground simulations. The observed benchmark uses its own held-out survey clusters.

The observed command also accepts `hl.dta` and `--grades 1 2`. Omitting method flags runs the faster baselines and copula. The [observed benchmark notes](docs/observed-benchmark.md) cover the generator API, experimental controls and interpretation.

## Name

**Haki Africa** is the working name. In Kiswahili, *haki* means justice or a right, and *kwa haki* means justly or fairly. The local repository slug is `haki-africa`. A Kenyan human rights organisation already uses HAKI Africa. A qualifier such as **Haki Africa ML** could distinguish the software at public release. [TUKI Kiswahili dictionary](https://swahili-dictionary.com/english-swahili/justice_justice), [African Commission on Human and Peoples’ Rights](https://achpr.au.int/index.php/en/ngos/haki-humanity-action-knowledge-integrity-africa).

## First release

A researcher can generate two documented training datasets, see exactly how their composition differs, compare a baseline and one mitigation on a shared test cohort, and rerun the experiment from a Jupyter notebook offline. The first scenario makes every assumed rate visible. Ghanaian researchers and education practitioners should help refine the definitions and decide which empirical anchors are warranted.
