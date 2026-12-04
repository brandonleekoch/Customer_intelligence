# Customer Intelligence dashboard

The application connects the project's five analysis milestones in a local Streamlit interface. The reference data is synthetic. Dashboard interactions are read-only, apart from browser session state and explicit aggregate CSV downloads.

## Start the dashboard

Use Python 3.12 and uv from the repository root.

```bash
uv sync --locked --extra dashboard
uv run --no-sync streamlit run dashboard/app.py --server.address 127.0.0.1
```

Open `http://localhost:8501` locally. The sidebar **Data source** can switch between **Full local** and **Portfolio demo**. The default uses full mode when the canonical database and generation config are present. Otherwise it visibly selects the tracked portfolio demo.

To force the demo at startup:

```bash
CI_DASHBOARD_MODE=demo uv run --no-sync streamlit run dashboard/app.py --server.address 127.0.0.1
```

The demo supplies actual computed monthly, plan, cohort, experiment, model and forecast aggregates from the reference snapshot. It retains filters, charts, calculators and aggregate downloads. Individual synthetic customer lookup, per-customer explanation contributions, sampled PCA coordinates and sampled SHAP distributions require full mode. Demo outreach capacities use the tracked exact 5%, 10%, and 20% ranking aggregates.

For a local dark presentation:

```bash
uv run --no-sync streamlit run dashboard/app.py --server.address 127.0.0.1 --theme.base dark --theme.backgroundColor '#111b2a' --theme.secondaryBackgroundColor '#192b40' --theme.textColor '#eff5ff' --theme.primaryColor '#68dcbe'
```

## Full local reproduction

```bash
uv sync --locked --extra dev --extra analytics --extra dashboard
uv run --no-sync customer-intelligence run
uv run --no-sync customer-intelligence-eda
uv run --no-sync customer-intelligence-experiment
uv run --no-sync customer-intelligence-ml run
uv run --no-sync customer-intelligence-forecast --ml-output reports/generated-ml
uv run --no-sync streamlit run dashboard/app.py --server.address 127.0.0.1
```

The dashboard does not run these analytical jobs during navigation. The EDA command is included to reproduce the portfolio artifacts. The dashboard uses its validated DuckDB views directly in full mode rather than needing a separate EDA CSV copy.

| Source | Contract |
|---|---|
| Canonical snapshot | `data/processed/customer_intelligence.duckdb` and its matching `data/raw/generation.toml`. DuckDB opens read-only and reconciles monthly and plan histories. |
| Experiment | `reports/generated-experiment/` aggregate population, effects, guardrail, subgroup, survival and financial tables. Assigned and eligible counts by variant must match the canonical snapshot. |
| Predictive models | `reports/generated-ml/` model and score metadata, aggregate tables, and `segmented_scores.parquet`. Current scores must match canonical customer IDs, cutoff, plan, region and subscription price. A precomputed `local_contributions.parquet` is available for the selected logistic model after scoring. |
| Forecasting | `reports/generated-forecast/` model, historical, backtest and scenario outputs. Issuance, observed months, subscriber stock, MRR and cash must match the selected snapshot. |
| Demo | Versioned aggregate CSV and JSON files in `dashboard/assets/demo/`. Refresh from the matching reference run with `uv run --no-sync python -m dashboard.services.demo_export`. |

Advanced local use can set `CI_DASHBOARD_MODE=full`, `CI_DASHBOARD_DATA`, and `CI_DASHBOARD_REPORTS` to choose a different snapshot root. The data root must have the same `processed/` and `raw/` structure, and reports must use the documented stage directory names.

Aggregates are cached by snapshot file identity, including modification time, size and replacement inode. Stage tables load only when a page needs them. Full mode aggregates product events in DuckDB. The risk explorer uses parameterized Parquet queries and returns a single score and matching context. It displays precomputed numeric contributions and does not deserialize Joblib or retrain models.

## Pages and controls

| Page | Main interaction and interpretation |
|---|---|
| Executive overview | Select a closed month for KPIs. Total acquired is cumulative through that close, cash is monthly, and risk exposure is shown only for the latest matching model cutoff. Latest-issuance forecasts and the completed experiment are explicitly labeled. |
| Customer analytics | Filter complete reporting months, plan, region, and tenure. Rates are computed after summing denominator counts. Cohort filters select acquisition cohorts and display only observed ages up to the report end. The original cohort size remains the denominator. Blank cells are outside the available or selected age window. |
| Revenue intelligence | Filter month, plan and region. Explore contract MRR, cash, ARPU, failures and a selectable month-close MRR waterfall. Failed attempts are unsuccessful collections. ARR is 12 times closing MRR. |
| Statistical experimentation | Select outcomes and subgroup dimensions. Completed estimates keep their original intent-to-treat population and follow-up. The calculator changes planning baseline, lift, arm size, target power and alpha independently. |
| Machine learning | Compare validation and final test, reliability, confusion, and top-capacity gains. Search a synthetic ID in full mode and view the exact cutoff score. Logistic local terms explain the raw score before calibration. XGBoost SHAP explains a separate benchmark. Outreach cost and avoidable-churn settings are hypothetical. |
| Forecasting & planning | Choose the statistical target, interval level, holdout horizon and planning case. Use the scenario form to change acquisition, churn, plan mix, failures, horizon and target. Click **Recalculate scenario** or **Reset to defaults**. Monte Carlo summaries are precomputed from Milestone 5. |
| Methodology | Review the pipeline, metric caveats and links to source documents, reports and notebooks. |

## Troubleshooting and limitations

- Missing database or generation settings in full mode produce a setup message. Run the generation command or switch to demo.
- An unavailable page artifact displays its stage command. Regenerate that stage against the same canonical database and reload. For current customer contributions, rerun `customer-intelligence-ml score` in the trusted local workspace after training.
- A customer ID may appear in the database without a current active score. The explorer shows an empty result for those IDs.
- Zero denominators render as unavailable rates. Empty filters and forecasts without interval evidence have explicit notices.
- Streamlit stacks layout elements on narrower screens. The app is designed for desktop analysis. Dark presentation uses the same data and plotting theme with dark backgrounds.
- Report results are synthetic. Churn discrimination is modest, subgroup estimates are exploratory, and forecast evidence is limited to 24 reference months. Financial calculator inputs are assumptions, not statistical forecasts or proven intervention effects.
