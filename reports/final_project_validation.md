# Final project validation

This report records local validation for the proposed v1.0.0 portfolio release. The full reproduction and fresh demo were run against `0d8cf7ee7bc8ed5c4691426b9ea733325036d9bb`, based on main at `8983ca1` after PR #6 merged. This validation report was recorded in a subsequent documentation-only commit.

**Hosted GitHub Actions: Deferred due to account usage allowance.** Hosted validation can resume when the allowance resets on December 16, 2026.

## Completed milestones

| Milestone | Implemented functionality |
|---|---|
| 1 | Seeded subscription SaaS generator, raw Parquet, canonical DuckDB and relational integrity checks |
| 2 | Reconciled recurring revenue, payment analysis, churn and retention cohorts with DuckDB SQL |
| 3 | Randomized onboarding, intent-to-treat estimation, survival and power analysis, simulation |
| 4 | Point-in-time features, temporal model evaluation, calibration, contribution analysis and behavioral segmentation |
| 5 | Rolling-origin forecasting, driver-based planning and conditional Monte Carlo simulation |
| 6 | Seven Streamlit pages, full local access and a tracked aggregate demo |
| 7 | Portfolio README, reproducibility and hosting instructions, case study, interview and profile materials, proposed release notes |

The seeded generator writes raw Parquet. Validation builds the canonical DuckDB database and canonical Parquet. SQL metrics support the EDA, point-in-time features, and forecasting. Experimentation uses canonical assignments and downstream outcomes. Model scoring can inform a current exposure check in forecasting, while the forecast fits historical monthly metrics. The dashboard reads local queries and exported analytical artifacts in full mode, or tracked reference aggregates in demo mode. [Architecture](../docs/architecture.md) · [Full reproduction](../docs/reproduction.md)

## Verified scale

| Metric | Count |
|---|---:|
| Synthetic customers | 50,000 |
| Canonical product events | 6,433,972 |
| Canonical tables | 7 |
| Historical months | 24 |
| Engineered predictive features | 34 |
| Test-set model benchmarks | 5 |
| Behavioral segments | 4 |
| Automated tests passed locally | 53 |
| Executed notebooks checked | 12 |
| Tracked analytical figures | 49 |
| Dashboard pages | 7 |
| Genuine dashboard screenshots | 8 |

The canonical build also produced 50,000 subscription rows, 588,645 transaction rows, 57,540 tickets, 50,000 experiment assignments, and 27,493 churn events. The project's [README](../README.md#what-the-analyses-found) categorizes project findings by evidence type.

## Local reproduction and artifact checks

Ruff lint and format checks passed, and pytest passed all 53 tests. The full workflow rebuilt the data, EDA, experiment and repeated-design simulation. Model training selected sigmoid-calibrated Logistic Regression. Scoring and segmentation covered 22,507 eligible current customers. Forecasting and financial planning completed, including 4,000 Monte Carlo draws per scenario. The small-profile generation, EDA, experimentation, quick ML workflow and forecasting commands also completed. All 12 notebooks executed in fresh kernels and wrote copies to a scratch directory. Both tracked and rerun notebooks passed schema validation and contained no error outputs. The 49 regenerated analytical figures matched the tracked figures byte for byte. The demo exporter produced no diff against the tracked aggregates. All eight screenshot PNGs decoded successfully.

## Local dashboard and hosting

The clean checkout had no DuckDB database, generated customer-level Parquet or serialized model. The dashboard-only locked install passed. Local Chromium rendered all seven demo pages. Streamlit AppTest checked the displayed December MRR and January cutoff exposure, including suppression of the exposure on a historical selection. Installing the hosting requirements into a separate Python 3.12 environment also passed. With the mode environment variable unset, all seven pages selected and rendered the portfolio demo. The model stack was unnecessary for demo startup. Additional AppTest runs exercised the customer plan filter, experiment power calculator and financial scenario form, including invalid inputs and reset. Missing and malformed copies of the history artifact showed restoration guidance.

Streamlit Community Cloud is a candidate for an owner-managed free demonstration from the existing public repository. Locally validated inputs are the Python 3.12 environment, `dashboard/app.py`, tracked aggregates and [dashboard requirements](../dashboard/requirements.txt). No hosting account, remote deployment, or paid resources were used. Provider builds, internet-facing behavior and future free-tier suitability remain unverified. [Deployment guide](../docs/deployment.md)

The full dashboard also rendered all seven pages in Chromium and Streamlit AppTest. Both verified that synthetic customer 3 displayed a 2.65% score and selected Logistic Regression contributions. Browser checks also exercised the financial scenario form and power calculator and inspected dark mode and a 430 px viewport.

## Review limits and release decision

Synthetic data and simulated treatment assignment limit external validity. Churn discrimination was modest, with test average precision of 0.0572 and a prevalence of 0.0484. The 24 monthly observations and limited holdout constrain forecast and interval evaluation. Some ARIMA fits experienced convergence issues, which the forecasting report documents. Financial scenarios and simulations depend on hypothetical inputs. [Forecasting analysis](revenue_forecasting_analysis.md)

The repository has no owner-selected license. MIT is a suitable option for consideration if the owner wants permissive reuse. Installed dependencies declare their own licenses, including MIT, BSD-family, Apache and PSF terms. Review their redistribution terms and notices before redistributing dependencies. The tracked-file review covers common credential patterns, local paths, generated datasets and model binaries, and internal documentation and notebook links. It does not establish comprehensive security or external link uptime.

Owner review and merge, the license decision, a potential v1.0.0 tag and release, and optional deployment remain separate owner actions. [Proposed release notes](../docs/release_notes_v1.0.0.md)

## Local execution record

Python 3.12.14 and the existing uv lockfile were used locally. Paths beginning with `/tmp` identify disposable local harnesses, environments or notebook outputs. The clean-clone command expresses the original checkout path relative to its repository root. Streamlit and Jupyter emitted runtime warnings during local testing. Forecast fitting emitted expected Statsmodels initialization warnings. Review the forecasting report for candidate limitations.

### Full-size pipeline, notebook execution and application checks

| Exact command | Exit code |
|---|---:|
| `git rev-parse HEAD` | 0 |
| `uv sync --locked --extra dev` | 0 |
| `uv run --no-sync ruff check .` | 0 |
| `uv run --no-sync ruff format --check .` | 0 |
| `uv run --no-sync pytest` | 0 |
| `uv run --no-sync customer-intelligence run --config config/small.toml --output data/processed/smoke` | 0 |
| `uv sync --locked --extra dev --extra analytics --extra dashboard` | 0 |
| `uv run --no-sync customer-intelligence generate` | 0 |
| `uv run --no-sync customer-intelligence build` | 0 |
| `uv run --no-sync customer-intelligence-eda` | 0 |
| `uv run --no-sync customer-intelligence-experiment` | 0 |
| `uv run --no-sync python -m customer_intelligence.experimentation.simulation --repeats 128` | 0 |
| `uv run --no-sync customer-intelligence-ml features` | 0 |
| `uv run --no-sync customer-intelligence-ml train` | 0 |
| `uv run --no-sync customer-intelligence-ml score` | 0 |
| `uv run --no-sync customer-intelligence-ml segment` | 0 |
| `uv run --no-sync customer-intelligence-ml report` | 0 |
| `uv run --no-sync customer-intelligence-forecast --ml-output reports/generated-ml` | 0 |
| `uv run --no-sync python -m dashboard.services.demo_export` | 0 |
| `env CI_DASHBOARD_MODE=full PYTHONPATH=. uv run --no-sync python /tmp/customer-intelligence-m6-apptest.py` | 0 |
| `uv run --no-sync jupyter nbconvert --to notebook --execute --output-dir=/tmp/ci-executed-notebooks --ExecutePreprocessor.timeout=180 --ExecutePreprocessor.record_timing=False notebooks/01_data_understanding.ipynb notebooks/02_customer_and_revenue_analytics.ipynb notebooks/03_engagement_and_churn_analysis.ipynb notebooks/04_experimental_design_and_power.ipynb notebooks/05_ab_testing_and_treatment_effects.ipynb notebooks/06_survival_analysis_and_business_impact.ipynb notebooks/07_feature_engineering_and_model_design.ipynb notebooks/08_churn_prediction_and_model_evaluation.ipynb notebooks/09_model_explainability_and_customer_segmentation.ipynb notebooks/10_time_series_analysis_and_forecasting.ipynb notebooks/11_forecast_evaluation_and_uncertainty.ipynb notebooks/12_financial_scenarios_and_monte_carlo.ipynb` | 0 |
| `git diff --exit-code -- dashboard/assets/demo` | 0 |

### Additional small-profile commands

| Exact command | Exit code |
|---|---:|
| `uv run --no-sync customer-intelligence-eda --database data/processed/smoke/processed/customer_intelligence.duckdb --output reports/generated-small` | 0 |
| `uv run --no-sync customer-intelligence-experiment --database data/processed/smoke/processed/customer_intelligence.duckdb --output reports/generated-experiment-small` | 0 |
| `uv run --no-sync customer-intelligence-ml run --database data/processed/smoke/processed/customer_intelligence.duckdb --output reports/generated-ml-small --quick` | 0 |
| `uv run --no-sync customer-intelligence-forecast --database data/processed/smoke/processed/customer_intelligence.duckdb --output reports/generated-forecast-small --draws 200` | 0 |

### Isolated checkout and hosting dependency checks

| Exact command | Exit code |
|---|---:|
| `git clone --no-local --branch milestone-07-portfolio-publication "$(git rev-parse --show-toplevel)" /tmp/ci-m7-clean-QBbF2n` | 0 |
| `git rev-parse HEAD` | 0 |
| `test ! -e data/processed/customer_intelligence.duckdb && test -z "$(find . -name '*.joblib' -o -name '*.parquet')"` | 0 |
| `uv sync --locked --extra dashboard` | 0 |
| `env CI_DASHBOARD_MODE=demo PYTHONPATH=. uv run --no-sync python /tmp/customer-intelligence-m6-apptest.py` | 0 |
| `uv venv --python 3.12 /tmp/ci-hosting-env` | 0 |
| `uv pip install --python /tmp/ci-hosting-env/bin/python -r dashboard/requirements.txt` | 0 |
| `env -u CI_DASHBOARD_MODE PYTHONPATH=. /tmp/ci-hosting-env/bin/python /tmp/ci-m7-host-smoke.py` | 0 |
| `bash /tmp/ci-m7-demo-browser.sh` (including the launch command below) | 0 |
| `CI_DASHBOARD_MODE=demo uv run --no-sync streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8541 --server.headless true` | 0 |

### Supplementary checks

| Exact command | Exit code |
|---|---:|
| `CI_DASHBOARD_MODE=demo uv run --no-sync streamlit run dashboard/app.py --server.address 127.0.0.1` | Running through health check, then stopped |
| `curl -fsS --retry 8 --retry-connrefused http://127.0.0.1:8501/_stcore/health` | 0 |
| `CI_DASHBOARD_MODE=demo UV_CACHE_DIR=/tmp/ci-uv uv run --no-sync python /tmp/ci-m7-interactions.py` | 0 |
| `CI_DASHBOARD_MODE=full bash /tmp/customer-intelligence-m6-browser.sh` | 0 |
| `UV_CACHE_DIR=/tmp/ci-uv uv run --no-sync python /tmp/ci-m7-artifacts.py` | 0 |
| `UV_CACHE_DIR=/tmp/ci-uv uv export --locked --no-dev --extra dashboard --no-emit-project --no-hashes --no-annotate --no-header &#124; diff - <(sed '1d;/^$/d;/^# Install/d;/^\.$/d' dashboard/requirements.txt)` | 0 |
| `python /tmp/ci-m7-audit.py` | 0 |
| `git diff --cached --check` | 0 |

The repository audit checked 218 tracked files and 225 relative documentation destinations or anchors. No tracked file exceeded 5 MiB. Findings were reconciled against the regenerated data and reports. The repository is ready for portfolio review with a verified local demonstration. Hosted Actions and live hosting remain unverified.
