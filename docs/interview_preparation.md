# Interview preparation

**Why DuckDB?** The data is already local and columnar. DuckDB can push filters and aggregate 6.4 million events inside the engine, run SQL window functions, and query the canonical snapshot without operating a database service.

**Where do SQL and Python each fit?** SQL produces the calendar, customer-month facts and reporting datasets. Every one-to-many fact is aggregated before joining. Pandas reshapes the small cohort result for a heatmap. NumPy represents the small correlation matrix calculated in SQL, and Matplotlib and Seaborn render the figures.

**How is customer retention calculated?** Month-close cohort survivors are divided by all original members. Monthly operational retention instead uses the opening subscriber population. Lifecycle churn uses that cohort period's exposed risk set. Each denominator answers a different question.

**How would you explain MRR versus cash to finance?** MRR is the contracted monthly value of open subscriptions at a point in time. Cash is paid attempts during a period. A customer can pay for a month and cancel at the close, contributing to cash but leaving ending MRR. A customer with a failed attempt can still contribute to MRR.

**What does right-censoring change?** Later cohorts have fewer observable lifecycle ages. Those cells remain absent and plot as blanks. Active subscriptions are followed only to the administrative boundary. Their recorded follow-up lengths are excluded from the distribution of observed cancellation times. A churn comparison requires a fully observed future horizon.

**How do you avoid point-in-time leakage?** Build one row per eligible customer and cutoff. Use events, payments and support strictly before that cutoff. Use cancellation after that cutoff only for the label. A fixture places an event, ticket and failed payment exactly at the cutoff and checks they stay out of the prior features.

**Does higher product usage prevent churn in this analysis?** The group difference is descriptive. Usage correlates with synthetic latent affinity and may vary with tenure, implied exposure and period. Repeated monthly observations also complicate inference. An experiment or a justified causal design is needed to estimate an intervention effect.

**What are the limits of this dataset?** Outcomes are generated from assumptions, including a forced acquisition cutoff, seasonality and a stochastic churn mechanism. Fixed plans, no payment retries and one subscription per customer simplify reconciliation. Findings demonstrate methodology and need external evidence for real customer decisions.

## Randomized onboarding experiment

| Interview question | Answer from this project |
|---|---|
| Why randomize at the customer level? | Onboarding is assigned once per acquired customer. Inference uses one record per customer, so events from the same customer cannot masquerade as independent observations. |
| What does intent to treat estimate? | It estimates the effect of assignment to the onboarding policy. The denominator retains eligible customers who never engage or cancel early. |
| What does a p-value mean? | It measures how unusual the test statistic would be under the specified null and assumptions. It does not give the probability that the null is true or quantify business value. |
| How do you interpret a 95% interval? | Across repeated samples the interval procedure targets 95% coverage. The Newcombe interval estimates a difference in proportions. The product decision compares its lower bound with the practical threshold. |
| What are Type I and Type II errors? | A Type I error rejects a true null. A Type II error fails to detect a specified effect that exists. At fixed alpha, larger samples generally improve detection for the same effect size. |
| How are power and MDE related? | Power is the probability of rejecting the null at a specified true effect. MDE inverts the power calculation at a given sample size, planning baseline and target power. The project computes 80% and 90% scenarios before considering observed outcomes. |
| How do you check randomization? | An exact binomial test checks sample ratio mismatch against 50/50. Standardized category differences check practical balance for pre-treatment attributes. The pipeline flags anomalies for investigation. |
| Why apply Holm adjustment? | The three prespecified secondary tests form a family. Holm controls family-wise error without requiring independent tests. The primary activation hypothesis is tested separately. |
| When is significance actionable? | The activation effect clears a prespecified practical threshold, but retention is uncertain and the illustrative financial return is negative at the assumed rollout cost. Product, statistical and financial decisions answer different questions. |
| How does Kaplan–Meier handle right-censoring? | It uses the number at risk when each event occurs. Administratively censored customers contribute time until the censoring date, then leave without being counted as cancellations. |
| Why adjust a randomized experiment? | Baseline covariates can improve precision or show sensitivity. Here the primary result remains unadjusted. Logistic standardization averages predicted probabilities under both assignments and robust OLS estimates an adjusted mean effect for events. |
| What are the causal limitations? | Randomization supports a causal interpretation of assignment inside the simulator. Real inference also requires sound instrumentation, limited interference and eligible follow-up. This generator builds in treatment mechanisms and cannot establish transportability. |

## Churn prediction and segmentation

| Interview question | Answer from this project |
|---|---|
| What is supervised here? | Cancellation prediction fits known outcomes. K-means creates behavioral segments without future labels or churn scores. Risk is profiled after clusters are fitted. |
| How does Logistic Regression work? | A linear score maps log-odds to a probability. Check coefficient contrasts for one-hot categories and the one-standard-deviation scale for numeric features. We chose L2 regularization and validated calibration separately. |
| How do Random Forest and boosting differ? | Random Forest averages bootstrap trees grown with randomized feature choices. XGBoost adds compact regularized trees to improve the current ensemble objective. |
| How did you handle class imbalance? | Churn is around 5%. We preserved natural prevalence and evaluated AP, precision, recall, calibration and outreach economics. No future or resampled customer information entered training. |
| How did feature engineering prevent leakage? | Complete monthly history ends strictly before each scoring cutoff. Separate label and eligibility logic uses cancellation state. IDs, outcome dates, future activity and full-lifetime attributes never enter the feature allowlist. |
| Why use temporal validation? | A random customer-month split could fit on future conditions and score earlier rows. We use consecutive train, calibration, validation and test blocks with mature labels at boundaries, plus a customer-disjoint sensitivity. |
| How do you avoid overfitting model selection? | Test stays untouched during bounded tuning, calibration choice and threshold selection. Tree depths, sample sizes and iteration counts are constrained, with a simple benchmark and prevalence model for comparison. |
| ROC-AUC versus AP? | ROC-AUC measures ranking over positive/negative pairs. AP summarizes the precision–recall ranking as recall increases and has a prevalence baseline. The test AP of 0.0572 is only a modest improvement over 0.0484 prevalence. |
| What is calibration? | Calibrated scores match observed outcome frequency in aggregate among similar score groups. Sigmoid calibration improved Brier and log loss a little. It did not improve ranking discrimination. |
| Why did the decision threshold lead to no outreach? | At $1 per contact and 20% assumed preventability, every tested active validation rule had negative one-month net value. A high-capacity ranking metric can improve while the action remains uneconomic. |
| What does SHAP explain? | Contributions sum with a base value to the XGBoost benchmark's raw log-odds. Correlated features can share attribution. SHAP does not measure how changing an input would change a real outcome. |
| What do K-means, PCA and silhouette contribute? | K-means minimizes within-cluster squared distances after scaling. Silhouette compares within-cluster distance to nearest alternative cluster distance. PCA projects the result for visualization and is not used to assign memberships. |
| How would you monitor drift? | Check feature coverage, recent tenure and engagement distributions, score distributions, and delayed observable churn prevalence alongside precision and calibration. Investigate changes before reusing a threshold. |
| Can this model identify preventable churn? | It estimates who cancels under the observed synthetic policy. Effectiveness of outreach requires a separate randomized intervention with relevant costs and outcomes. |

## Revenue forecasting and financial planning

| Interview question | Answer from this project |
|---|---|
| Why forecast cash and MRR separately? | MRR is the recurring contract stock at close. Cash is paid attempts during the report month. They differ because customers can pay before canceling and payment failures reduce cash without reducing contractual MRR. |
| What does stationarity mean here? | Stationary dynamics have time-invariant distributional properties under the model. On this short, changing series, level persistence and a unit-root test do not establish a reliable stationarity conclusion. |
| How do ACF and PACF differ? | ACF describes correlation with lagged values. PACF removes linear relationships through intermediate lags. The project displays both on levels and first differences as descriptive diagnostics. |
| How does ARIMA use differencing? | We fit two small orders with one difference and either one AR or one MA term. Several optimizers did not converge, so those specifications lacked comparable validation origins. |
| How does damping change exponential smoothing? | Holt estimates level and trend. Damped Holt progressively discounts the trend at later horizons, limiting extrapolation from a short run. |
| Why compare with simple benchmarks? | Last observed, mean, drift and seasonal naive define inexpensive alternatives. Seasonal naive performed poorly over the observed shifting level. Validation selected Damped Holt, while plain Holt had lower one-month holdout MAE. |
| What is rolling-origin evaluation? | Every origin trains on the completed prefix. Development outcomes end before the final holdout starts. Holdout models refit as new actuals close, with the selected specification fixed. |
| How do bias, MAE, and RMSE inform decisions? | Bias is mean forecast minus actual and detects directional misses. MAE is typical absolute dollar error, while RMSE emphasizes large misses. The selected models overpredicted on the holdout despite winning validation. |
| Why report WAPE and MASE? | WAPE divides total absolute error by total absolute actual value. MASE uses the prior-month naive change scale available at each origin. A zero denominator makes the respective metric undefined. |
| What does a forecast interval cover? | It targets a future report outcome under error assumptions. These intervals use only prior completed out-of-origin errors, with an approximate Student-t multiplier. They differ from a confidence interval on a parameter. |
| How does the Monte Carlo simulation preserve ledgers? | It draws acquisitions, allocates plans, caps binomial churn at opening subscribers, and draws failures from total payment attempts. Every path reconciles subscribers, contracted MRR and cash. |
| How do forecasts and planning scenarios differ? | Forecasts estimate the next report from observations at issuance. Scenarios answer conditional questions about hypothetical acquisition, churn, mix and failures. Scenario probabilities are conditional and carry no real-world calibration claim. |
| What limits model selection here? | There are 24 monthly values and just one final six-month-ahead target. Validation chooses one-month error using comparable origins; wider models and seasonal claims would exceed the information budget. |

## Interactive analytics application

| Interview question | Answer from this project |
|---|---|
| How is the dashboard structured? | A single Streamlit entry point routes to seven views. Shared components own formatting and charts, services own source validation, and milestone modules own statistical and financial calculations. |
| What goes into SQL versus Python? | DuckDB constructs the calendar and aggregates the six-million-row event history. Python combines small aggregate cells, recomputes weighted rates, and prepares Plotly charts. |
| How do caches avoid mixing snapshots? | Cache keys include the selected file path, inode, size and modification time. The app checks scope before displaying an experiment, forecast or risk artifact. |
| How did you make KPIs consistent? | The app reads the same canonical monthly revenue and cohort views as the reports. Customer rates are computed from summed counts, and revenue filters select one disjoint rollup. |
| What explains a customer score? | Full mode reads a single synthetic ID from a reconciled score artifact. The raw-logit contribution file is exported offline by the selected logistic scorer. The separate XGBoost SHAP panel names the benchmark it explains. |
| How did you design filters? | Date, plan, region and tenure apply only to relevant observed datasets. Experiment populations, model test windows and forecast issuance stay fixed. Null cohort cells remain blank. |
| What keeps the app responsive? | It caches database aggregates, loads stage-specific tables only on the relevant page, and limits score lookups and scenario calculation to small results. It never fits a model on navigation. |
| How do you communicate forecast uncertainty? | Observed history, statistical forecasts with approximate intervals, and assumption-driven scenario views are labeled separately. Monte Carlo uses stored conditional summaries. |
| How does the product demo handle missing data? | The tracked demo displays actual aggregate outputs without requiring local generation. It explains disabled individual exploration, while full mode provides commands for missing stages. |
