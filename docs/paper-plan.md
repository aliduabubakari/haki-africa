# Tool paper plan

The paper will present a reusable way to specify local fairness experiments, change selected properties of synthetic training data, audit what changed, and replay a comparison from exported artifacts. Ghanaian junior-high continuation is the first illustrated scenario. The strength of any empirical Ghana claim depends on the source audit.

## Research questions and evidence

| Question | Design | Evidence to report |
| --- | --- | --- |
| Can the tooling deliver the requested shift while preserving the planned relationships? | Compare a reference-composition arm, a same-marginals association shift, and an underrepresentation sweep. Hold the feature model within each cell constant. Add simple cell resampling as a comparator where source data are suitable. | Cell errors, within-cell distribution differences, missingness, feature–label signal, and small-cell failure rates. |
| Does the ranking of mitigation methods change across training conditions? | Compare unmitigated and reweighted logistic regression on shared evaluation cohorts. Audit results across repeated training seeds. Add a second model once the protocol is stable. | Predictive performance and group errors with denominators. Show where conclusions change across settings or remain inconclusive. |
| Can another researcher reproduce the analysis? | Execute exported notebooks in a clean offline environment and rerun an experiment independently from the CLI. | Cohort and configuration fingerprints, metric agreement under a stated tolerance, environment details, and measured reproduction failures. |
| Can a second scenario reuse the same engine? | Add one independent scenario through the documented contract after stabilizing the Ghana case. A Ghana attendance or continuation variant is sufficient to test packaging. Select a different domain if you plan to substantiate a cross-domain claim. | List required scenario files and report whether core changes were required. |

Before the full benchmark, fix a small scenario grid, comparison models, metrics, split rules, seeds, and sample-size rules. Include a low-signal condition. A small fairness gap can coincide with weak prediction. Pair methods on the same test cases and show results across replicates. Use null or inconclusive findings as results when sample support or effect size warrants them.

Compare against the original school-dropout product-of-marginals design, a simple resampling baseline where eligible, and close prior work. [Bias on Demand](https://doi.org/10.1145/3593013.3594058) already generates distinct bias mechanisms and has a [published demonstration](https://ijcai.org/proceedings/2023/0828.pdf). [FairX](https://arxiv.org/abs/2406.14281) and [Aequitas Flow](https://jmlr.org/papers/volume25/24-0677/24-0677.pdf) cover parts of the benchmarking workflow. Compare what each workflow allows researchers to specify, verify, and reproduce. Claim only differences verified by the comparison.

## Paper and artifact sequence

1. During engine development, collect the scenario card, source audit, validation examples and benchmark protocol. Start drafting the methods and related work.
2. Use the deterministic engine and offline notebook for an initial software paper or artifact submission. Select a venue after checking the concrete contribution and artifact requirements.
3. If the playground and LLM guidance are ready for evaluation, include their measured effects or use them for a follow-up study. For a teaching claim, compare the guided workflow against the notebook or form workflow on matched tasks. Measure correct interpretation of small groups, performance trade-offs and observed versus hypothetical labels. Add an assistant-off comparison for claims about the LLM.
4. Release source, a versioned recipe, a reproducible benchmark, and example exports and results with applicable licenses. Include a citation file and explain how people can contribute reviewed scenarios.

Report simulation results as conditional on scenario assumptions. If an empirical dataset becomes available, report its exact population and observation period and keep any real-cohort evaluation separate from the illustrative benchmark. A classifier audit measures prediction behavior in that evaluation setting. The effect of outreach requires a study of outreach and student outcomes.
