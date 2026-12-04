-- One assignment per customer. Each fact is aggregated before joining.
WITH assigned AS (
    SELECT a.customer_id, a.assigned_at, a.variant, s.plan, c.region,
           date_trunc('month', c.acquired_on)::DATE AS cohort,
           s.ended_at, w.observation_end,
           a.assigned_at + INTERVAL '30 days' <= w.observation_end AS eligible_30,
           a.assigned_at + INTERVAL '60 days' <= w.observation_end AS eligible_60,
           a.assigned_at + INTERVAL '90 days' <= w.observation_end AS eligible_90
    FROM main.experiment_assignments a
    JOIN main.customers c USING (customer_id)
    JOIN main.subscriptions s USING (customer_id)
    CROSS JOIN experiment_window w
    WHERE a.experiment_id = 'onboarding_v1'
), activity AS (
    SELECT a.customer_id, count(*) AS events_30,
           count(*) FILTER (WHERE e.event_type = 'session') AS sessions_30,
           count(*) FILTER (WHERE e.event_type = 'search') AS searches_30,
           count(*) FILTER (WHERE e.event_type = 'export') AS exports_30
    FROM assigned a JOIN main.product_events e
      ON e.customer_id = a.customer_id AND e.occurred_at >= a.assigned_at
     AND e.occurred_at < a.assigned_at + INTERVAL '30 days'
    WHERE a.eligible_30 GROUP BY 1
), support AS (
    SELECT a.customer_id, count(*) AS tickets_30
    FROM assigned a JOIN main.support_tickets t
      ON t.customer_id = a.customer_id AND t.opened_at >= a.assigned_at
     AND t.opened_at < a.assigned_at + INTERVAL '30 days'
    WHERE a.eligible_30 GROUP BY 1
), billing AS (
    SELECT a.customer_id, count(*) AS charges_30,
           count(*) FILTER (WHERE t.status = 'failed') AS failures_30,
           coalesce(sum(t.amount) FILTER (WHERE t.status = 'paid'), 0) AS cash_30
    FROM assigned a JOIN main.subscriptions s USING (customer_id)
    JOIN main.transactions t ON t.subscription_id = s.subscription_id
     AND t.billed_at >= a.assigned_at AND t.billed_at < a.assigned_at + INTERVAL '30 days'
    WHERE a.eligible_30 GROUP BY 1
)
SELECT a.customer_id, assigned_at, variant, plan, region, cohort,
       eligible_30, eligible_60, eligible_90,
       CASE WHEN eligible_30 THEN coalesce(sessions_30, 0) >= 5 END AS activated,
       CASE WHEN eligible_30 THEN coalesce(events_30, 0) END AS events_30,
       CASE WHEN eligible_30 THEN coalesce(sessions_30, 0) END AS sessions_30,
       CASE WHEN eligible_30 THEN coalesce(searches_30, 0) END AS searches_30,
       CASE WHEN eligible_30 THEN coalesce(exports_30, 0) END AS exports_30,
       CASE WHEN eligible_30 THEN coalesce(tickets_30, 0) END AS tickets_30,
       CASE WHEN eligible_30 THEN coalesce(tickets_30, 0) > 0 END AS any_ticket,
       CASE WHEN eligible_30 THEN coalesce(charges_30, 0) END AS charges_30,
       CASE WHEN eligible_30 THEN coalesce(failures_30, 0) END AS failures_30,
       CASE WHEN eligible_30 THEN coalesce(failures_30, 0) > 0 END AS any_failure,
       CASE WHEN eligible_30 THEN coalesce(cash_30, 0) END AS cash_30,
       CASE WHEN eligible_60 THEN coalesce(ended_at > assigned_at + INTERVAL '60 days', true) END AS retained_60,
       CASE WHEN eligible_90 THEN coalesce(ended_at > assigned_at + INTERVAL '90 days', true) END AS retained_90,
       epoch(least(coalesce(ended_at, observation_end), observation_end) - assigned_at) / 86400 AS survival_days,
       coalesce(ended_at <= observation_end, false) AS canceled
FROM assigned a LEFT JOIN activity USING (customer_id)
LEFT JOIN support USING (customer_id) LEFT JOIN billing USING (customer_id)
ORDER BY a.customer_id;
