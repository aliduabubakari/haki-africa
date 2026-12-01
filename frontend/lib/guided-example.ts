import type { SimulationDesign } from "./api";

export const guidedQuestion = "Can the model identify students who may need support at similar rates across groups?";
export const guidedMethod = "post_equal_opportunity";

const settings: SimulationDesign = {
  rows: 3000,
  female_share: 50,
  female_rate: 2,
  male_rate: 18,
  estimator: "logistic_regression",
  fairness_objective: "equal_opportunity",
  group_at_prediction: true,
  method: guidedMethod,
};

export const guidedCohorts = {
  different: { title: "Different starting rates", design: settings },
  similar: { title: "Same starting rates", design: { ...settings, female_rate: 10, male_rate: 10 } },
};

export type GuidedCohort = keyof typeof guidedCohorts;

export function isGuidedCohort(value: string | null): value is GuidedCohort {
  return value !== null && Object.hasOwn(guidedCohorts, value);
}
