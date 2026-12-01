# Observed Ghana MICS benchmark

The benchmark starts from the [Ghana MICS cohort audit](mics-cohort-audit.md). The observed target is retrospective current-school-year non-attendance by the interview date among respondents who attended the selected JHS grade in the prior year. The model uses age at the beginning of the current school year, area, wealth quintile and household-head education. Some household predictors describe circumstances at the interview. Recorded sex is used for subgroup evaluation and requested training adjustments. [Household member data dictionary](https://catalog.ihsn.org/catalog/10022/data-dictionary/F6?file_name=hl.sav).

Each outer fold holds out complete survey clusters. Within the development fold, a separate cluster split is used for choosing thresholds. The pipeline fits preprocessing, models and generators on the fit clusters only. Every method sees the same observed test respondents. Overall average precision and balanced accuracy are averaged over folds. Group errors pool the out-of-fold predictions. Group counts are small and the reported metrics are unweighted.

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
