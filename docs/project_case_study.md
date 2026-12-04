# Customer Intelligence case study

This is an **AI-assisted personal portfolio project** for a fictional subscription SaaS company. It demonstrates an end-to-end analytical workflow using synthetic inputs and outcomes.

## Business problem and objectives

A subscription business needs consistent answers across Finance, Product and Customer Success. Finance needs a revenue bridge and cash outlook. Product needs an estimate of an onboarding change. Customer Success needs a realistic view of prediction quality and planning economics. The project links those questions to common customer, billing, engagement and cancellation definitions.

## Data architecture and analytical methodology

A seeded generator produces an inspectable raw Parquet layer and seven canonical tables in DuckDB. The ingestion process deduplicates exact product event records and validates keys, event timing, assignment timing and payment values. The SQL layer builds a complete reporting calendar and aggregates fact tables before joining. It separates recurring contract value from collections and reconciles openings, acquisition, churn and closing balances. Cohort retention preserves original cohort size and omits periods beyond follow-up. [Architecture](architecture.md) · [Metric definitions](metric_definitions.md)

## Statistical experimentation

The randomized synthetic onboarding comparison uses intent to treat and consistent observation windows. Prespecified activation improved by **6.07 pp** (95% CI **5.38–6.77 pp**). Estimated retention improvement remained inconclusive. Passing the simulated product gate supported a measured rollout in the scenario. Retention-based economics were sensitive to assumed costs and effect size. [Experiment report](../reports/experiment_analysis.md)

## Predictive modeling

Thirty-four point-in-time features use observable pre-cutoff information. Chronological blocks separate fitting, calibration, model selection and final test. The selected Logistic Regression has **0.0572 test AP** versus **0.0484 prevalence**. Four behavioral clusters use current behavior, with risk profile joined after fitting. The dashboard labels selected-model logistic contributions separately from XGBoost benchmark SHAP. [Modeling report](../reports/machine_learning_analysis.md)

## Financial forecasting

Damped Holt won one-month validation for MRR and cash. The January 2026 MRR projection was **$774,917**. Undamped Holt had lower one-month holdout error. Each of the three planning scenarios reconciles customers, MRR and cash. The deterministic base ends month 12 at **$528,107 MRR**, conditional on the chosen financial drivers. [Forecasting report](../reports/revenue_forecasting_analysis.md)

## Interactive application

Seven Streamlit pages expose observed metrics, randomized effects, predictive results, forecasts and planning assumptions. The demo serves computed aggregate artifacts from the checkout. Full mode uses local read-only DuckDB queries and matching artifacts. Calculators reuse analytical functions, so scenario and experiment settings remain separate from completed results. [Dashboard guide](dashboard_guide.md)

## Technical challenges and trade-offs

- **Fact fan-out and censoring.** Aggregate inputs at the intended grain before joining, and preserve the distinction between unresolved and observed cohorts or labels. This makes the SQL longer and its reconciliation testable.
- **Model and forecast evidence.** Modest churn discrimination and incomplete ARIMA convergence motivated transparent benchmarks and explicit unavailable forecasts. The short history supports stronger one-month evidence than six-month comparisons.
- **Artifact parsing.** Dashboard validation caught pandas interpreting the literal region code `NA` as a missing value. CSV parsing now preserves that label while treating blank values as missing.
- **Demo accessibility.** Aggregates keep startup independent of large data and training. Full mode retains individual synthetic exploration and its additional artifact requirements.

## Business recommendations, limitations and future work

Use MRR and cash as separate indicators. Monitor later retention before expanding a real onboarding program. Treat weak individual risk scores as a monitoring input, and evaluate outreach in a dedicated randomized study. Use short-term forecasts with clearly labeled financial scenarios for budget discussions.

Synthetic outcomes cannot establish real-world impact. Limited history constrains seasonality and error estimation, and scenario results depend on assumed drivers. Future validation could use an appropriately governed real dataset, longer temporal coverage and intervention evidence. Those are follow-up research questions beyond the completed portfolio.
