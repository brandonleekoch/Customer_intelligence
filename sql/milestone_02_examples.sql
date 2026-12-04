-- Run on a connection returned by customer_intelligence.analytics.queries.connect.
SELECT month, acquisitions, acquisition_growth, cumulative_acquired
FROM monthly_metrics ORDER BY month;

SELECT month, plan, region, active_subscribers, ending_mrr, cash_collections
FROM monthly_segments ORDER BY month, plan, region;

-- Pivot only observed cells. Missing future lifecycle periods remain NULL.
PIVOT (
    SELECT cohort_month, lifecycle_month, retention_rate
    FROM cohort_retention WHERE plan = 'All' AND region = 'All'
) ON lifecycle_month USING first(retention_rate) GROUP BY cohort_month ORDER BY cohort_month;

SELECT dimension, segment, observations, churns, churn_rate
FROM churn_comparisons ORDER BY dimension, segment;

SELECT * FROM analytical_reconciliation ORDER BY metric;
