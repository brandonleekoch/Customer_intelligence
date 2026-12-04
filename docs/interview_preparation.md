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
