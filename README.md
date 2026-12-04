# Customer Intelligence

Customer Intelligence is an end-to-end data science portfolio project for a fictional subscription SaaS business. The business needs to understand which customers stay, what drives changes in paid revenue, and whether onboarding improvements increase product adoption. This project builds the data foundation for answering those questions with SQL, statistical analysis and machine learning.

Milestone 1 established seeded data generation, canonical DuckDB, validated Parquet and data quality checks. **Milestone 2** adds exploratory analysis, advanced SQL reporting, reproducible figures and a leadership report from the default 24-month synthetic snapshot.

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

## Methodology and roadmap

- [Data dictionary](docs/data_dictionary.md)
- [Generation methodology](docs/data_generation_methodology.md)
- [Architecture and repository layout](docs/architecture.md)
- [Analytical methodology and leakage prevention](docs/analytical_methodology.md)

Milestone 3 can evaluate the randomized onboarding experiment with prespecified metrics, a fixed follow-up window, and uncertainty estimates. Later milestones can cover segmentation, churn prediction and explainability, revenue forecasting, and a Streamlit dashboard.

All records and observed outcomes are synthetic. Rates, relationships and operational performance depend on the simulation assumptions.
