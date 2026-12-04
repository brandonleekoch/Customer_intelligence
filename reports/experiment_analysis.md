# Onboarding experiment analysis

## Executive summary

The simulated onboarding change increased 30-day activation from **77.07% to 83.14%**, a lift of **6.07 percentage points** (95% CI **+5.38 to +6.77**). The prespecified product criteria support a measured rollout in the simulation, and all three safety guardrails cleared their margins. The retention evidence is inconclusive. At an assumed deployment cost of $0.20 per assigned customer, the retention-based scenario has negative estimated net contribution. A real broad rollout would require separate evidence on costs and sustained value.

## Business question, hypotheses and design

Would improved onboarding produce enough early adoption to justify a broader release while protecting support, payments and retention? The null was equal activation probability by assignment. The two-sided alternative was a nonzero difference. The business rule required a lower 95% confidence bound above **+2 points** and joint guardrail clearance. The [prespecified analytical plan](../docs/experiment_design.md) was committed before outcome differences were examined.

The generator assigned customers once at acquisition and varied product-event intensity and cancellation hazard over the first three calendar lifecycle periods. The primary metric counts customers with five or more session events in the first 30 elapsed days. Outcomes use fixed windows and intention to treat. Customers who cancel or generate no events remain in their assigned arm. Fixed-window comparisons omit only assignments without sufficient administrative observation for that outcome. Cancellation exactly at day 60 or 90 is an observed failure.

## Population and randomization

All **50,000** assigned customers had complete 30-, 60-, and 90-day horizons in the default snapshot. Control had **25,127** and treatment **24,873** customers. The treatment share was **49.75%**. The exact binomial sample-ratio mismatch test gave **p = 0.258** against the intended 50/50 allocation. Absolute baseline standardized differences were at most **0.023** across plan, region and acquisition cohort. These checks are consistent with balanced assignment and cannot certify randomization by themselves. The pipeline checks all three analysis horizons and reports exclusions even when they are zero. [Design and power notebook](../notebooks/04_experimental_design_and_power.ipynb) · [Baseline balance](figures/experiment_balance.png)

## Statistical methodology and results

Absolute binary effects use Newcombe intervals based on Wilson limits. The two-proportion z test falls back to Fisher's exact test on sparse expected cells. Count and cash outcomes compare assigned-customer means via Welch's test and a 1,000-draw within-arm percentile bootstrap. Holm adjustment covers the prespecified secondary family. The event p-value is below floating-point precision in the export. Positive effects favor treatment for activation, engagement and retention.

| Outcome | Control | Treatment | Absolute effect (95% CI) | Raw p | Holm p |
|---|---:|---:|---:|---:|---:|
| 30-day activation | 19,365 / 25,127 (77.07%) | 20,680 / 24,873 (83.14%) | +6.07 pp (+5.38, +6.77) | 7.47 × 10⁻⁶⁵ | — |
| 30-day events per assigned customer | 11.23 | 12.97 | +1.75 events (+1.66, +1.84) | <1 × 10⁻³⁰⁰ | <1 × 10⁻³⁰⁰ |
| 60-day retention | 94.41% | 94.44% | +0.04 pp (−0.37, +0.44) | 0.863 | 0.863 |
| 90-day retention | 89.42% | 89.66% | +0.24 pp (−0.30, +0.77) | 0.385 | 0.771 |

Activation increased **7.88% relative to control**. The 95% one-sided guardrail upper bounds were **+0.34 pp** for any support ticket and **+0.43 pp** for any failed charge, below their +2-point margins. The day-90 retention lower safety bound was **−0.21 pp**, above its −1-point margin. Guardrail clearance supports absence of harm beyond the specified margins at the chosen confidence level. It does not establish that risk is identical between arms.

Event counts were bounded and discrete, with control and treatment medians of **11** and **13**, and maxima of **28** and **32**. Capping each arm at its 99th percentile gave **11.21** versus **12.96** mean events, close to the untrimmed result. The primary engagement estimate retains the full sample. Logistic standardization over plan, region and cohort yielded **+6.03 pp** adjusted activation, and robust OLS estimated **+1.73 events**. [Treatment effects notebook](../notebooks/05_ab_testing_and_treatment_effects.ipynb) · [Effect intervals](figures/experiment_effects.png) · [Bootstrap](figures/experiment_bootstrap.png)

## Subgroups and survival

Exploratory activation differences range from **+5.86 pp** in Basic (n = 30,101) to **+7.78 pp** in Team (n = 3,964). The omnibus activation interaction tests gave p = **0.334** for plan, **0.201** for region and **0.277** for cohort. These results provide limited evidence of heterogeneity. They do not support a targeted rollout rule. [Subgroup intervals and counts](figures/experiment_subgroups.png)

Kaplan–Meier estimates used one duration per customer. Control had **13,837** observed cancellations and **11,290** censorings. Treatment had **13,656** cancellations and **11,217** censorings. Estimated day-180 survival was **75.78%** in control (95% CI 75.24%–76.30%) and **76.78%** in treatment (76.25%–77.30%). The corresponding risk sets just before day 180 held **18,536** and **18,587** customers. Median estimates were **423** and **438** days. The exploratory log-rank p-value was **0.152**. It compares the full curves and can be insensitive to effects confined to early exposure. [Survival and impact notebook](../notebooks/06_survival_analysis_and_business_impact.ipynb) · [Survival curves and risk sets](figures/experiment_survival.png)

## Business impact and recommendation

For a hypothetical **10,000** future eligible customers, the activation estimate implies **607** incremental activations (95% CI **538 to 677**). The 90-day retention estimate implies **24** incremental retained customers (interval **−30 to 77**). At **$35** per account for one additional month, the implied recurring value is approximately **$832** (interval **−$1,047 to $2,710**). Assuming an **80%** contribution margin, the point-estimated break-even cost is **$0.067 per assigned customer** (interval **−$0.084 to $0.217**). At **$0.20** per assigned customer, the modeled net contribution is **−$1,334** (interval **−$2,837 to $168**). These are scenario values conditional on fixed unit economics. They do not convert activation gains into assumed retention or realized cash. [Cost sensitivity](figures/experiment_impact.png)

**Recommend a measured rollout under the synthetic product gate**, with guardrail monitoring. For a real decision at the modeled $0.20 cost, continue testing and validate the unit economics before broad rollout. The decision framework also recommends against rollout when the activation interval falls entirely below the practical threshold or a guardrail demonstrates material harm.

## Design sensitivity and limitations

At a planning baseline of 50%, the two-proportion normal approximation requires **9,806** customers per arm for 80% power against a +2-point alternative and **13,127** for 90%. These are prospective planning calculations against the null of zero difference. Evidence above the rollout threshold is a different requirement. [MDE curves](figures/experiment_mde.png) · [Power curves](figures/experiment_power.png)

Across **128** null runs of 480 customers each, primary tests rejected **9** times (**7.0%**, Monte Carlo 95% Wilson interval **3.7%–12.8%**) and the absolute-effect intervals covered zero **93.0%** of the time (**87.2%–96.3%**). At configured positive lift 0.35, the mean estimated activation effect was **+10.05 pp** and **118 of 128** runs rejected (**92.2%**, **86.2%–95.7%**). The positive rejection fraction describes those generator settings. The configured lift changes engagement intensity and churn hazard, so it does not serve as ground truth for activation interval coverage.

The assignment and outcomes are synthetic. The generator explicitly induces engagement and cancellation changes, with calendar-period exposure that varies by acquisition date. Sparse classes, model assumptions and dependent subgroup searches limit adjusted and exploratory inferences. Survival requires administrative censoring to be independent of future cancellation within arms, and staggered acquisition with time-varying hazards can weaken that assumption. Late survival uses progressively smaller risk sets. Financial scenarios assume one extra month of uniform account value and omit uncertainty in costs and margins.

## Reproduction

Use the [README commands](../README.md#reproduce-milestone-3) to build the snapshot, reproduce experiment figures and tables, run null and positive simulations, and execute all three notebooks.
