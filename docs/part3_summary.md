# Part 3: forecast and ML

Origin Aug 2026; horizon Sep, Oct, Nov 2026; 53 markets in the money screen (8 have no current data and get no forecast). All numbers from `data/processed/` via `notebooks/03_forecast.py` and `04_decision.py`.

## Design

- **Target:** year-on-year change of the target month, `log(y[t+h]) - log(y[t+h-12])`; forecast = same month last year x exp(prediction). Scale-free, so one pooled model can serve markets from US$8M to US$5B a year.
- **Features (all known at the origin):** last three monthly YoY changes, 3-month and 12-month YoY, log size, seasonal position of the target month, month dummies, horizon, cocoa price level and 6-month change, lagged inflation, GDP growth and GDP per capita.
- **Pooled vs per-market:** pooled (about 13,000 market-month rows). A per-market model would have around 35 usable rows per market; I did not test it, so this is a design choice, not a finding.
- **Split:** hyperparameters tuned on the training window only (fit on targets up to Dec 2023, validated on 2024 targets). Primary model chosen on that validation: **Gradient boosting**. Rolling-origin test: **17 origins, Jan 2025 to May 2026**, refit at every origin using only rows whose target month was already known; 2,538 scored forecasts.
- **Baselines (no model):** last value; seasonal naive (same month last year); seasonal naive x 12-month drift; seasonal naive x 3-month drift.
- **Metric:** WAPE = sum of absolute errors / sum of actuals. It is value-weighted, so large markets count more, and it stays defined for small markets (unlike MAPE, which explodes on small or near-zero months). Bias (sum of forecast minus actual, over actuals, positive = over-forecast) and MAE in US$ are reported next to it.

## Back-test results

| Model | WAPE all | 2025 targets | 2026 targets | Bias | MAE (US$M) |
|---|---|---|---|---|---|
| Last value | 15.0% | 14.6% | 15.7% | -0.2% | 10.6 |
| Seasonal naive | 16.2% | 19.0% | 11.1% | -11.7% | 11.4 |
| Seasonal naive x drift (12m) | 15.3% | 12.3% | 20.9% | 7.7% | 10.8 |
| Seasonal naive x drift (3m) | 12.6% | 12.1% | 13.3% | 5.1% | 8.9 |
| Ridge | 10.3% | 8.9% | 13.1% | 2.4% | 7.3 |
| Gradient boosting | 11.0% | 10.0% | 12.8% | 0.2% | 7.7 |
| Ridge + GB average | 10.5% | 9.2% | 12.8% | 1.3% | 7.4 |

**Compared with the best baseline, not the weakest.** Over the whole test window the best baseline is *Seasonal naive x drift (3m)* (12.6%); Gradient boosting gains **12.7%**.
- **2025 targets:** gain 17.8% against the best baseline that year (Seasonal naive x drift (3m)).
- **2026 targets:** the best baseline is *Seasonal naive* and the model is **15.4% worse** than it. Against plain seasonal naive the model wins in only 18 of 49 markets (Wilcoxon one-sided p = 0.96). **The model's edge disappears in 2026**, as one reference deck also found; the overall gain comes from 2025.
- Ridge scored slightly better than gradient boosting on the test window (10.3% vs 11.0%); the primary model was fixed on validation before the test and I did not switch.
- Across markets (all targets): the model beats the best baseline in 45 of 53 markets (Wilcoxon p < 0.001).

## Error analysis

**Five best markets:** UKR 7.5%, SAU 7.9%, USA 8.2%, SWE 8.2%, CAN 9.1%.  **Five worst:** KAZ 20.6%, TUR 19.8%, HKG 19.1%, IND 19.1%, BRA 18.4% (markets with at least 15 scored forecasts).

By size:

| size_grp | Model WAPE | Best baseline WAPE | Model bias | n |
|---|---|---|---|---|
| small | 13.7% | 16.0% | 0.5% | 854 |
| medium | 13.7% | 14.9% | 2.0% | 799 |
| large | 10.2% | 11.8% | -0.1% | 885 |

By volatility:

| vol_grp | Model WAPE | Best baseline WAPE | Model bias | n |
|---|---|---|---|---|
| stable | 9.8% | 11.3% | 0.9% | 888 |
| medium | 12.3% | 13.9% | -1.3% | 843 |
| volatile | 14.8% | 16.5% | 0.3% | 807 |

By horizon (months ahead):

| h | Model WAPE | Best baseline WAPE | Model bias | n |
|---|---|---|---|---|
| 1 | 10.5% | 10.8% | -1.7% | 855 |
| 2 | 11.3% | 12.8% | 0.0% | 846 |
| 3 | 11.2% | 14.1% | 2.3% | 837 |

**Bias.** Overall bias is small, but it is not stable: the model **under-forecast in 2025 (-4.8%) and over-forecast in 2026 (+9.4%)**, with the 2026 over-forecast peaking around +17% in Apr-May. Two corrections were tested using only information available at each origin: (1) expanding-window bias: WAPE 10.3% -> 12.8%; (2) trailing 6-month bias: WAPE 10.4% -> 11.3%, bias 1.9% -> 7.4%. Both made forecasts worse, because the bias changes sign. **The published forecast is therefore uncorrected**, and the corrected version is shown as a sensitivity (below).

## Forecast Sep-Nov 2026

Full table for all markets: `data/processed/forecast_table.csv` (monthly, with p10-p90 from back-test errors by horizon and volatility group) and `forecast_growth.csv`. Growth = Sep-Nov 2026 forecast vs Sep-Nov 2025 actual. 'Bias-adjusted' multiplies by the trailing 6-month factor 0.892 (the model has recently been about 12% too high).

| Market | Forecast Sep-Nov (US$M) | p10-p90 (US$M) | Same months 2025 (US$M) | Growth | Growth if bias-adjusted |
|---|---|---|---|---|---|
| USA | 1,598 | 1,323-1,864 | 1,546 | 3.3% | -7.9% |
| United Kingdom | 1,377 | 1,142-1,607 | 1,388 | -0.8% | -11.5% |
| Canada | 618 | 512-721 | 579 | 6.8% | -4.8% |
| Denmark | 207 | 172-242 | 183 | 13.0% | 0.7% |
| Australia | 212 | 168-255 | 201 | 5.4% | -6.0% |
| Germany | 1,414 | 1,172-1,650 | 1,417 | -0.2% | -11.1% |
| Italy | 431 | 341-519 | 407 | 5.8% | -5.7% |
| Switzerland | 144 | 119-168 | 141 | 2.2% | -8.9% |
| Mexico | 133 | 105-160 | 125 | 6.7% | -4.9% |
| Netherlands | 690 | 572-805 | 686 | 0.5% | -10.4% |

Stale markets without a current forecast: FRA, KOR, MAR, SAU, SGP, THA, UKR, ZAF (no report in Jun-Aug 2026).

**Live check.** Actuals for Sep and Oct 2026 arrived after the origin for a subset of markets (partial, mostly large reporters): month +1: 33 markets, model WAPE 10.9% vs seasonal naive 11.8%, bias 10.6%; month +2: 16 markets, model WAPE 11.5% vs seasonal naive 12.8%, bias 7.6%. The model is again high against actuals, consistent with the 2026 bias. 40 of 49 early actuals fall inside the p10-p90 range (target 80%); outside it, below p10: CAN 202609, GRC 202609, HKG 202609, IRL 202609, ISR 202609, JPN 202609, NLD 202609, NZL 202609, PRT 202609.

## Integration: the forecast changes the decision

Two criteria come from the forecast: **forecast growth** (percentile of Sep-Nov growth) and **forecast reliability** (percentile of the market's back-test WAPE). A market with no current forecast scores 0 on both.

| Criterion | Weight |
|---|---|
| size | 30% |
| growth | 10% |
| forecast growth | 10% |
| headroom | 15% |
| predictability | 7.5% |
| forecast reliability | 7.5% |
| purchasing power | 10% |
| macro risk | 10% |

**Like-for-like integration.** Each Part-2 concept keeps its weight. Only growth (20%) and predictability (15%) depend on how imports move over time, so only those two are split in half between past and forecast data: growth = 10% historical + 10% forecast growth; predictability = 7.5% volatility + 7.5% forecast reliability. Size, room to grow, purchasing power and macro risk (30/15/10/10) are not affected by a three-month forecast and keep their Part-2 weights. The forecast criteria carry 17.5% in total.

| Market | Preliminary rank | **Final rank** | Forecast growth | Back-test WAPE | Wave |
|---|---|---|---|---|---|
| USA | 1 | **1** | 3.3% | 8.2% | Wave 1 |
| United Kingdom | 2 | **2** | -0.8% | 9.5% | Wave 1 |
| Canada | 4 | **3** | 6.8% | 9.1% | Wave 1 |
| Denmark | 6 | **4** | 13.0% | 9.3% | Wave 1 |
| Australia | 8 | **5** | 5.4% | 10.8% | Wave 1 |
| Germany | 3 | **6** | -0.2% | 10.9% | Wave 2 |
| Italy | 18 | **7** | 5.8% | 9.7% | Wave 2 |
| Switzerland | 19 | **8** | 2.2% | 9.5% | Wave 2 |
| Mexico | 13 | **9** | 6.7% | 11.8% | Hold |
| Netherlands | 14 | **10** | 0.5% | 10.9% | Hold |
| Czechia | 12 | **11** | 0.3% | 10.0% | Hold |
| Japan | 10 | **12** | -5.1% | 17.6% | Hold |

Biggest moves vs preliminary: up: Israel 28 to 14, Italy 18 to 7, Switzerland 19 to 8; down: France 5 to 18, Thailand 29 to 38, Spain 7 to 15, Georgia 38 to 46.
Because the weights keep the Part-2 concepts, the move from the preliminary to the final rank is the effect of the forecast data (the `nofc_*` columns in `decision_before_after.csv` are the preliminary weights on the same markets and equal the preliminary rank).

## Robustness of the final ranking

Rank correlation of the base ranking with other weight sets: equal 0.95, size_heavy 0.98, forecast_heavy 0.76, risk_averse 0.91, no_forecast 0.94. 5,000 random weightings (Dirichlet, seed 42):

| Market | Top 3 | Top 5 | Final rank |
|---|---|---|---|
| USA | 100% | 100% | 1 |
| Denmark | 74% | 87% | 4 |
| Canada | 24% | 76% | 3 |
| United Kingdom | 53% | 75% | 2 |
| Australia | 23% | 61% | 5 |
| Switzerland | 2% | 20% | 8 |
| Israel | 6% | 15% | 14 |
| Norway | 5% | 14% | 19 |

## Recommendation and wave plan

Rule (thresholds are my judgement, not tuned to the outcome): **Wave 1** = in the top 5 in at least half of the random weightings and with a current forecast; **Wave 2** = final top 8 or in the top 5 in at least 20% of draws; no current data = hold.

- **Wave 1:** USA (#1), United Kingdom (#2), Canada (#3), Denmark (#4), Australia (#5).
- **Wave 2:** Germany (#6), Italy (#7), Switzerland (#8).
- **Hold (no current data):** Saudi Arabia, France, Rep. of Korea, Singapore, Thailand, Morocco, South Africa, Ukraine (France is the notable one: it falls from rank 5 to 18 because it stopped reporting in Dec 2025, so it scores 0 on the two forecast criteria; on the criteria we do have it is a strong market. If France resumes reporting it should be re-scored).

What would change the answer: US tariffs and entry costs (not modelled); the forecast bias (a 12% lower level turns most forecast growth negative, though ranks are unchanged because the adjustment is uniform); a re-weighting towards size alone (the USA stays first); France resuming reports.

## Limits

- Model edge over a plain seasonal naive is not demonstrated in 2026; use the forecast mainly for ranking, ranges and reliability, not for the level of growth.
- 8 of 53 screened markets have no current data and no forecast.
- Partial late months (Sep, Oct 2026) are biased towards large reporters.
- Weights are a judgement; the producer discount and headroom (domestic production ignored) carry over from Part 2.
- Pooled model only; a per-market model was not tested. No tariff or news variables yet.
