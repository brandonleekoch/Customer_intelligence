# Architecture

The generation stage uses a temporary DuckDB connection and SQL relations to simulate customer-month histories. It publishes seven compressed Parquet files plus a copy of the generation settings. The build stage materializes the snapshots under the DuckDB `raw` schema, audits event repetitions, then inserts into typed canonical tables in dependency order. Exact repeated product rows are collapsed. Conflicting event payloads sharing an ID fail the primary key. Other duplicates, missing required values, and orphaned references fail DuckDB constraints. SQL business rules check chronology, prices, one charge per active month, and enrollment consistency.

The database and canonical Parquet are staged before publication. A validation failure leaves the previous processed outputs intact. Publication replaces artifacts individually. Run one writer per output directory and query after a run completes. A failed or interrupted publication can be regenerated from the same config.

| Location | Purpose |
|---|---|
| `.github/workflows/` | Lightweight lint, test and smoke-generation job |
| `config/` | Small dataset profile, with defaults packaged alongside the generator |
| `data/raw/` | Raw Parquet inputs and generation config |
| `data/processed/` | Local DuckDB snapshot and canonical Parquet exports |
| `docs/` | Schema, methodology and architecture |
| `sql/` | Runnable verification and view queries |
| `src/customer_intelligence/data/` | Installable simulation, ingestion and validation code |
| `tests/` | End-to-end and data corruption checks |
| `notebooks/` | Reserved for exploratory analysis |
| `src/customer_intelligence/analytics/` | Reserved for metrics and cohort analysis |
| `src/customer_intelligence/experimentation/` | Reserved for statistical and experiment analysis |
| `src/customer_intelligence/features/` and `models/` | Reserved for feature engineering and churn modeling |
| `src/customer_intelligence/forecasting/` | Reserved for revenue forecasts |
| `dashboard/` | Reserved for Streamlit |

Git tracks the raw and processed directory markers. Future empty directories are represented by this layout until their first implementation.

## Milestone 2 analytical layer

`customer-intelligence-eda` opens the Milestone 1 DuckDB snapshot read-only and obtains its calendar from the adjacent generation TOML. Packaged SQL builds temporary calendar and reporting relations. A customer-month table joins one pre-aggregated usage, support and billing row per key, preserving exposure in the absence of events. Separate SQL views produce point-in-time observations, acquisition cohorts, revenue, operating metrics and data quality comparisons.

The CLI exports small ordered CSV tables, a point-in-time Parquet dataset, a JSON summary, Markdown evidence and twelve PNG figures under the output directory. The default `reports/generated/` artifacts are ignored by Git. Selected figures and three executed notebooks are tracked for portfolio viewing. Core analytical output is independent of notebook execution. The existing lightweight CI invokes the SQL integration tests without installing the analytics visualization extra.

## Milestone 3 experimentation layer

The experiment CLI opens the canonical DuckDB snapshot read-only and uses the generation TOML for administrative observation boundaries. Packaged SQL aggregates each post-assignment fact independently to eligible customer-level outcomes. Python calculates balance, effects, power, survival, regression, and illustrative cost sensitivity on these bounded aggregates. The simulation entry point reuses the existing generator and canonical build in temporary directories. Charts and notebooks consume the resulting summary tables.

## Milestone 4 modeling layer

The feature builder reuses the Milestone 2 exposed customer-month table and enriches it with timestamped event, payment and support aggregates. It exports separate labeled and current customer-cutoff Parquet datasets. Modeling fits training-only preprocessing and selects candidate hyperparameters, calibration and outreach policy in chronological blocks. The selected Joblib artifact, metadata and per-customer scores stay in the git-ignored output. Current K-means fits behavior only, with risk and MRR joined afterward. Reports and notebooks use compact CSV/JSON summaries and PNGs.

## Milestone 5 financial forecasting

The forecast CLI opens the canonical snapshot read-only and reuses Milestone 2 monthly and plan views to build complete financial time series. It verifies plan and portfolio ledgers before expanding-window backtesting. Candidate fits use observed prefixes only, with a validation-selected specification and a chronological holdout. Historical driver benchmarks and future scenario simulations share a fixed-price subscriber and cash ledger. Statistical forecasts, exploratory intervals, scenario paths and conditional simulation percentiles are exported separately. An optional matching Milestone 4 scored population supplies a current-only exposure check. Large landmark simulation samples and regenerated reports remain in the ignored output directory.

## Milestone 6 dashboard

The Streamlit entry point under `dashboard/` selects one of seven views. Views use shared Plotly and metric components and page-scoped controls. The data service binds each request to a full local snapshot or the tracked aggregate demo. DuckDB aggregates live records on a read-only connection, with a snapshot-token cache for reused monthly results. Prepared CSV, JSON and bounded Parquet reads supply experiment, model and forecast results. No model artifacts are deserialized by the dashboard. An offline scoring step exports matching logistic contributions as numeric Parquet. Scenario calculation reuses the Milestone 5 plan ledger and power calculation reuses the Milestone 3 planning functions.
