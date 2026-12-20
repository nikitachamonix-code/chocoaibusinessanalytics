# data/

| Folder | What it is |
|---|---|
| `raw/` | Untouched API responses, kept as evidence: `comtrade/` (one file per month, imports), `comtrade_exports/` (annual exports), `extras/` (World Bank indicators, FRED cocoa price) |
| `processed/` | Everything computed from `raw/`. The files below are the ones the write-ups use most |

| Key file in `processed/` | Contents |
|---|---|
| `panel_final.csv` | The Part 1 dataset: one row per country and month, with import value, weight, unit value and the extra variables. Missing months are empty and flagged, never zero |
| `funnel.csv`, `exclusions.csv` | From 140 reporters to the final 81 markets, and why each one dropped out |
| `hypothesis_results.csv` | The five hypotheses with test, statistic and result |
| `scores_prelim.csv` | Part 2 score per market (six criteria) |
| `backtest_metrics.csv`, `backtest_predictions.csv` | Forecast accuracy for every model and every test forecast |
| `forecast_table.csv`, `forecast_growth.csv` | The Sep, Oct and Nov 2026 forecast with p10 to p90 ranges |
| `decision_before_after.csv`, `robustness_final.csv` | Final score and rank, the rank without the forecast, and stability under 5,000 random weightings |

Column meanings: `value_usd` is US$ (CIF), `netwgt_kg` net weight, `unit_value_usd_per_kg` the price proxy; flags such as `missing_flag`, `interpolated` and `trailing_gap` mark every gap.
