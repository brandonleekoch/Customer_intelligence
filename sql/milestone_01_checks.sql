-- Execute against data/processed/customer_intelligence.duckdb.
SELECT 'customers' AS dataset, count(*) AS row_count FROM customers
UNION ALL SELECT 'subscriptions', count(*) FROM subscriptions
UNION ALL SELECT 'transactions', count(*) FROM transactions
UNION ALL SELECT 'product_events', count(*) FROM product_events
UNION ALL SELECT 'support_tickets', count(*) FROM support_tickets
UNION ALL SELECT 'experiment_assignments', count(*) FROM experiment_assignments
UNION ALL SELECT 'churn_events', count(*) FROM churn_events;

SELECT (SELECT count(*) FROM raw.product_events) - count(*) AS removed_ingestion_rows
FROM product_events;

-- Both values should be zero.
SELECT count(*) FILTER (WHERE s.customer_id IS NULL) AS orphan_events,
       count(*) FILTER (
           WHERE e.occurred_at < s.started_at OR e.occurred_at >= s.ended_at
       ) AS events_outside_subscription
FROM product_events e LEFT JOIN subscriptions s USING (customer_id);

SELECT * FROM monthly_billing ORDER BY month;
SELECT * FROM monthly_product_usage ORDER BY month;
