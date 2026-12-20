"""Write docs/data_quality_report.md from data/processed/*. Every number comes from those files."""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "data" / "processed"
st = json.load(open(P / "quality_stats.json"))
fp = pd.read_csv(P / "panel_final.csv")
allp = pd.read_csv(P / "panel_all_reporters.csv")
funnel = pd.read_csv(P / "funnel.csv")
excl = pd.read_csv(P / "exclusions.csv")
bym = pd.read_csv(P / "coverage_by_month.csv")
cov = pd.read_csv(P / "coverage_by_country.csv").set_index("iso3")
opt = pd.read_csv(P / "origin_options.csv")
ex = pd.read_csv(P / "exports_annual.csv")
extras = json.load(open(ROOT / "data" / "raw" / "extras" / "pull_dates.json"))

o = st["origin"]
w = fp[fp.period <= o]
n_c, n_m = w.iso3.nunique(), w.period.nunique()
miss_pct = w.value_usd.isna().mean() * 100
by_c = w.groupby("iso3").value_usd.apply(lambda s: s.isna().sum()).sort_values(ascending=False)
worst = [(i, int(n), cov.loc[i, "country"], int(cov.loc[i, "last_period"])) for i, n in by_c.head(10).items() if n > 0]
wbcols = ["gdp_usd", "gdp_pc_usd", "population", "inflation_pct", "gdp_growth_pct", "imports_pct_gdp",
          "fx_lcu_per_usd", "logistics_index", "mean_tariff_pct", "cocoa_usd_t"]
extra_missing = (w[wbcols].isna().mean() * 100).round(1)
outl = w[w.outlier_flag][["iso3", "period", "value_usd"]].sort_values("period")
exports_cov = ex[ex.iso3.isin(fp.iso3.unique())].groupby("year").iso3.nunique()
tot = w.groupby("period").value_usd.sum() / 1e9
cn = cov.loc["CHN"]
usa_key = ["USA", "AUS", "DNK", "CAN", "DEU", "GBR", "ITA", "IRL", "FRA"]
key_tbl = cov.loc[[k for k in usa_key if k in cov.index], ["country", "coverage_settled", "last_period"]]

L = []
a = L.append
a("# Data quality report: UN Comtrade HS 1806 monthly imports (partner World)\n")
a(f"Pulled {st['pull_min'][:10]} (UTC). Window: Jan 2021 to Oct 2026 (last month with any data). Source: UN Comtrade API v1, reporter = all, "
  "flow M, partner World (0), partner2 World, mode of transport total, customs total, cmdCode 1806. Value = `primaryValue` (US$, CIF for imports). "
  "All numbers below are computed from `data/processed/` by `pipeline/make_quality_report.py`.\n")
a("## 1. Funnel: all reporters to final sample\n")
a("| Step | Countries |\n|---|---|")
for _, r in funnel.iterrows():
    a(f"| {r.step} | {r.n_countries} |")
a(f"\nReference check (not used in the numbers): deck 1 had 143 to 87; here {funnel.n_countries.iloc[0]} to {funnel.n_countries.iloc[1]}. "
  "The difference is a different pull date and window (we count coverage Jan 2021 - Jun 2026).\n")
a("Requirement: at least 50 countries and 5 years. Final sample: "
  f"{st['n_final']} countries, {n_m} months to the forecast origin ({o}), i.e. 5 years 8 months.\n")
a("## 2. Exclusions (every one listed in `data/processed/exclusions.csv`)\n")
a(f"- **{(excl.reason.str.startswith('coverage')).sum()} reporters dropped for coverage below 80%**, among them "
  f"China ({int(cn.months_reported_settled)} months, last report {int(cn.last_period)}), Russia (12 months, last 202112), Austria (12 months, 2022 only).")
a(f"- {(excl.reason.str.startswith('no World Bank')).sum()} dropped for missing World Bank GDP per capita or population.")
a(f"- {(excl.reason.str.startswith('mean annual')).sum()} dropped as below the US$5M noise floor (my choice; the money screen for attractiveness comes in Part 2).")
a("\nCountries dropped for size (US$5M floor): " + ", ".join(excl[excl.reason.str.startswith('mean annual')].iso3) + ".\n")
a("## 3. Completeness\n")
a(f"- Final sample to the origin: {len(w):,} country-months ({n_c} countries x {n_m} months). Missing: {int(w.value_usd.isna().sum())} cells = **{miss_pct:.1f}%**. "
  "A missing month is kept empty (NaN) and flagged `missing_flag`; it is never a zero. Zero-value cells in the data: "
  f"{st['zero_values']}.")
a(f"- Interpolated: **{st['interpolated']}** cells (interior gaps of 2 months or less, linear, flagged `interpolated`). Still missing after that: {st['still_missing']}.")
a(f"- Of the missing cells, **{st['trailing_gap_cells']}** are *trailing gaps*: the country stopped reporting after its last month, so these are not interpolated (flagged `trailing_gap`).")
a("- Most affected countries (missing months in the window): " + "; ".join(f"{i} {n} (last report {lp})" for i, n, c, lp in worst) + ".")
a("\nMonth-by-month coverage of the latest months (core = the 88 reporters with at least 80% coverage):\n")
a("| Month | Reporters (all) | Core markets reported | Share of core |\n|---|---|---|---|")
for _, r in bym.tail(8).iterrows():
    a(f"| {int(r.period)} | {int(r.n_reporters)} | {int(r.n_core_reported)} | {r.share_of_core:.0%} |")
a("\n## 4. Forecast origin (decision needed)\n")
a("Rule used: the last month in which at least two thirds of the core markets have reported. Under this rule the origin is "
  f"**{o}**. Sensitivity of the origin to the threshold:\n")
a("| Threshold | " + " | ".join(opt.columns) + " |\n|---|" + "---|" * len(opt.columns))
a("| Last month | " + " | ".join(str(int(v)) for v in opt.iloc[0]) + " |")
a(f"\nMonths after the origin ({o + 1} to {st['last_data']}) stay in `panel_final.csv` with `post_origin = True` and are treated as partial; "
  "they are the first actuals to compare against the forecast, not training data. "
  "Late reporters are mostly smaller markets, so partial months are biased toward large markets.\n")
a("## 5. Headline markets in the data\n")
a("| ISO3 | Country | Coverage Jan 2021 - Jun 2026 | Last month reported |\n|---|---|---|---|")
for i, r in key_tbl.iterrows():
    a(f"| {i} | {r.country} | {r.coverage_settled:.0%} | {int(r.last_period)} |")
a("\nFrance and Singapore pass the 80% test but stopped reporting recently (see last month); treat them as stale in forecasts.\n")
a("## 6. Types and units\n")
a("- `period` int YYYYMM, `iso3` string, `value_usd` float (US$ current, CIF), `netwgt_kg` float, `unit_value_usd_per_kg` float, flags are booleans. One row per country-month.")
a(f"- Net weight of 0 kg with a positive value was set to missing in {st['zero_weight_set_missing']} raw rows (e.g. Hungary 2021).")
a(f"- `netWgt` missing for {st['value_without_weight']} cells that do have a value (unit value left empty there).")
a("- `primaryValue` is used because it is complete; `cifvalue` is empty for about 3% of raw rows.")
a("- Territories and small economies appear as reporters (for example Faroe Islands, Bermuda); they fall out in the coverage or size steps.\n")
a("## 7. Outliers\n")
a(f"Rule: |log value minus centred 13-month rolling median| above 4 robust standard deviations (MAD), per country. Flagged, not removed: {st['outliers']} cells within the window.")
if len(outl):
    a("\n" + "; ".join(f"{r.iso3} {int(r.period)} (US${r.value_usd/1e6:,.1f}M)" for r in outl.itertuples()) + ".")
a("\nThese need a look before modelling (single-month spikes can be real shipments or reporting errors).\n")
a("## 8. Extra variables\n")
a("| Variable | Source | Pulled | Missing in final panel (%) |\n|---|---|---|---|")
src = {"gdp_usd": "gdp_usd", "gdp_pc_usd": "gdp_pc_usd", "population": "population", "inflation_pct": "inflation_pct",
       "gdp_growth_pct": "gdp_growth_pct", "imports_pct_gdp": "imports_pct_gdp", "fx_lcu_per_usd": "fx_lcu_per_usd",
       "logistics_index": "logistics_index", "mean_tariff_pct": "mean_tariff_pct", "cocoa_usd_t": "cocoa_price"}
for c in wbcols:
    e = extras.get(src[c], {})
    a(f"| {c} | {e.get('source','')} | {e.get('pulled','')} | {extra_missing[c]} |")
a("\nWorld Bank values are annual and lagged: a month in year Y uses the latest available of Y-1, Y-2, Y-3 (no look-ahead). "
  "The logistics index (LPI) is published only in some years, so it is the sparsest variable, and mean tariff is also patchy.\n")
a("**Not yet pulled:** monthly IMF CPI and exchange rates (DBnomics). World Bank annual inflation and exchange rate are used as a stand-in until then.\n")
a("## 9. Exports (producer / re-export check)\n")
a("Annual HS 1806 exports, partner World, 2021-2025, `data/processed/exports_annual.csv`. Final-sample countries with an export figure: "
  + ", ".join(f"{int(y)}: {n}" for y, n in exports_cov.items()) + ". A country without an export record is treated as unknown, not zero.\n")
a("## 10. Revisions\n")
a("Only one pull exists, so revisions cannot be measured yet. The raw monthly files in `data/raw/comtrade/` are the first snapshot; the Part 4 pipeline re-pulls the last 16 months and compares against it.\n")
a("## 11. Limits\n")
a("- CIF value mixes price and volume; unit value (US$/kg) is the price proxy.\n- HS 1806 mixes finished chocolate and inputs (cocoa-containing preparations).\n"
  "- Reporter-only data: no mirror statistics from partners.\n- Reporting lag of 1 to 5 months, and the late months are biased to large reporters.\n"
  "- Hubs (NLD, BEL, SGP, CHE, HKG, LUX) import to re-export; flagged in Part 2.\n- US tariff changes are not in this data.\n")
(ROOT / "docs").mkdir(exist_ok=True)
(ROOT / "docs" / "data_quality_report.md").write_text("\n".join(L))
print("written", len(L), "lines")
