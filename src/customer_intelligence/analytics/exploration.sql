CREATE TEMP VIEW event_mix AS
SELECT date_trunc('month', occurred_at)::DATE AS month, event_type, count(*) AS events
FROM main.product_events GROUP BY 1, 2;

CREATE TEMP VIEW support_mix AS
SELECT date_trunc('month', opened_at)::DATE AS month, category, count(*) AS tickets
FROM main.support_tickets GROUP BY 1, 2;

CREATE TEMP VIEW engagement_by_tenure AS
SELECT lifecycle_month, count(*) AS exposed_subscribers, sum(exposure_days) AS subscriber_days,
       count(*) FILTER (WHERE events = 0) AS zero_activity, sum(events) AS events,
       30.0 * sum(events) / nullif(sum(exposure_days), 0) AS events_per_30_days
FROM customer_month GROUP BY 1;

CREATE TEMP VIEW usage_by_calendar_month AS
SELECT month(month) AS month_of_year, count(*) AS periods, sum(events) AS events,
       30.0 * sum(events) / nullif(sum(subscriber_days), 0) AS events_per_30_days
FROM monthly_metrics GROUP BY 1;

CREATE TEMP VIEW observed_lifetimes AS
WITH lifetimes AS (
    SELECT s.plan, s.ended_at IS NOT NULL AS observed_cancellation,
           date_diff('day', s.started_at, coalesce(s.ended_at, w.window_end)) AS days_observed
    FROM main.subscriptions s CROSS JOIN analysis_window w
)
SELECT coalesce(plan, 'All') AS plan, observed_cancellation, count(*) AS customers,
       min(days_observed) AS min_days, avg(days_observed) AS mean_days,
       quantile_cont(days_observed, 0.25) AS p25_days,
       median(days_observed) AS median_days, quantile_cont(days_observed, 0.75) AS p75_days,
       max(days_observed) AS max_days
FROM lifetimes GROUP BY GROUPING SETS ((observed_cancellation), (plan, observed_cancellation));

CREATE TEMP VIEW lifetime_distribution AS
SELECT 30 * floor(date_diff('day', started_at, coalesce(ended_at, window_end)) / 30)::INTEGER
       AS bin_start_days, ended_at IS NOT NULL AS observed_cancellation,
       count(*) AS customers
FROM main.subscriptions CROSS JOIN analysis_window GROUP BY 1, 2;

-- Retrospective series on the same canceling customers, with three complete
-- active calendar months per customer. It is descriptive and outcome-selected.
CREATE TEMP VIEW pre_churn_usage AS
WITH churn_months AS (
    SELECT p.customer_id, date_diff('month', p.month, e.churned_at) AS months_before_churn,
           p.events, p.exposure_days
    FROM customer_month p JOIN main.churn_events e USING (customer_id)
    WHERE p.month < e.churned_at AND p.month + INTERVAL '3 months' >= e.churned_at
      AND p.exposure_days = day(last_day(p.month))
), balanced AS (
    SELECT * FROM churn_months QUALIFY count(*) OVER (PARTITION BY customer_id) = 3
)
SELECT months_before_churn, count(*) AS customers, sum(events) AS events,
       30.0 * sum(events) / sum(exposure_days) AS events_per_30_days
FROM balanced GROUP BY 1;

CREATE TEMP VIEW engagement_distribution AS
SELECT count(*) AS customer_months, min(events) AS min_events, avg(events) AS mean_events,
       stddev_samp(events) AS stddev_events, median(events) AS median_events,
       quantile_cont(events, 0.95) AS p95_events, quantile_cont(events, 0.99) AS p99_events,
       max(events) AS max_events
FROM customer_month;

CREATE TEMP VIEW high_usage_cases AS
SELECT customer_id, month, plan, exposure_days, events,
       30.0 * events / nullif(exposure_days, 0) AS events_per_30_days,
       rank() OVER (ORDER BY events DESC) AS volume_rank
FROM customer_month
QUALIFY row_number() OVER (ORDER BY events DESC, customer_id, month) <= 10;

CREATE TEMP VIEW data_profile AS
SELECT 'customers' AS dataset, count(*) AS canonical_rows FROM main.customers
UNION ALL SELECT 'subscriptions', count(*) FROM main.subscriptions
UNION ALL SELECT 'transactions', count(*) FROM main.transactions
UNION ALL SELECT 'product_events', count(*) FROM main.product_events
UNION ALL SELECT 'support_tickets', count(*) FROM main.support_tickets
UNION ALL SELECT 'experiment_assignments', count(*) FROM main.experiment_assignments
UNION ALL SELECT 'churn_events', count(*) FROM main.churn_events;

CREATE TEMP VIEW missingness AS
SELECT 'subscriptions.ended_at' AS field, 'Right-censored' AS interpretation,
       count(*) FILTER (WHERE ended_at IS NULL) AS missing_rows, count(*) AS total_rows
FROM main.subscriptions
UNION ALL
SELECT 'product_events.device', 'Simulated random missing',
       count(*) FILTER (WHERE device IS NULL), count(*) FROM main.product_events;

CREATE TEMP VIEW duplicate_reconciliation AS
WITH raw_count AS (
    SELECT count(*) AS raw_rows, count(DISTINCT event_id) AS raw_unique_ids FROM raw.product_events
), canonical_count AS (
    SELECT count(*) AS canonical_rows, count(DISTINCT event_id) AS canonical_unique_ids
    FROM main.product_events
)
SELECT *, raw_rows - canonical_rows AS removed_ingestion_rows FROM raw_count, canonical_count;

CREATE TEMP VIEW analytical_reconciliation AS
WITH modeled AS (
    SELECT 'acquired' AS metric, coalesce(sum(acquisitions), 0) AS analytical_value FROM monthly_metrics
    UNION ALL SELECT 'event rows', coalesce(sum(events), 0) FROM monthly_metrics
    UNION ALL SELECT 'support tickets', coalesce(sum(tickets), 0) FROM monthly_metrics
    UNION ALL SELECT 'payment attempts', coalesce(sum(payment_attempts), 0) FROM monthly_metrics
    UNION ALL SELECT 'failed attempts', coalesce(sum(failed_attempts), 0) FROM monthly_metrics
    UNION ALL SELECT 'cash collections', coalesce(sum(cash_collections), 0) FROM monthly_metrics
    UNION ALL SELECT 'failed amount', coalesce(sum(failed_amount), 0) FROM monthly_metrics
    UNION ALL SELECT 'cancellations', coalesce(sum(cancellations), 0) FROM monthly_metrics
    UNION ALL SELECT 'MRR movement residual', coalesce(sum(abs(mrr_residual)), 0) FROM monthly_segments
    UNION ALL SELECT 'MRR opening continuity', coalesce(sum(abs(beginning_mrr - previous_end)), 0)
              FROM (SELECT *, lag(ending_mrr, 1, 0) OVER (ORDER BY month) AS previous_end
                    FROM monthly_metrics)
    UNION ALL SELECT 'customer-month duplicate keys', count(*) - count(DISTINCT (customer_id, month))
              FROM customer_month
    UNION ALL SELECT 'canonical event duplicate keys', canonical_rows - canonical_unique_ids
              FROM duplicate_reconciliation
    UNION ALL SELECT 'raw and canonical unique event gap', raw_unique_ids - canonical_rows
              FROM duplicate_reconciliation
), source AS (
    SELECT 'acquired' AS metric, count(*) AS source_value FROM main.customers
    UNION ALL SELECT 'event rows', count(*) FROM main.product_events
    UNION ALL SELECT 'support tickets', count(*) FROM main.support_tickets
    UNION ALL SELECT 'payment attempts', count(*) FROM main.transactions
    UNION ALL SELECT 'failed attempts', count(*) FROM main.transactions WHERE status = 'failed'
    UNION ALL SELECT 'cash collections', coalesce(sum(amount), 0) FROM main.transactions WHERE status = 'paid'
    UNION ALL SELECT 'failed amount', coalesce(sum(amount), 0) FROM main.transactions WHERE status = 'failed'
    UNION ALL SELECT 'cancellations', count(*) FROM main.churn_events
)
SELECT m.metric, analytical_value, coalesce(source_value, 0) AS expected_value,
       analytical_value - coalesce(source_value, 0) AS difference
FROM modeled m LEFT JOIN source s USING (metric);
