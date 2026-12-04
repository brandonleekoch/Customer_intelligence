# Reproduce the project

Use Python 3.12 and uv from the repository root. The default snapshot generates roughly 6.4 million product events. Allow space for the local database, generated Parquet, reports and model files.

```bash
uv sync --locked --extra dev --extra analytics --extra dashboard
uv run --no-sync customer-intelligence run
uv run --no-sync customer-intelligence-eda
uv run --no-sync customer-intelligence-experiment
uv run --no-sync python -m customer_intelligence.experimentation.simulation --repeats 128
uv run --no-sync customer-intelligence-ml run
uv run --no-sync customer-intelligence-forecast --ml-output reports/generated-ml
uv run --no-sync python -m dashboard.services.demo_export
uv run --no-sync streamlit run dashboard/app.py --server.address 127.0.0.1
```

The first data command combines generation and canonical database construction. The model command builds features, trains and evaluates the models, scores current subscribers, segments customers, and exports evaluation figures. The forecast command fits and backtests candidates and generates the scenario and Monte Carlo results. Generated artifacts remain local. Run the demo exporter only when refreshing the tracked reference aggregates from the matching full-sized dataset.

To execute all analytical notebooks from fresh kernels without replacing tracked notebooks, write executed copies outside the notebook directory:

```bash
uv run --no-sync jupyter nbconvert --to notebook --execute --output-dir=/tmp/ci-executed-notebooks --ExecutePreprocessor.timeout=180 --ExecutePreprocessor.record_timing=False notebooks/*.ipynb
```

Notebook file links below point to the checked-in executed copies. On a host with a read-only home directory, set `JUPYTER_CONFIG_DIR`, `JUPYTER_RUNTIME_DIR` and `IPYTHONDIR` to writable locations.

## Small profile

```bash
uv run --no-sync customer-intelligence run --config config/small.toml --output data/processed/smoke
uv run --no-sync customer-intelligence-eda --database data/processed/smoke/processed/customer_intelligence.duckdb --output reports/generated-small
uv run --no-sync customer-intelligence-experiment --database data/processed/smoke/processed/customer_intelligence.duckdb --output reports/generated-experiment-small
uv run --no-sync customer-intelligence-ml run --database data/processed/smoke/processed/customer_intelligence.duckdb --output reports/generated-ml-small --quick
uv run --no-sync customer-intelligence-forecast --database data/processed/smoke/processed/customer_intelligence.duckdb --output reports/generated-forecast-small --draws 200
```

## Quality checks

```bash
uv sync --locked --extra dev
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest
```

For the aggregate-only startup and dark mode, see the [dashboard guide](dashboard_guide.md). To query the canonical data, see the [SQL checks](../sql/milestone_01_checks.sql) and [advanced SQL examples](../sql/milestone_02_examples.sql).

## Notebook index

| Topic | Executed notebooks |
|---|---|
| Data, retention and revenue | [Data understanding](../notebooks/01_data_understanding.ipynb) · [Customer and revenue](../notebooks/02_customer_and_revenue_analytics.ipynb) · [Engagement and churn](../notebooks/03_engagement_and_churn_analysis.ipynb) |
| Experimentation | [Design and power](../notebooks/04_experimental_design_and_power.ipynb) · [Treatment effects](../notebooks/05_ab_testing_and_treatment_effects.ipynb) · [Survival and impact](../notebooks/06_survival_analysis_and_business_impact.ipynb) |
| Machine learning | [Features and design](../notebooks/07_feature_engineering_and_model_design.ipynb) · [Model evaluation](../notebooks/08_churn_prediction_and_model_evaluation.ipynb) · [Explainability and segmentation](../notebooks/09_model_explainability_and_customer_segmentation.ipynb) |
| Forecasting | [Time series](../notebooks/10_time_series_analysis_and_forecasting.ipynb) · [Evaluation and uncertainty](../notebooks/11_forecast_evaluation_and_uncertainty.ipynb) · [Scenarios and Monte Carlo](../notebooks/12_financial_scenarios_and_monte_carlo.ipynb) |
