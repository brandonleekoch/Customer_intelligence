-- Run after analytics.queries.connect has created the canonical monthly views.
CREATE TEMP VIEW forecast_monthly AS
SELECT month::DATE AS month, opening_subscribers::BIGINT AS opening_subscribers,
       active_subscribers::BIGINT AS closing_subscribers, acquisitions::BIGINT AS acquisitions,
       cancellations::BIGINT AS cancellations, beginning_mrr::DECIMAL(18,2) AS opening_mrr,
       new_mrr::DECIMAL(18,2) AS new_mrr, churned_mrr::DECIMAL(18,2) AS churned_mrr,
       ending_mrr::DECIMAL(18,2) AS ending_mrr, cash_collections::DECIMAL(18,2) AS cash_collections,
       payment_attempts::BIGINT AS payment_attempts, failed_attempts::BIGINT AS failed_payments,
       failed_amount::DECIMAL(18,2) AS failed_amount, arpu::DOUBLE AS contractual_arpu,
       churn_rate::DOUBLE AS opening_churn_rate, mrr_growth::DOUBLE AS mrr_growth,
       acquisition_growth::DOUBLE AS acquisition_growth,
       payment_failure_rate::DOUBLE AS payment_failure_rate
FROM monthly_metrics;

CREATE TEMP VIEW forecast_plan AS
WITH catalog AS (
    SELECT * FROM (VALUES ('basic', 19), ('pro', 49), ('team', 99)) AS t(plan, price)
)
SELECT c.month::DATE AS month, p.plan, p.price::INTEGER AS price,
       coalesce(s.opening_subscribers, 0)::BIGINT AS opening_subscribers,
       coalesce(s.active_subscribers, 0)::BIGINT AS closing_subscribers,
       coalesce(s.acquisitions, 0)::BIGINT AS acquisitions,
       coalesce(s.cancellations, 0)::BIGINT AS cancellations,
       coalesce(s.opening_cancellations, 0)::BIGINT AS opening_cancellations,
       coalesce(s.payment_attempts, 0)::BIGINT AS payment_attempts,
       coalesce(s.failed_attempts, 0)::BIGINT AS failed_payments,
       coalesce(s.ending_mrr, 0)::DECIMAL(18,2) AS ending_mrr,
       coalesce(s.cash_collections, 0)::DECIMAL(18,2) AS cash_collections,
       coalesce(s.failed_amount, 0)::DECIMAL(18,2) AS failed_amount
FROM calendar c CROSS JOIN catalog p
LEFT JOIN monthly_segments s ON s.month = c.month AND s.plan = p.plan AND s.region = 'All';
