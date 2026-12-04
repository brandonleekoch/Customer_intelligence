CREATE VIEW monthly_billing AS
SELECT date_trunc('month', billed_at)::DATE AS month,
       count(*) AS attempts,
       count(*) FILTER (WHERE status = 'failed') AS failed_attempts,
       sum(CASE WHEN status = 'paid' THEN amount ELSE 0 END) AS paid_amount
FROM transactions GROUP BY 1;

CREATE VIEW monthly_product_usage AS
SELECT date_trunc('month', occurred_at)::DATE AS month,
       count(*) AS events,
       count(DISTINCT customer_id) AS active_customers
FROM product_events GROUP BY 1;
