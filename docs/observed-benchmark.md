# Observed Ghana MICS benchmark

The benchmark starts from the [Ghana MICS cohort audit](mics-cohort-audit.md). The observed target is retrospective current-school-year non-attendance by the interview date among respondents who attended the selected JHS grade in the prior year. The model uses age at the beginning of the current school year, area, wealth quintile and household-head education. Some household predictors describe circumstances at the interview. Recorded sex is used for subgroup evaluation and requested training adjustments. [Household member data dictionary](https://catalog.ihsn.org/catalog/10022/data-dictionary/F6?file_name=hl.sav).

The observed benchmark defaults to logistic regression and also supports decision tree, random forest, and gradient boosting. Choose a model in the Playground or use `haki-africa observe --estimator gradient_boosting` with the survey and output paths. The selected model is recorded in the results, notebook, and replay script.

Each outer fold holds out complete survey clusters. Within the development fold, a separate cluster split is used for choosing thresholds. The pipeline fits preprocessing, models and generators on the fit clusters only. Every method sees the same observed test respondents. Overall average precision and balanced accuracy are averaged over folds. Group errors pool the out-of-fold predictions. Group counts are small and the reported metrics are unweighted.

## Optional household context

The paired comparison adds household size (`HH48`, grouped as 1–3, 4–6, or 7+ people) and internet access at home (`HC13`, yes/no/unknown) from the Ghana MICS 2017/18 household file. The join uses cluster and household number (`HH1`, `HH2`). It retains unlinked members and marks unavailable inputs as missing. Both feature sets use the same test respondents, splits, estimator, training methods, and threshold selection rule. These household conditions were measured at the interview, so the comparison remains retrospective. [Ghana MICS household data dictionary](https://catalog.ihsn.org/catalog/10022/data-dictionary/F5?file_name=hh.sav).

Review outcomes by recorded sex, residence, or national household wealth quintile. A supplemental true-positive or false-positive rate is left undefined if it has fewer than five relevant cases. The counts and rates are descriptive. A larger recall estimate may come with a higher false-alarm rate. Explore Data shows coverage, and the result JSON records both file fingerprints, the join, input definitions and test fold fingerprints.

```bash
haki-africa observe /path/to/hl.sav --household /path/to/hh.sav --output runs/household-comparison
```

The exported notebook and replay script use both authorised files locally and verify their fingerprints. To run the exported script, pass the member file as the first argument and the household file with `--household`. Use the original Docker image for exact replay of fitted copula results. The copula's matrix decomposition can vary across platforms even with the same package versions and seed.

## Training methods

| Fit method | What is fitted or changed |
| --- | --- |
| Observed | Unmodified observed fit data |
| Reweighted | Observed fit rows weighted by group and outcome |
| Resampling | Observed positives sampled with replacement within each group |
| Copula | Regularized Gaussian copula with empirical discrete marginals fitted within each group-and-outcome cell |
| CTGAN | Conditional GAN fitted across the observed fit cells. Use a joint group/outcome category, then keep only draws matching the requested cell. |

The three augmentation methods use the same positive counts within each group to reach at least the target training prevalence where feasible. A cell with fewer than five observed fit rows is unsupported for fitted augmentation. A CTGAN shortfall raises an error with its requested and achieved counts. The observed benchmark exports aggregate counts, metrics, the split protocol, versions, and a notebook that can rerun the pipeline with the user's authorised local file.

## Use the fitted sampling API

Install the observed extra for the copula and add the gan extra for CTGAN. Features currently take discrete strings. Fit on the training data only.

```python
from haki_africa.fitted import fit_generator, sample_fitted

fit_rows = [
    {"group": "female", "label": 1, "features": {"age": age, "residence": residence}}
    for age, residence in [
        ("12", "rural"), ("13", "rural"), ("14", "urban"), ("14", "rural"), ("15", "urban")
    ]
]
generator = fit_generator("copula", fit_rows, ["age", "residence"])
rows, audit = sample_fitted(generator, {("female", 1): 12}, seed=42)
```

The fitted API is for local exploration. A generator changing row origin does not, by itself, provide a formal privacy guarantee. The playground executes simulations and can display a precomputed aggregate report. Starting it with `--observed-source` enables observed runs in the browser. The server opens the configured file locally and returns aggregate results and a replay notebook.
