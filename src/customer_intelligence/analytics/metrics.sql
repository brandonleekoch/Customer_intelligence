-- Run via the EDA CLI. analysis_window is a one-row temporary input.
CREATE TEMP VIEW calendar AS
SELECT month::DATE AS month, (month + INTERVAL '1 month')::DATE AS month_end
FROM analysis_window, LATERAL range(window_start, window_end, INTERVAL '1 month') AS r(month);

-- Aggregate each fact before joining. The resulting grain is one customer per exposed month.
CREATE TEMP TABLE customer_month AS
WITH events AS (
    SELECT customer_id, date_trunc('month', occurred_at)::DATE AS month, count(*) AS events
    FROM main.product_events GROUP BY 1, 2
), support AS (
    SELECT customer_id, date_trunc('month', opened_at)::DATE AS month, count(*) AS tickets
    FROM main.support_tickets GROUP BY 1, 2
), billing AS (
    SELECT subscription_id, date_trunc('month', billed_at)::DATE AS month,
           count(*) AS attempts, count(*) FILTER (WHERE status = 'failed') AS failures,
           sum(amount) FILTER (WHERE status = 'failed') AS failed_amount,
           sum(amount) FILTER (WHERE status = 'paid') AS cash
    FROM main.transactions GROUP BY 1, 2
)
SELECT c.customer_id, c.region, s.plan, s.monthly_price, cal.month, cal.month_end,
       date_trunc('month', c.acquired_on)::DATE AS cohort_month,
       date_diff('month', c.acquired_on, cal.month) AS lifecycle_month,
       s.started_at >= cal.month AS acquired,
       s.started_at < cal.month AS opening,
       coalesce(s.ended_at <= cal.month_end, false) AS canceled,
       NOT coalesce(s.ended_at <= cal.month_end, false) AS closing,
       date_diff('day', greatest(s.started_at, cal.month),
                 least(coalesce(s.ended_at, cal.month_end), cal.month_end)) AS exposure_days,
       coalesce(e.events, 0) AS events, coalesce(t.tickets, 0) AS tickets,
       coalesce(b.attempts, 0) AS attempts, coalesce(b.failures, 0) AS failures,
       coalesce(b.cash, 0) AS cash, coalesce(b.failed_amount, 0) AS failed_amount
FROM main.subscriptions s JOIN main.customers c USING (customer_id)
JOIN calendar cal ON s.started_at < cal.month_end AND coalesce(s.ended_at > cal.month, true)
LEFT JOIN events e ON c.customer_id = e.customer_id AND e.month = cal.month
LEFT JOIN support t ON c.customer_id = t.customer_id AND t.month = cal.month
LEFT JOIN billing b ON s.subscription_id = b.subscription_id AND b.month = cal.month;

CREATE TEMP VIEW monthly_segments AS
WITH aggregate AS (
    SELECT month, coalesce(plan, 'All') AS plan, coalesce(region, 'All') AS region,
           count(*) AS exposed_subscribers, count(*) FILTER (WHERE acquired) AS acquisitions,
           count(*) FILTER (WHERE opening) AS opening_subscribers,
           count(*) FILTER (WHERE closing) AS active_subscribers,
           count(*) FILTER (WHERE canceled) AS cancellations,
           count(*) FILTER (WHERE opening AND canceled) AS opening_cancellations,
           count(*) FILTER (WHERE events > 0) AS mau,
           count(*) FILTER (WHERE events = 0) AS zero_activity,
           sum(exposure_days) AS subscriber_days,
           coalesce(sum(monthly_price) FILTER (WHERE opening), 0) AS beginning_mrr,
           coalesce(sum(monthly_price) FILTER (WHERE acquired), 0) AS new_mrr,
           coalesce(sum(monthly_price) FILTER (WHERE canceled), 0) AS churned_mrr,
           coalesce(sum(monthly_price) FILTER (WHERE closing), 0) AS ending_mrr,
           sum(cash) AS cash_collections, sum(failed_amount) AS failed_amount,
           sum(events) AS events, sum(tickets) AS tickets,
           sum(attempts) AS payment_attempts, sum(failures) AS failed_attempts
    FROM customer_month
    GROUP BY GROUPING SETS ((month), (month, plan), (month, region), (month, plan, region))
), segments AS (
    SELECT 'All' AS plan, 'All' AS region
    UNION ALL SELECT DISTINCT plan, 'All' FROM customer_month
    UNION ALL SELECT 'All', region FROM customer_month GROUP BY region
    UNION ALL SELECT DISTINCT plan, region FROM customer_month
), filled AS (
    SELECT cal.month, s.plan, s.region,
           coalesce(exposed_subscribers, 0) AS exposed_subscribers,
           coalesce(acquisitions, 0) AS acquisitions,
           coalesce(opening_subscribers, 0) AS opening_subscribers,
           coalesce(active_subscribers, 0) AS active_subscribers,
           coalesce(cancellations, 0) AS cancellations,
           coalesce(opening_cancellations, 0) AS opening_cancellations,
           coalesce(mau, 0) AS mau, coalesce(zero_activity, 0) AS zero_activity,
           coalesce(subscriber_days, 0) AS subscriber_days,
           coalesce(beginning_mrr, 0) AS beginning_mrr, coalesce(new_mrr, 0) AS new_mrr,
           coalesce(churned_mrr, 0) AS churned_mrr, coalesce(ending_mrr, 0) AS ending_mrr,
           coalesce(cash_collections, 0) AS cash_collections,
           coalesce(failed_amount, 0) AS failed_amount, coalesce(events, 0) AS events,
           coalesce(tickets, 0) AS tickets, coalesce(payment_attempts, 0) AS payment_attempts,
           coalesce(failed_attempts, 0) AS failed_attempts
    FROM calendar cal CROSS JOIN segments s LEFT JOIN aggregate a
      ON a.month = cal.month AND a.plan = s.plan AND a.region = s.region
), lagged AS (
    SELECT *, lag(acquisitions) OVER segment_time AS previous_acquisitions,
           lag(ending_mrr) OVER segment_time AS previous_mrr,
           sum(acquisitions) OVER segment_time AS cumulative_acquired,
           CASE WHEN count(*) OVER rolling = 3 THEN avg(mau) OVER rolling END AS mau_rolling_3m
    FROM filled
    WINDOW segment_time AS (PARTITION BY plan, region ORDER BY month),
           rolling AS (PARTITION BY plan, region ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
)
SELECT * EXCLUDE (previous_acquisitions, previous_mrr),
       12 * ending_mrr AS arr, ending_mrr / nullif(active_subscribers, 0) AS arpu,
       (acquisitions - previous_acquisitions) / nullif(previous_acquisitions, 0) AS acquisition_growth,
       (ending_mrr - previous_mrr) / nullif(previous_mrr, 0) AS mrr_growth,
       opening_cancellations / nullif(opening_subscribers, 0) AS churn_rate,
       1 - opening_cancellations / nullif(opening_subscribers, 0) AS retention_rate,
       failed_attempts / nullif(payment_attempts, 0) AS payment_failure_rate,
       events / nullif(exposed_subscribers, 0) AS events_per_subscriber,
       30.0 * events / nullif(subscriber_days, 0) AS events_per_30_days,
       tickets / nullif(exposed_subscribers, 0) AS tickets_per_subscriber,
       30.0 * tickets / nullif(subscriber_days, 0) AS tickets_per_30_days,
       ending_mrr - beginning_mrr - new_mrr + churned_mrr AS mrr_residual
FROM lagged;

CREATE TEMP VIEW monthly_metrics AS
SELECT * EXCLUDE (plan, region) FROM monthly_segments WHERE plan = 'All' AND region = 'All';

-- Observed periods remain present even after a cohort has entirely churned.
CREATE TEMP VIEW cohort_retention AS
WITH cohort_members AS (
    SELECT c.customer_id, date_trunc('month', c.acquired_on)::DATE AS cohort_month,
           s.plan, c.region, s.ended_at
    FROM main.customers c JOIN main.subscriptions s USING (customer_id)
), cohort_sizes AS (
    SELECT cohort_month, coalesce(plan, 'All') AS plan, coalesce(region, 'All') AS region,
           count(*) AS cohort_size
    FROM cohort_members
    GROUP BY GROUPING SETS ((cohort_month), (cohort_month, plan), (cohort_month, region),
                            (cohort_month, plan, region))
), observed AS (
    SELECT cohort_month, month, coalesce(plan, 'All') AS plan, coalesce(region, 'All') AS region,
           count(*) AS at_risk, count(*) FILTER (WHERE closing) AS retained,
           count(*) FILTER (WHERE canceled) AS cancellations
    FROM customer_month
    GROUP BY GROUPING SETS ((cohort_month, month), (cohort_month, month, plan),
                            (cohort_month, month, region), (cohort_month, month, plan, region))
)
SELECT s.*, cal.month, date_diff('month', s.cohort_month, cal.month) AS lifecycle_month,
       coalesce(o.at_risk, 0) AS at_risk, coalesce(o.retained, 0) AS retained,
       coalesce(o.cancellations, 0) AS cancellations,
       coalesce(o.retained, 0) / s.cohort_size AS retention_rate,
       o.cancellations / nullif(o.at_risk, 0) AS lifecycle_churn_rate
FROM cohort_sizes s JOIN calendar cal ON cal.month >= s.cohort_month
LEFT JOIN observed o USING (cohort_month, plan, region, month);

-- Each row is an observation after the prior month closes. All features come
-- from rows whose underlying facts occurred strictly before cutoff.
CREATE TEMP VIEW churn_observations AS
WITH history AS (
    SELECT *, sum(tickets) OVER lifecycle AS prior_lifetime_tickets,
           sum(failures) OVER lifecycle AS prior_lifetime_failures
    FROM customer_month
    WINDOW lifecycle AS (PARTITION BY customer_id ORDER BY month ROWS UNBOUNDED PRECEDING)
), features AS (
    SELECT customer_id, plan, region, month_end AS cutoff, lifecycle_month + 1 AS tenure_month,
           events AS prior_events, exposure_days AS prior_exposure_days,
           30.0 * events / nullif(exposure_days, 0) AS prior_events_per_30_days,
           tickets AS prior_tickets, failures AS prior_failures,
           prior_lifetime_tickets, prior_lifetime_failures,
           (month_end + INTERVAL '1 month')::DATE AS horizon_end
    FROM history CROSS JOIN analysis_window
    WHERE closing AND month_end + INTERVAL '1 month' <= window_end
)
SELECT f.*, CASE WHEN prior_events = 0 THEN '0' WHEN prior_events_per_30_days < 8 THEN '(0, 8)'
                 WHEN prior_events_per_30_days < 14 THEN '[8, 14)' ELSE '14+' END AS engagement_band,
       coalesce(e.churned_at > cutoff AND e.churned_at <= horizon_end, false) AS churn_next_month
FROM features f LEFT JOIN main.churn_events e USING (customer_id);

CREATE TEMP VIEW churn_comparisons AS
WITH groups AS (
    SELECT *,
           CASE WHEN tenure_month <= 3 THEN '01–03' WHEN tenure_month <= 6 THEN '04–06'
                WHEN tenure_month <= 12 THEN '07–12' ELSE '13+' END AS tenure_band,
           IF(prior_lifetime_failures > 0, 'Any failure', 'No failures') AS payment_history,
           IF(prior_lifetime_tickets > 0, 'Any ticket', 'No tickets') AS support_history,
           IF(prior_failures > 0, 'Failure', 'No failure') AS prior_month_payment,
           IF(prior_tickets > 0, 'Ticket', 'No ticket') AS prior_month_support
    FROM churn_observations
)
SELECT dimension, segment, count(*) AS observations,
       count(*) FILTER (WHERE churn_next_month) AS churns,
       avg(churn_next_month::INTEGER) AS churn_rate
FROM groups
CROSS JOIN LATERAL (VALUES ('Plan', plan), ('Region', region), ('Tenure', tenure_band),
    ('Prior engagement', engagement_band), ('Support history', support_history),
    ('Payment history', payment_history), ('Prior month support', prior_month_support),
    ('Prior month payment', prior_month_payment)) AS g(dimension, segment)
GROUP BY 1, 2;
