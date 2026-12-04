# Onboarding experiment design

This is a prespecified analytical plan for an existing synthetic dataset. It records decisions before inspecting treatment outcome differences in this implementation.

## Objective and assignment

Determine whether improved onboarding increases early activation enough to warrant rollout without materially worsening support, payment or 90-day retention outcomes. The experimental unit is the customer. The generator uses an independent seeded 50/50 draw at acquisition for `onboarding_v1`. Control receives the baseline generator, and treatment changes engagement intensity and cancellation hazard during the first three calendar lifecycle periods. Calendar exposure varies with the acquisition date. The estimand is the effect of assignment to this policy averaged over eligible customers (intent to treat).

## Outcomes and eligibility

- **Primary:** activation is at least five canonical `session` events during the first 30 elapsed days. Five sessions sets a repeated-use threshold while allowing sporadic use. The logs cannot distinguish sessions on distinct days unless a separate rule is applied. Counts use the half-open interval `[assigned_at, assigned_at + 30 days)`.
- **Secondary family:** total 30-day canonical product events per assigned customer, 60-day retention, and 90-day retention. Retained means cancellation is absent or strictly later than the horizon instant. Cancellation exactly at the horizon is an observed failure.
- **Guardrails:** any support ticket and any failed charge in the first 30 elapsed days, and 90-day retention. Report tickets, billing attempts, paid cash, failed attempts and utilization of each event type as supplemental outcomes. Guardrails use one-sided 95% safety bounds (equivalent to the relevant side of a two-sided 90% interval). Use Holm correction across the three secondary efficacy tests. All further outcomes, survival/log-rank, regression, and subgroup interactions are exploratory. A requirement that all guardrails clear their margins is a joint safety gate.
- **Eligibility:** assignment during the observation window, one valid assignment at acquisition, and the relevant horizon on or before the observation end. The 30-day population is nested within the all-assigned population, and 60/90-day populations are formed analogously. Preserve zero-event customers and cancellations. Include all valid assignments in survival with administrative censoring. Report allocation overall and within each horizon. Invalid assignments cause diagnostic failure. An administratively unavailable fixed-horizon outcome is missing and excluded only for that comparison.
- Canonical device missingness does not affect session counts. No device imputation is needed. A missing end date means no observed cancellation and does not imply indefinite retention.

## Inference and decision thresholds

The primary null is equal activation probability under assignment to treatment and control. The two-sided alternative is a nonzero risk difference. Use two-sided alpha 0.05, Wilson/Newcombe intervals for absolute binary differences, and fallback exact testing when expected cells are sparse. Planning uses 50% baseline activation and power of 80% and 90%. The target minimum effect is **2 percentage points absolute**. Baseline rates and sample sizes are varied in planning. Observed power is not a validity check.

Recommend **rollout** only if the lower two-sided 95% confidence bound for activation exceeds +2 points, both 30-day adverse-outcome upper guardrail bounds are below +2 points, and the 90-day retention lower bound is above −1 point. A sample ratio mismatch at p < 0.01 blocks rollout pending investigation. Recommend **against rollout** if the activation upper 95% bound is below +2 points or a guardrail interval demonstrates harm beyond its margin. Otherwise **continue experimentation**. These are statistical and product gates for the simulation. Financial readiness would also require validated unit economics and rollout costs.

## Additional analyses

Use assignment-time plan, region and month for baseline balance, adjusted comparisons and exploratory interaction tests. Keep unadjusted comparisons primary. Kaplan–Meier uses one customer record, elapsed days, and known cancellation events through the administrative end, including cancellations observed at that exact boundary. The financial scenario scales the independently estimated 90-day retention effect at an assumed $35 monthly recurring value and 80% contribution margin over one additional month. Vary per-customer rollout costs around $0.20 and report uncertainty without using activation as a revenue proxy.
