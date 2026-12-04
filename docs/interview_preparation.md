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
