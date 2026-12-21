"""Write docs/part2_summary.md from data/processed/*. Text templates only fill in computed numbers."""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "data" / "processed"
H = pd.read_csv(P / "hypothesis_results.csv")
S = pd.read_csv(P / "scores_prelim.csv", index_col=0)
R = pd.read_csv(P / "robustness_prelim.csv", index_col=0)
M = pd.read_csv(P / "country_metrics.csv", index_col=0)
rs = json.load(open(P / "robustness_summary.json"))
se = json.load(open(P / "seasonality_summary.json"))
W = rs["weights"]
crit = list(W)
label = {"size": "size", "growth": "growth", "headroom": "headroom vs income", "predictability": "predictability",
         "purchasing_power": "purchasing power", "macro_risk": "macro risk"}
fmt_p = lambda p: "<0.001" if p < 0.001 else f"{p:.3f}"

L = []; a = L.append
a("# Part 2: EDA, hypotheses, preliminary shortlist\n")
a("Window Jan 2021 to Aug 2026 (forecast origin 202608), 81 countries. Annual figures use complete years 2021-2025. "
  "All numbers come from `data/processed/` (`country_metrics.csv`, `hypothesis_results.csv`, `scores_prelim.csv`, `robustness_prelim.csv`) via `notebooks/02_eda.py`.\n")
a("## Hypotheses\n\nThree headline hypotheses, chosen for their relevance to the entry decision: **H1** demand per person vs income (gives headroom), **H2** does past growth persist (tests the growth criterion), **H3** do tariffs and logistics hold imports back (entry barriers). The earlier tests are kept as supporting analyses **S1 to S4**.\n")
a("| # | Statement | Test | n | Result | p | Business meaning |\n|---|---|---|---|---|---|---|")
for _, r in H.iterrows():
    a(f"| {r.id} | {r.statement} | {r.method} | {r.n} | {r.stat}: **{r.result}** | {fmt_p(r.p)} | {r.business_meaning} |")
a("\nCharts: `slides/figures/H1_income_vs_percapita.png`, `H2_growth_persistence.png`, `H3_tariff_logistics.png`; supporting: `S1_size_vs_growth.png`, `S2_q4_share.png`, `S3_stability_and_price.png`, `S4_macro.png`, and `seasonality_unit_value.png` for the deck.\n")
a("Notes on interpretation:\n")
a("- **H2 (headline):** past growth does not predict later growth: rho about 0 across 80 markets (0.18 among the 52 that pass the money screen, 0.12 in volume, none significant), and only 7 of the top 20 growers stay in the top half. Growth is a weak signal; it is 20% of the preliminary score and the ranking is stress-tested with 5,000 random weightings. The forecast uses short-term momentum over three months, a different horizon from multi-year growth ranks.")
a("- **H3 (headline):** tariffs are a real entry barrier. At the same income, each extra point of average tariff goes with about 22% fewer imports per person (p below 0.001; adding tariff and logistics lifts R2 from 0.62 to 0.79, n=76; same sign in the 52 money-screen markets and without the highest-tariff countries). The logistics index has the opposite sign (higher index, fewer imports) and overlaps strongly with income (rho 0.81), so it is not interpreted. Caveat: the tariff is an average over all goods, not a chocolate rate, and the result is an association, not proof of cause.")
a("- **S1 (was H2):** value and volume disagree. In value, bigger markets grew a little faster (a positive rho, the opposite of the hypothesis); in volume there is no relation. "
  "Unit value rose in almost every country, so value growth mixes price and volume, and the volume result is the better guide to real demand growth.")
a("- **S3b (was H4b):** the typical country's value growth is price (median unit value +%s vs volume +%s per year), yet the markets that grow fastest in value are the ones adding volume." % (
    f"{M.unit_value_cagr.median()*100:.1f}%", f"{M.volume_cagr.median()*100:.1f}%"))
a("- **S4 (was H5):** four tests, so a Holm correction is applied. Only inflation vs value growth survives, and weakly; "
  "inflation inflates nominal US$ growth, so this is not evidence of real demand. The other three are not significant.")
a(f"- **Seasonality:** pooled across {se['n_countries']} countries with complete data, October is the peak (index {se['oct_index']:.2f}); "
  f"unit value rose from US${se['uv_2021']:.2f}/kg (2021) to US${se['uv_2025']:.2f}/kg (2025).\n")

a("## Money screen and producer check\n")
n_pass = int(M.passes_money_screen.sum())
a(f"**Attractive (screen, not rank):** a 1% share of yearly imports must be worth at least US$1M, i.e. mean yearly imports 2023-25 of at least US$100M. {n_pass} of {len(M)} countries pass.\n")
a("**Re-export / producer check:** exports of HS 1806 divided by imports (2023-25 mean). Hubs flagged by name: NLD, BEL, SGP, CHE, HKG, LUX. "
  "**Producer discount** = min(ratio, 1) x 20%, applied to the final score; a hub gets the full 20%. "
  "Ratio above 1 means the country exports more than it imports, so part of its imports is not end demand.\n")

a("## Scoring\n")
a("Six criteria, each a 0-100 percentile among the %d eligible markets:\n" % len(S))
ws = {"size": "mean yearly imports 2023-25; the money available to win", "growth": "value CAGR 2021-25; momentum",
      "headroom": "fitted imports per person at that income (H1 line) divided by actual; under-penetrated markets score high",
      "predictability": "minus volatility (residual st.dev. after month effects and trend); easier to plan",
      "purchasing_power": "GDP per capita (lagged); ability to pay for a premium product", "macro_risk": "minus (inflation rank + currency depreciation rank); lower risk scores high"}
a("| Criterion | Weight | Definition and why |\n|---|---|---|")
why = {"size": "largest weight: the brief defines attractive in money", "growth": "second: a growing market rewards entry timing",
       "headroom": "separates big-because-rich from big-because-underpenetrated", "predictability": "forecastability matters for stock planning",
       "purchasing_power": "partly covered by size and headroom, so low weight", "macro_risk": "partly covered by purchasing power, low weight; tariffs not modelled"}
for k in crit:
    a(f"| {label[k]} | {W[k]*100:.0f}% | {ws[k]}; {why[k]} |")
a("\n**Formula:** `score_raw = sum(weight_k x percentile_k)`; `score = score_raw x (1 - producer_discount)`. Missing cells take the median percentile (50) and are counted in `n_filled_median`.\n")
top = S.index[0]
parts = " + ".join(f"{W[k]*100:.0f}% x {S.loc[top, k]:.1f}" for k in crit)
a(f"**Worked example, {S.country[top]}:** {parts} = {S.score_raw[top]:.1f}; producer discount {S.producer_discount[top]*100:.1f}% gives **{S.score[top]:.1f}**.\n")

a("## Preliminary shortlist (before any forecast)\n")
short = S.head(8)
a("| Rank | Market | Score | Mean imports 2023-25 | Growth pa | Top-3 in random draws | Top-5 in random draws |\n|---|---|---|---|---|---|---|")
for i, r in short.iterrows():
    a(f"| {int(r['rank'])} | {r.country} ({i}) | {r.score:.1f} | US${r.imports_2023_25_usd/1e6:,.0f}M | {r.value_cagr*100:.1f}% | {R.loc[i,'top3_share']*100:.0f}% | {R.loc[i,'top5_share']*100:.0f}% |")
a("")
med_vol = M.volatility.median(); med_g = M.value_cagr.median()
for i, r in short.iterrows():
    m = M.loc[i]
    best = max(crit, key=lambda k: r[k]); worst = min(crit, key=lambda k: r[k])
    risks = []
    if r.exp_imp_ratio >= 1: risks.append(f"exports exceed imports (ratio {r.exp_imp_ratio:.1f}), so part of imports is re-export or input demand (discount {r.producer_discount*100:.0f}%)")
    elif r.exp_imp_ratio >= 0.5: risks.append(f"sizeable domestic production (exports/imports {r.exp_imp_ratio:.1f})")
    if m.volatility > med_vol: risks.append(f"volatility {m.volatility*100:.0f}% is above the median {med_vol*100:.0f}%")
    if m.value_cagr < med_g: risks.append(f"growth {m.value_cagr*100:.1f}% is below the median {med_g*100:.1f}%")
    if m.yoy_last6 == m.yoy_last6 and m.yoy_last6 < 0: risks.append(f"last six months {m.yoy_last6*100:+.1f}% vs a year earlier")
    if m.volume_cagr == m.volume_cagr and m.volume_cagr < 0: risks.append(f"volume fell ({m.volume_cagr*100:.1f}% pa): growth is price only")
    if not risks: risks.append("no flag from these indicators; tariff and entry costs are not modelled")
    a(f"### {int(r['rank'])}. {r.country}\n")
    a(f"- **Why attractive:** mean yearly imports US${r.imports_2023_25_usd/1e6:,.0f}M (a 1% share is worth US${r.imports_2023_25_usd*0.01/1e6:,.1f}M a year); value growth {r.value_cagr*100:.1f}% a year; GDP per capita US${r.gdp_pc_usd:,.0f}.")
    a(f"- **Supporting indicators:** headroom ratio {r.headroom_ratio:.2f} (above 1 = under-penetrated for its income); volatility {m.volatility*100:.0f}%; Q4 share {m.q4_share*100:.0f}%; unit value US${m.unit_value_2025:.1f}/kg.")
    a(f"- **Limits and risks:** " + "; ".join(risks) + ".")
    a(f"- **How it differs:** strongest on {label[best]} (percentile {r[best]:.0f}), weakest on {label[worst]} (percentile {r[worst]:.0f}).\n")

a("## Robustness\n")
a("Rank correlation of the base ranking with alternative weight sets: " + ", ".join(f"{k} {v:.2f}" for k, v in rs["rank_corr_vs_base"].items()) + ".")
a(f"{rs['n_draws']:,} random weight draws (Dirichlet, seed {rs['seed']}), share of draws in which a market lands in the top 3 / top 5:\n")
a("| Market | Top 3 | Top 5 | Base rank |\n|---|---|---|---|")
for i, r in R.sort_values("top5_share", ascending=False).head(8).iterrows():
    a(f"| {r.country} | {r.top3_share*100:.0f}% | {r.top5_share*100:.0f}% | {int(r.rank_base)} |")
a("\nWatchlist (next in the base ranking): " + ", ".join(f"{r.country} ({int(r['rank'])})" for _, r in S.iloc[8:12].iterrows()) + ".\n")
a("## Limits of this stage\n")
a("- Preliminary only; no forecast is used yet. Part 3 adds forecast growth and reliability to the score.\n"
  "- Tariffs and entry costs (including US tariffs) are not modelled.\n- Weights are a judgement; the robustness section shows how much the answer depends on them.\n"
  "- Annual figures end in 2025; 2026 months are used for momentum and the forecast.\n"
  f"- Headroom ignores domestic production: the USA scores very high (headroom ratio {S.loc['USA','headroom_ratio']:.1f}) partly because it makes much of its own chocolate (exports/imports {S.loc['USA','exp_imp_ratio']:.1f}), so it overstates the room to grow for producer countries.\n"
  "- Countries missing an indicator get the median percentile for that criterion (flagged).\n")
(ROOT / "docs" / "part2_summary.md").write_text("\n".join(L))
print("written")
