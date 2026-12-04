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
