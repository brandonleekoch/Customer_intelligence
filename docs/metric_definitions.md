# Analytical metric definitions

## Calendar and reporting population

The reporting calendar comes from the snapshot's generation TOML. Only complete calendar months in the configured UTC window are included. For a month `[start, end)`, transactions, usage and tickets use timestamps in that half-open interval. Cancellations effective at `end` belong to the month that just closed. The opening subscriber stock includes starts strictly before `start` with service continuing past `start`. The opening stock excludes subscriptions acquired exactly at `start`, which enter as new business. The closing stock includes starts before `end` and service continuing past `end`.

An **exposed subscriber** has any service during the month. Exposure days run from the later of start and acquisition to the earlier of end and cancellation. In this simulation, activation and cancellation are midnight aligned. Plans and regions are fixed. Monthly segment outputs distinguish plan totals, regional totals and plan–region cells. Sum within one level to avoid double counting.

## Metrics

All monetary values are in USD. Count and stock measures have no ratio denominator unless one is shown.

| Metric | Business meaning and calculation | Canonical source | Frequency and limits |
|---|---|---|---|
| Total acquired customers | Count of customers acquired before month close, including departed customers | `customers.customer_id, acquired_on` | Monthly cumulative and full-window total. Includes only simulated acquisitions. |
| Active subscribers | Count of subscriptions in the closing stock | `subscriptions.started_at, ended_at` | Month close. Includes subscribers who recorded zero activity. |
| Monthly active users | Distinct customers with at least one product event in the month | `product_events.customer_id, occurred_at` | Monthly period flow. Can exceed closing subscribers because customers who cancel at close contributed events. |
| New customer acquisition | Count acquired during the month. Growth is `(new − prior new) / prior new` | `customers.acquired_on, region`, `subscriptions.plan` | Monthly. Partial service in the acquisition month still contributes one customer. Growth is undefined in the first month or after a zero month. |
| Customer churn rate | Opening subscribers whose service ends by close divided by opening subscribers | `subscriptions.started_at, ended_at` | Monthly. Holds the opening population fixed and excludes same-month arrivals from both terms. |
| Customer retention rate | Opening subscribers retained at close divided by opening subscribers | `subscriptions.started_at, ended_at` | Monthly opening-population retention equals one minus churn. Cohort retention below uses a fixed original cohort instead. |
| Monthly recurring revenue | Sum of monthly prices in the closing stock | `subscriptions.monthly_price, started_at, ended_at` | Month close. Contractual run rate uses full prices and includes subscribers whose latest payment failed. |
| Annualized recurring revenue | 12 × ending MRR | Same as MRR | Month close. Annualized snapshot with no projection of future churn, growth or cash. |
| Average revenue per active subscriber | Ending MRR divided by closing subscriber count | Same as MRR | Month close. Contractual ARPU under the current one-subscription-per-customer model. |
| Cash collections | Sum of amounts on paid attempts billed in the month | `transactions.billed_at, amount, status` | Monthly flow. The simulation has one full-price attempt per exposed subscriber-month with no retries, refunds or proration. |
| Payment failure rate | Failed attempts divided by all attempts. Failed amount sums the amounts on those failed attempts | `transactions.billed_at, amount, status` | Monthly. Failed amount measures unsuccessful collections and carries no assumption about ultimate loss in a real billing system. |
| Revenue lost to cancellation | Sum of monthly prices for service ending during the report month or exactly at close, excluding the opening boundary | `subscriptions.ended_at, monthly_price` | Monthly MRR movement, not a cash write-off or a lost lifetime value estimate. |
| Product engagement | Event count divided by exposed subscribers. Exposure-adjusted version is `30 × events / subscriber days`. Zero activity counts exposed customers with no events | `product_events.occurred_at, customer_id, event_type`, subscription dates | Monthly and by plan, region or lifecycle age. Zero-event customers contribute days. Normalization is a rate, with partial-month rates potentially noisy. |
| Support ticket rate | Tickets divided by exposed subscribers. Exposure-adjusted version is `30 × tickets / subscriber days` | `support_tickets.opened_at, customer_id, category`, subscription dates | Monthly and by segment. Counts opened tickets, with at most one per exposed month in this generator. |
| Customer lifetime to cancellation | Number of calendar days from start to an observed cancellation | `subscriptions.started_at`, `churn_events.churned_at` (equivalent to `ended_at`) | Snapshot distribution. Percentiles over observed cancellations are conditional on having churned. Active customers' duration through the observation end is listed separately as right-censored follow-up. |

Zero denominators produce SQL NULL, including an empty opening population or a month with no attempts. True zero volumes stay zero. Missing product device labels remain unknown and do not remove events. A null cancellation timestamp represents censoring at the observation end. Required facts and fields come from Milestone 1's validated canonical layer.

## MRR movement

`Beginning MRR + New MRR − Churned MRR = Ending MRR`. Beginning and ending are the opening and closing stocks above. New MRR sums full list prices for starts in the month. A subscription acquired and canceled within the same reporting month would contribute to both movement terms. The generator fixes plans and prices and allows no reactivation, so expansion, contraction and reactivation movements are absent. The pipeline checks monthly reconciliation and consecutive opening/closing continuity.

## Cohorts and churn horizons

Acquisition cohorts use acquisition calendar month. Lifecycle month 0 is the acquisition month, with variable exposure before its close. Cohort retention at lifecycle age `k` is original cohort members in the closing stock divided by the original cohort size. Lifecycle churn is cancellations divided by members exposed during that period. An exhausted cohort has 0% observed retention and an undefined hazard once its risk set is empty. Unobserved future periods are omitted from the underlying table and masked in the pivot. Segment comparisons hold lifecycle age fixed and should disclose denominators.

A churn observation is one customer active after the cutoff boundary, using complete prior calendar-month facts with timestamps strictly before that cutoff. Prior activity is adjusted for active service days, and prior lifetime support and failure counts roll up through the same cutoff. The outcome is cancellation in `(cutoff, next month boundary]`. Exact-cutoff cancellations are already known and excluded from eligibility. Observations whose horizon extends past the administrative window are omitted. Fixed bands use 0, positive values below 8, 8 through below 14, and 14 or more events per 30 days. These descriptive comparisons are unadjusted and can contain repeated observations from the same customer.
