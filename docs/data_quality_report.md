# Data quality report: UN Comtrade HS 1806 monthly imports (partner World)

Pulled 2026-12-20 (UTC). Window: Jan 2021 to Oct 2026 (last month with any data). Source: UN Comtrade API v1, reporter = all, flow M, partner World (0), partner2 World, mode of transport total, customs total, cmdCode 1806. Value = `primaryValue` (US$, CIF for imports). All numbers below are computed from `data/processed/` by `pipeline/make_quality_report.py`.

## 1. Funnel: all reporters to final sample

| Step | Countries |
|---|---|
| All reporters with any HS 1806 import data | 140 |
| Reporting in >= 80% of settled months (Jan 2021 - Jun 2026) | 88 |
| ... with World Bank GDP per capita and population | 88 |
| ... with mean annual imports >= US$5M (2023-25) | 81 |

Reference check (not used in the numbers): deck 1 had 143 to 87; here 140 to 88. The difference is a different pull date and window (we count coverage Jan 2021 - Jun 2026).

Requirement: at least 50 countries and 5 years. Final sample: 81 countries, 68 months to the forecast origin (202608), i.e. 5 years 8 months.

## 2. Exclusions (every one listed in `data/processed/exclusions.csv`)

- **52 reporters dropped for coverage below 80%**, among them China (48 months, last report 202412), Russia (12 months, last 202112), Austria (12 months, 2022 only).
- 0 dropped for missing World Bank GDP per capita or population.
- 7 dropped as below the US$5M noise floor (my choice; the money screen for attractiveness comes in Part 2).

Countries dropped for size (US$5M floor): BDI, BEN, BLZ, GHA, GRD, MMR, TGO.

## 3. Completeness

- Final sample to the origin: 5,508 country-months (81 countries x 68 months). Missing: 136 cells = **2.5%**. A missing month is kept empty (NaN) and flagged `missing_flag`; it is never a zero. Zero-value cells in the data: 0.
- Interpolated: **4** cells (interior gaps of 2 months or less, linear, flagged `interpolated`). Still missing after that: 132.
- Of the missing cells, **116** are *trailing gaps*: the country stopped reporting after its last month, so these are not interpolated (flagged `trailing_gap`).
- Most affected countries (missing months in the window): NGA 14 (last report 202512); UKR 11 (last report 202509); KAZ 10 (last report 202608); MNE 8 (last report 202512); CYP 8 (last report 202512); KOR 8 (last report 202512); MAR 8 (last report 202512); MLT 8 (last report 202512); FRA 8 (last report 202512); PAK 7 (last report 202601).

Month-by-month coverage of the latest months (core = the 88 reporters with at least 80% coverage):

| Month | Reporters (all) | Core markets reported | Share of core |
|---|---|---|---|
| 202604 | 81 | 74 | 84% |
| 202605 | 75 | 69 | 78% |
| 202606 | 69 | 66 | 75% |
| 202607 | 66 | 63 | 72% |
| 202608 | 64 | 61 | 69% |
| 202609 | 48 | 48 | 55% |
| 202610 | 23 | 23 | 26% |
| 202611 | 0 | 0 | 0% |

## 4. Forecast origin (decision needed)

Rule used: the last month in which at least two thirds of the core markets have reported. Under this rule the origin is **202608**. Sensitivity of the origin to the threshold:

| Threshold | share>=50% | share>=60% | share>=67% | share>=70% | share>=75% | share>=80% | share>=90% |
|---|---|---|---|---|---|---|---|
| Last month | 202609 | 202608 | 202608 | 202607 | 202606 | 202604 | 202512 |

Months after the origin (202609 to 202610) stay in `panel_final.csv` with `post_origin = True` and are treated as partial; they are the first actuals to compare against the forecast, not training data. Late reporters are mostly smaller markets, so partial months are biased toward large markets.

## 5. Headline markets in the data

| ISO3 | Country | Coverage Jan 2021 - Jun 2026 | Last month reported |
|---|---|---|---|
| USA | USA | 100% | 202609 |
| AUS | Australia | 100% | 202610 |
| DNK | Denmark | 100% | 202609 |
| CAN | Canada | 100% | 202609 |
| DEU | Germany | 100% | 202609 |
| GBR | United Kingdom | 100% | 202609 |
| ITA | Italy | 100% | 202609 |
| IRL | Ireland | 100% | 202609 |
| FRA | France | 91% | 202512 |

France and Singapore pass the 80% test but stopped reporting recently (see last month); treat them as stale in forecasts.

## 6. Types and units

- `period` int YYYYMM, `iso3` string, `value_usd` float (US$ current, CIF), `netwgt_kg` float, `unit_value_usd_per_kg` float, flags are booleans. One row per country-month.
- Net weight of 0 kg with a positive value was set to missing in 76 raw rows (e.g. Hungary 2021).
- `netWgt` missing for 155 cells that do have a value (unit value left empty there).
- `primaryValue` is used because it is complete; `cifvalue` is empty for about 3% of raw rows.
- Territories and small economies appear as reporters (for example Faroe Islands, Bermuda); they fall out in the coverage or size steps.

## 7. Outliers

Rule: |log value minus centred 13-month rolling median| above 4 robust standard deviations (MAD), per country. Flagged, not removed: 13 cells within the window.

CHL 202101 (US$7.1M); BRB 202106 (US$1.5M); NGA 202107 (US$0.2M); MAC 202201 (US$6.3M); MNE 202201 (US$0.9M); UKR 202203 (US$1.8M); UKR 202204 (US$3.0M); ISL 202310 (US$5.3M); PAK 202405 (US$0.2M); KGZ 202406 (US$1.9M); KGZ 202411 (US$17.4M); PAK 202511 (US$0.7M); NGA 202512 (US$19.4M).

These need a look before modelling (single-month spikes can be real shipments or reporting errors).

## 8. Extra variables

| Variable | Source | Pulled | Missing in final panel (%) |
|---|---|---|---|
| gdp_usd | World Bank NY.GDP.MKTP.CD | 2026-12-20 | 0.0 |
| gdp_pc_usd | World Bank NY.GDP.PCAP.CD | 2026-12-20 | 0.0 |
| population | World Bank SP.POP.TOTL | 2026-12-20 | 0.0 |
| inflation_pct | World Bank FP.CPI.TOTL.ZG | 2026-12-20 | 1.5 |
| gdp_growth_pct | World Bank NY.GDP.MKTP.KD.ZG | 2026-12-20 | 0.0 |
| imports_pct_gdp | World Bank NE.IMP.GNFS.ZS | 2026-12-20 | 4.9 |
| fx_lcu_per_usd | World Bank PA.NUS.FCRF | 2026-12-20 | 0.2 |
| logistics_index | World Bank LP.LPI.OVRL.XQ | 2026-12-20 | 34.2 |
| mean_tariff_pct | World Bank TM.TAX.MRCH.SM.AR.ZS | 2026-12-20 | 16.6 |
| cocoa_usd_t | FRED PCOCOUSDM | 2026-12-20 | 0.0 |

World Bank values are annual and lagged: a month in year Y uses the latest available of Y-1, Y-2, Y-3 (no look-ahead). The logistics index (LPI) is published only in some years, so it is the sparsest variable, and mean tariff is also patchy.

**Not yet pulled:** monthly IMF CPI and exchange rates (DBnomics). World Bank annual inflation and exchange rate are used as a stand-in until then.

## 9. Exports (producer / re-export check)

Annual HS 1806 exports, partner World, 2021-2025, `data/processed/exports_annual.csv`. Final-sample countries with an export figure: 2021: 81, 2022: 81, 2023: 81, 2024: 81, 2025: 80. A country without an export record is treated as unknown, not zero.

## 10. Revisions

Only one pull exists, so revisions cannot be measured yet. The raw monthly files in `data/raw/comtrade/` are the first snapshot; the Part 4 pipeline re-pulls the last 16 months and compares against it.

## 11. Limits

- CIF value mixes price and volume; unit value (US$/kg) is the price proxy.
- HS 1806 mixes finished chocolate and inputs (cocoa-containing preparations).
- Reporter-only data: no mirror statistics from partners.
- Reporting lag of 1 to 5 months, and the late months are biased to large reporters.
- Hubs (NLD, BEL, SGP, CHE, HKG, LUX) import to re-export; flagged in Part 2.
- US tariff changes are not in this data.
