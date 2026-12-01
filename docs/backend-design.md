# Backend design

Build one installable Python library in this repository. The command line, Jupyter export, and future web worker call the same runner. Define the experiment and result contracts now, then build one complete Ghana experiment locally before adding a hosted service.

```mermaid
flowchart LR
    CLI[Command line] --> Engine[Python experiment engine]
    NB[Jupyter notebook] --> Engine
    UI[Playground] --> API[FastAPI]
    API --> Queue[Job queue]
    Queue --> Worker[Python worker]
    Worker --> Engine
    Engine --> Results[Manifest, metrics and export files]
    Results --> Guide[Optional LLM guidance]
```

## Repository and package boundaries

| Component | Responsibility |
| --- | --- |
| `src/haki_africa/specs/` | Validate and resolve versioned scenario and experiment inputs. Use typed models with explicit versions and reject unknown fields. Publish the JSON Schema for clients. |
| `src/haki_africa/scenarios/` | Ship reviewed scenario cards, definitions and tutorial recipes. Load the Ghana pilot through the same registry as later scenarios. |
| `src/haki_africa/generation/` | Translate validated requests into cell counts. Start with a seeded conditional simulator. Add a fitted backend when approved data and baselines exist. |
| `src/haki_africa/evaluation/` | Build splits and pipelines, apply training interventions, and compute structured overall and group results. |
| `src/haki_africa/artifacts/` | Write manifests, reports, and offline notebook bundles. Implement a filesystem store first. |
| `src/haki_africa/cli.py` and future `apps/api/` | Translate inputs and expose results. Keep training logic in the library. The core package installs without web, notebook, or LLM dependencies. |

## The experiment contract

- **Scenario card.** Pin the ID and version. Define the outcome and positive label, prediction cutoff, input features, group codes and audit dimensions, generation parameters, provenance, scope, and evidence for each calibrated parameter.
- **Experiment spec.** Reference a scenario version. Declare training arms, exact group-by-label counts, reference evaluation cohorts, predictor allowlist, estimators, mitigation, and randomness. A validation step previews resolved defaults and identifies unsupported cells or incompatible requests before execution.
- **Run manifest.** Record the resolved spec fingerprint, scenario version and content fingerprint, reference cohort fingerprints, engine and package versions, seed streams, artifact checksums, and warnings. Expose run IDs for tracking individual executions. Name the canonical serialization and hashing rules before using a spec fingerprint as a cache key. An environment change can alter numerical results, so record it separately from the spec.
- **Results.** Version the result format independently. Include requested and achieved counts, overall utility, subgroup confusion counts and denominators, signed gaps, support warnings, undefined metrics and their reasons, and the role and fingerprint of the evaluation cohort.

Keep configuration and recorded results in JSON. Use CSV initially for generated tables and benchmark summaries. Derive component seeds from stable names and a recorded base seed. Use independent streams for training, reference validation, reference test, and estimators. Avoid deriving seeds with Python’s process-dependent built-in hash.

## The first implementation

1. **Package and validate.** Add `pyproject.toml`, a typed scenario card and experiment schema, a `validate` command, and a CI job that runs the existing checks and builds the wheel. Lift the [draft experiment](../examples/ghana-jhs-joint-shift.json) into the versioned format and publish the resolved cell preview.
2. **Generate and audit.** Add `generate` and a validation report. The two Ghana training arms should each have 6,000 rows, equal group shares, and 10% overall non-continuation. Their within-group rates differ. Hold the within-cell feature model constant and persist the reference validation and test cohorts independently of the training arms.
3. **Compare and run offline.** Add `run` and `export notebook`. Compare logistic regression with and without group-by-label reweighting. Fit all preprocessing and weighting on training data. Evaluate both models on the same reference test cases and export signed gaps with denominators. Execute the notebook from a clean, preprovisioned offline environment and compare results with the CLI.

Use targeted checks wherever a failure would invalidate the experiment. Verify exact cell counts, deterministic draws for a fixed environment, invariant holdout fingerprints when training changes, rejection of impossible requests, metric direction, and missing results for rates with zero denominators. Include a held-out fixture that exposes fitting or preprocessing leakage. Keep a small complete run in CI.

## Standalone backend

The `haki_africa.backend` package implements the request contracts, SQLite job store, artifact adapters, and worker. The API accepts validated specs and returns HTTP `202` with a persisted run ID. The worker claims each job for a bounded time and stores checksummed artifacts before marking it complete. The [deployment guide](deployment.md) describes the runtime and Docker setup.

The CLI and notebooks can still call the experiment engine directly. The Playground can use the same API with an embedded worker for local development or a separate worker in Docker. Existing pre-v0.4 run URLs keep working when their original output directory remains the configured state directory.
