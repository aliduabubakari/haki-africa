import type { SimulationResults } from "./api";

// Aggregate snapshot produced by the default guided experiment (Different starting rates).
export const exampleResult = {
  "evaluation_origin": "simulated",
  "comparisons": [
    {
      "training_arm": "custom_playground",
      "method": {
        "estimator": "logistic_regression",
        "mitigation": "none"
      },
      "overall": {
        "average_precision": 0.5777898576537046,
        "balanced_accuracy": 0.8451167695787736
      },
      "by_group": {
        "female": {
          "rows": 3108,
          "positives": 128,
          "selection_rate": 0.15701415701415702,
          "true_positive_rate": 0.828125,
          "false_positive_rate": 0.12818791946308725
        },
        "male": {
          "rows": 3060,
          "positives": 92,
          "selection_rate": 0.1388888888888889,
          "true_positive_rate": 0.7934782608695652,
          "false_positive_rate": 0.11859838274932614
        }
      },
      "fairness_differences": {
        "demographic_parity_difference": 0.01812526812526813,
        "equal_opportunity_difference": 0.03464673913043481,
        "equalized_odds_difference": 0.03464673913043481,
      },
      "test_fingerprint": "e9876a2e0631c3c1d29110580ce187aad50c3276c90bd1c2fd4ad3155c8f0ad6"
    },
    {
      "training_arm": "custom_playground",
      "method": {
        "estimator": "logistic_regression",
        "mitigation": "post_equal_opportunity"
      },
      "overall": {
        "average_precision": 0.5777898576537046,
        "balanced_accuracy": 0.8294094271565691
      },
      "by_group": {
        "female": {
          "rows": 3108,
          "positives": 128,
          "selection_rate": 0.15765765765765766,
          "true_positive_rate": 0.828125,
          "false_positive_rate": 0.12885906040268458
        },
        "male": {
          "rows": 3060,
          "positives": 92,
          "selection_rate": 0.23594771241830065,
          "true_positive_rate": 0.8369565217391305,
          "false_positive_rate": 0.21731805929919137
        }
      },
      "fairness_differences": {
        "demographic_parity_difference": 0.07829005476064299,
        "equal_opportunity_difference": 0.008831521739130488,
        "equalized_odds_difference": 0.0884589988965068,
      },
      "test_fingerprint": "e9876a2e0631c3c1d29110580ce187aad50c3276c90bd1c2fd4ad3155c8f0ad6"
    }
  ]
} satisfies SimulationResults;
