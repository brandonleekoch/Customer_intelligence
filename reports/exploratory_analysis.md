# Customer Intelligence exploratory analysis

## Executive summary

The synthetic business acquired **50,000 customers** and collected **$19.66M** across 24 months. At the December 2025 close, **22,507 subscriptions** supported **$806,533 in MRR**. Acquisition had already ended under the simulation schedule, so December lost **$39,288 of MRR** through cancellations with no new MRR to offset it. The results demonstrate how to distinguish acquisition, retention, contract value and cash collections when diagnosing recurring revenue performance.

## Business problem and dataset

A SaaS leadership team needs to know whether recurring revenue changes come from acquisition or retention, where product engagement varies, and which signals warrant further investigation. This analysis uses seven related synthetic tables from January 2024 through December 2025, including **6,433,972 canonical events**, **588,645 charge attempts** and **57,540 support tickets**. The raw-to-canonical reconciliation removed **32,116** repeated ingestion records, and **192,283** canonical events had an unknown device. Missing end dates are censored subscriptions.

The SQL layer aggregates facts before joining them to customer-month exposure. It measures active subscribers at month close, uses cohort risk sets at observable lifecycle ages and compares next-month churn only over complete outcome horizons. [Metric definitions](../docs/metric_definitions.md) · [SQL examples](../sql/milestone_02_examples.sql) · [Data understanding notebook](../notebooks/01_data_understanding.ipynb)

## Key performance indicators

| Measure | Result |
|---|---:|
| Customers acquired across the window | 50,000 |
| Confirmed cancellations across the window | 27,493 |
| Cash collected across the window | $19,664,601 |
| Failed charge amounts across the window | $1,095,244 |
| Failed charge share across the window | 5.27% |
| December closing subscribers | 22,507 |
| December monthly active users | 23,609 |
| December ending MRR | $806,533 |
| December annualized run rate | $9,678,396 |
| December contractual ARPU | $35.83 |
| December opening-population churn | 4.67% |

## Findings

1. **Acquisition drove the build-up in MRR.** The first month acquired 8,786 customers. Ending MRR peaked at $1,012,025 in July 2025, then fell to $806,533 by December as the deliberately front-loaded acquisition schedule ran out. The December bridge was $845,821 opening MRR plus $0 new MRR minus $39,288 canceled MRR. All monthly bridges reconcile. [Acquisition](figures/acquisition.png) · [MRR movement](figures/mrr_movements.png)
2. **Contracted revenue and cash tell different stories.** December generated $802,580 of cash while closing MRR was $806,533. The month recorded $43,241 in failed attempts, while some customers with December service were excluded from the closing stock after cancellation. Pro contributed the largest closing MRR at $372,302 across 7,598 subscriptions. Basic had 13,022 closing subscriptions and $247,418 MRR. North America accounted for $423,248 in closing MRR. [Cash versus MRR](figures/cash_vs_mrr.png) · [Customer and revenue notebook](../notebooks/02_customer_and_revenue_analytics.ipynb)
3. **Retention falls with cohort age.** Of 8,786 January 2024 acquisitions, 94.46% remained after lifecycle month 1 and 53.72% after month 12. At the same month-12 cutoff, January Basic was 52.41% retained, Pro 55.49% and Team 56.56%, with different original cohort sizes. The observed cancellation median was 211 days among customers who canceled. It excludes 22,507 right-censored customers and therefore does not estimate a population median lifetime. [Cohort heatmap](figures/cohort_retention.png)
4. **Usage volume reflects both subscriber base and seasonality.** MAU reached 29,929 in July 2025 and fell to 23,609 in December. Across the two years, February averaged 14.12 events per 30 subscriber days versus October's 9.16, consistent with intentionally simulated seasonality. Sessions accounted for 4,182,473 of 6,433,972 canonical events. The broad event mix measures interaction, and the exposure-adjusted comparison helps distinguish usage intensity from subscriber volume. [Monthly active users](figures/active_users.png) · [Feature distribution](figures/event_distribution.png)
5. **Lower prior engagement was associated with more next-month churn.** The rate was 5.79% among 146,502 observations with positive usage below eight events per 30 active days and 4.61% among 150,043 at or above 14. The no-usage group had only 14 observations and is unstable. Among 22,237 observed cancellations with three full months of preceding service, usage fell from 10.67 to 10.15 events per 30 days from the third to the final month before cancellation. This outcome-selected series describes churners only. [Churn by engagement](figures/churn_by_engagement.png) · [Engagement and churn notebook](../notebooks/03_engagement_and_churn_analysis.ipynb)
6. **Recent tickets and failed attempts were modest churn signals.** Next-month churn was 5.66% after a month with a support ticket versus 5.05% without one, and 5.80% after a failed attempt versus 5.07% without one. The generator intentionally links billing and support to churn risk and uses latent customer characteristics. These lagged comparisons remain unadjusted exploratory associations. [Support trends](figures/support.png) · [Payment failures](figures/payment_failures.png) · [Correlations](figures/correlations.png)

## Business implications and next analyses

Track a monthly contractual MRR bridge alongside paid collections. Use fixed-age cohorts before comparing retention across plans. Prior engagement, payment and support history are reasonable candidates for follow-up analysis, with sample sizes and exposure reported alongside rates. A potential next milestone is to evaluate randomized onboarding assignment with a prespecified early activation outcome and a common follow-up window, then compare its relationship to retention.

## Limitations

The acquisition cutoff, seasonality, pricing, tenure effects and elements of the churn mechanism are designed into the generator. The observed rates and rankings describe this run. Regional and plan comparisons are unadjusted, two years provide limited evidence of recurring seasonality, and the repeated customer-month observations are dependent. Small groups require particular care. No production decisions, causal effects or future cash projections can be inferred from these synthetic results.

The CLI regenerates the source CSV tables, JSON summary, figures and computed Markdown evidence. See [reproduction instructions](../README.md#reproduce-milestone-2).
