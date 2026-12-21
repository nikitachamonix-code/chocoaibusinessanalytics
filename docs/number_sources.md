# Number sources (every slide number must trace here)

| Number | Value | File / script |
|---|---|---|
| Reporters with any HS 1806 import data | 140 | data/processed/funnel.csv (pipeline/build_panel.py) |
| Reporters with >= 80% coverage | 88 | data/processed/funnel.csv |
| Final sample | 81 countries, 68 months to 202608 | data/processed/funnel.csv, panel_final.csv |
| Missing cells in final sample | 136 of 5,508 (2.5%) | data/processed/quality_stats.json |
| Forecast origin | 202608 (rule: >= 2/3 of core reported) | data/processed/origin_options.csv |
| Exclusions with reasons | 59 rows | data/processed/exclusions.csv |

Raw pulls: data/raw/comtrade/<yyyymm>.json (pulled 2026-12-20), data/raw/extras/, data/raw/comtrade_exports/.
Rebuild: python pipeline/pull_comtrade.py; python pipeline/pull_extras.py; (cd pipeline && python pull_exports.py); python pipeline/build_panel.py; python pipeline/make_quality_report.py

## Part 2 (notebooks/02_eda.ipynb, docs/part2_summary.md)

| Number | Value | File |
|---|---|---|
| H1 rho / elasticity | 0.74 / 1.24 (n=81) | data/processed/hypothesis_results.csv |
| H2 growth persistence rho (all / money screen / volume) | -0.01 / 0.18 / 0.12 (p 0.90 / 0.21 / 0.28) | hypothesis_results.csv |
| H3 tariff effect on imports per person | -0.248 per point (about -22%), p<0.001, n=76; R2 0.62 -> 0.79 | hypothesis_results.csv |
| S1 (size vs growth) value rho / volume rho | +0.25 / -0.07 | hypothesis_results.csv |
| S2 median Q4 share | 30.0% (99% of countries above 25%) | hypothesis_results.csv |
| S3a size vs volatility rho | -0.66 | hypothesis_results.csv |
| S3b median unit value / volume growth | +11.1% / +0.8% pa | hypothesis_results.csv |
| S4 macro (Holm adjusted) | only inflation vs value growth, p=0.042 | hypothesis_results.csv |
| October seasonal index; unit value 2021 -> 2025 | 1.27; US$5.26 -> 8.47 per kg | data/processed/seasonality_summary.json |
| Markets passing money screen (1% >= US$1M) | 53 of 81 | data/processed/country_metrics.csv |
| Preliminary scores and ranks | see file | data/processed/scores_prelim.csv |
| Top-3 / top-5 share in 5,000 random weightings | see file | data/processed/robustness_prelim.csv |

Rebuild: `cd notebooks && ../.venv/bin/python 02_eda.py`; `python pipeline/make_part2_summary.py`; `python pipeline/make_notebooks.py`.

## Part 3 (notebooks/03_forecast.ipynb, 04_decision.ipynb, docs/part3_summary.md)

| Number | Value | File |
|---|---|---|
| Test design | 17 origins Jan 2025 - May 2026, 2,538 scored forecasts | data/processed/backtest_summary.json |
| WAPE by model, all / 2025 / 2026 | see table | data/processed/backtest_metrics.csv |
| Best baseline and gain per year | drift(3m) 12.6%; model gain 17.8% (2025), -15.4% vs seasonal naive (2026) | backtest_summary.json |
| Bias by year | -4.8% (2025), +9.4% (2026) | data/processed/backtest_predictions.csv |
| Bias corrections (both worse) | expanding 10.3% -> 12.8%; trailing 6m 10.4% -> 11.3% | backtest_summary.json |
| Per-market errors, best/worst 5 | see file | data/processed/market_errors.csv |
| Forecast Sep-Nov 2026 with p10-p90 | all markets | data/processed/forecast_table.csv, forecast_growth.csv |
| Live check on Sep/Oct 2026 actuals | 33 and 16 markets | data/processed/forecast_live_check.json |
| Preliminary / final rank (the without-forecast columns equal the preliminary rank) | all 53 | data/processed/decision_before_after.csv |
| Random-weight stability of final ranking | 5,000 draws | data/processed/robustness_final.csv |

Rebuild: `cd notebooks && ../.venv/bin/python 03_forecast.py && ../.venv/bin/python 04_decision.py`; `python pipeline/make_part3_summary.py`; `python pipeline/make_notebooks.py`.

## Part 4 (pipeline/runs/202612, docs/part4_summary.md)

| Number | Value | File |
|---|---|---|
| Alerts raised | 6 across 6 of 8 markets (5 YOY_DROP, 1 SEASONAL_SURPRISE) | pipeline/runs/202612/alerts.csv |
| Per-market facts used in the report | latest month, YoY, MoM, unit value, forecast error | pipeline/runs/202612/facts.json |
| LLM calls, tokens, cost of the final run | 10 calls, 34,399 in / 8,841 out, $0.0542 (both variants) | pipeline/runs/202612/run_log.json, pipeline/runs/cost_log.csv |
| Variant comparison and chosen variant | A $0.0248 vs B $0.0293, both 100% guard pass; A chosen | run_log.json (variant_comparison) |
| List prices used | Haiku 5.5 $0.10/$0.50, Sonnet 5.5 $2/$10 per MTok (live pricing page, 2026-12-20) | pipeline/config.json |

| News task: searches, events kept, dropped, cost | 27 searches, 12 kept, 0 dropped, $0.3489 | pipeline/runs/202612/news.json, cost_log.csv |
| Rule tests (synthetic) | 21 checks pass | pipeline/test_rules.py |

## Deck (slides/HS1806_Market_Entry_Final.html)

Every number on a slide comes from the files listed in the sections above (the script that generates the deck is not part of this repository). The appendix hypothesis charts are `slides/figures/*.png`, produced by `notebooks/02_eda`.
