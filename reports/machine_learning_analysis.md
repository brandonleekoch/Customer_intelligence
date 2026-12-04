# Churn prediction and customer segmentation

## Executive summary

The selected calibrated Logistic Regression ranks cancellation risk slightly above prevalence, with **0.0572 average precision** against **0.0484 test prevalence**. This is enough to study risk concentration, but the model offers limited separation between customers who stay and customers who cancel. At the January 2026 scoring cutoff, the model estimates **$36,189 of next-month recurring revenue exposure** across **22,507 active customers**. The validation decision was to abstain from outreach under the stated $1 cost and 20% preventability scenario. Behavioral segmentation found four descriptive groups useful for further research.

## Business objective and prediction design

The unit is an active customer at a UTC month boundary. The outcome is cancellation strictly after cutoff through the next calendar boundary, inclusive. Customers canceled at cutoff are already inactive. Only completed outcome windows contribute labels. The latest active population is scored with unknown future outcomes. Feature SQL constructs 34 inputs from immutable subscription attributes, assignment, tenure, service exposure, prior engagement, behavioral trends, billing and support. Facts are aggregated at customer-month grain before joining. Identifiers, outcome dates, future cancellation state and generator internals are excluded from model inputs. [Feature methodology](../docs/modeling_methodology.md) · [Notebook](../notebooks/07_feature_engineering_and_model_design.ipynb)

| Period | Prediction cutoffs | Observations | Unique customers | Churn prevalence |
|---|---|---:|---:|---:|
| Train | Feb–Dec 2024 | 216,242 | 35,821 | 5.28% |
| Calibration | Jan–Mar 2025 | 80,378 | 29,950 | 5.20% |
| Validation | Apr–Jul 2025 | 111,608 | 32,497 | 5.01% |
| Untouched test | Aug–Dec 2025 | 130,417 | 28,816 | 4.84% |

Training, calibration and validation labels are available by each following block. There are 17,128 overlapping train/test customers because the intended use is repeated scoring of existing customers. A separate logistic model with disjoint customer IDs scored 5,903 unseen test customers at 0.544 ROC-AUC and 0.0566 AP. Data drift is visible. Mean tenure rose from 127 days in training to 371 in test, while mean recent activity declined from 10.96 to 9.56 events per 30 days. [Temporal coverage](figures/ml_split_and_prevalence.png)

## Model comparison and calibration

Validation AP selected the regularized Logistic Regression (`C=0.15`) before test evaluation. Sigmoid calibration retained the raw ranking while improving validation Brier and log loss. Isotonic reduced validation Brier from 0.047563 to 0.047550 but worsened log loss from 0.198619 to 0.201697. Wide reliability bins mostly contain low probabilities, so the equal-width ECE is a coarse check rather than independent evidence of per-customer precision.

| Model | Validation AP | Test ROC-AUC | Test AP | Test Brier | Test log loss |
|---|---:|---:|---:|---:|---:|
| Prevalence | 0.0501 | 0.500 | 0.0484 | 0.046055 | 0.193903 |
| Business rule | 0.0520 | 0.526 | 0.0512 | 0.046036 | 0.193702 |
| Logistic Regression | **0.0589** | 0.549 | **0.0572** | 0.045979 | 0.193101 |
| Random Forest | 0.0582 | 0.548 | 0.0570 | 0.045992 | 0.193250 |
| XGBoost | 0.0584 | 0.553 | 0.0571 | 0.045965 | 0.192927 |

On untouched test, the selected model's Brier improved from **0.045989 to 0.045979**, log loss from **0.193294 to 0.193101** and mean probability bias from **−0.29 to +0.11 percentage points**. Customer-clustered bootstrap 95% intervals were **0.543–0.555** for ROC-AUC and **0.0550–0.0593** for AP. These intervals condition on the five test months and do not account for a new calendar regime. XGBoost led test ROC-AUC and Brier by small margins, while the locked selection remained Logistic Regression. [Precision–recall](figures/ml_precision_recall.png) · [Calibration](figures/ml_calibration.png) · [Evaluation notebook](../notebooks/08_churn_prediction_and_model_evaluation.ipynb)

## Outreach policy and subgroup diagnostics

An illustrative $1 outreach cost and 20% preventability assumption gave negative validation value for every nonempty outreach policy tested, so the locked floor is 1.0 and no customers are contacted. On test that policy has 95.16% accuracy and 50% balanced accuracy because it misses all 6,309 cancellations. Highest-risk 10% ranking is a separate capacity diagnostic. It reached 836 test churners, with **6.41% precision**, **13.25% recall**, **8.64% F1**, **90.17% specificity**, and **1.33× lift**. At the 1% capacity point, precision was 7.76% while recall was 1.60%. The limited precision and the expense of contacting customers argue for passive monitoring under these assumptions. [Validation threshold trade-offs](figures/ml_threshold_tradeoffs.png) · [Test gains and lift](figures/ml_gains_and_lift.png)

Across plan groups, test ROC-AUC ranged from **0.544 to 0.564** and prevalence from **4.40% to 5.12%**. Across months, ROC-AUC ranged from **0.542 to 0.560**. CSV diagnostics include sample counts, prevalence, discrimination, Brier, and precision and recall under both the locked policy and global 10% capacity ranking. Region, plan, tenure and treatment summaries are synthetic business diagnostics and do not establish demographic fairness.

## Explanations

On a seeded 3,500-row validation sample, permutation identified historical support tickets, recency of failed payment, and tenure as the top three features for selected-model AP. Plan and list price were permuted jointly to avoid creating impossible combinations. The XGBoost benchmark's SHAP ranking emphasized tenure and trailing engagement, and the local example reconciled to its raw model probability. Different algorithms, correlated model inputs and different importance definitions can produce different rankings. Neither importance output gives a causal driver or an intervention effect. [Permutation](figures/ml_permutation.png) · [XGBoost SHAP](figures/ml_shap_summary.png) · [Local explanation](figures/ml_shap_local_and_dependence.png)

## Behavioral segments and current recurring revenue exposure

K-means used current usage intensity, active-day share, tenure, cumulative payment failure share and recent ticket rate. Four clusters achieved the best eligible silhouette (**0.277**) and mean neighboring-seed adjusted Rand score of **0.999**. High seed agreement does not prove the boundaries are well separated. Predicted risk and price are added after fitting.

| Segment | Customers | Defining observed pattern | Mean risk | Expected MRR exposure |
|---|---:|---|---:|---:|
| 1. Engaged and low recent support | 8,670 | 14.0 events per 30 active days, no tickets in the trailing window | 4.00% | $12,090 |
| 2. Lower engagement | 7,277 | 6.7 events per 30 active days | 4.79% | $12,204 |
| 3. Billing-sensitive and newer | 2,543 | 17.4% historical failure share and 342 days mean tenure | 5.48% | $4,823 |
| 4. Support-intensive | 4,017 | 0.38 tickets per 30 active days with comparatively high usage | 5.00% | $7,072 |

The January 1 scoring snapshot held **$806,533 in contracted MRR**, with average modeled churn risk of **4.60%** and about **1,036 expected cancellations**. Expected exposure is **$36,189**, the sum of modeled probabilities multiplied by current list prices. Under a hypothetical 10% outreach quota, top-risk customers account for $4,202 of exposure. At 20% preventability and $1 per contact, that implies $840 potential preservation and **−$1,410 net** for one month. The 20% assumption is untested. Expected exposure, potential preservation and realized losses are distinct quantities. [Segmentation notebook](../notebooks/09_model_explainability_and_customer_segmentation.ipynb) · [Segment profiles](figures/ml_segment_profiles_and_exposure.png) · [Outreach sensitivity](figures/ml_outreach_sensitivity.png)

## Recommendations, limitations and reproduction

Use the risk scores for aggregate monitoring and the segments to design customer research. Before funded outreach, validate costs, estimate intervention uplift in a separate randomized trial, and recheck calibration on the target population. Onboarding experiment results do not estimate preventability for a retention campaign. The synthetic generator uses a large stochastic churn component, fixed list prices, calendar seasonality and a front-loaded acquisition schedule. Future exposure is a scenario and model bias can distort it. Read the [model card](../docs/model_card.md) and [reproduction commands](../README.md#reproduce-milestone-4).
