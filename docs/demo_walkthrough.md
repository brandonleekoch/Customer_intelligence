# Customer Intelligence demo walkthrough

Open the aggregate demo using the [README quick start](../README.md#explore-the-dashboard). The recorded [screenshots](screenshots/README.md) show the same application against the full reference data.

## 60 seconds for a recruiter

1. **0:00–0:15.** Describe the fictional SaaS business. Leadership needs to explain churn, measure an onboarding change and plan recurring revenue.
2. **0:15–0:30.** On Executive overview, point to 50,000 acquired customers, 22,507 active subscribers and $806,533 closing MRR. Explain that 6.4 million synthetic product events are aggregated in DuckDB.
3. **0:30–0:45.** Open Statistical experimentation and show the activation comparison. Then open Machine learning and show why the final model's average precision is only modestly above baseline.
4. **0:45–1:00.** Open Forecasting & planning and point out the scenario form. Summarize the stack as Python, DuckDB SQL, Statsmodels, Scikit-learn and Streamlit. The [case study](project_case_study.md) gives the complete evidence.

## Five minutes for a hiring manager

| Time | Show | Explain |
|---|---|---|
| 0:00–0:50 | Executive and Revenue pages | Select December 2025. Reconcile the close in the MRR waterfall. Explain the difference between $806,533 contracted MRR and $802,580 paid cash that month. |
| 0:50–1:40 | Customer analytics | Filter by plan or region and inspect the cohort heatmap. Use the initial cohort count as the retention denominator. Explain why future cohort cells are blank. |
| 1:40–2:30 | Statistical experimentation | Switch between activation and 90-day retention. Activation increased 6.07 percentage points. The retention interval includes zero. Show that the power calculator is a hypothetical planning tool. |
| 2:30–3:35 | Machine learning | Compare test AP and prevalence, then inspect calibration and segment profiles. Explain modest model discrimination, separately constructed behavioral groups, and the assumed costs behind outreach. |
| 3:35–5:00 | Forecasting & planning | Compare the historical series, selected forecast and holdout errors. Adjust acquisition in the scenario form, apply the change and reset it. Distinguish statistical forecast uncertainty from assumptions driving the scenario. |

## Fifteen minutes for a technical interview

1. **0–3 minutes. Data architecture.** Walk through [canonical schema](../src/customer_intelligence/data/schema.sql), [validation SQL](../src/customer_intelligence/data/validate.sql) and [EDA queries](../src/customer_intelligence/analytics/metrics.sql). Show why facts aggregate before joining, how the month spine is built, and how canonical totals reconcile.
2. **3–6 minutes. Experimentation.** Walk through assignment and outcome windows in [experiment SQL](../src/customer_intelligence/experimentation/outcomes.sql). Explain intent to treat, Newcombe confidence intervals, the prespecified product gate and why Holm is applied to a defined secondary family.
3. **6–10 minutes. Prediction and segmentation.** Open the [feature SQL](../src/customer_intelligence/features/churn.sql), [temporal split](../src/customer_intelligence/models/temporal.py), and [training code](../src/customer_intelligence/models/training.py). Show cutoff exclusions, separate calibration, validation selection and the final test. Explain raw-logit Logistic Regression contributions and XGBoost benchmark SHAP. Describe how K-means excludes churn labels.
4. **10–13 minutes. Forecasting.** Trace [backtesting](../src/customer_intelligence/forecasting/backtest.py) and [scenario drivers](../src/customer_intelligence/forecasting/drivers.py). Explain the held-out window, why six-month evidence is sparse, and how the Monte Carlo path preserves the MRR bridge.
5. **13–15 minutes. Application.** Trace the [Streamlit entry point](../dashboard/app.py) and [data service](../dashboard/services/data.py). Explain read-only queries, artifact validation, cache invalidation and the trade-off between accessible aggregate demo mode and full synthetic customer lookup.

Practice these steps unaided. Use the [interview exercises](interview_preparation.md#study-plan-and-practical-exercises) to check your understanding before presenting the work.
