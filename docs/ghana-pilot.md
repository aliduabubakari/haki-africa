# Ghana education pilot

## Proposed cohort and decision

Start with students enrolled in the first year of junior high school (JHS 1). At the end of the first term, estimate who may need outreach to support continued enrollment into the following academic year. One row represents one student at that decision point. The pilot outcome is **non-continuation by a defined point in the next academic year**. The specific follow-up window is a design decision to review with Ghanaian educators. A confirmed transfer or re-enrollment counts as continuation. An unresolved record remains unknown. If the source only observes attendance at interview, define and name an attendance task separately.

Use a first synthetic feature set such as age at decision time, attendance accumulated through the first term, and travel-time category. Use recorded sex as the first audit attribute in the illustrative scenario. Keep its source wording and categories visible and document coverage limits. Explore residence and intersections after reviewing their meaning, measurement, and subgroup support. False negatives can delay outreach. False positives can divert staff time. The synthetic experiment measures disparities in classification under these assumptions.

## Source audit

| Source | Candidate use | What must be checked |
| --- | --- | --- |
| [Ghana MICS 2017/18](https://www.unicef.org/ghana/reports/ghana-multiple-indicator-cluster-survey) | Attendance and progression definitions, selected context aggregates | Questionnaire timing, usable intersections, weights and historical coverage, data access and derived-data terms |
| [Ghana DHS 2022 report](https://dhsprogram.com/pubs/pdf/FR387/FR387.pdf) and [catalogue](https://microdata.worldbank.org/catalog/6122) | Attendance aggregates by group and residence | Survey denominator, age bands, dates and coding, and which estimates are comparable to the pilot cohort |
| [GSS 2021 census education report](https://census2021.statsghana.gov.gh/subreport.php?readreport=MTMxOTU3MTAxLjg4MjU%3D) and [GSS StatsBank](https://statsbank.statsghana.gov.gh/index.html) | Geography, education and attendance summaries | Published tables' year, population, and granularity before using them as anchors |
| [GLSS 7 catalogue](https://www.microdata.statsghana.gov.gh/index.php/catalog/97/study-description) | Candidate household and educational context | Education module, timing of covariates, weight and household identifiers, access and reuse terms |
| [ISSER–Northwestern–Yale Ghana Socioeconomic Panel Survey](https://doi.org/10.7910/DVN/E5QP0F) | First candidate for assessing whether an empirical continuation outcome can be observed | Individual links and interview spacing, cross-wave harmonization, baseline predictors, attrition, transfers, survey weights, and fit to the chosen outcome horizon |
| [Ghana EMIS publications](https://home.moegh.com/reports.php) | Administrative enrollment context and a starting point for scoping a potential school-record partnership | Whether lawful student-level historical linkage exists and can observe continuation and transfers, which data may be used or redistributed |

For every candidate, record the release, access route, license or terms, variable definitions, cohort and dates, major exclusions, missingness, split keys, survey design, and allowed derivatives. Verify sample sizes and positive outcomes by subgroup after eligibility filters. Review the result with a Ghana-based education researcher or practitioner. Candidate organisations include ISSER at the University of Ghana, Ghana Statistical Service, and Ghana Education Service. Partnership and access are to be established.

## Release decision

1. **Illustrative:** ship the simulator with clearly marked invented rates and a versioned card. Draft values in this repo are experimental inputs.
2. **Evidence-informed:** cite the exact source table and cohort for each compatible parameter. Record which parameters still come from scenario design. Attendance prevalence can anchor an attendance parameter for the matched population.
3. **Empirically calibrated:** require dated baseline predictors, a defensible continuation label, sufficient subgroup support, and documented permission. If the available records cannot establish the proposed outcome, use a separately named and versioned attendance task for empirical validation. The continuation lesson can run as an illustrative scenario.

Keep any restricted microdata local. Publish scenario assumptions, eligible aggregates, and shareable outputs under permissions verified for each source. Fit calibration on training data and report feasibility and validation results with the applicable time period and population.
