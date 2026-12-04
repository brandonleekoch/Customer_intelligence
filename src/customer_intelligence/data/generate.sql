-- Independent keyed draws keep results insensitive to scan order and thread scheduling.
CREATE MACRO draw(id, period, stream) AS
    ((hash((SELECT seed FROM settings), id, period, stream) % 1000000) / 1000000.0);
CREATE TEMP TABLE population AS
WITH attributes AS (
    SELECT i AS customer_id,
           floor(draw(i, 0, 'acquire') ^ 1.7 * window_months * 0.8)::INTEGER AS entry_month,
           draw(i, 0, 'affinity') AS affinity,
           draw(i, 0, 'risk') AS risk,
           draw(i, 0, 'plan') AS plan_draw,
           draw(i, 0, 'region') AS region_draw,
           start_date
    FROM settings, range(1, customers + 1) r(i)
)
SELECT customer_id, entry_month, affinity, risk,
       (start_date + entry_month * INTERVAL '1 month'
          + floor(draw(customer_id, 0, 'day') * 20)::INTEGER * INTERVAL '1 day')::DATE AS acquired_on,
       CASE WHEN plan_draw < 0.60 THEN 'basic' WHEN plan_draw < 0.92 THEN 'pro'
            ELSE 'team' END AS plan,
       CASE WHEN region_draw < 0.52 THEN 'NA' WHEN region_draw < 0.82 THEN 'EMEA'
            ELSE 'APAC' END AS region
FROM attributes;
CREATE TEMP TABLE customers AS SELECT customer_id, acquired_on, region FROM population;

CREATE TEMP TABLE experiment_assignments AS
SELECT customer_id, 'onboarding_v1' AS experiment_id, acquired_on::TIMESTAMP AS assigned_at,
       IF(draw(customer_id, 0, 'variant') < 0.5, 'control', 'treatment') AS variant
FROM customers;

CREATE TEMP TABLE months_at_risk AS
WITH predictors AS (
    SELECT p.customer_id, m, m - entry_month AS tenure,
           greatest(acquired_on, (start_date + m * INTERVAL '1 month')::DATE) AS period_start,
           (start_date + (m + 1) * INTERVAL '1 month')::DATE AS period_end,
           draw(p.customer_id, m, 'activity') AS activity,
           affinity, risk, plan,
           IF(variant = 'treatment' AND m - entry_month < 3, treatment_lift, 0) AS lift,
           events_per_month
    FROM population p JOIN experiment_assignments e USING (customer_id)
    CROSS JOIN settings CROSS JOIN range(window_months) r(m)
    WHERE m >= entry_month
), behavior AS (
    SELECT *,
           draw(customer_id, m, 'billing') < (0.01 + 0.09 * risk) AS failed,
           draw(customer_id, m, 'support') < (0.018 + 0.12 * risk + 0.045 * (1 - activity))
             AS ticket,
           floor(events_per_month * (0.20 + 1.45 * affinity + 0.7 * activity)
             * (1 + 0.18 * sin(2 * pi() * month(period_start) / 12))
             * (1 + lift) * (period_end - period_start) / day(last_day(period_start)))::INTEGER
             AS event_count
    FROM predictors
)
SELECT *,
       tenure > 0 AND draw(customer_id, m, 'churn') <
       greatest(0.003, 0.008 + 0.035 * risk + 0.018 / (1 + tenure)
          + 0.085 * failed::INTEGER + 0.045 * ticket::INTEGER
          + 0.022 * (1 - affinity) + 0.014 * (1 - activity)
          - 0.006 * (plan <> 'basic')::INTEGER - 0.012 * lift) AS churned
FROM behavior;

CREATE TEMP TABLE churn_events AS
SELECT customer_id, min(period_end)::TIMESTAMP AS churned_at
FROM months_at_risk WHERE churned GROUP BY customer_id;
CREATE TEMP TABLE subscriptions AS
SELECT customer_id AS subscription_id, p.customer_id, acquired_on::TIMESTAMP AS started_at,
       churned_at AS ended_at, plan,
       (CASE plan WHEN 'basic' THEN 19 WHEN 'pro' THEN 49 ELSE 99 END)::DECIMAL(10,2)
         AS monthly_price
FROM population p LEFT JOIN churn_events c USING (customer_id);
CREATE TEMP TABLE active_months AS
SELECT a.*, monthly_price
FROM months_at_risk a JOIN subscriptions s USING (customer_id)
WHERE ended_at IS NULL OR period_start < ended_at;

CREATE TEMP TABLE transactions AS
SELECT row_number() OVER (ORDER BY customer_id, m) AS transaction_id,
       customer_id AS subscription_id, period_start::TIMESTAMP AS billed_at,
       monthly_price AS amount, IF(failed, 'failed', 'paid') AS status
FROM active_months;
CREATE TEMP TABLE support_tickets AS
SELECT row_number() OVER (ORDER BY customer_id, m) AS ticket_id, customer_id,
       period_start::TIMESTAMP + INTERVAL '12 hours' AS opened_at,
       CASE WHEN failed THEN 'billing' WHEN activity < 0.4 THEN 'onboarding'
            ELSE 'technical' END AS category
FROM active_months WHERE ticket;
CREATE TEMP TABLE product_events AS
SELECT row_number() OVER (ORDER BY customer_id, m, n) AS event_id, customer_id,
       period_start::TIMESTAMP + INTERVAL '1 second' *
         floor(draw(customer_id, m, 'time-' || n) * (period_end - period_start) * 86400)
         AS occurred_at,
       CASE WHEN draw(customer_id, m, 'type-' || n) < 0.65 THEN 'session'
            WHEN activity < 0.55 THEN 'search' ELSE 'export' END AS event_type,
       CASE WHEN draw(customer_id, m, 'missing-' || n) >= missing_rate THEN
            IF(draw(customer_id, m, 'device-' || n) < 0.76, 'desktop', 'mobile')
       END AS device
FROM active_months CROSS JOIN settings CROSS JOIN LATERAL range(event_count) r(n);
