# Data dictionary

The canonical tables are in DuckDB's `main` schema. Every column is required unless marked nullable. Dates and timestamps use a simulated UTC calendar. Amounts represent USD as fixed-point decimals.

| Table | Grain | Primary key |
|---|---|---|
| customers | One acquired customer | customer_id |
| subscriptions | One initial subscription per customer | subscription_id |
| transactions | One charge attempt per active customer-month | transaction_id |
| product_events | One product interaction | event_id |
| support_tickets | One support issue, at most one per customer-month | ticket_id |
| experiment_assignments | One assignment per customer and experiment | customer_id, experiment_id |
| churn_events | One observed cancellation per churned customer | customer_id |

| Table | Column | Type | Definition |
|---|---|---|---|
| customers | customer_id | BIGINT | Synthetic customer identifier |
| customers | acquired_on | DATE | Acquisition date and start of the customer lifecycle |
| customers | region | VARCHAR | Synthetic region, one of NA, EMEA, APAC |
| subscriptions | subscription_id | BIGINT | Subscription identifier |
| subscriptions | customer_id | BIGINT | Unique FK to customers |
| subscriptions | started_at | TIMESTAMP | Acquisition date at midnight |
| subscriptions | ended_at | TIMESTAMP, nullable | Effective cancellation, exclusive endpoint for activity; NULL for observed active through the window |
| subscriptions | plan | VARCHAR | basic, pro or team |
| subscriptions | monthly_price | DECIMAL(10,2) | Listed monthly charge, 19, 49 or 99 by plan |
| transactions | transaction_id | BIGINT | Charge attempt identifier |
| transactions | subscription_id | BIGINT | FK to subscriptions |
| transactions | billed_at | TIMESTAMP | First active instant of the billing month |
| transactions | amount | DECIMAL(10,2) | Attempted charge, including failed attempts |
| transactions | status | VARCHAR | paid or failed |
| product_events | event_id | BIGINT | Stable event identifier for a fixed configuration |
| product_events | customer_id | BIGINT | FK to customers |
| product_events | occurred_at | TIMESTAMP | Event time during active service |
| product_events | event_type | VARCHAR | session, search or export |
| product_events | device | VARCHAR, nullable | desktop, mobile or unknown (NULL) |
| support_tickets | ticket_id | BIGINT | Support issue identifier |
| support_tickets | customer_id | BIGINT | FK to customers |
| support_tickets | opened_at | TIMESTAMP | Issue creation time |
| support_tickets | category | VARCHAR | billing, onboarding or technical |
| experiment_assignments | customer_id | BIGINT | FK to customers |
| experiment_assignments | experiment_id | VARCHAR | onboarding_v1 |
| experiment_assignments | assigned_at | TIMESTAMP | Acquisition instant |
| experiment_assignments | variant | VARCHAR | control or treatment |
| churn_events | customer_id | BIGINT | FK to customers |
| churn_events | churned_at | TIMESTAMP | Effective cancellation at a calendar month boundary |

Raw tables mirror the exported source columns and retain exact product event repetitions. The validated table keeps one record per event identifier.
