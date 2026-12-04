-- Reuse canonical exposed customer-months from Milestone 2. The feature
-- windows include the just-ended month and earlier rows only.
CREATE TEMP TABLE churn_features AS
WITH product AS (
    SELECT customer_id, date_trunc('month', occurred_at)::DATE AS month,
           count(*) FILTER (WHERE event_type = 'session') AS sessions,
           count(*) FILTER (WHERE event_type = 'search') AS searches,
           count(*) FILTER (WHERE event_type = 'export') AS exports,
           count(DISTINCT occurred_at::DATE) AS active_days, max(occurred_at) AS last_event
    FROM main.product_events GROUP BY 1, 2
), billing AS (
    SELECT s.customer_id, date_trunc('month', t.billed_at)::DATE AS month,
           max(t.billed_at) FILTER (WHERE t.status = 'failed') AS last_failure
    FROM main.transactions t JOIN main.subscriptions s USING (subscription_id)
    GROUP BY 1, 2
), support AS (
    SELECT customer_id, date_trunc('month', opened_at)::DATE AS month,
           max(opened_at) AS last_ticket,
           count(*) FILTER (WHERE category = 'billing') AS billing_tickets,
           count(*) FILTER (WHERE category = 'technical') AS technical_tickets,
           count(*) FILTER (WHERE category = 'onboarding') AS onboarding_tickets
    FROM main.support_tickets GROUP BY 1, 2
), enriched AS (
    SELECT m.*, coalesce(p.sessions, 0) AS sessions, coalesce(p.searches, 0) AS searches,
           coalesce(p.exports, 0) AS exports, coalesce(p.active_days, 0) AS active_days,
           30.0 * m.events / nullif(m.exposure_days, 0) AS event_rate,
           p.last_event, b.last_failure, s.last_ticket,
           coalesce(s.billing_tickets, 0) AS billing_tickets,
           coalesce(s.technical_tickets, 0) AS technical_tickets,
           coalesce(s.onboarding_tickets, 0) AS onboarding_tickets
    FROM customer_month m LEFT JOIN product p USING (customer_id, month)
    LEFT JOIN billing b USING (customer_id, month) LEFT JOIN support s USING (customer_id, month)
), history_rollup AS (
    SELECT *,
           lag(event_rate) OVER trajectory AS previous_event_rate,
           lag(exports) OVER trajectory AS previous_exports,
           sum(events) OVER last_three AS events_3m,
           sum(exposure_days) OVER last_three AS exposure_3m,
           avg(event_rate) OVER last_three AS mean_event_rate_3m,
           stddev_pop(event_rate) OVER last_three AS event_volatility_3m,
           count(*) OVER last_three AS months_3m,
           sum(failures) OVER last_three AS failures_3m,
           sum(tickets) OVER last_three AS tickets_3m,
           sum(failures) OVER trajectory AS failures_history,
           sum(attempts) OVER trajectory AS attempts_history,
           sum(tickets) OVER trajectory AS tickets_history,
           max(last_event) OVER trajectory AS latest_event,
           max(last_failure) OVER trajectory AS latest_failure,
           max(last_ticket) OVER trajectory AS latest_ticket
    FROM enriched
    WINDOW trajectory AS (PARTITION BY customer_id ORDER BY month ROWS UNBOUNDED PRECEDING),
           last_three AS (PARTITION BY customer_id ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
), features AS (
    SELECT t.customer_id, t.month_end AS cutoff, (t.month_end + INTERVAL '1 month')::DATE AS horizon_end,
           t.plan, t.region, t.monthly_price::DOUBLE AS monthly_price,
           coalesce(a.variant, 'unassigned') AS experiment_variant,
           date_diff('day', c.acquired_on, t.month_end) AS tenure_days,
           t.exposure_days, t.months_3m, t.exposure_3m, t.exposure_days < day(last_day(t.month)) AS partial_month,
           t.previous_event_rate IS NULL AS no_previous_month,
           t.events AS events_1m, t.sessions AS sessions_1m, t.searches AS searches_1m, t.exports AS exports_1m,
           t.active_days, t.event_rate, t.events = 0 AS zero_activity, t.events_3m,
           t.mean_event_rate_3m, t.event_volatility_3m,
           t.event_rate - t.previous_event_rate AS event_rate_change,
           t.exports - t.previous_exports AS exports_change,
           date_diff('day', t.latest_event, t.month_end) AS days_since_event,
           t.failures AS failures_1m, t.failures_3m,
           t.failures_history / nullif(t.attempts_history, 0) AS failure_rate_history,
           date_diff('day', t.latest_failure, t.month_end) AS days_since_failure,
           t.tickets AS tickets_1m, t.tickets_3m, t.tickets_history,
           t.billing_tickets, t.technical_tickets, t.onboarding_tickets,
           date_diff('day', t.latest_ticket, t.month_end) AS days_since_ticket
    FROM history_rollup t JOIN main.customers c USING (customer_id)
    LEFT JOIN main.experiment_assignments a ON a.customer_id = t.customer_id
        AND a.experiment_id = 'onboarding_v1' AND a.assigned_at < t.month_end
    WHERE t.closing
)
SELECT f.*, CASE WHEN horizon_end <= w.window_end THEN
    coalesce(e.churned_at > cutoff AND e.churned_at <= horizon_end, false)::INTEGER END AS churn
FROM features f CROSS JOIN analysis_window w LEFT JOIN main.churn_events e USING (customer_id);
