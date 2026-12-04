# Customer Intelligence
### End-to-end data science and predictive analytics platform

A fictional subscription SaaS company needs to understand why customers stay, whether onboarding improves activation, and how changes in acquisition and churn affect recurring revenue. Customer Intelligence turns synthetic event, billing, support and subscription data into a seven-page dashboard, reproducible analyses and a financial scenario planner.

**AI-assisted personal portfolio project** · Python 3.12 · DuckDB · Streamlit

## Explore the dashboard

[![Executive dashboard showing customer, revenue and risk metrics](docs/screenshots/executive-overview.png)](docs/screenshots/README.md)

| Experimentation | Machine learning | Financial planning |
|---|---|---|
| [![Onboarding experiment dashboard](docs/screenshots/statistical-experimentation.png)](docs/screenshots/statistical-experimentation.png) | [![Churn model evaluation dashboard](docs/screenshots/machine-learning.png)](docs/screenshots/machine-learning.png) | [![Forecast and scenario dashboard](docs/screenshots/forecasting-financial-planning.png)](docs/screenshots/forecasting-financial-planning.png) |

Start the local aggregate demo from the repository root with Python 3.12 and [uv](https://docs.astral.sh/uv/):

```bash
uv sync --locked --extra dashboard
CI_DASHBOARD_MODE=demo uv run --no-sync streamlit run dashboard/app.py --server.address 127.0.0.1
```

Open `http://localhost:8501`. All seven pages use tracked, computed aggregates. Try the cohort filters, MRR waterfall, experiment power calculator, or financial scenario form. Individual synthetic customer lookup and local score explanations are available in full mode. [Demo walkthrough] · [Full reproduction] · [Dashboard guide]

## Scale and capabilities

| Data | Analytical work | Application and verification |
|---|---|---|
| 50,000 customers, 6,433,972 product events, 7 canonical tables | 34 predictive features, 5 model comparisons, 4 behavioral segments | 7 dashboard pages, 12 executed notebooks, 49 analytical figures, 8 dashboard screenshots, 53 local tests |

- **SQL and BI:** DuckDB validation, calendar spines, window functions, retention cohorts and reconciled MRR movements.
- **Experimentation:** Customer-level randomization, intent-to-treat analysis, confidence intervals, Holm adjustment, statistical power and Kaplan–Meier survival.
- **Predictive analytics:** Point-in-time features, chronological evaluation, probability calibration, permutation importance, XGBoost benchmark SHAP and K-means segmentation.
- **Financial planning:** Rolling-origin forecasts, uncertainty intervals, reconciled driver scenarios and conditional Monte Carlo simulation.

## What the analyses found

| Evidence | Finding |
|---|---|
| Observed synthetic performance | The 24-month history collected **$19.66M** in cash and ended December 2025 at **$806,533 MRR**. The January 2024 cohort had **53.72% retention** at lifecycle month 12. [EDA report](reports/exploratory_analysis.md) |
| Randomized onboarding | Treatment raised 30-day activation by **6.07 percentage points** (95% CI 5.38–6.77). Evidence of improved retention was inconclusive. [Experiment report](reports/experiment_analysis.md) |
| Churn prediction and segmentation | Calibrated Logistic Regression achieved **0.0572 test average precision** against **0.0484 prevalence**, a modest improvement. Four clusters summarize observed behavior. The model estimated **$36,189** of next-month MRR exposure at the January 2026 cutoff. [Modeling report](reports/machine_learning_analysis.md) |
| Statistical forecast | Validation selected Damped Holt for both revenue targets. Its January 2026 MRR forecast was **$774,917**, with an approximate 95% interval of **$725,644–$808,110**. Undamped Holt had lower one-month holdout errors. [Forecast report](reports/revenue_forecasting_analysis.md) |
| Hypothetical scenarios | The base planning case ended month 12 at **$528,107 MRR**. Under base assumptions, **96.45%** of simulated paths ended below the hypothetical $625,000 target. [Scenario analysis](reports/revenue_forecasting_analysis.md#conditional-monte-carlo-and-sensitivity) |

## Architecture

```mermaid
flowchart LR
    G["Seeded synthetic generator"] --> P["Raw Parquet"]
    P --> D["Validated DuckDB and canonical Parquet"]
    D --> A["SQL analytics and cohorts"]
    D --> E["Randomized experiment analysis"]
    A --> F["Point-in-time feature engineering"]
    F --> M["Churn models and segments"]
    A --> R["Forecasts and financial scenarios"]
    M -. "Optional current exposure check" .-> R
    A --> O["Dashboard, notebooks and reports"]
    E --> O
    M --> O
    R --> O
```

Python and uv manage the workflows. DuckDB and Parquet handle data and SQL. NumPy, pandas, SciPy, and Statsmodels support analysis. Scikit-learn, XGBoost and SHAP support modeling and evaluation. Jupyter, Matplotlib, Seaborn, Streamlit and Plotly present the results. Ruff and pytest validate the repository.

## Technical review

| Discipline | Start here |
|---|---|
| Data engineering and BI | [Architecture](docs/architecture.md) · [Data dictionary](docs/data_dictionary.md) · [Metric definitions](docs/metric_definitions.md) · [EDA notebooks](docs/reproduction.md#notebook-index) |
| Statistics and modeling | [Experiment design](docs/experiment_design.md) · [Model card](docs/model_card.md) · [Modeling methodology](docs/modeling_methodology.md) |
| Time series and planning | [Forecasting methodology](docs/forecasting_methodology.md) · [Forecasting notebooks](docs/reproduction.md#notebook-index) |
| Portfolio and interviews | [Case study](docs/project_case_study.md) · [Interview study guide](docs/interview_preparation.md) · [Profile materials](docs/portfolio_profile.md) |
| Reproduction and release | [Full reproduction] · [Final validation](reports/final_project_validation.md) · [Optional hosting preparation](docs/deployment.md) · [Proposed v1.0.0 notes](docs/release_notes_v1.0.0.md) |

## Limitations

The data and business outcomes are synthetic. The experiment measures an assignment effect inside the simulation, and the churn model has modest discrimination. Twenty-four monthly observations limit forecasting and interval validation. Financial scenarios depend on hypothetical drivers and intervention assumptions. The project demonstrates reproducible analytics and local application behavior. Real-world predictive validity and production readiness remain unestablished.

## License

Project code and documentation are available under the [MIT License](LICENSE). Third-party dependencies retain their own licenses.

[Demo walkthrough]: docs/demo_walkthrough.md
[Full reproduction]: docs/reproduction.md
[Dashboard guide]: docs/dashboard_guide.md
