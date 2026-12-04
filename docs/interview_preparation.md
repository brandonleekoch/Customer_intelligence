# Interview preparation

Customer Intelligence is an AI-assisted personal project on synthetic data. Use the answers to locate and study the implementation. Practice reproducing calculations and describing what you understand in your own words.

## SQL and data engineering

| Question | Implementation and trade-off |
|---|---|
| Why DuckDB? | The analytical workflow is local and columnar. DuckDB scans and summarizes millions of events without loading all rows into Python or operating a database service. The trade-off is a local analytical snapshot. [Dashboard data access](../dashboard/services/data.py) |
| How are raw and canonical tables separated? | Raw Parquet and the DuckDB raw schema preserve the generated input. The canonical layer applies schema, integrity and business rules before analytics consume it. [Data pipeline](../src/customer_intelligence/data/pipeline.py) |
| How are duplicates detected? | Product-event QA counts repeated event identifiers, removes identical records and uses constraints to reject conflicting identifiers. Follow up with why deduplication on customer ID would lose valid activity. [Data pipeline](../src/customer_intelligence/data/pipeline.py) |
| How is referential integrity validated? | DuckDB primary and foreign keys protect identities and relationships. Business-rule SQL also checks chronology and financial validity. A valid customer key by itself does not show that an event time is eligible. [Schema](../src/customer_intelligence/data/schema.sql) · [Validation](../src/customer_intelligence/data/validate.sql) |
| How do joins avoid inflated metrics? | Aggregate payments, support and product activity to their target customer or subscription-month grain before joining. Reconcile canonical totals after the join. [Metrics](../src/customer_intelligence/analytics/metrics.sql) · [Exploration checks](../src/customer_intelligence/analytics/exploration.sql) |
| Why use calendar spines and window functions? | The spine supplies every report month, including zero-activity periods. Windows provide prior-month changes, cumulative acquisition and trailing activity without collapsing the grain. Follow up by identifying a denominator that should remain null when exposure is zero. [Metrics](../src/customer_intelligence/analytics/metrics.sql) |

## Business intelligence

| Question | Implementation and trade-off |
|---|---|
| How is MRR calculated? | Sum monthly contract prices for customers active at month close. Beginning MRR plus new MRR minus churned MRR reconciles to ending MRR under the fixed-price simulator. [Metrics](../src/customer_intelligence/analytics/metrics.sql) |
| How does MRR differ from cash? | Cash counts paid attempts during the month. MRR represents contracts at close. A customer may pay before canceling, and a failed charge reduces cash without immediately changing MRR. [Definitions](metric_definitions.md) |
| How is churn calculated? | Operating churn counts cancellations from the opening subscriber base divided by that opening count. Predictive churn uses a separate future calendar-month label. [Definitions](metric_definitions.md) |
| What is the cohort denominator? | Divide month-close survivors by the original acquisition cohort size. An observed zero differs from an age the dataset has yet to observe. [Cohort SQL](../src/customer_intelligence/analytics/metrics.sql) |
| How are dashboard metrics reconciled? | Read canonical rollups and validate the financial history. Sum filtered numerator and exposure counts before calculating rates. [Dashboard metrics](../dashboard/services/metrics.py) · [Reconciliation](../src/customer_intelligence/forecasting/history.py) |

## Statistics and experimentation

| Question | Implementation and trade-off |
|---|---|
| Why randomize assignment? | Customer-level assignment supports an estimate of the simulated onboarding effect by balancing expected pre-treatment differences. Repeat events still belong to one experimental unit. [Design](experiment_design.md) |
| What is intent to treat? | Analyze eligible customers by assigned arm, including those with zero activity or early cancellation. The SQL applies full-horizon availability rules to both arms. [Outcomes](../src/customer_intelligence/experimentation/outcomes.sql) |
| How should I interpret the confidence interval? | The interval procedure targets repeated-sample coverage under its assumptions. Newcombe estimates the difference between binary rates. The lower bound also enters a practical activation gate. [Inference](../src/customer_intelligence/experimentation/inference.py) |
| What is power? | Prospective power is the rejection probability at a specified alternative under planning assumptions. The dashboard varies inputs without changing the completed trial. [Planning](../src/customer_intelligence/experimentation/planning.py) |
| What is minimum detectable effect? | The specified effect needed for target power given sample size and baseline. Be ready to solve the reverse problem by calculating required customers per arm at a fixed lift. [Planning](../src/customer_intelligence/experimentation/planning.py) |
| Why check sample ratio mismatch? | An exact binomial allocation test flags a departure from 50/50, a potential signal of assignment or instrumentation problems. Passing the check cannot certify data quality. [Inference](../src/customer_intelligence/experimentation/inference.py) |
| Why correct for multiple testing? | Holm controls family-wise error within the prespecified secondary family. The primary endpoint and exploratory analyses retain their own interpretations. [Design](experiment_design.md) |
| Why did activation improve with inconclusive retention evidence? | The endpoints capture different behaviors and horizons. Activation cleared the product gate; the retention interval includes zero. The trial leaves small retention effects unresolved. [Experiment report](../reports/experiment_analysis.md) |
| What does Kaplan–Meier add? | It estimates time-to-cancellation survival from changing risk sets and administratively censored records. Follow up by explaining which customers leave each risk set. [Survival code](../src/customer_intelligence/experimentation/survival.py) |

## Machine learning

| Question | Implementation and trade-off |
|---|---|
| How is predictive churn defined? | For customers active after the scoring cutoff, the label records a cancellation after that cutoff through the next calendar boundary. Unobservable horizons stay unlabeled. [Feature SQL](../src/customer_intelligence/features/churn.sql) |
| How are point-in-time features generated? | Customer-month rows use observable engagement, billing, support, plan, region, assignment and exposure. Rolling history is bounded at the scoring date. [Feature SQL](../src/customer_intelligence/features/churn.sql) |
| How is leakage prevented? | Facts must precede cutoff, future cancellation is used only for the label, and training uses an allowlist. Preprocessing fits on training rows. Review tests that inject boundary facts. [Feature loader](../src/customer_intelligence/features/dataset.py) · [Model tests](../tests/test_modeling.py) |
| Why chronological evaluation? | Random customer-month splits could fit on later conditions and evaluate earlier ones. Train, calibration, validation and final test preserve label maturity. A separate customer-disjoint sensitivity study addresses a different generalization question. [Temporal splits](../src/customer_intelligence/models/temporal.py) |
| Why Logistic Regression? | It won the prespecified validation AP comparison. Sigmoid calibration was selected separately. Final test results report generalization after locking the choice. [Training](../src/customer_intelligence/models/training.py) · [Model report](../reports/machine_learning_analysis.md) |
| Why was predictive performance modest? | The synthetic churn outcome has a sizable stochastic component and the observable signals offer limited ranking information. Test AP was 0.0572 at 0.0484 prevalence. [Model card](model_card.md) |
| What is average precision? | AP summarizes ranked precision across increases in recall. Compare it to prevalence for context. ROC-AUC instead measures pairwise ranking over positives and negatives. [Evaluation](../src/customer_intelligence/models/evaluation.py) |
| How is calibration evaluated? | Reliability, Brier score and log loss check whether scores match observed frequencies. Compare raw and calibrated scores and discuss why calibration can improve probability estimates without improving ranking. [Evaluation](../src/customer_intelligence/models/evaluation.py) |
| How are decision thresholds selected? | Validation examines capacity, assumed preventability and contact cost. The selected policy abstains under the stated inputs. A real outreach effect requires separate evidence. [Model report](../reports/machine_learning_analysis.md) |
| How does SHAP differ from causal inference? | Benchmark TreeSHAP allocates the XGBoost raw score among inputs. Correlated features can share attribution. Full mode separately shows selected logistic score terms. Neither identifies the effect of an intervention. [SHAP](../src/customer_intelligence/models/explain.py) · [Local contributions](../src/customer_intelligence/models/local_explanations.py) |

## Customer segmentation

| Question | Implementation and trade-off |
|---|---|
| Why K-means? | It creates compact, reproducible groups for exploration. Its distance objective favors compact shapes and depends on feature scaling. [Segmentation](../src/customer_intelligence/models/segmentation.py) |
| Which features are used and scaled? | Current behavioral usage, tenure, failure and support features are standardized before clustering. PCA displays a projection and does not assign groups. [Segmentation](../src/customer_intelligence/models/segmentation.py) |
| How was cluster count chosen? | Compare silhouette among feasible candidates under a minimum cluster-size rule and examine stability. Four groups met the documented selection rule for the reference run. [Model report](../reports/machine_learning_analysis.md) |
| How are segments interpreted? | Compare observed behavior across profiles, then inspect associated risk or revenue. Segment labels summarize the synthetic reference population. [Model report](../reports/machine_learning_analysis.md) |
| How are segments different from risk classes? | Clustering uses unlabeled current behaviors. Supervised risk scores use observed historical churn labels. Scores are joined after clustering to describe groups. [Segmentation](../src/customer_intelligence/models/segmentation.py) |

## Forecasting

| Question | Implementation and trade-off |
|---|---|
| Why benchmark forecasts? | Last observation, mean, drift and seasonal naive establish transparent comparators before adding complexity. The leaderboard compares common origins. [Models](../src/customer_intelligence/forecasting/models.py) |
| Why Damped Holt? | It won one-month validation MAE for MRR and cash. Undamped Holt performed better on the holdout, demonstrating selection uncertainty. [Forecast report](../reports/revenue_forecasting_analysis.md) |
| Why did ARIMA have convergence problems? | Some rolling windows produced nonconverged optimizer fits. Short, changing histories make estimation difficult. The workflow records failures and excludes incomplete validation results from selection. [Models](../src/customer_intelligence/forecasting/models.py) |
| What is rolling-origin backtesting? | Refit using the observed prefix at each origin, score common target months, and freeze selection before holdout. Later fits may use newly observed historical values. [Backtest](../src/customer_intelligence/forecasting/backtest.py) |
| How does a 24-month history limit the result? | There are only two annual cycles and a single six-month holdout forecast. Interval evidence is thinner at longer horizons, especially when usable errors overlap. [Methodology](forecasting_methodology.md) |
| Prediction interval versus confidence interval? | A forecast interval targets a future observation and incorporates error variation. A parameter confidence interval targets uncertainty about an estimated parameter. [Backtest](../src/customer_intelligence/forecasting/backtest.py) |
| Statistical forecast versus scenario? | The selected forecast uses an observed history prefix; the scenario recomputes the financial ledger under chosen acquisition, churn, payment and plan-mix assumptions. [Drivers](../src/customer_intelligence/forecasting/drivers.py) |
| How does Monte Carlo propagate uncertainty? | Each simulated path samples driver variation and carries the subscriber and revenue balance forward. Miss frequencies are conditional on the scenario assumptions. [Drivers](../src/customer_intelligence/forecasting/drivers.py) |

## Application architecture

| Question | Implementation and trade-off |
|---|---|
| How does Streamlit access data? | The shared service reads a local read-only database or tracked aggregate tables and validates matching stage artifacts. [Data access](../dashboard/services/data.py) |
| How does caching work? | Version keys include source identity and file metadata, so changed snapshots invalidate cached reads. Cache placement keeps repeated navigation from scanning events unnecessarily. [Data access](../dashboard/services/data.py) |
| Why avoid raw event data in Pandas? | DuckDB can aggregate the event table in-engine and return small frames for plotting. Python handles presentation and compact calculations. [Metrics](../src/customer_intelligence/analytics/metrics.sql) |
| How are model artifacts consumed? | The app reads safe, scoped prediction and contribution outputs. Model fitting and serialized model loading occur offline in the trusted training workflow. [Risk explorer](../dashboard/services/risk.py) |
| How do full and demo modes differ? | Demo charts and calculators use tracked aggregates. Full mode supplies matching read-only history and individual synthetic scores. [Dashboard guide](dashboard_guide.md) |
| How are financial controls validated? | The scenario form calls the same business-driver calculation, validates plan mix and displays balances checked against the financial identities. [Dashboard tests](../tests/test_dashboard.py) |

## Study plan and practical exercises

1. **Data and SQL.** Read [schema and validation](../src/customer_intelligence/data), run the [verification queries](../sql/milestone_01_checks.sql), and reconcile the December MRR bridge with a hand calculation. Explain why joining monthly engagement to unaggregated payment rows would fan out.
2. **Experimentation.** Open [treatment effects](../notebooks/05_ab_testing_and_treatment_effects.ipynb). Calculate the activation difference from arm counts and explain both interval endpoints. Change the prospective power assumptions and explain why completed trial counts remain fixed.
3. **Models.** Inspect [feature and temporal design](../notebooks/07_feature_engineering_and_model_design.ipynb), [evaluation](../notebooks/08_churn_prediction_and_model_evaluation.ipynb), and [segmentation](../notebooks/09_model_explainability_and_customer_segmentation.ipynb). Explain cutoff and label maturity for one row. Compare AP with prevalence and explain why calibration and ranking answer different questions.
4. **Forecasting.** Trace one origin in [forecast evaluation](../notebooks/11_forecast_evaluation_and_uncertainty.ipynb), list eligible training months and explain the holdout reversal. In [financial scenarios](../notebooks/12_financial_scenarios_and_monte_carlo.ipynb), vary one driver and reconcile projected ending MRR.
5. **Application.** Start from a clean checkout and use the [walkthrough](demo_walkthrough.md). Show the demo and full switches, trace a filtered KPI to its source and explain why the calculators have different evidentiary status from observed results.

Rehearse each exercise without AI, then compare your results to the repository's reports.
