# Interview preparation

**Why DuckDB?** The data is already local and columnar. DuckDB can push filters and aggregate 6.4 million events inside the engine, run SQL window functions, and query the canonical snapshot without operating a database service.

**Where do SQL and Python each fit?** SQL produces the calendar, customer-month facts and reporting datasets. Every one-to-many fact is aggregated before joining. Pandas reshapes the small cohort result for a heatmap. NumPy represents the small correlation matrix calculated in SQL, and Matplotlib and Seaborn render the figures.

**How is customer retention calculated?** Month-close cohort survivors are divided by all original members. Monthly operational retention instead uses the opening subscriber population. Lifecycle churn uses that cohort period's exposed risk set. Each denominator answers a different question.

**How would you explain MRR versus cash to finance?** MRR is the contracted monthly value of open subscriptions at a point in time. Cash is paid attempts during a period. A customer can pay for a month and cancel at the close, contributing to cash but leaving ending MRR. A customer with a failed attempt can still contribute to MRR.

**What does right-censoring change?** Later cohorts have fewer observable lifecycle ages. Those cells remain absent and plot as blanks. Active subscriptions are followed only to the administrative boundary. Their recorded follow-up lengths are excluded from the distribution of observed cancellation times. A churn comparison requires a fully observed future horizon.

**How do you avoid point-in-time leakage?** Build one row per eligible customer and cutoff. Use events, payments and support strictly before that cutoff. Use cancellation after that cutoff only for the label. A fixture places an event, ticket and failed payment exactly at the cutoff and checks they stay out of the prior features.

**Does higher product usage prevent churn in this analysis?** The group difference is descriptive. Usage correlates with synthetic latent affinity and may vary with tenure, implied exposure and period. Repeated monthly observations also complicate inference. An experiment or a justified causal design is needed to estimate an intervention effect.

**What are the limits of this dataset?** Outcomes are generated from assumptions, including a forced acquisition cutoff, seasonality and a stochastic churn mechanism. Fixed plans, no payment retries and one subscription per customer simplify reconciliation. Findings demonstrate methodology and need external evidence for real customer decisions.
