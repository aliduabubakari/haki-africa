# Offline export and optional LLM guidance

## The notebook is the first interface

The CLI and the notebook execute the same experiment specification through the Python library. Render notebook cells from maintained templates. Curate the sequence around the user’s experiment so someone can audit the assumptions and reproduce the comparison.

1. Describe the decision, feature cutoff, outcome window, source evidence, and simulated assumptions.
2. Load the locked specification and display the requested and achieved group-by-outcome table.
3. Regenerate or load eligible training, validation, and test inputs and verify their fingerprints.
4. Fit the baseline and mitigation using the recorded seeds and splits.
5. Compare overall performance, subgroup errors, and uncertainty. Record a reflection on the trade-off.
6. Write tables, plots, and the manifest to a local output directory.

The downloadable bundle should contain the notebook, quickstart, resolved experiment specification, scenario card, results and manifest, dependency lock, and eligible data or deterministic generation recipe. Publish a separate wheel bundle for each platform and Python version claimed to support a fully offline installation. Include the project wheel and dependency wheels with checksums and document local installation with index access disabled. Core science and runnable code are identical across the CLI and notebook. Run the notebook from a fresh environment after staging the bundle and verify that it uses relative paths, needs no API credentials, and reproduces agreed metrics and cohort fingerprints. Declare any tolerance for differences in numerical libraries.

If a run relies on restricted source data, the export contains the steps and an explicit local file requirement. A separate illustrative recipe gives learners a complete offline walkthrough with shareable inputs. Any optional LLM explanation can be included as a static, clearly attributed note. The numbers, plots, and default report come from the library.

## What the LLM can propose

Start after the deterministic report and notebook are available. A provider-neutral adapter receives the approved scenario card, a method catalogue, and a structured result summary with evidence IDs. The first integration can run as a local CLI command so the workflow can be tested before the playground.

| User moment | LLM role | Deterministic checks and fallback |
| --- | --- | --- |
| “I want to test what happens when a group is underrepresented.” | Propose a spec amendment and ask for an ambiguous choice, such as whether to change only training or also evaluation. | Validate feasibility, counts, split choices and scenario bounds. Show an explicit training/evaluation preview. A form can make the same choices. |
| “Which mitigation should I try?” | Suggest supported options and explain how each relates to the user's criterion and when group membership is required. | Filter candidates using the method catalogue, available group inputs, and cohort support. Require the user to select the final option. Provide standard method descriptions. |
| “Does this model improve fairness?” | Explain which measured gap changed, which group gained or lost, and how predictive performance changed. | Reference typed metric and cohort IDs. Render numbers from the engine and withhold or flag claims based on low support or missing denominators. Use the standard report if a claim cannot be grounded. |
| “Give me a report and notebook.” | Draft optional narrative and reflection prompts from the observed run. | Use a deterministic template for result tables and code. Flag narrative as generated. Regenerate the export directly from the saved spec. |

The model can suggest an experiment and help explain an outcome. The simulator, method eligibility checks, training, thresholds, splits, and metrics run in Python. For the first adapter, send scenario documentation, aggregate results, and the learner’s prompt. Keep student records outside model inputs. Validate configuration changes against a strict schema and present them for user selection before execution. A generated rate with no approved source is either a labeled hypothetical value or a request for clarification.

## Playground after the release

Use the same experiment contract for the UI and Python. Guide users from selecting a scenario through previewing the data shift, choosing an objective, running a baseline and comparison, reflecting on trade-offs, and exporting the bundle. Start with a first-class form workflow and an optional conversational assistant. Make subgroup counts, metric definitions and comparison settings visible beside the plots. Use lightweight pages, keyboard navigation, accessible tables, and downloadable assets for users with limited connectivity. Add API workers when interactive use requires background execution. Defer public uploads until there is a clear research need and data-handling design.

Evaluate configuration and report suggestions on clear, ambiguous, infeasible, and sparse-group examples. Track invalid suggestions, ungrounded claims, wrong group attribution, and whether users understand the trade-off with and without the assistant.
