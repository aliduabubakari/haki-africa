# What-if comparisons and the fairness method selector

The Playground changes the training distribution, fits one estimator with different interventions, and evaluates all methods on the same simulated test cohort. It uses a deterministic selector for binary classifiers. Selection uses the user's objective, fit and validation cell counts, and the explicit choice to use a protected group at prediction time.

| User objective | Method to try first | What its held-out gap means |
| --- | --- | --- |
| Explore training imbalance | Group-by-outcome reweighting | Compare rates and utility before deciding whether a particular parity target is appropriate. |
| Comparable selection rates | Demographic parity threshold optimization | Difference between the highest and lowest predicted positive rates. |
| Comparable detection of actual positives | Equality of opportunity threshold optimization | Difference between the highest and lowest true-positive rates. |
| Comparable detection and false alerts | Equalized odds threshold optimization | The larger of the true-positive-rate gap and the false-positive-rate gap. |

Preprocessing methods use group membership in training. Reweighting changes the contribution of rows in each group-and-label cell. Resampling keeps the original group sizes and the overall label count while moving the cell counts toward independence. Neither preprocessing method directly constrains a parity metric.

The three postprocessing methods use [Fairlearn ThresholdOptimizer](https://fairlearn.org/v0.15/api_reference/generated/fairlearn.postprocessing.ThresholdOptimizer.html). The base estimator fits on training rows. Threshold optimization uses a separate validation cohort and balanced accuracy as its objective. Prediction uses group membership and can randomize decisions, with a recorded seed for replay. Test gaps can differ from validation gaps. Average precision is reported for the base score ranking, which postprocessing leaves intact.

For the initial selector, each postprocessing method requires permission and availability of group membership at prediction time and at least 10 positive and 10 negative validation rows per group. These counts are an explicit Playground rule for eligibility. Resampling requires at least five training rows in each cell. Reweighting requires nonempty cells. When a preferred method is blocked, the selector explains the reason and suggests reweighting or a baseline comparison. Users can choose another available method or compare all eligible methods. The engine rechecks eligibility when it runs the spec.

Custom synthetic experiments offer logistic regression, a shallow decision tree, random forest, and gradient boosting. Each supports training weights and provides probability scores for the same threshold policies. The Playground can compare saved synthetic runs on a shared test cohort.

The [method registry](../src/haki_africa/methods.py) is independent of Ghana scenario names or group labels. Future scenario adapters can pass their own group counts and prediction-time data availability using the same contract. The observed Ghana MICS view remains a separate benchmark of observed training and augmentation methods.

To reproduce the six-method example from the repository root:

```bash
uv run --extra ml --extra fairness haki-africa run examples/ghana-jhs-fairness-methods.json --output runs/fairness-methods
```

The example keeps the archived reference files intact. The run manifest records eligibility, selected methods, cohort fingerprints and package versions. The notebook export uses the same spec, including method choices and seeds.
