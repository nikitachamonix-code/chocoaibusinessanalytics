# Part 2: EDA, hypotheses, preliminary shortlist

Window Jan 2021 to Aug 2026 (forecast origin 202608), 81 countries. Annual figures use complete years 2021-2025. All numbers come from `data/processed/` (`country_metrics.csv`, `hypothesis_results.csv`, `scores_prelim.csv`, `robustness_prelim.csv`) via `notebooks/02_eda.py`.

## Hypotheses

Three headline hypotheses, chosen for their relevance to the entry decision: **H1** demand per person vs income (gives headroom), **H2** does past growth persist (tests the growth criterion), **H3** do tariffs and logistics hold imports back (entry barriers). The earlier tests are kept as supporting analyses **S1 to S4**.

| # | Statement | Test | n | Result | p | Business meaning |
|---|---|---|---|---|---|---|
| H1 | Richer countries import more HS 1806 per person | Spearman and log-log OLS, imports per capita 2023-25 vs GDP per capita | 81 | rho=0.74; elasticity=1.24 (R2 0.63): **supported** | <0.001 | Income is a strong predictor of demand per person; residuals from this line define headroom (under-penetrated markets). |
| H2 | Markets that grew faster in the past keep growing faster | Spearman, annual growth 2021-23 vs 2023-25 (value); also the 53 markets passing the money screen, and volume | 80 | rho=-0.01 (all), 0.18 (money screen, n=52), 0.12 (volume, n=78); 7 of the top 20 growers stay in the top half (10 expected by chance): **not supported** | 0.897 | Past growth is a weak guide to future growth, so growth rank must not drive entry; read the growth criterion cautiously and rely on size, steadiness and headroom, and on the stress test of weights. |
| H3 | Higher tariffs and weaker logistics hold imports back at the same income | OLS, log imports per person on log GDP per person, mean tariff and logistics index (World Bank, averaged over the window) | 76 | tariff -0.248 per point (p=0.0000), i.e. -22% imports per person per extra point; logistics -1.02 (p=0.0005, wrong sign; rho with income 0.81); R2 0.62 -> 0.79: **partly supported: tariffs yes, logistics not** | <0.001 | Tariffs are a real entry barrier: at the same income, each extra point of average tariff goes with about a fifth fewer imports per person. Penalise or check high-tariff markets. The logistics index overlaps with income and is not interpreted. |
| S1 | Smaller markets grow faster (value and volume) | Spearman, log size vs CAGR 2021-25, value and volume separately | 80 value / 76 volume | value rho=0.25; volume rho=-0.07: **value p=0.027, volume p=0.534: no evidence small markets grow faster** | 0.027 | Size does not buy slower growth; growth must be scored separately from size. Value and volume can differ because of price inflation. |
| S2 | Q4 (Oct-Dec) carries more than 25% of annual imports | Wilcoxon signed-rank (one-sided) on per-country Q4 share minus 25% | 81 | median Q4 share=30.0%; 99% of countries above 25%: **supported** | <0.001 | Seasonal peak is the holiday season: stock and launch for Q3, and judge a market on twelve months, never on autumn alone. |
| S3a | Bigger markets are more stable | Spearman, log size vs volatility (residual st.dev. of log monthly imports after month effects and trend) | 81 | rho=-0.66: **supported** | <0.001 | Large markets give predictable volume, so they are easier to plan and forecast; small ones need wider safety margins. |
| S3b | Value growth is price-driven (unit value), not volume-driven | Paired Wilcoxon (unit-value CAGR > volume CAGR per country) plus Spearman of value CAGR against each driver | 76 | median value +13.2% = unit value +11.1% and volume +0.8% pa; unit value up in 99% of countries; pooled unit value +12.8% pa; across countries value growth tracks volume (rho 0.65) more than price (rho 0.51): **price-driven on average (typical country); differences between countries come from volume** | <0.001 | US$ growth of the typical market is mostly price, so it overstates extra boxes sold; but the fast growers are the ones adding real volume, so check volume before sizing capacity. |
| S4a | Macro stress: inflation vs value growth | Spearman; Holm correction across the 4 S4 tests | 79 | rho=0.29; Holm-adjusted p=0.042: **significant after correction** | 0.011 | Treat macro variables as risk flags and score inputs, not as growth predictors; do not oversell p values near 0.05. |
| S4b | Macro stress: inflation vs volatility | Spearman; Holm correction across the 4 S4 tests | 79 | rho=0.14; Holm-adjusted p=0.456: **not significant after correction** | 0.228 | Treat macro variables as risk flags and score inputs, not as growth predictors; do not oversell p values near 0.05. |
| S4c | Macro stress: FX depreciation vs value growth | Spearman; Holm correction across the 4 S4 tests | 79 | rho=-0.00; Holm-adjusted p=0.997: **not significant after correction** | 0.997 | Treat macro variables as risk flags and score inputs, not as growth predictors; do not oversell p values near 0.05. |
| S4d | Macro stress: FX depreciation vs volatility | Spearman; Holm correction across the 4 S4 tests | 79 | rho=0.18; Holm-adjusted p=0.327: **not significant after correction** | 0.109 | Treat macro variables as risk flags and score inputs, not as growth predictors; do not oversell p values near 0.05. |

Charts: `slides/figures/H1_income_vs_percapita.png`, `H2_growth_persistence.png`, `H3_tariff_logistics.png`; supporting: `S1_size_vs_growth.png`, `S2_q4_share.png`, `S3_stability_and_price.png`, `S4_macro.png`, and `seasonality_unit_value.png` for the deck.

Notes on interpretation:

- **H2 (headline):** past growth does not predict later growth: rho about 0 across 80 markets (0.18 among the 52 that pass the money screen, 0.12 in volume, none significant), and only 7 of the top 20 growers stay in the top half. Growth is a weak signal; it is 20% of the preliminary score and the ranking is stress-tested with 5,000 random weightings. The forecast uses short-term momentum over three months, a different horizon from multi-year growth ranks.
- **H3 (headline):** tariffs are a real entry barrier. At the same income, each extra point of average tariff goes with about 22% fewer imports per person (p below 0.001; adding tariff and logistics lifts R2 from 0.62 to 0.79, n=76; same sign in the 52 money-screen markets and without the highest-tariff countries). The logistics index has the opposite sign (higher index, fewer imports) and overlaps strongly with income (rho 0.81), so it is not interpreted. Caveat: the tariff is an average over all goods, not a chocolate rate, and the result is an association, not proof of cause.
- **S1 (was H2):** value and volume disagree. In value, bigger markets grew a little faster (a positive rho, the opposite of the hypothesis); in volume there is no relation. Unit value rose in almost every country, so value growth mixes price and volume, and the volume result is the better guide to real demand growth.
- **S3b (was H4b):** the typical country's value growth is price (median unit value +11.1% vs volume +0.8% per year), yet the markets that grow fastest in value are the ones adding volume.
- **S4 (was H5):** four tests, so a Holm correction is applied. Only inflation vs value growth survives, and weakly; inflation inflates nominal US$ growth, so this is not evidence of real demand. The other three are not significant.
- **Seasonality:** pooled across 78 countries with complete data, October is the peak (index 1.27); unit value rose from US$5.26/kg (2021) to US$8.47/kg (2025).

## Money screen and producer check

**Attractive (screen, not rank):** a 1% share of yearly imports must be worth at least US$1M, i.e. mean yearly imports 2023-25 of at least US$100M. 53 of 81 countries pass.

**Re-export / producer check:** exports of HS 1806 divided by imports (2023-25 mean). Hubs flagged by name: NLD, BEL, SGP, CHE, HKG, LUX. **Producer discount** = min(ratio, 1) x 20%, applied to the final score; a hub gets the full 20%. Ratio above 1 means the country exports more than it imports, so part of its imports is not end demand.

## Scoring

Six criteria, each a 0-100 percentile among the 53 eligible markets:

| Criterion | Weight | Definition and why |
|---|---|---|
| size | 30% | mean yearly imports 2023-25; the money available to win; largest weight: the brief defines attractive in money |
| growth | 20% | value CAGR 2021-25; momentum; second: a growing market rewards entry timing |
| headroom vs income | 15% | fitted imports per person at that income (H1 line) divided by actual; under-penetrated markets score high; separates big-because-rich from big-because-underpenetrated |
| predictability | 15% | minus volatility (residual st.dev. after month effects and trend); easier to plan; forecastability matters for stock planning |
| purchasing power | 10% | GDP per capita (lagged); ability to pay for a premium product; partly covered by size and headroom, so low weight |
| macro risk | 10% | minus (inflation rank + currency depreciation rank); lower risk scores high; partly covered by purchasing power, low weight; tariffs not modelled |

**Formula:** `score_raw = sum(weight_k x percentile_k)`; `score = score_raw x (1 - producer_discount)`. Missing cells take the median percentile (50) and are counted in `n_filled_median`.

**Worked example, USA:** 30% x 100.0 + 20% x 71.2 + 15% x 96.2 + 15% x 100.0 + 10% x 92.5 + 10% x 86.8 = 91.6; producer discount 8.4% gives **83.9**.

## Preliminary shortlist (before any forecast)

| Rank | Market | Score | Mean imports 2023-25 | Growth pa | Top-3 in random draws | Top-5 in random draws |
|---|---|---|---|---|---|---|
| 1 | USA (USA) | 83.9 | US$4,943M | 16.1% | 100% | 100% |
| 2 | United Kingdom (GBR) | 72.3 | US$3,687M | 16.2% | 68% | 81% |
| 3 | Germany (DEU) | 61.7 | US$3,964M | 16.3% | 4% | 15% |
| 4 | Canada (CAN) | 61.6 | US$1,575M | 13.0% | 5% | 32% |
| 5 | France (FRA) | 60.1 | US$3,516M | 14.9% | 5% | 13% |
| 6 | Denmark (DNK) | 59.3 | US$508M | 10.9% | 31% | 50% |
| 7 | Spain (ESP) | 58.5 | US$1,049M | 16.4% | 0% | 2% |
| 8 | Australia (AUS) | 58.2 | US$562M | 6.9% | 21% | 44% |

### 1. USA

- **Why attractive:** mean yearly imports US$4,943M (a 1% share is worth US$49.4M a year); value growth 16.1% a year; GDP per capita US$86,170.
- **Supporting indicators:** headroom ratio 6.55 (above 1 = under-penetrated for its income); volatility 8%; Q4 share 27%; unit value US$7.7/kg.
- **Limits and risks:** last six months -4.1% vs a year earlier.
- **How it differs:** strongest on size (percentile 100), weakest on growth (percentile 71).

### 2. United Kingdom

- **Why attractive:** mean yearly imports US$3,687M (a 1% share is worth US$36.9M a year); value growth 16.2% a year; GDP per capita US$53,590.
- **Supporting indicators:** headroom ratio 0.99 (above 1 = under-penetrated for its income); volatility 10%; Q4 share 30%; unit value US$9.0/kg.
- **Limits and risks:** last six months -3.6% vs a year earlier; volume fell (-0.3% pa): growth is price only.
- **How it differs:** strongest on size (percentile 96), weakest on headroom vs income (percentile 49).

### 3. Germany

- **Why attractive:** mean yearly imports US$3,964M (a 1% share is worth US$39.6M a year); value growth 16.3% a year; GDP per capita US$56,855.
- **Supporting indicators:** headroom ratio 1.20 (above 1 = under-penetrated for its income); volatility 11%; Q4 share 29%; unit value US$9.1/kg.
- **Limits and risks:** exports exceed imports (ratio 1.9), so part of imports is re-export or input demand (discount 20%); last six months -10.4% vs a year earlier.
- **How it differs:** strongest on size (percentile 98), weakest on headroom vs income (percentile 57).

### 4. Canada

- **Why attractive:** mean yearly imports US$1,575M (a 1% share is worth US$15.8M a year); value growth 13.0% a year; GDP per capita US$55,016.
- **Supporting indicators:** headroom ratio 1.43 (above 1 = under-penetrated for its income); volatility 8%; Q4 share 27%; unit value US$8.3/kg.
- **Limits and risks:** exports exceed imports (ratio 1.7), so part of imports is re-export or input demand (discount 20%); growth 13.0% is below the median 13.2%.
- **How it differs:** strongest on predictability (percentile 98), weakest on growth (percentile 42).

### 5. France

- **Why attractive:** mean yearly imports US$3,516M (a 1% share is worth US$35.2M a year); value growth 14.9% a year; GDP per capita US$46,194.
- **Supporting indicators:** headroom ratio 0.86 (above 1 = under-penetrated for its income); volatility 13%; Q4 share 29%; unit value US$8.5/kg.
- **Limits and risks:** sizeable domestic production (exports/imports 0.6); volume fell (-1.0% pa): growth is price only.
- **How it differs:** strongest on size (percentile 94), weakest on predictability (percentile 40).

### 6. Denmark

- **Why attractive:** mean yearly imports US$508M (a 1% share is worth US$5.1M a year); value growth 10.9% a year; GDP per capita US$72,450.
- **Supporting indicators:** headroom ratio 0.90 (above 1 = under-penetrated for its income); volatility 8%; Q4 share 29%; unit value US$9.1/kg.
- **Limits and risks:** sizeable domestic production (exports/imports 0.5); growth 10.9% is below the median 13.2%.
- **How it differs:** strongest on predictability (percentile 96), weakest on growth (percentile 31).

### 7. Spain

- **Why attractive:** mean yearly imports US$1,049M (a 1% share is worth US$10.5M a year); value growth 16.4% a year; GDP per capita US$35,403.
- **Supporting indicators:** headroom ratio 1.47 (above 1 = under-penetrated for its income); volatility 12%; Q4 share 30%; unit value US$7.9/kg.
- **Limits and risks:** sizeable domestic production (exports/imports 0.9); last six months -13.4% vs a year earlier.
- **How it differs:** strongest on size (percentile 85), weakest on predictability (percentile 57).

### 8. Australia

- **Why attractive:** mean yearly imports US$562M (a 1% share is worth US$5.6M a year); value growth 6.9% a year; GDP per capita US$64,688.
- **Supporting indicators:** headroom ratio 3.23 (above 1 = under-penetrated for its income); volatility 12%; Q4 share 27%; unit value US$9.4/kg.
- **Limits and risks:** growth 6.9% is below the median 13.2%; volume fell (-3.6% pa): growth is price only.
- **How it differs:** strongest on headroom vs income (percentile 87), weakest on growth (percentile 12).

## Robustness

Rank correlation of the base ranking with alternative weight sets: equal 0.96, size_heavy 0.98, growth_heavy 0.91, risk_averse 0.95, headroom_heavy 0.93.
5,000 random weight draws (Dirichlet, seed 42), share of draws in which a market lands in the top 3 / top 5:

| Market | Top 3 | Top 5 | Base rank |
|---|---|---|---|
| USA | 100% | 100% | 1 |
| United Kingdom | 68% | 81% | 2 |
| Denmark | 31% | 50% | 6 |
| Australia | 21% | 44% | 8 |
| Canada | 5% | 32% | 4 |
| Saudi Arabia | 14% | 25% | 11 |
| Norway | 11% | 22% | 16 |
| Switzerland | 3% | 20% | 19 |

Watchlist (next in the base ranking): Portugal (9), Japan (10), Saudi Arabia (11), Czechia (12).

## Limits of this stage

- Preliminary only; no forecast is used yet. Part 3 adds forecast growth and reliability to the score.
- Tariffs and entry costs (including US tariffs) are not modelled.
- Weights are a judgement; the robustness section shows how much the answer depends on them.
- Annual figures end in 2025; 2026 months are used for momentum and the forecast.
- Headroom ignores domestic production: the USA scores very high (headroom ratio 6.5) partly because it makes much of its own chocolate (exports/imports 0.4), so it overstates the room to grow for producer countries.
- Countries missing an indicator get the median percentile for that criterion (flagged).
