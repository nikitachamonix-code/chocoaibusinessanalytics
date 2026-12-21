"""Write docs/part3_summary.md from data/processed/*."""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "data" / "processed"
sg = json.load(open(P / "backtest_summary.json"))
MT = pd.read_csv(P / "backtest_metrics.csv")
PM = pd.read_csv(P / "market_errors.csv", index_col=0)
F = pd.read_csv(P / "forecast_table.csv")
G = pd.read_csv(P / "forecast_growth.csv", index_col=0)
D = pd.read_csv(P / "decision_before_after.csv", index_col=0)
R = pd.read_csv(P / "robustness_final.csv", index_col=0)
ds = json.load(open(P / "decision_summary.json"))
lv = json.load(open(P / "forecast_live_check.json"))
err = {k: pd.read_csv(P / f"errors_by_{k}.csv") for k in ("size", "volatility", "horizon")}
pc = lambda x, d=1: f"{x*100:.{d}f}%"
M = lambda x: f"{x/1e6:,.0f}"

L = []; a = L.append
a("# Part 3: forecast and ML\n")
a(f"Origin Aug 2026; horizon Sep, Oct, Nov 2026; 53 markets in the money screen (8 have no current data and get no forecast). All numbers from `data/processed/` via `notebooks/03_forecast.py` and `04_decision.py`.\n")
a("## Design\n")
a("- **Target:** year-on-year change of the target month, `log(y[t+h]) - log(y[t+h-12])`; forecast = same month last year x exp(prediction). Scale-free, so one pooled model can serve markets from US$8M to US$5B a year.")
a("- **Features (all known at the origin):** last three monthly YoY changes, 3-month and 12-month YoY, log size, seasonal position of the target month, month dummies, horizon, cocoa price level and 6-month change, lagged inflation, GDP growth and GDP per capita.")
a("- **Pooled vs per-market:** pooled (about 13,000 market-month rows). A per-market model would have around 35 usable rows per market; I did not test it, so this is a design choice, not a finding.")
a(f"- **Split:** hyperparameters tuned on the training window only (fit on targets up to Dec 2023, validated on 2024 targets). Primary model chosen on that validation: **{sg['primary']}**. Rolling-origin test: **{sg['n_origins']} origins, Jan 2025 to May 2026**, refit at every origin using only rows whose target month was already known; {sg['n_rows']:,} scored forecasts.")
a("- **Baselines (no model):** last value; seasonal naive (same month last year); seasonal naive x 12-month drift; seasonal naive x 3-month drift.")
a("- **Metric:** WAPE = sum of absolute errors / sum of actuals. It is value-weighted, so large markets count more, and it stays defined for small markets (unlike MAPE, which explodes on small or near-zero months). Bias (sum of forecast minus actual, over actuals, positive = over-forecast) and MAE in US$ are reported next to it.\n")

a("## Back-test results\n")
piv = MT.pivot(index="model", columns="period", values="wape")
bias = MT[MT.period == "all"].set_index("model").bias
mae = MT[MT.period == "all"].set_index("model").mae_usd
order = ["Last value", "Seasonal naive", "Seasonal naive x drift (12m)", "Seasonal naive x drift (3m)", "Ridge", "Gradient boosting", "Ridge + GB average"]
a("| Model | WAPE all | 2025 targets | 2026 targets | Bias | MAE (US$M) |\n|---|---|---|---|---|---|")
for m in order:
    a(f"| {m} | {pc(piv.loc[m,'all'])} | {pc(piv.loc[m,'2025 targets'])} | {pc(piv.loc[m,'2026 targets'])} | {pc(bias[m])} | {mae[m]/1e6:.1f} |")
a(f"\n**Compared with the best baseline, not the weakest.** Over the whole test window the best baseline is *{sg['best_baseline']}* ({pc(sg['all_wape'][sg['best_baseline']])}); "
  f"{sg['primary']} gains **{pc(sg['gain_all'])}**.")
a(f"- **2025 targets:** gain {pc(sg['gain_by_year_vs_year_best']['2025 targets'])} against the best baseline that year ({sg['best_baseline_by_year']['2025 targets']}).")
a(f"- **2026 targets:** the best baseline is *{sg['best_baseline_by_year']['2026 targets']}* and the model is **{pc(-sg['gain_by_year_vs_year_best']['2026 targets'])} worse** than it. "
  f"Against plain seasonal naive the model wins in only {sg['wins_2026_vs_sn']} of {sg['n_2026']} markets (Wilcoxon one-sided p = {sg['wilcoxon_2026_p']:.2f}). **The model's edge disappears in 2026**, as one reference deck also found; the overall gain comes from 2025.")
a(f"- Ridge scored slightly better than gradient boosting on the test window ({pc(piv.loc['Ridge','all'])} vs {pc(piv.loc['Gradient boosting','all'])}); the primary model was fixed on validation before the test and I did not switch.")
a(f"- Across markets (all targets): the model beats the best baseline in {sg['wins']} of {sg['n_markets']} markets (Wilcoxon p < 0.001).\n")

a("## Error analysis\n")
a("**Five best markets:** " + ", ".join(f"{i} {pc(PM.loc[i,'model_wape'])}" for i in sg["best5"]) + ".  **Five worst:** " + ", ".join(f"{i} {pc(PM.loc[i,'model_wape'])}" for i in sg["worst5"]) + " (markets with at least 15 scored forecasts).\n")
for k, lab in (("size", "size"), ("volatility", "volatility"), ("horizon", "horizon (months ahead)")):
    d = err[k]; col = d.columns[0]
    a(f"By {lab}:\n")
    a(f"| {col} | Model WAPE | Best baseline WAPE | Model bias | n |\n|---|---|---|---|---|")
    for _, r in d.iterrows():
        a(f"| {int(r[col]) if k == 'horizon' else r[col]} | {pc(r.model_wape)} | {pc(r.best_base_wape)} | {pc(r.model_bias)} | {int(r.n)} |")
    a("")
a("**Bias.** Overall bias is small, but it is not stable: the model **under-forecast in 2025 (-4.8%) and over-forecast in 2026 (+9.4%)**, "
  "with the 2026 over-forecast peaking around +17% in Apr-May. Two corrections were tested using only information available at each origin: "
  f"(1) expanding-window bias: WAPE {pc(sg['expanding_corr']['wape_raw'])} -> {pc(sg['expanding_corr']['wape_corrected'])}; "
  f"(2) trailing 6-month bias: WAPE {pc(sg['trailing6']['wape_raw'])} -> {pc(sg['trailing6']['wape_corrected'])}, bias {pc(sg['trailing6']['bias_raw'])} -> {pc(sg['trailing6']['bias_corrected'])}. "
  "Both made forecasts worse, because the bias changes sign. **The published forecast is therefore uncorrected**, and the corrected version is shown as a sensitivity (below).\n")

a("## Forecast Sep-Nov 2026\n")
a(f"Full table for all markets: `data/processed/forecast_table.csv` (monthly, with p10-p90 from back-test errors by horizon and volatility group) and `forecast_growth.csv`. "
  f"Growth = Sep-Nov 2026 forecast vs Sep-Nov 2025 actual. 'Bias-adjusted' multiplies by the trailing 6-month factor {list(lv['factors'].values())[0]:.3f} (the model has recently been about {(1/list(lv['factors'].values())[0]-1)*100:.0f}% too high).\n")
a("| Market | Forecast Sep-Nov (US$M) | p10-p90 (US$M) | Same months 2025 (US$M) | Growth | Growth if bias-adjusted |\n|---|---|---|---|---|---|")
top = D[D.wave != "Hold (no current data)"].head(10)
for i in top.index:
    g = G.loc[i]
    a(f"| {D.loc[i,'country']} | {M(g.f_sum)} | {M(g.p10)}-{M(g.p90)} | {M(g.base_sum)} | {pc(g.fcst_growth)} | {pc(g.fcst_growth_adj)} |")
a(f"\nStale markets without a current forecast: {', '.join(G[G.stale].index)} (no report in Jun-Aug 2026).\n")
lv_rows = F[F.actual_so_far.notna() & F.f_point.notna()]
inside = ((lv_rows.actual_so_far >= lv_rows.p10) & (lv_rows.actual_so_far <= lv_rows.p90))
below = lv_rows[lv_rows.actual_so_far < lv_rows.p10]
live_txt = f"{int(inside.sum())} of {len(lv_rows)} early actuals fall inside the p10-p90 range (target 80%); outside it, below p10: " + (", ".join(f"{r.iso3} {int(r.target_period)}" for r in below.itertuples()) or "none") + "."
a("**Live check.** Actuals for Sep and Oct 2026 arrived after the origin for a subset of markets (partial, mostly large reporters): "
  + "; ".join(f"month +{h}: {v['n']} markets, model WAPE {pc(v['wape'])} vs seasonal naive {pc(v['sn_wape'])}, bias {pc(v['bias'])}" for h, v in lv["live"].items())
  + ". The model is again high against actuals, consistent with the 2026 bias. " + live_txt + "\n")

a("## Integration: the forecast changes the decision\n")
a("Two criteria come from the forecast: **forecast growth** (percentile of Sep-Nov growth) and **forecast reliability** (percentile of the market's back-test WAPE). A market with no current forecast scores 0 on both.\n")
a("| Criterion | Weight |\n|---|---|")
for k, v in ds["weights"].items():
    a(f"| {k.replace('_',' ')} | {v*100:g}% |")
a("\n**Like-for-like integration.** Each Part-2 concept keeps its weight. Only growth (20%) and predictability (15%) depend on how imports move over time, so only those two are split in half between past and forecast data: growth = 10% historical + 10% forecast growth; predictability = 7.5% volatility + 7.5% forecast reliability. Size, room to grow, purchasing power and macro risk (30/15/10/10) are not affected by a three-month forecast and keep their Part-2 weights. The forecast criteria carry 17.5% in total.\n")
a("| Market | Preliminary rank | **Final rank** | Forecast growth | Back-test WAPE | Wave |\n|---|---|---|---|---|---|")
for i, r in D.head(12).iterrows():
    a(f"| {r.country} | {int(r.prelim_rank)} | **{int(r.final_rank)}** | {pc(r.fcst_growth)} | {pc(r.model_wape)} | {r.wave} |")
mv = D.assign(d=D.prelim_rank - D.final_rank)
a("\nBiggest moves vs preliminary: up: " + ", ".join(f"{r.country} {int(r.prelim_rank)} to {int(r.final_rank)}" for _, r in mv.nlargest(3, "d").iterrows())
  + "; down: " + ", ".join(f"{r.country} {int(r.prelim_rank)} to {int(r.final_rank)}" for _, r in mv.nsmallest(4, "d").iterrows()) + ".")
a("Because the weights keep the Part-2 concepts, the move from the preliminary to the final rank is the effect of the forecast data (the `nofc_*` columns in `decision_before_after.csv` are the preliminary weights on the same markets and equal the preliminary rank).\n")

a("## Robustness of the final ranking\n")
a("Rank correlation of the base ranking with other weight sets: " + ", ".join(f"{k} {v:.2f}" for k, v in ds["rank_corr_vs_base"].items()) + ". 5,000 random weightings (Dirichlet, seed 42):\n")
a("| Market | Top 3 | Top 5 | Final rank |\n|---|---|---|---|")
for i, r in R.sort_values("top5_share", ascending=False).head(8).iterrows():
    a(f"| {r.country} | {pc(r.top3_share,0)} | {pc(r.top5_share,0)} | {int(r.final_rank)} |")
a("\n## Recommendation and wave plan\n")
a("Rule (thresholds are my judgement, not tuned to the outcome): **Wave 1** = in the top 5 in at least half of the random weightings and with a current forecast; **Wave 2** = final top 8 or in the top 5 in at least 20% of draws; no current data = hold.\n")
for w in ("Wave 1", "Wave 2"):
    m = D[D.wave == w]
    a(f"- **{w}:** " + ", ".join(f"{r.country} (#{int(r.final_rank)})" for _, r in m.iterrows()) + ".")
a("- **Hold (no current data):** " + ", ".join(D[D.wave.str.startswith('Hold (no')].country) + " (France is the notable one: it falls from rank " + str(int(D.loc['FRA', 'prelim_rank'])) + " to " + str(int(D.loc['FRA', 'final_rank'])) + " because it stopped reporting in Dec 2025, so it scores 0 on the two forecast criteria; on the criteria we do have it is a strong market. If France resumes reporting it should be re-scored).\n")
a("What would change the answer: US tariffs and entry costs (not modelled); the forecast bias (a 12% lower level turns most forecast growth negative, though ranks are unchanged because the adjustment is uniform); "
  "a re-weighting towards size alone (the USA stays first); France resuming reports.\n")
a("## Limits\n")
a("- Model edge over a plain seasonal naive is not demonstrated in 2026; use the forecast mainly for ranking, ranges and reliability, not for the level of growth.\n"
  "- 8 of 53 screened markets have no current data and no forecast.\n- Partial late months (Sep, Oct 2026) are biased towards large reporters.\n"
  "- Weights are a judgement; the producer discount and headroom (domestic production ignored) carry over from Part 2.\n"
  "- Pooled model only; a per-market model was not tested. No tariff or news variables yet.\n")
(ROOT / "docs" / "part3_summary.md").write_text("\n".join(L))
print("written")
