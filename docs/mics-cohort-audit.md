# Ghana MICS 2017/18 cohort audit

**Result:** JHS 1 supports descriptive analysis. With 7 male and 6 female positives in the diagnostic test split, it offers limited support for comparing true-positive rates. Pooling JHS 1–2 increases the sample, but its test split still contains just 11 male and 18 female positives. The Stata and SPSS releases agree on cohort membership, recorded sex and label for JHS 1–2.

| Prior-year cohort | Male participants | Male positives | Female participants | Female positives | Test positives, male / female |
| --- | ---: | ---: | ---: | ---: | ---: |
| JHS 1 | 765 | 23 | 777 | 32 | 7 / 6 |
| JHS 1–2 | 1,506 | 53 | 1,510 | 81 | 11 / 18 |

JHS 1 weighted non-attendance estimates are 1.96% for male and 2.86% for female respondents. Both cohorts have zero unknown attendance outcomes. Use the continuation scenario for simulation and the observed JHS results for descriptive context. Foundational reading is a candidate next empirical task. Check its usable outcome counts and predictors before selecting it. The JHS 3 cohort crosses the end of junior high, when transitions to senior high or other schooling change the interpretation.

## Cohort and outcome

The retrospective benchmark uses one row per person in the household roster. The benchmark conditions on reported attendance at JHS 1 in 2016/17. Current-year attendance is measured through the 2017/18 interview, including attendance at another school or level. The analysis estimates cohort support for a retrospective survey label. Prospective early warning would need predictors measured by the prediction date and independently observed follow-up.

| Field | Audit rule |
| --- | --- |
| ED15, ED16A, ED16B | Previous-year attendance yes (1), previous-year JSS/JHS (3), and previous-year grade 1 (1). Count missing or unrecognised grades within prior-year JHS separately. |
| ED9 | No attendance (2) is positive and yes (1) is negative. Keep all other values, including missing responses, as unknown in the cohort report. |
| HL4 | Audit the two recorded responses, male (1) and female (2). Report other responses separately if present. |
| HH1, HH2, HL1 | Identify cluster, household and member. Check uniqueness. Keep household members together when sampling a diagnostic holdout. |
| HHWEIGHT | Describe weighted rates among known outcomes if all contributing weights are valid. Use unweighted case counts to assess model and subgroup support. |

[Ghana questionnaire](https://mics.ipums.org/mics-action/source_documents/survey_form_gh2017a_hh_tag.xml), [ED9 coding](https://microdata.worldbank.org/catalog/4156/variable/F6/V1249?name=ED9), [HL4 coding](https://microdata.worldbank.org/catalog/4156/variable/F6/V1220?name=HL4), [MICS analysis manual](https://data.unicef.org/wp-content/uploads/2019/07/MICS6-manual-for-stats-data-analysis-English_2020_v2.pdf).

## Run locally

Download Ghana MICS 2017/18 through the [GSS access page](https://microdata.statsghana.gov.gh/index.php/catalog/111/get-microdata) according to the survey's terms. Extract `hl.sav` into `data/private/mics/`. Keep the file and restricted outputs outside Git.

```bash
mkdir -p runs
uv run --no-project --with 'pyreadstat>=1.2,<2' python scripts/audit_ghana_mics.py data/private/mics/hl.sav > runs/ghana-mics-jhs1-audit.json
```

Add `--prior-grades 1 2` after the file path to reproduce the pooled check.

The JSON contains aggregate counts only, plus the input hash, variable definitions and split seed. A diagnostic split holds out roughly 20% of households. Its realised row counts and case counts may differ from 20%. It estimates whether validation is plausible and does not establish the final evaluation design.

Assess both positives and negatives by group. For a true-positive-rate comparison, the relevant denominator is the observed positive count in each group. Also check how many households contribute those positives. If counts are thin, report the audit as exploratory. Consider a prespecified pooled JHS 1–2 cohort as a separately named task or pivot to foundational learning. For a paper, confirm a precision target before model comparisons and account for survey clustering when estimating uncertainty.

As a planning yardstick, a 95% margin of roughly ±15 percentage points on the difference in true-positive rates takes about 86 actual positives per group in the evaluation set under independent observations, equal group counts, and worst-case binomial variance. Use this to interpret support rather than as a pass/fail rule. Survey weights and clustering can change the precision, and a model-fit comparison needs enough positive cases in training as well.

## Aggregate reference connector

Capture an observed enrolment statistic and its provenance through the [GSS StatsBank Education Trend Statistics table](https://statsbank.statsghana.gov.gh/pxweb/en/Education%28Admin%29/-/enrollment.px/).

```bash
python3 scripts/fetch_ghana_education.py --year 2022/23 --region 'Greater Accra' > runs/ghana-jhs-reference.json
```

The output includes the exact request, retrieval date, source metadata and hash of the response. It stores missing cells as null and retains the original marker. This table describes enrolment for a stated region and year. Any use in scenario calibration needs matching indicator definitions, denominators and dates.
