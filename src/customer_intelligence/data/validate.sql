CREATE TEMP TABLE validation_rules AS
SELECT * FROM (VALUES
('Invalid acquisition date', '
 SELECT c.* FROM customers c CROSS JOIN settings
 WHERE acquired_on < start_date OR acquired_on >= start_date + window_months * INTERVAL ''1 month''
'),
('Missing subscription or assignment', '
 SELECT c.customer_id FROM customers c
 LEFT JOIN subscriptions s USING (customer_id)
 LEFT JOIN experiment_assignments a USING (customer_id)
 WHERE s.customer_id IS NULL OR a.customer_id IS NULL
'),
('Invalid subscription, plan price or churn date', '
 SELECT s.customer_id, started_at, ended_at, churned_at, monthly_price
 FROM subscriptions s JOIN customers c USING (customer_id)
 LEFT JOIN churn_events e USING (customer_id) CROSS JOIN settings
 WHERE started_at <> acquired_on::TIMESTAMP
 OR ended_at IS DISTINCT FROM churned_at
 OR ended_at > start_date + window_months * INTERVAL ''1 month''
 OR ended_at <> date_trunc(''month'', ended_at)
 OR ended_at < date_trunc(''month'', started_at) + INTERVAL ''2 months''
 OR monthly_price <> CASE plan WHEN ''basic'' THEN 19 WHEN ''pro'' THEN 49 ELSE 99 END
'),
('Invalid experiment timing', '
 SELECT a.* FROM experiment_assignments a JOIN customers c USING (customer_id)
 WHERE assigned_at <> acquired_on::TIMESTAMP
'),
('Invalid billing timestamp or amount', '
 SELECT t.* FROM transactions t JOIN subscriptions s USING (subscription_id)
 CROSS JOIN settings
 WHERE billed_at < started_at OR billed_at >= ended_at
 OR billed_at >= start_date + window_months * INTERVAL ''1 month''
 OR billed_at <> greatest(started_at, date_trunc(''month'', billed_at))
 OR amount <> monthly_price
'),
('Missing or repeated monthly charge attempt', '
 WITH expected AS (
   SELECT subscription_id,
          date_diff(''month'', started_at, coalesce(ended_at, start_date + window_months *
             INTERVAL ''1 month'')) AS expected_count
   FROM subscriptions CROSS JOIN settings
 )
 SELECT e.subscription_id, expected_count, count(t.transaction_id) AS attempts
 FROM expected e LEFT JOIN transactions t USING (subscription_id)
 GROUP BY e.subscription_id, expected_count
 HAVING attempts <> expected_count OR count(DISTINCT billed_at) <> attempts
'),
('Product event outside the active window', '
 SELECT event_id, e.customer_id, occurred_at FROM product_events e
 JOIN subscriptions s USING (customer_id) CROSS JOIN settings
 WHERE occurred_at < started_at OR occurred_at >= ended_at
 OR occurred_at >= start_date + window_months * INTERVAL ''1 month''
'),
('Support ticket outside the active window', '
 SELECT ticket_id, t.customer_id, opened_at FROM support_tickets t
 JOIN subscriptions s USING (customer_id) CROSS JOIN settings
 WHERE opened_at < started_at OR opened_at >= ended_at
 OR opened_at >= start_date + window_months * INTERVAL ''1 month''
')
) AS rules(rule, query);
