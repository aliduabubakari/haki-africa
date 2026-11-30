# Haki Africa

A Python toolkit for reproducible fairness experiments with synthetic tabular data. The first scenario studies how school continuation models could prioritize supportive outreach in Ghana. Scenario packages carry the local context. The experiment engine works independently of geography and domain.

**Status:** project planning. The repository contains a draft experiment and plans for the toolkit, Ghana pilot, offline export, and paper.

| Document | What it specifies |
| --- | --- |
| [Backend design](docs/backend-design.md) | Shared Python engine, experiment contracts, and implementation order |
| [Tooling roadmap](docs/tooling-roadmap.md) | Milestones, engine design, evaluation protocol, and release criteria |
| [Ghana pilot](docs/ghana-pilot.md) | Cohort, outcome, candidate sources, and calibration decisions |
| [Offline export and LLM guidance](docs/export-and-guidance.md) | Reproducible notebook bundles and the future wizard's boundaries |
| [Paper plan](docs/paper-plan.md) | Research questions, baselines, evaluation, and claim limits |
| [Draft experiment](examples/ghana-jhs-joint-shift.json) | A paired fairness stress test with equal overall non-continuation prevalence |

## Name

**Haki Africa** is the working name. In Kiswahili, *haki* means justice or a right, and *kwa haki* means justly or fairly. The local repository slug is `haki-africa`. A Kenyan human rights organisation already uses HAKI Africa. A qualifier such as **Haki Africa ML** could distinguish the software at public release. [TUKI Kiswahili dictionary](https://swahili-dictionary.com/english-swahili/justice_justice), [African Commission on Human and Peoples’ Rights](https://achpr.au.int/index.php/en/ngos/haki-humanity-action-knowledge-integrity-africa).

## First release

A researcher can generate two documented training datasets, see exactly how their composition differs, compare a baseline and one mitigation on a shared test cohort, and rerun the experiment from a Jupyter notebook offline. The first scenario makes every assumed rate visible. Ghanaian researchers and education practitioners should help refine the definitions and decide which empirical anchors are warranted.
