# Churn modeling methodology

## Prediction contract

At the start of each UTC calendar month, score each customer whose subscription started before the cutoff and continues immediately after it. The target is a confirmed cancellation in `(cutoff, next calendar boundary]`, consistent with Milestone 2. Cancellation at the cutoff is already known and excludes the customer. An outcome is observed only if the entire horizon is inside the configured snapshot, even if a cancellation in a partially observed horizon were known. The inference cohort is the active population at the last observed boundary. It carries null targets and uses exactly the same feature schema.

## Availability and leakage controls

Use immutable plan, price and region and an onboarding assignment strictly before cutoff if present. Build monthly usage, billing and support aggregates from canonical timestamps before each cutoff. Join each fact at customer-month grain before calculating rolling history. Completed history includes the partial acquisition month, with explicit exposure days and exposure-normalized rates. No activity yields a valid zero. Recency before a first recorded event, ticket or failed payment is structurally missing. No prior comparison month yields a missing change. IDs, cutoff/label dates, future end dates and latent generator values are excluded from training. The label and activity-at-cutoff predicates alone can use cancellation state.

## Split and model selection

The default window has 23 fully labeled cutoffs. Predeclare January 2025 and April 2025 as the calibration and validation start dates, and August 2025 as the untouched test start. Train on February–December 2024, calibrate on January–March 2025, validate on April–July 2025, then test on August–November 2025. A label at an exact next-period boundary is observable before scoring at that boundary. The code checks this condition for every adjoining block. Smaller snapshots use consecutive blocks with one cutoff each for calibration and validation, the last fifth for test (at least one), and earlier cutoffs for training. Fewer than four labeled cutoffs or single-class training, calibration or validation are insufficient for a full comparison.

Fit encoders, imputers and scales only on training. Compare prevalence, a prespecified low-engagement/payment-failure rule, Logistic Regression, Random Forest and XGBoost. Rank bounded candidates by validation average precision (AP), then Brier score as a tie-break. Fit calibration candidates on the calibration block only. Retain a calibrator if its validation Brier score improves by at least 0.00001 and validation log loss does not worsen. AP for model selection comes from the raw ranking, so isotonic ties do not determine the model. Lock model, calibration and outreach threshold before evaluating test. Keep a separate customer-disjoint logistic sensitivity with held-out customer IDs chosen independently of outcomes. Repeated customers across main splits reflect the task of rescoring existing accounts.

## Evaluation and prioritization

Report discrimination (ROC-AUC and AP), threshold metrics, Brier score, log loss, probability bias (average score minus prevalence), and 10-bin equal-width expected calibration error. Threshold metrics use an operational probability floor selected on validation under a per-cutoff 10% capacity cap. Choose the floor maximizing simulated net value at $1 outreach cost and 20% preventability among otherwise-churning customers, using observed validation labels as outcomes. Include abstention as a candidate. Stable ties use customer ID, which is never a predictor. Also report top-K ranking without the floor. Customer-clustered bootstrap intervals describe sampling uncertainty conditional on the observed calendar and the already fitted model.

Expected one-month contract exposure is `sum(probability × monthly_price)`. Intervention scenarios multiply probability-weighted exposure within selected rows by hypothetical effectiveness and subtract contact cost. Milestone 3 studied onboarding and supplies no evidence for retention-intervention effectiveness. Synthetic predictive accuracy does not establish real business outcomes.

## Segmentation and limitations

Use only current standardized behavioral and tenure measurements for K-means. Compare k = 2–6 on silhouette, distortion, sizes and repeat-seed agreement. Choose the highest silhouette where all clusters represent at least 5% of customers, and profile prices and predicted risk afterward. Risk is a supervised score and cluster membership is descriptive.

Calendar seasonality, simulator simplicity and modest class prevalence constrain generalization. Predictive associations, coefficients, permutation scores and SHAP values do not establish causal mechanisms. Plan, region and assignment breakdowns are diagnostics for synthetic business groups.
