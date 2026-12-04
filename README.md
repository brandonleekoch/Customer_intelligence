# Customer Intelligence

Customer Intelligence is an end-to-end data science portfolio project for a fictional subscription SaaS business. The business needs to understand which customers stay, what drives changes in paid revenue, and whether onboarding improvements increase product adoption. This project builds the data foundation for answering those questions with SQL, statistical analysis and machine learning.

Milestone 1 established seeded data generation, canonical DuckDB, validated Parquet and data quality checks. **Milestone 2** adds exploratory analysis, advanced SQL reporting, reproducible figures and a leadership report from the default 24-month synthetic snapshot. **Milestone 3** evaluates randomized onboarding with a prespecified activation outcome, fixed-horizon retention, right-censored survival and rollout economics. **Milestone 4** adds leakage-safe churn prediction, calibrated risk scores, model explanations and unsupervised customer segments. **Milestone 5** adds recurring revenue and cash forecasting, chronological backtests, reconciled financial planning and conditional Monte Carlo analysis. **Milestone 6** adds a seven-page interactive Customer Intelligence dashboard with a tracked aggregate demo and full local analysis.

- What drives changes in recurring revenue, and how do those movements differ from cash collections?
- How does retention change as acquisition cohorts age?
- Which prior product, payment and support behaviors warrant follow-up as churn signals?

## Architecture

```mermaid
flowchart LR
    Config["Seed and simulation TOML"] --> Generate["Python CLI and DuckDB simulation"]
    Generate --> Raw["Raw Parquet and generation config"]
    Raw --> Ingest["DuckDB raw schema"]
    Ingest --> Validate["Duplicate audit, constraints and business rules"]
    Validate --> Canonical["Canonical DuckDB tables"]
    Canonical --> Parquet["Validated Parquet"]
    Canonical --> Views["Monthly billing and usage views"]
    Canonical --> Analytics["SQL exposure, cohorts, MRR and cutoff observations"]
    Analytics --> Outputs["CSV, Parquet, summary, and figures"]
    Canonical --> Experiment["Customer-level experiment outcomes"]
    Canonical --> Finance["Monthly financial and plan series"]
    Finance --> Forecast["Rolling backtests, forecasts and intervals"]
    Analytics --> Dashboard["Interactive Streamlit dashboard"]
    Forecast --> Dashboard
    Risk --> Dashboard
    Finance --> Scenarios["Reconciled scenarios and Monte Carlo"]
    Canonical --> Features["Point-in-time features and chronological blocks"]
    Features --> Model["Churn ranking, calibration and evaluation"]
    Model --> Risk["Current customer scores and recurring exposure"]
    Features --> Segments["Behavior-only segmentation"]
    Experiment --> Inference["Statistical tests, survival and decision scenarios"]
    Analytics --> Notebooks["Jupyter notebooks and executive report"]
```

Python 3.12 provides the CLI and configuration, DuckDB runs set-based simulation and validation, and Parquet stores the portable datasets. uv locks dependencies. Pandas and NumPy reshape aggregates, Matplotlib and Seaborn render figures, and Jupyter presents the analysis. Ruff and pytest provide local validation and lightweight CI.

## Local setup

With Python 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/) installed, run these commands from the repository root.

```bash
uv sync --locked --extra dev
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest
```

## Generate and query the data

The small profile writes to an independent output directory. The default run generates 50,000 customers over 24 calendar months and exceeds one million canonical product events. Allow several hundred MB for the default artifacts and additional temporary space for staging.

```bash
uv run --no-sync customer-intelligence run --config config/small.toml --output data/processed/smoke
uv run --no-sync customer-intelligence run
```

The `run` command combines two independently runnable steps. To customize the simulation, copy the [default TOML](src/customer_intelligence/data/default.toml) and pass it to `generate --config`. The build uses the config saved with the raw snapshot.

```bash
uv run --no-sync customer-intelligence generate
uv run --no-sync customer-intelligence build
```

Query the resulting database using the installed DuckDB Python package.

```bash
uv run --no-sync python - <<'PY'
import duckdb

with duckdb.connect("data/processed/customer_intelligence.duckdb", read_only=True) as con:
    con.sql("SELECT * FROM monthly_billing ORDER BY month").show()
    con.sql("SELECT * FROM monthly_product_usage ORDER BY month").show()
PY
```

[Verification queries](sql/milestone_01_checks.sql) include table totals, duplicate reconciliation and an event lifecycle check. Processing runs locally and requires no cloud credentials, paid service or Docker. The generated datasets and database are Git-ignored.

## Exploratory results

- The simulated business acquired **50,000 customers** and collected **$19.66M** over 24 months. December 2025 closed at **$806,533 MRR**, after **$39,288** in canceled MRR and no new MRR.
- The January 2024 cohort was **53.72% retained** at the end of lifecycle month 12. More recent cohorts lack comparable follow-up at that age.
- Next-month churn was **5.79%** for positive prior usage under eight events per 30 active days versus **4.61%** for 14 or more. This was an exploratory association in synthetic data.

![Monthly recurring revenue](reports/figures/mrr.png)

![Acquisition cohort retention at month close](reports/figures/cohort_retention.png)

[Executive report](reports/exploratory_analysis.md) · [Metric definitions](docs/metric_definitions.md) · [Interview preparation](docs/interview_preparation.md)

1. [Data understanding](notebooks/01_data_understanding.ipynb)
2. [Customer and revenue analytics](notebooks/02_customer_and_revenue_analytics.ipynb)
3. [Engagement and churn analysis](notebooks/03_engagement_and_churn_analysis.ipynb)

## Reproduce Milestone 2

From the repository root, install the locked analytics extra and build the default snapshot and report artifacts.

```bash
uv sync --locked --extra dev --extra analytics
uv run --no-sync customer-intelligence run
uv run --no-sync customer-intelligence-eda
```

The analytics command opens the database read-only and reads the calendar from the sibling raw layer's generation TOML. Use `--database` and `--config` to select a snapshot or a separately stored generation TOML. Keep the TOML matched to its database. The command exports summary JSON, computed Markdown evidence, aggregate CSVs, churn-observation Parquet, and twelve figures to the ignored `reports/generated/` directory. It fails if analytical and canonical totals disagree.

For a small independent run:

```bash
uv run --no-sync customer-intelligence run --config config/small.toml --output data/processed/smoke
uv run --no-sync customer-intelligence-eda --database data/processed/smoke/processed/customer_intelligence.duckdb --output reports/generated-small
```

The checked-in notebooks show the default snapshot. Re-execute them from clean kernels after generating the default report artifacts:

```bash
uv run --no-sync jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=180 --ExecutePreprocessor.record_timing=False notebooks/0*.ipynb
```

## Onboarding experiment results

The customer-level intention-to-treat comparison included **50,000** randomized assignments. Thirty-day activation increased from **77.07% to 83.14%** (**+6.07 pp**, 95% CI **+5.38 to +6.77**). Engagement increased by **1.75 events per assigned customer**. The day-90 retention estimate was **+0.24 pp** (95% CI **−0.30 to +0.77**). The synthetic product rollout gate passed, while the modeled return at a $0.20 onboarding cost remained uncertain with a negative point estimate.

![Activation and guardrail treatment effects](reports/figures/experiment_effects.png)

[Prespecified experiment design](docs/experiment_design.md) · [Executive experimentation report](reports/experiment_analysis.md)

1. [Experimental design and power](notebooks/04_experimental_design_and_power.ipynb)
2. [A/B testing and treatment effects](notebooks/05_ab_testing_and_treatment_effects.ipynb)
3. [Survival and business impact](notebooks/06_survival_analysis_and_business_impact.ipynb)

## Reproduce Milestone 3

With Python 3.12, install the locked experiment and analytics extras, then run from the repository root.

```bash
uv sync --locked --extra dev --extra analytics --extra experiment
uv run --no-sync customer-intelligence run
uv run --no-sync customer-intelligence-experiment
uv run --no-sync python -m customer_intelligence.experimentation.simulation --repeats 128
uv run --no-sync jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=180 --ExecutePreprocessor.record_timing=False notebooks/0[456]*.ipynb
```

The CLI writes customer-level Parquet, statistical tables, decision metadata and ten figures to `reports/generated-experiment/`. SciPy and Statsmodels support inference, adjustment and planning. The survival module computes Kaplan–Meier with pointwise Greenwood intervals and a two-sample log-rank test. The corresponding generation TOML is inferred from the database path. Pass `--config` to locate it separately.

For a small run on the Milestone 2 smoke snapshot:

```bash
uv run --no-sync customer-intelligence run --config config/small.toml --output data/processed/smoke
uv run --no-sync customer-intelligence-experiment --database data/processed/smoke/processed/customer_intelligence.duckdb --output reports/generated-experiment-small
```

## Churn prediction and customer segmentation

The pipeline builds **34 point-in-time predictors** from customer attributes, product activity, behavioral trends, billing, support and observable service exposure. It uses separate training, calibration, validation and test blocks, then scores the current active customer population with unknown future labels. It also fits K-means to current behavior without using churn outcomes or predicted probabilities.

Calibrated **Logistic Regression** won on validation AP. On the final test it achieved **0.549 ROC-AUC** and **0.0572 AP** against **0.0484 prevalence**. Business-rule, Random Forest and XGBoost test AP were **0.0512**, **0.0570**, and **0.0571** respectively. The selected model estimated **$36,189** in next-month MRR exposure across **22,507** active customers. The cost-sensitive validation policy recommended **no outreach** under the modeled assumptions. Four descriptive customer segments highlighted engagement, payment history and support differences.

![Churn precision–recall comparison](reports/figures/ml_precision_recall.png)

![Behavioral profiles and recurring revenue exposure](reports/figures/ml_segment_profiles_and_exposure.png)

[Executive machine learning report](reports/machine_learning_analysis.md) · [Model card](docs/model_card.md) · [Feature and evaluation methodology](docs/modeling_methodology.md) · [Aggregate results](reports/ml_summary.json)

1. [Feature engineering and model design](notebooks/07_feature_engineering_and_model_design.ipynb)
2. [Churn prediction and model evaluation](notebooks/08_churn_prediction_and_model_evaluation.ipynb)
3. [Model explainability and customer segmentation](notebooks/09_model_explainability_and_customer_segmentation.ipynb)

## Reproduce Milestone 4

```bash
uv sync --locked --extra dev --extra analytics --extra ml
uv run --no-sync customer-intelligence run
uv run --no-sync customer-intelligence-ml run
uv run --no-sync jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=180 --ExecutePreprocessor.record_timing=False notebooks/0[789]*.ipynb
```

The CLI supports individual stages `features`, `train`, `score`, `segment`, and `report`. Local Parquet and Joblib artifacts and regenerated charts live in git-ignored `reports/generated-ml/`. Load only trusted, locally generated Joblib artifacts. Model fitting uses Scikit-learn and XGBoost, with SHAP explaining the XGBoost benchmark.

For the small profile:

```bash
uv run --no-sync customer-intelligence run --config config/small.toml --output data/processed/smoke
uv run --no-sync customer-intelligence-ml run --database data/processed/smoke/processed/customer_intelligence.duckdb --output reports/generated-ml-small --quick
```

A dataset without adequate chronological coverage or class variation exits with a diagnostic. The full-scale report and checked-in notebooks use the default snapshot.

## Revenue forecasting and financial planning

Damped Holt won one-month validation MAE for both ending MRR (**$2,476**) and cash collections (**$2,713**). Its final one-month holdout MAE was **$18,817 MRR** and **$13,236 cash**. Undamped Holt had lower errors on the holdout. The locked January 2026 forecasts were **$774,917 ending MRR** and **$769,408 cash**, from December observed values of $806,533 and $802,580.

The financial planning cases produce month-12 ending MRR of **$383,898 downside**, **$528,107 base**, and **$824,061 upside**. With 4,000 conditional simulations per case, the base scenario fell below the hypothetical $625,000 month-12 MRR target in **96.45%** of draws. These scenarios use stated acquisition, churn, mix and payment assumptions.

![Revenue and cash prediction intervals](reports/figures/forecast_prediction_intervals.png)

![Reconciled financial scenarios](reports/figures/forecast_driver_scenarios.png)

[Executive forecasting report](reports/revenue_forecasting_analysis.md) · [Prespecified forecasting methodology](docs/forecasting_methodology.md) · [Aggregate results](reports/forecast_summary.json)

1. [Time-series analysis and forecasting](notebooks/10_time_series_analysis_and_forecasting.ipynb)
2. [Forecast evaluation and uncertainty](notebooks/11_forecast_evaluation_and_uncertainty.ipynb)
3. [Financial scenarios and Monte Carlo](notebooks/12_financial_scenarios_and_monte_carlo.ipynb)

## Reproduce Milestone 5

```bash
uv sync --locked --extra dev --extra analytics
uv run --no-sync customer-intelligence run
uv run --no-sync customer-intelligence-forecast
uv run --no-sync jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=180 --ExecutePreprocessor.record_timing=False notebooks/1[012]*.ipynb
```

The CLI exports historical series, candidate forecasts, failure diagnostics, backtests, intervals, scenario projections, sensitivities, simulation summaries and figures under `reports/generated-forecast/`. Use `--scenarios` to pass a case TOML and `--draws` or `--seed` to control conditional simulation. Optionally pass `--ml-output reports/generated-ml` after running Milestone 4 on the same snapshot for a separately reconciled current-only risk exposure reference.

For the small profile:

```bash
uv run --no-sync customer-intelligence run --config config/small.toml --output data/processed/smoke
uv run --no-sync customer-intelligence-forecast --database data/processed/smoke/processed/customer_intelligence.duckdb --output reports/generated-forecast-small --draws 200
```

The six-month smoke snapshot supplies short-history benchmarks and financial scenarios. Methods and prediction intervals without enough history are disclosed in the exported records.

## Interactive Customer Intelligence dashboard

The local Streamlit app connects business performance, customer behavior, recurring revenue, experiments, churn models and financial scenarios. It uses read-only DuckDB aggregates, generated milestone artifacts and Plotly interactive charts.

![Executive overview with synthetic customer, revenue and risk KPIs](docs/screenshots/executive-overview.png)

| Page | Explore |
|---|---|
| Executive overview | Monthly operating KPIs, historical trends, current-cutoff risk exposure and latest forecast |
| Customer analytics | Date, plan, region and tenure filters, acquisition, engagement, churn and cohort heatmap |
| Revenue intelligence | Payment performance, plan and region revenue, and a monthly MRR reconciliation |
| Statistical experimentation | Onboarding effects, subgroup and survival estimates, and prospective power |
| Machine learning | Model evaluation, calibration, segment profiles, separate SHAP, and full-mode synthetic risk lookup |
| Forecasting & planning | Issuance-specific intervals, rolling backtests, conditional simulation and a resettable scenario form |
| Methodology | Architecture, metric definitions, limitations, and notebook and report links |

[Dashboard guide](docs/dashboard_guide.md) · [Dashboard screenshots](docs/screenshots) · [Forecast report](reports/revenue_forecasting_analysis.md) · [Model card](docs/model_card.md)

### Start with the aggregate demo

```bash
uv sync --locked --extra dashboard
CI_DASHBOARD_MODE=demo uv run --no-sync streamlit run dashboard/app.py --server.address 127.0.0.1
```

Open `http://localhost:8501`. The demo uses the tracked aggregate outputs from the reference synthetic run. It supports filters, charts, power and scenario calculations, and aggregate downloads. Individual synthetic scores and local explanations require full mode.

### Reproduce the full local dashboard

```bash
uv sync --locked --extra dev --extra analytics --extra dashboard
uv run --no-sync customer-intelligence run
uv run --no-sync customer-intelligence-eda
uv run --no-sync customer-intelligence-experiment
uv run --no-sync customer-intelligence-ml run
uv run --no-sync customer-intelligence-forecast --ml-output reports/generated-ml
uv run --no-sync streamlit run dashboard/app.py --server.address 127.0.0.1
```

Use **Full local** in the sidebar. Analytical jobs run independently of page navigation. Changing the date filter does not change the completed trial, final model evaluation or latest forecast issuance. Synthetic risk scores have modest discrimination, and the forecast reference contains 24 months. Financial calculator results are hypothetical. See the [guide](docs/dashboard_guide.md) for the artifact contract, controls and dark presentation.

## Methodology and roadmap

- [Data dictionary](docs/data_dictionary.md)
- [Generation methodology](docs/data_generation_methodology.md)
- [Architecture and repository layout](docs/architecture.md)
- [Analytical methodology and leakage prevention](docs/analytical_methodology.md)

Milestone 7 can polish the public portfolio narrative, package a review-ready demonstration, and prepare role-specific interview walkthroughs.

All records and observed outcomes are synthetic. Rates, relationships and operational performance depend on the simulation assumptions.
