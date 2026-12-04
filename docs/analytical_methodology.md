# Analytical methodology

Use canonical tables for analysis. Reconcile the raw and canonical event counts when checking ingestion. Monthly billing reports all attempts, failed attempts and amounts on paid attempts. Paid amount is cash collected under the simulation's simplified rules. Product usage reports event counts and distinct observed customers by event month. A month with zero rows in the underlying fact table is absent from the corresponding view. A calendar spine and subscription exposure should be joined in for zero-filled series and rates.

For retention analysis, anchor cohorts to acquisition month and compute risk sets at each lifecycle age. Distinguish a confirmed cancellation from administrative right-censoring at the observation boundary. Use paid attempts for cash revenue and subscription plan prices for active recurring revenue as of a defined timestamp. Detailed metric definitions should state the cancellation boundary convention and use complete denominator periods.

For onboarding analysis, use assignment as the unit and follow intent-to-treat. Define the exposure horizon and primary outcome before examining results. Compare groups with equal follow-up or use a censoring-aware estimator. Test balance, check group sizes and report uncertainty alongside effect estimates. Post-assignment usage and billing can be outcomes or mediators.

For churn prediction, build point-in-time customer snapshots and compute features only from observations available at each snapshot. Exclude future effective end dates, churn rows, future billing or support and any full-window aggregate. Treat end status as a label source and allow adequate follow-up for the prediction horizon. Split by time and check for customer overlap where the evaluation goal requires customer-level independence. Fit preprocessing on the training split. For forecasting, use chronological validation and only covariates available at forecast issuance.

## Implemented exploratory workflow

[Metric definitions](metric_definitions.md) specify opening versus closing stocks, complete calendar periods, exposure rates and censoring. The analytical layer joins separately aggregated billing, product and support facts to complete subscription exposure. Canonical counts and amounts are reconciled before exporting results. The reference window is loaded from the matching generation TOML so a low-volume month does not silently truncate the reporting calendar.

Pearson coefficients are computed in SQL on eligible customer-cutoff rows. The correlation matrix and churn group rates are descriptive, with repeated observations and potential confounding. For future inferential comparisons, account for within-customer dependence and shared calendar shocks. Outcome-aligned pre-churn usage describes customers with an observed cancellation and three full preceding months. It is unsuitable as a baseline comparison or predictor measured after the fact.
