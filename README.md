# Customer Intelligence

Customer Intelligence is an end-to-end data science portfolio project for a fictional subscription SaaS business. The business needs to understand which customers stay, what drives changes in paid revenue, and whether onboarding improvements increase product adoption. This project builds the data foundation for answering those questions with SQL, statistical analysis and machine learning.

**Milestone 1** delivers seeded data generation, seven relational tables, raw and validated Parquet, a constrained DuckDB database, two monthly SQL views, and automated quality checks.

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
```

Python 3.12 provides the CLI and configuration, DuckDB runs set-based simulation and validation, and Parquet stores the portable datasets. uv locks dependencies. Ruff, pytest and GitHub Actions cover lightweight CI.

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

## Methodology and roadmap

- [Data dictionary](docs/data_dictionary.md)
- [Generation methodology](docs/data_generation_methodology.md)
- [Architecture and repository layout](docs/architecture.md)
- [Analytical methodology and leakage prevention](docs/analytical_methodology.md)

The next milestone should establish exploratory data analysis, SQL metrics and acquisition cohort retention. Subsequent milestones can add hypothesis testing and onboarding experiment analysis, segmentation, churn prediction and explainability, revenue forecasting, and a Streamlit dashboard.

All data is synthetic and generated from documented assumptions. The project contains no real customer records or observed business outcomes. Simulation outputs do not establish real-world rates, effects or predictive performance.
