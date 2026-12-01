# Haki Africa

Haki Africa is a Python toolkit and browser Playground for reproducible fairness experiments. Its first case study uses junior high school in Ghana. You can generate synthetic training data, see how its composition affects a model, compare fairness methods, and replay the experiment in a Jupyter notebook. Scenario cards describe the local setting, outcome, and assumptions so the Python engine can support other settings.

![Haki Africa home page with links to the guided example and its completed results](assets/playground/home.jpg)

- [Start the Playground](#start-the-playground)
- [Run the guided example](#run-the-guided-example)
- [Explore a dataset](#explore-a-dataset)
- [Set up a custom experiment](#set-up-a-custom-experiment)
- [Read the results](#read-the-results)
- [Run the observed Ghana MICS benchmark](#run-the-observed-ghana-mics-benchmark)
- [Save and replay experiments](#save-and-replay-experiments)
- [Use the Python toolkit](#use-the-python-toolkit)
- [Development and research notes](#development-and-research-notes)

## Start the Playground

Install Docker with Compose and GNU Make. Start Docker, then run these commands from a terminal with access to the repository.

```bash
git clone https://github.com/aliduabubakari/haki-africa.git
cd haki-africa
make playground-up
```

Open [the Playground](http://127.0.0.1:3000). The built-in examples work with the default setup. If you want to understand the output before running an experiment, start with **View example results** on the home page.

```bash
make playground-down
```

The default stack stores runs in a local Docker volume. Stopping the stack retains it. You can select SeaweedFS or MinIO AIStor through `STORAGE=seaweedfs` or `STORAGE=aistor`. Use the same storage setting when starting and stopping the stack. The [deployment guide](docs/deployment.md) covers the AIStor license, local development, storage, and API configuration.

## Run the guided example

1. From **Home**, select **Try a guided example**. The question asks whether a model can identify students who may need support at similar rates across groups.
2. Select **Choose training data**. Pick **Different starting rates** to simulate 2% non-continuation in the female group and 18% in the male group. Pick **Same starting rates** to set both groups to 10%. The preview shows the resulting counts before you run anything.
3. Select **Review experiment**, then **Run guided example**. Haki Africa fits logistic regression and compares one shared prediction cutoff with an equality-of-opportunity adjustment. Both versions use the same held-out simulated records.
4. When the run completes, review the group results and download the experiment from **Downloads**.

![Guided step showing two starting-rate presets and the resulting counts for 3,000 fictional students](assets/playground/guided-training.jpg)

The fictional outcome is whether a student is still in school at a check-in during the following school year. The observed Ghana survey uses a different outcome, described under the [MICS benchmark](#run-the-observed-ghana-mics-benchmark).

## Explore a dataset

Open **Explore data** in the sidebar. The default profile is **Observed Ghana MICS · JHS 1**. The selector also offers two **Built-in simulation examples**. Use **Try this example** to open the corresponding preset in the guided flow.

| Section | What to look for |
| --- | --- |
| **Overview** | Inspect the first five study records, see how many fields are missing, and check which fields are inputs, outcomes, or grouping attributes. |
| **Feature distributions** | Select an input to see how its values are distributed. |
| **Group comparisons** | Compare distributions, outcome rates, and the number of cases available in each group and data split. |
| **Household context** | In the MICS profile, review optional household fields, match coverage, missing values, and source details. |

![Explore Data table showing the first five synthetic records, followed by the Data health section](assets/playground/explore-synthetic.jpg)

Without a local MICS file, the explorer shows a bundled aggregate survey audit. A configured local file enables its field-level profile and retrospective benchmark.

## Set up a custom experiment

Open **Playground → Custom experiment**.

1. In **Training data**, choose the number of synthetic records, the share in each recorded-sex group, and the share in each group that did not continue. Check the **Cohort preview** for the implied counts. If a group has very few outcome cases, some methods may be unavailable.
2. In **Model and methods**, choose logistic regression, a decision tree, a random forest, or gradient boosting. Choose a fairness objective using the table below.
3. Enable **Recorded sex is available at prediction time** when the scenario allows group-specific cutoffs. Open **Method eligibility** to see why a method is available or disabled.
4. Choose **Recommended method + baseline**, **All eligible methods**, or a specific available method. Select **Run experiment** and wait for the results page.

| Objective | What it compares across groups |
| --- | --- |
| **Demographic parity** | The share of all students flagged. |
| **Equality of opportunity** | The share flagged among students who did not continue. |
| **Equalized odds** | The share flagged among students who did not continue and the share flagged among those who continued. |

![Custom experiment controls for the model, fairness objective, prediction-time group availability, and methods](assets/playground/custom-model-and-methods.jpg)

The Playground can compare training-time reweighting and resampling with eligible adjustments to prediction thresholds. The [fairness methods guide](docs/fairness-methods.md) describes the requirements, comparison rules, and metrics.

## Read the results

Use **Look at flags among** to change the question the chart answers.

- **Students who did not continue** shows how many actual cases the model found. This is the true-positive rate, also called recall.
- **Students who continued** shows the false-alarm rate. These students were flagged even though they continued.
- **All students** shows the overall flag rate and lets you compare who would receive follow-up under each model.

Check the group counts alongside the rates. A few predictions can move the rate considerably in a small group. In the illustrated synthetic run, the gap in recall narrows from **3.5 to 0.9 percentage points**. The false-alarm rate rises in the male group, and balanced accuracy falls. Read these outcomes together when deciding whether an adjustment fits the experiment.

![Synthetic results showing recall by recorded sex before and after the equality-of-opportunity adjustment](assets/playground/synthetic-results.jpg)

Use **View original reference results** from a saved simulation to open the [original synthetic reference](src/haki_africa/playground/baseline/README.md). Results indicate whether the current run uses the same held-out synthetic test records.

## Run the observed Ghana MICS benchmark

The 2017/18 Ghana Multiple Indicator Cluster Survey (MICS) benchmark asks whether respondents who attended a selected junior high school grade in the prior school year **had attended school in the current school year by their survey interview**. It supports a retrospective comparison on held-out survey clusters. Obtain the files through the [Ghana Statistical Service microdata catalogue](https://microdata.statsghana.gov.gh/index.php/catalog/111/get-microdata).

### Add the local survey files

Supply the household-member file (`hl.sav`) to enable the observed benchmark. Supply the companion household file (`hh.sav`) from the same release to enable household enrichment.

```bash
MICS_FILE="/path/to/hl.sav" \
MICS_HOUSEHOLD_FILE="/path/to/hh.sav" \
make playground-up
```

For the core benchmark, omit `MICS_HOUSEHOLD_FILE`. For two Stata files, use their `.dta` paths and add `MICS_FORMAT=dta`. Docker mounts supplied survey files read-only. Exports from observed runs contain aggregate results and replay code. The [deployment guide](docs/deployment.md#observed-mics-benchmarking) explains the file configuration and formats.

### Review coverage and choose a comparison

Start with **Explore data → Household context**. This view shows how many study records could be linked, coverage for both added fields, and their distributions. Expand **Data sources and provenance** for the data dictionary, source fields, join keys, and fingerprints for the exact files.

![Aggregate household coverage for all 1,542 study records, showing one missing home internet response](assets/playground/mics-household-context.jpg)

Open **Playground → Ghana MICS survey**, or use **Compare with household context** from the explorer. Choose the prior grade, the model, and the target training share for non-attendance. The methods that add training records use this target. The held-out survey records keep their observed distribution.

- **Run observed benchmark** compares training methods using the existing inputs, including age, residence, wealth quintile, and household-head education.
- **Add household context** adds a second version of each method using household-size bands and home internet access. **Compare feature sets** evaluates both versions using the same held-out survey clusters.
- **Include CTGAN** becomes available when the stack starts with `HAKI_WITH_GAN=1` and the same survey file settings. The default comparison includes observed-only training, reweighting, resampling, and a fitted Gaussian copula. [Observed benchmark protocol](docs/observed-benchmark.md).

![Observed benchmark setup with the cohort, model, target training share, and household-context checkbox](assets/playground/mics-experiment-setup.jpg)

In the paired results, choose a **Training method** and select **Recorded sex**, **Area of residence**, or **Household wealth quintile** in **Compare results by**. Look at non-attendance cases, recall, and false alarms for each group. In this example, logistic regression trained on observed records flagged 36 of 55 non-attenders with the current inputs and 32 of 55 with household context. The result illustrates the need to test the additional fields for the chosen cohort and method.

![Paired observed result comparing current inputs and household context, including a recall gap by area of residence](assets/playground/mics-comparison.jpg)

## Save and replay experiments

**Run history** lists experiments that are queued, running, complete, or failed. Select a saved run to return to its results and downloads. **Clear saved simulation runs** requires confirmation and removes finished simulation runs and their files. The built-in examples, observed runs, original survey files, and reference baseline remain available.

![Run history with saved observed comparisons and the Clear saved simulation runs control](assets/playground/run-history.jpg)

At the bottom of a completed run, open **Downloads**.

- For a **simulation**, download the **Notebook bundle** to keep the runnable notebook, replay script, experiment settings, and scenario card together. Use **Full run ZIP** to also keep the generated datasets and run reports.
- For an **observed** run, download the **Jupyter notebook** or **Replay script**. Set the paths to the authorised local survey files. The replay verifies their fingerprints. Paired copula runs reproduce exactly in the original Docker environment. Native platforms can produce different copula draws even with the same package versions and seed.

![Downloads section of an observed comparison with buttons for the ZIP, Jupyter notebook, replay script, and metrics JSON](assets/playground/downloads.jpg)

Install the relevant Python extras before going offline. A simulated replay script uses the two JSON settings files next to it.

```bash
python replay.py --output /path/to/new-results
```

A paired MICS replay script also takes both local data files.

```bash
python replay.py "/path/to/hl.sav" --household "/path/to/hh.sav" \
  --output /path/to/new-results
```

## Use the Python toolkit

The CLI requires Python 3.10 or later. These examples use uv and run from the repository root. Choose new output directories when running or exporting.

```bash
uv run --extra ml haki-africa validate examples/ghana-jhs-rare-outcome.json
uv run --extra ml haki-africa run examples/ghana-jhs-rare-outcome.json \
  --output runs/rare-outcome
uv run --extra ml haki-africa export notebook examples/ghana-jhs-rare-outcome.json \
  --output exports/rare-outcome
```

Use `generate` in place of `run` to skip model fitting. A run contains generated CSVs, requested and achieved cell counts, model results, and a manifest with the settings and artifact fingerprints. In the [rare-outcome experiment](examples/ghana-jhs-rare-outcome.json), one training cohort uses observed MICS group-by-outcome counts as simulation inputs, while the other raises the simulated outcome rate to 10%. In the [joint-distribution experiment](examples/ghana-jhs-joint-shift.json), the overall outcome rate stays fixed while the rates within groups change.

Run an observed comparison from the CLI as follows. Add `--grades 1 2` to include both prior grades. The `gan` extra enables explicit selection of `--method ctgan`.

```bash
uv run --extra observed haki-africa observe "/path/to/hl.sav" \
  --household "/path/to/hh.sav" --output runs/mics-jhs1
```

Print the versioned schemas with `haki-africa schema experiment` or `haki-africa schema scenario`. Use `--scenario` with a custom scenario card when validating, generating, running, or exporting a simulation.

## Development and research notes

The Next.js frontend sends requests to FastAPI. A separate worker runs experiments and publishes artifacts. SQLite stores jobs and their artifact catalogue. The Python CLI uses the same experiment engine. To run the development checks locally, install uv and Node.js 20.9 or later.

```bash
make test
make frontend-check
```

| Document | What it covers |
| --- | --- |
| [Deployment](docs/deployment.md) | Docker, storage, backups, and the API contract |
| [Backend design](docs/backend-design.md) | Experiment contracts and the shared engine |
| [Tooling roadmap](docs/tooling-roadmap.md) | Milestones and release criteria |
| [Ghana pilot and source audit](docs/ghana-pilot.md) | Cohort definitions, candidate sources, and calibration decisions |
| [Ghana MICS cohort audit](docs/mics-cohort-audit.md) | Attendance outcome, access, and subgroup counts |
| [Offline export and LLM guidance](docs/export-and-guidance.md) | Replay design and planned guided assistance |
| [Paper plan](docs/paper-plan.md) | Research questions, baselines, and evaluation scope |

**Haki Africa** is the working name. In Kiswahili, *haki* means justice or a right, and *kwa haki* means justly or fairly. A Kenyan human rights organisation also uses HAKI Africa. [TUKI Kiswahili dictionary](https://swahili-dictionary.com/english-swahili/justice_justice) · [African Commission on Human and Peoples’ Rights](https://achpr.au.int/index.php/en/ngos/haki-humanity-action-knowledge-integrity-africa).
