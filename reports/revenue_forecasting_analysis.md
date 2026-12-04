# Revenue forecasting and financial planning

## Executive summary

The synthetic business closed December 2025 with **$806,533 of MRR**, **$802,580 collected that month**, and **22,507 active subscribers**. The locked Damped Holt specifications forecast **$774,917 MRR** and **$769,408 cash** for January 2026. The selected models underpredicted on the validation block and overpredicted on average in the holdout as the customer base shrank. Undamped Holt had lower one-month holdout error for both targets. Preserve the validation choice, monitor the near-term misses, and use reconciled assumption scenarios for longer-term planning.

## Observed financial history

The January 2024–December 2025 synthetic series contains 24 complete reports. Cumulative cash in the series was **$19.66M**. MRR peaked at **$1,012,025** in July 2025 and ended **20.3%** below that peak. July was also the highest collection month at **$1,004,137**. Acquisitions tapered to zero after August 2025 in the observed history. December opened with $845,821 MRR, added no new MRR, and lost $39,288 to cancellations. Cash represents paid full-price charges, while ending MRR represents contracts still active after cancellation at close.

The month-over-month MRR change had an approximately **$46,000** sample standard deviation. Level and differenced autocorrelation diagnostics indicate persistent dynamics and an evolving trend. ADF tests with one lag did not reject a unit root for the levels or first differences. With 24 observations and only two annual cycles, these diagnostics cannot identify robust seasonality, stationarity or a structural break. Associations among first differences reflect the joint cohort and billing process. [Observed revenue](figures/forecast_revenue_history.png) · [Customer movement](figures/forecast_customer_movements.png) · [Time-series notebook](../notebooks/10_time_series_analysis_and_forecasting.ipynb)

## Model design and performance

Monthly forecasts refit on expanding observed histories. The initial origin uses 12 months. January–June 2025 supplies validation outcomes, and July–December 2025 supplies a chronological holdout with origins beginning in July. At horizons one, three and six, each block has **6, 4 and 1 origins**, respectively. Horizon forecasts refer to the corresponding single report month. Earlier realized outcomes can enter a later rolling refit, while the selected specification stays locked. [Prespecified methodology](../docs/forecasting_methodology.md) · [Origin design](figures/forecast_rolling_origins.png)

| Model | MRR validation MAE | Cash validation MAE | MRR holdout MAE | Cash holdout MAE |
|---|---:|---:|---:|---:|
| Last observed | $12,393 | $12,973 | $35,624 | $34,794 |
| Historical mean | $227,479 | $228,916 | $99,627 | $100,067 |
| Drift | $36,862 | $37,121 | $65,951 | $66,072 |
| Seasonal naive | $420,953 | $423,389 | $108,400 | $106,826 |
| Simple exponential smoothing | $12,393 | $12,973 | $35,624 | $34,794 |
| Holt trend | $8,740 | $8,567 | **$10,022** | **$11,092** |
| **Damped Holt (selected)** | **$2,476** | **$2,713** | $18,817 | $13,236 |
| Historical drivers | $3,730 | $3,010 | $18,710 | $18,295 |

The table compares one-month error on all six common origins in each block. Both low-order ARIMA specifications failed to converge at some validation origins, so neither qualified for model selection. The origin results retain successful fits and failure reasons. Seasonal naive performed poorly on this changing level. The last-observation benchmark had higher holdout errors than both Holt variants. [Model comparison](figures/forecast_model_comparison.png)

Selected-model one-month holdout RMSE was **$26,727 MRR** and **$18,966 cash**. WAPE was **2.07%** and **1.46%**, respectively. Mean forecast-minus-actual error was **+$18,490 MRR** and **+$13,236 cash**. At three months, MAE rose to **$101,284 MRR** and **$79,180 cash**. At six months the sole holdout errors were **$225,462** and **$221,545**. These sparse longer-horizon results signal vulnerability to trend changes. They cannot establish comparative superiority. [Forecast residuals](figures/forecast_residuals.png) · [Horizon errors](figures/forecast_horizon_errors.png) · [Backtesting notebook](../notebooks/11_forecast_evaluation_and_uncertainty.ipynb)

## Forward forecasts and uncertainty

| Report month | MRR point | Approx. MRR 95% interval | Cash point | Approx. cash 95% interval |
|---|---:|---:|---:|---:|
| January 2026 · 1 month | $774,917 | $725,644–$808,110 | $769,408 | $734,065–$793,372 |
| March 2026 · 3 months | $729,002 | $515,959–$849,491 | $721,640 | $547,308–$823,089 |
| June 2026 · 6 months | $688,599 | Unavailable | $680,199 | Unavailable |

Intervals use earlier out-of-origin errors from the same horizon and specification. January’s approximate 80% intervals were **$741,335–$792,420 MRR** and **$745,350–$782,088 cash**. In the one-month holdout, both the 80% and 95% intervals covered **4 of 6 MRR** and **5 of 6 cash** observations. At three months they covered **1 of 4** for each target at each level. There were two eligible six-month errors at forward issuance, below the four-error interval minimum. Such coverage counts are too small to establish calibration. Forecasts for stock and cash are independent. Use reconciled projections where a coherent financial bridge is needed. [Forecast intervals](figures/forecast_prediction_intervals.png)

## Reconciled financial scenarios

The historical driver benchmark froze plan-level rates estimated from the trailing three observed months. It gave a January ending MRR of **$768,981** and cash of **$765,174**, with 1,078 expected rounded cancellations and zero acquisitions based on the currently observed acquisition run rate. The optional Milestone 4 reference reconciled 22,507 scores to the same January issuance and estimated **$36,189** in next-month cancellation exposure. The historical benchmark and scenarios use their own rates.

The three policy cases vary monthly acquisitions, churn of opening subscribers, mix and failed-charge rates. The base assumes 250 new customers per month, 4.8% churn, and 5% failures. Downside assumes 0, 6%, and 8%. Upside assumes 750, 3.5%, and 3%. Every month ties back to plan prices and reconciles subscriber, MRR and cash movements.

| Case | Month-3 MRR | Month-6 MRR | Month-12 MRR | Month-12 customers | 12-month cumulative cash |
|---|---:|---:|---:|---:|---:|
| Downside | $669,945 | $556,521 | $383,898 | 10,712 | $6,481,901 |
| Base | $720,847 | $646,925 | $528,107 | 14,793 | $7,685,036 |
| Upside | $811,613 | $816,291 | $824,061 | 22,129 | $9,838,194 |

Twelve-month values are hypothetical financial plans. They depend on the stated assumptions, including a restart of acquisition in the base and upside cases. [Driver projections](figures/forecast_driver_scenarios.png) · [Scenario notebook](../notebooks/12_financial_scenarios_and_monte_carlo.ipynb)

## Conditional Monte Carlo and sensitivity

Each scenario used **4,000 seeded paths**. Under the base case, month-12 median MRR was **$527,673**, with a conditional **P10–P90 of $452,381–$599,527**. Median cumulative cash was **$7.68M**, with P10–P90 of **$7.13M–$8.17M**. The simulated fraction below the hypothetical $625,000 month-12 MRR target was **96.45%** (Monte Carlo SE **0.29 pp**). All sampled downside paths missed this target, versus **0.73%** of upside paths. These fractions describe assumed path distributions. They exclude uncertainty about which scenario applies. [Simulation distributions](figures/forecast_simulation_distribution.png)

Relative to the deterministic base at month 12, adding 250 acquisitions per month increased MRR by **$81,405**. Reducing monthly churn by one point increased MRR by **$64,187** and cumulative cash by **$395,481**. Shifting 10 points of new-customer mix from Basic to Pro increased month-12 MRR by **$7,126**. Reducing payment failure by two points added **$161,790** to cumulative cash without changing contractual MRR. A sustained one-point churn reduction would imply an undiscounted break-even cost of approximately **$1.77 per opening subscriber-month** under this model. Intervention effectiveness is assumed. [Sensitivity](figures/forecast_sensitivity.png)

## Recommendations and limitations

Use the January estimates as a short-term planning reference with explicit downside bands. Refit monthly and investigate sustained positive forecast bias. For budgeting, track acquisition restart, opening-customer churn and charge failures as separate drivers. Use the downside case for cash stress planning and validate the cost and achievable effect of retention programs before assigning value. The experiment and churn scores provide no direct treatment-effect estimate for that intervention.

Two observed annual cycles, one six-month holdout forecast, overlapping errors, changing acquisition and synthetic fixed-price billing limit inference. Conditional simulation ranges and nominal prediction intervals answer different questions. The [README](../README.md#reproduce-milestone-5) provides instructions for reproducing both.
