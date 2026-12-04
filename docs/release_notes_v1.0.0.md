# Proposed v1.0.0 release notes

Customer Intelligence is an AI-assisted personal portfolio project for a synthetic subscription SaaS business. It connects validated data generation, SQL and cohort analysis, randomized onboarding, calibrated churn prediction, behavioral segmentation, forecast backtesting and reconciled financial scenarios.

## Highlights

- Seven canonical tables and an auditable DuckDB/Parquet workflow.
- Twelve executed analytical notebooks and a seven-page interactive Streamlit dashboard.
- Local full mode with synthetic customer scoring and aggregate demo mode for quick review.
- Portfolio case study, guided demonstrations, role-specific profile copy and interview exercises.

## Run and reproduce

Use the [README quick start](../README.md#explore-the-dashboard) for the tracked demo and [full reproduction](reproduction.md) for the analytical pipeline. [Final validation](../reports/final_project_validation.md) separates local evidence from hosted CI and platform verification.

## Limitations and known issues

All data and outcomes are synthetic. Churn prediction shows modest test discrimination, and forecasting has only 24 observed months. Scenario outputs are conditional. Some ARIMA candidates did not converge and are recorded as unavailable. Individual customer lookup needs full local artifacts. Hosting configuration was prepared for owner review. A live deployment requires separate verification.

The version identifier is proposed. The owner can decide on a license, review and merge the PR, and then create the release and tag.
