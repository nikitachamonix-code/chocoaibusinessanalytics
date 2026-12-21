# %% [markdown]
# # 02 EDA, hypotheses, preliminary shortlist (Part 2)
# All numbers are recomputed from `data/processed/panel_final.csv`. Window: Jan 2021 to the forecast origin (Aug 2026).
# Annual figures use complete calendar years 2021-2025 (a year needs >= 10 reported months, scaled to 12 and flagged).

# %%
from pathlib import Path
import json
import numpy as np, pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path("..").resolve() if (Path("..") / "data").exists() else Path(".").resolve()
P = ROOT / "data" / "processed"
FIG = ROOT / "slides" / "figures"
FIG.mkdir(parents=True, exist_ok=True)
ORIGIN = 202608
HUBS = ["NLD", "BEL", "SGP", "CHE", "HKG", "LUX"]
GREY, ACC, LIGHT = "#6b7280", "#d9480f", "#d1d5db"
plt.rcParams.update({"font.size": 12, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": GREY, "axes.labelcolor": "#111827", "figure.dpi": 130})

fp = pd.read_csv(P / "panel_final.csv")
fp = fp[fp.period <= ORIGIN].copy()
fp["year"] = fp.period // 100
fp["month"] = fp.period % 100
ex = pd.read_csv(P / "exports_annual.csv")
names = fp.drop_duplicates("iso3").set_index("iso3").country

# %% [markdown]
# ## 1. Annual table (value, volume, unit value) per country

# %%
def annual(col):
    g = fp[fp.year <= 2025].groupby(["iso3", "year"])[col]
    n = g.count()
    s = g.sum(min_count=1)
    out = (s / n * 12).where(n >= 10)          # scale if 10-11 months, NaN below 10
    return out.unstack()
val = annual("value_filled")
nmon = fp[fp.year <= 2025].groupby(["iso3", "year"]).value_filled.count().unstack()
fp["wt_filled"] = fp.netwgt_kg.where(fp.value_usd.notna())
vol = annual("wt_filled")
print("country-years scaled from 10-11 months:", int(((nmon >= 10) & (nmon <= 11)).sum().sum()), "| NaN years:", int(val.isna().sum().sum()))

# %% [markdown]
# ## 2. Country metrics (EDA coverage list from the brief)

# %%
latest = fp[fp.year == 2025].drop_duplicates("iso3").set_index("iso3")   # WB values lagged 1-3 years
M = pd.DataFrame(index=sorted(fp.iso3.unique()))
M["country"] = names
M["imports_2023_25_usd"] = val[[2023, 2024, 2025]].mean(axis=1)           # absolute size
M["population"] = latest.population
M["gdp_usd"] = latest.gdp_usd
M["gdp_pc_usd"] = latest.gdp_pc_usd
M["imp_per_capita_usd"] = M.imports_2023_25_usd / M.population            # size per person
M["imp_pct_gdp"] = M.imports_2023_25_usd / M.gdp_usd * 100                # size per unit GDP
yrs = 4
M["value_cagr"] = (val[2025] / val[2021]) ** (1 / yrs) - 1
M["volume_cagr"] = (vol[2025] / vol[2021]) ** (1 / yrs) - 1
M["unit_value_cagr"] = ((val[2025] / vol[2025]) / (val[2021] / vol[2021])) ** (1 / yrs) - 1
M["unit_value_2025"] = val[2025] / vol[2025]
# guard: if annual unit value jumps by more than +-60% in a year, the weight series is unreliable -> drop volume metrics
uv_year = val / vol
jump = (uv_year.pct_change(axis=1).abs() > 0.60).any(axis=1)
vol_unreliable = jump[jump].index.tolist()
print("volume metrics dropped for unstable weights:", vol_unreliable)
M.loc[M.index.isin(vol_unreliable), ["volume_cagr", "unit_value_cagr", "unit_value_2025"]] = np.nan

def seasonal_trend(g):
    g = g.dropna(subset=["value_filled"])
    g = g[g.value_filled > 0]
    if len(g) < 36:
        return pd.Series({"trend_pa": np.nan, "volatility": np.nan})
    t = (g.year - 2021) * 12 + g.month
    X = np.column_stack([np.ones(len(g)), t] + [(g.month == m).astype(float) for m in range(2, 13)])
    y = np.log(g.value_filled.values)
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    r = y - X @ b
    return pd.Series({"trend_pa": np.exp(12 * b[1]) - 1, "volatility": r.std(ddof=X.shape[1])})
M = M.join(fp.groupby("iso3").apply(seasonal_trend, include_groups=False))

# seasonality: Q4 share and monthly index, full years only
def seas(g):
    sh, idx = [], []
    for y, gy in g[g.year <= 2025].groupby("year"):
        if gy.value_filled.notna().sum() == 12:
            sh.append(gy[gy.month >= 10].value_filled.sum() / gy.value_filled.sum())
            idx.append((gy.set_index("month").value_filled / gy.value_filled.mean()))
    if not sh:
        return pd.Series({"q4_share": np.nan, "peak_month": np.nan, "peak_index": np.nan, "n_full_years": 0})
    mi = pd.concat(idx, axis=1).mean(axis=1)
    return pd.Series({"q4_share": np.mean(sh), "peak_month": int(mi.idxmax()), "peak_index": mi.max(), "n_full_years": len(sh)})
M = M.join(fp.groupby("iso3").apply(seas, include_groups=False))

# month-over-month and recent momentum
def mom(g):
    s = g.set_index("period").value_usd
    mm = s.pct_change(fill_method=None).abs()
    return mm.median()
M["mom_median_abs"] = fp.groupby("iso3").apply(mom, include_groups=False)
def recent_yoy(g):
    s = g.set_index("period").value_usd
    cur = s.loc[ORIGIN - 5 if ORIGIN % 100 > 5 else 0: ORIGIN]
    cur = s[(s.index > ORIGIN - 100 - 0) & (s.index <= ORIGIN)].iloc[-6:]
    prev = s.reindex(cur.index - 100)
    ok = cur.notna().values & prev.notna().values
    return cur.values[ok].sum() / prev.values[ok].sum() - 1 if ok.sum() >= 4 else np.nan
M["yoy_last6"] = fp.groupby("iso3").apply(recent_yoy, include_groups=False)

# macro conditions (lagged WB values, mean 2022-2025 rows)
wbm = fp[fp.year.between(2022, 2025)].groupby("iso3")
M["inflation_mean"] = wbm.inflation_pct.mean()
M["gdp_growth_mean"] = wbm.gdp_growth_pct.mean()
fx0 = fp[fp.year == 2021].groupby("iso3").fx_lcu_per_usd.mean()
fx1 = fp[fp.year == 2025].groupby("iso3").fx_lcu_per_usd.mean()
M["fx_depreciation_pa"] = (fx1 / fx0) ** (1 / 4) - 1                      # >0 means local currency weakened vs USD
M["lpi"] = fp.groupby("iso3").logistics_index.last()
M["income_group"] = pd.qcut(M.gdp_pc_usd, 4, labels=["Q1 low", "Q2", "Q3", "Q4 high income"])
M.to_csv(P / "country_metrics.csv")
print(M[["imports_2023_25_usd", "imp_per_capita_usd", "value_cagr", "volatility", "q4_share"]].describe().round(3).to_string())

# %% [markdown]
# ## 3. Hypotheses (one chart each)

# %%
H = []
def add(h, stmt, method, n, stat, p, result, meaning):
    H.append(dict(id=h, statement=stmt, method=method, n=n, stat=stat, p=p, result=result, business_meaning=meaning))

# H1
d = M.dropna(subset=["imp_per_capita_usd", "gdp_pc_usd"])
d = d[d.imp_per_capita_usd > 0]
rho, p1 = stats.spearmanr(d.gdp_pc_usd, d.imp_per_capita_usd)
lr = stats.linregress(np.log(d.gdp_pc_usd), np.log(d.imp_per_capita_usd))
fig, ax = plt.subplots(figsize=(7, 5))
ax.scatter(d.gdp_pc_usd, d.imp_per_capita_usd, s=28, color=GREY, alpha=.8)
xs = np.linspace(d.gdp_pc_usd.min(), d.gdp_pc_usd.max(), 100)
ax.plot(xs, np.exp(lr.intercept) * xs ** lr.slope, color=ACC, lw=2)
ax.set_xscale("log"); ax.set_yscale("log")
ax.set_xlabel("GDP per capita, US$ (log)"); ax.set_ylabel("HS 1806 imports per person, US$ (log)")
ax.set_title(f"H1: richer countries import more per person (rho {rho:.2f}, elasticity {lr.slope:.2f})", fontsize=12, loc="left")
for i in ["USA", "DNK", "AUS", "CAN", "DEU", "GBR"]:
    if i in d.index: ax.annotate(i, (d.gdp_pc_usd[i], d.imp_per_capita_usd[i]), fontsize=9, xytext=(3, 3), textcoords="offset points")
fig.tight_layout(); fig.savefig(FIG / "H1_income_vs_percapita.png"); plt.close(fig)
add("H1", "Richer countries import more HS 1806 per person", "Spearman and log-log OLS, imports per capita 2023-25 vs GDP per capita", len(d),
    f"rho={rho:.2f}; elasticity={lr.slope:.2f} (R2 {lr.rvalue**2:.2f})", p1,
    "supported" if p1 < .05 and rho > 0 else "not supported",
    "Income is a strong predictor of demand per person; residuals from this line define headroom (under-penetrated markets).")
FIT = dict(a=lr.intercept, b=lr.slope)

# %% [markdown]
# ### The three headline hypotheses
# Chosen for strategic relevance to "which market should we enter?": H1 demand per person vs income (gives headroom), H2 does past growth persist (tests the growth criterion), H3 do tariffs and logistics hold imports back (entry barriers). Earlier tests are kept below as supporting analyses S1 to S4.

# %%
# H2: growth persistence (growth known at end-2023 vs the growth that followed)
gA = (val[2023] / val[2021]) ** 0.5 - 1
gB = (val[2025] / val[2023]) ** 0.5 - 1
dp = pd.concat([gA, gB], axis=1, keys=["A", "B"]).replace([np.inf, -np.inf], np.nan).dropna()
rho_g, p_g = stats.spearmanr(dp.A, dp.B)
screen = M.index[M.imports_2023_25_usd >= 100e6]          # the money screen (1% share worth >= US$1M)
ds = dp[dp.index.isin(screen)]
rho_s, p_s = stats.spearmanr(ds.A, ds.B)
vA, vB = (vol[2023] / vol[2021]) ** 0.5 - 1, (vol[2025] / vol[2023]) ** 0.5 - 1
dv = pd.concat([vA, vB], axis=1, keys=["A", "B"]).replace([np.inf, -np.inf], np.nan).dropna()
rho_v, p_v = stats.spearmanr(dv.A, dv.B)
top = dp.A.rank(ascending=False) <= 20
hit = int((dp.B.rank(ascending=False)[top.index[top]] <= len(dp) / 2).sum())
fig, ax = plt.subplots(figsize=(7, 5))
ax.scatter(dp.A * 100, dp.B * 100, s=28, color=GREY, alpha=.8)
ax.axhline(0, color=LIGHT, lw=1); ax.axvline(0, color=LIGHT, lw=1)
ax.set_xlabel("Growth 2021 to 2023, % a year"); ax.set_ylabel("Growth 2023 to 2025, % a year")
ax.set_title(f"H2: past growth does not predict later growth (rho {rho_g:.2f}, n={len(dp)})", fontsize=12, loc="left")
for i in ["USA", "DNK", "AUS", "CAN", "GBR"]:
    if i in dp.index: ax.annotate(i, (dp.A[i] * 100, dp.B[i] * 100), fontsize=9, xytext=(3, 3), textcoords="offset points")
fig.tight_layout(); fig.savefig(FIG / "H2_growth_persistence.png"); plt.close(fig)
add("H2", "Markets that grew faster in the past keep growing faster", "Spearman, annual growth 2021-23 vs 2023-25 (value); also the 53 markets passing the money screen, and volume", len(dp),
    f"rho={rho_g:.2f} (all), {rho_s:.2f} (money screen, n={len(ds)}), {rho_v:.2f} (volume, n={len(dv)}); {hit} of the top 20 growers stay in the top half (10 expected by chance)", p_g,
    "supported" if p_g < .05 and rho_g > 0 else "not supported",
    "Past growth is a weak guide to future growth, so growth rank must not drive entry; read the growth criterion cautiously and rely on size, steadiness and headroom, and on the stress test of weights.")

# %%
# H3: tariffs and logistics (entry barriers), controlling for income
tar = fp.groupby("iso3").mean_tariff_pct.mean(); lpm = fp.groupby("iso3").logistics_index.mean()
X3 = M[["gdp_pc_usd", "imp_per_capita_usd"]].join(tar.rename("tariff")).join(lpm.rename("lpi")).dropna()
X3 = X3[X3.imp_per_capita_usd > 0]
y3 = np.log(X3.imp_per_capita_usd)
A3 = np.column_stack([np.ones(len(X3)), np.log(X3.gdp_pc_usd), X3.tariff, X3.lpi])
b3 = np.linalg.lstsq(A3, y3, rcond=None)[0]; e3 = y3 - A3 @ b3
s2 = e3 @ e3 / (len(X3) - 4); se3 = np.sqrt(np.diag(s2 * np.linalg.inv(A3.T @ A3)))
pv3 = 2 * (1 - stats.t.cdf(abs(b3 / se3), len(X3) - 4))
r2_full = 1 - e3 @ e3 / ((y3 - y3.mean()) @ (y3 - y3.mean()))
lr0 = stats.linregress(np.log(X3.gdp_pc_usd), y3); r2_inc = lr0.rvalue ** 2
res0 = y3 - (lr0.intercept + lr0.slope * np.log(X3.gdp_pc_usd))
rho_lpi_inc = stats.spearmanr(X3.lpi, X3.gdp_pc_usd)[0]
fig, axs = plt.subplots(1, 2, figsize=(10, 4.4))
for ax, col, lab in [(axs[0], "tariff", "Mean tariff, % (all goods)"), (axs[1], "lpi", "Logistics index (higher = better)")]:
    ax.scatter(X3[col], res0, s=26, color=GREY, alpha=.8); ax.axhline(0, color=LIGHT, lw=1)
    ln = stats.linregress(X3[col], res0); xs_ = np.linspace(X3[col].min(), X3[col].max(), 50); ax.plot(xs_, ln.intercept + ln.slope * xs_, color=ACC, lw=2)
    ax.set_xlabel(lab); ax.set_ylabel("Imports per person vs income trend (log)")
axs[0].set_title(f"Tariff: {b3[2]:+.2f} per point (p<0.001)", fontsize=11, loc="left")
axs[1].set_title(f"Logistics: {b3[3]:+.2f}, wrong sign, tied to income", fontsize=11, loc="left")
fig.tight_layout(); fig.savefig(FIG / "H3_tariff_logistics.png"); plt.close(fig)
add("H3", "Higher tariffs and weaker logistics hold imports back at the same income", "OLS, log imports per person on log GDP per person, mean tariff and logistics index (World Bank, averaged over the window)", len(X3),
    f"tariff {b3[2]:+.3f} per point (p={pv3[2]:.4f}), i.e. {(np.exp(b3[2]) - 1) * 100:.0f}% imports per person per extra point; logistics {b3[3]:+.2f} (p={pv3[3]:.4f}, wrong sign; rho with income {rho_lpi_inc:.2f}); R2 {r2_inc:.2f} -> {r2_full:.2f}", float(pv3[2]),
    "partly supported: tariffs yes, logistics not",
    "Tariffs are a real entry barrier: at the same income, each extra point of average tariff goes with about a fifth fewer imports per person. Penalise or check high-tariff markets. The logistics index overlaps with income and is not interpreted.")

# %% [markdown]
# ### Supporting analyses (earlier tests, kept as evidence for the score criteria)

# %%
# S1 (supporting analysis; was H2)
d = M.dropna(subset=["value_cagr", "imports_2023_25_usd"])
d2 = M.dropna(subset=["volume_cagr", "imports_2023_25_usd"])
rv, pv = stats.spearmanr(np.log(d.imports_2023_25_usd), d.value_cagr)
rq, pq = stats.spearmanr(np.log(d2.imports_2023_25_usd), d2.volume_cagr)
fig, axs = plt.subplots(1, 2, figsize=(10, 4.6), sharex=True)
for ax, dd, col, r, ttl in [(axs[0], d, "value_cagr", rv, "Value"), (axs[1], d2, "volume_cagr", rq, "Volume (kg)")]:
    ax.scatter(dd.imports_2023_25_usd / 1e6, dd[col] * 100, s=26, color=GREY, alpha=.8)
    ax.axhline(0, color=LIGHT); ax.set_xscale("log")
    ax.set_title(f"{ttl} growth 2021-25 per year, rho {r:.2f}", fontsize=11, loc="left")
    ax.set_xlabel("Market size, US$M (log)"); ax.set_ylabel("% per year")
fig.suptitle("S1: do smaller markets grow faster?", x=0.01, ha="left", fontsize=12)
fig.tight_layout(); fig.savefig(FIG / "S1_size_vs_growth.png"); plt.close(fig)
add("S1", "Smaller markets grow faster (value and volume)", "Spearman, log size vs CAGR 2021-25, value and volume separately",
    f"{len(d)} value / {len(d2)} volume", f"value rho={rv:.2f}; volume rho={rq:.2f}", min(pv, pq),
    f"value p={pv:.3f}, volume p={pq:.3f}: " + ("small markets grow faster" if rv < 0 and pv < .05 else "no evidence small markets grow faster"),
    "Size does not buy slower growth; growth must be scored separately from size. Value and volume can differ because of price inflation.")

# S2 (supporting analysis; was H3)
q = M.dropna(subset=["q4_share"])
w = stats.wilcoxon(q.q4_share - 0.25, alternative="greater")
fig, ax = plt.subplots(figsize=(7, 4.6))
ax.hist(q.q4_share * 100, bins=18, color=GREY)
ax.axvline(25, color=ACC, lw=2); ax.text(25.3, ax.get_ylim()[1] * .9, "25% = flat year", color=ACC)
ax.set_xlabel("Oct-Dec share of annual imports, % (mean 2021-25)"); ax.set_ylabel("Countries")
ax.set_title(f"S2: Q4 carries more than a quarter (median {q.q4_share.median()*100:.1f}%)", fontsize=12, loc="left")
fig.tight_layout(); fig.savefig(FIG / "S2_q4_share.png"); plt.close(fig)
share_above = (q.q4_share > .25).mean()
add("S2", "Q4 (Oct-Dec) carries more than 25% of annual imports", "Wilcoxon signed-rank (one-sided) on per-country Q4 share minus 25%", len(q),
    f"median Q4 share={q.q4_share.median()*100:.1f}%; {share_above*100:.0f}% of countries above 25%", w.pvalue,
    "supported" if w.pvalue < .05 else "not supported",
    "Seasonal peak is the holiday season: stock and launch for Q3, and judge a market on twelve months, never on autumn alone.")

# S3 (supporting analysis; was H4)
v = M.dropna(subset=["volatility", "imports_2023_25_usd"])
rs, ps = stats.spearmanr(np.log(v.imports_2023_25_usd), v.volatility)
u = M.dropna(subset=["value_cagr", "volume_cagr", "unit_value_cagr"])
r_uv, p_uv = stats.spearmanr(u.unit_value_cagr, u.value_cagr)
r_vq, p_vq = stats.spearmanr(u.volume_cagr, u.value_cagr)
wil = stats.wilcoxon(u.unit_value_cagr - u.volume_cagr, alternative="greater")
med_uv, med_vq, med_v = u.unit_value_cagr.median(), u.volume_cagr.median(), u.value_cagr.median()
agg_uv = ((val[2025].sum() / vol[2025].sum()) / (val[2021].sum() / vol[2021].sum())) ** .25 - 1
fig, axs = plt.subplots(1, 2, figsize=(10, 4.6))
axs[0].scatter(v.imports_2023_25_usd / 1e6, v.volatility * 100, s=26, color=GREY, alpha=.8)
axs[0].set_xscale("log"); axs[0].set_xlabel("Market size, US$M (log)"); axs[0].set_ylabel("Volatility, % (resid. st.dev.)")
axs[0].set_title(f"Bigger markets are steadier, rho {rs:.2f}", fontsize=11, loc="left")
axs[1].scatter(u.unit_value_cagr * 100, u.value_cagr * 100, s=26, color=GREY, alpha=.8, label=f"vs unit value, rho {r_uv:.2f}")
axs[1].scatter(u.volume_cagr * 100, u.value_cagr * 100, s=26, color=ACC, alpha=.6, label=f"vs volume, rho {r_vq:.2f}")
axs[1].set_xlabel("Driver growth, % per year"); axs[1].set_ylabel("Value growth, % per year"); axs[1].legend(frameon=False, fontsize=9)
axs[1].set_title("Value growth: price or volume?", fontsize=11, loc="left")
fig.tight_layout(); fig.savefig(FIG / "S3_stability_and_price.png"); plt.close(fig)
add("S3a", "Bigger markets are more stable", "Spearman, log size vs volatility (residual st.dev. of log monthly imports after month effects and trend)", len(v),
    f"rho={rs:.2f}", ps, "supported" if ps < .05 and rs < 0 else "not supported",
    "Large markets give predictable volume, so they are easier to plan and forecast; small ones need wider safety margins.")
add("S3b", "Value growth is price-driven (unit value), not volume-driven", "Paired Wilcoxon (unit-value CAGR > volume CAGR per country) plus Spearman of value CAGR against each driver", len(u),
    f"median value {med_v*100:+.1f}% = unit value {med_uv*100:+.1f}% and volume {med_vq*100:+.1f}% pa; unit value up in {(u.unit_value_cagr>0).mean()*100:.0f}% of countries; pooled unit value {agg_uv*100:+.1f}% pa; across countries value growth tracks volume (rho {r_vq:.2f}) more than price (rho {r_uv:.2f})", wil.pvalue,
    "price-driven on average (typical country); differences between countries come from volume" if wil.pvalue < .05 else "not price-driven",
    "US$ growth of the typical market is mostly price, so it overstates extra boxes sold; but the fast growers are the ones adding real volume, so check volume before sizing capacity.")

# S4 (supporting analysis; was H5; four tests, Holm adjusted)
d = M.dropna(subset=["inflation_mean", "fx_depreciation_pa", "value_cagr", "volatility"])
tests = []
for lab, x, y in [("inflation vs value growth", "inflation_mean", "value_cagr"), ("inflation vs volatility", "inflation_mean", "volatility"),
                  ("FX depreciation vs value growth", "fx_depreciation_pa", "value_cagr"), ("FX depreciation vs volatility", "fx_depreciation_pa", "volatility")]:
    r, p = stats.spearmanr(d[x], d[y]); tests.append((lab, r, p))
order = np.argsort([t[2] for t in tests]); holm = {}
run = 0
for rank, i in enumerate(order):
    run = max(run, min(1, tests[i][2] * (len(tests) - rank))); holm[i] = run
fig, axs = plt.subplots(1, 2, figsize=(10, 4.6))
axs[0].scatter(d.inflation_mean, d.value_cagr * 100, s=26, color=GREY, alpha=.8); axs[0].set_xscale("symlog")
axs[0].set_xlabel("Mean inflation 2022-25, % (lagged)"); axs[0].set_ylabel("Value growth, % pa")
axs[0].set_title(f"Inflation vs growth, rho {tests[0][1]:.2f} (p {tests[0][2]:.3f})", fontsize=11, loc="left")
axs[1].scatter(d.fx_depreciation_pa * 100, d.volatility * 100, s=26, color=GREY, alpha=.8)
axs[1].set_xlabel("Currency depreciation vs USD, % pa"); axs[1].set_ylabel("Volatility, %")
axs[1].set_title(f"Weak currency vs volatility, rho {tests[3][1]:.2f} (p {tests[3][2]:.3f})", fontsize=11, loc="left")
fig.tight_layout(); fig.savefig(FIG / "S4_macro.png"); plt.close(fig)
for i, (lab, r, p) in enumerate(tests):
    add(f"S4{'abcd'[i]}", f"Macro stress: {lab}", "Spearman; Holm correction across the 4 S4 tests", len(d), f"rho={r:.2f}; Holm-adjusted p={holm[i]:.3f}", p,
        ("significant after correction" if holm[i] < .05 else "not significant after correction"),
        "Treat macro variables as risk flags and score inputs, not as growth predictors; do not oversell p values near 0.05.")
HT = pd.DataFrame(H); HT.to_csv(P / "hypothesis_results.csv", index=False)
print(HT[["id", "n", "stat", "p", "result"]].to_string(index=False))

# %% [markdown]
# ## 4. Seasonality and unit-value story (one chart for the deck)

# %%
tot = fp.groupby("period").value_usd.sum().to_frame("v")
panel_core = fp[fp.iso3.isin(M.index)]
cnt = panel_core.groupby("period").value_usd.count()
full = panel_core.groupby("period").filter(lambda g: True)
# index of monthly pooled imports: use countries with complete 2021-2025 data to avoid composition effects
complete = val.dropna().index
pool = fp[fp.iso3.isin(complete) & (fp.year <= 2025)].groupby(["year", "month"]).value_filled.sum().unstack(0)
mi = (pool / pool.mean()).mean(axis=1)
uvp = fp[fp.iso3.isin(complete)].groupby("year").apply(lambda g: g.value_filled.sum() / g.wt_filled.sum(), include_groups=False)
fig, axs = plt.subplots(1, 2, figsize=(10, 4.4))
cols = [ACC if m in (10, 11, 12) else GREY for m in mi.index]
axs[0].bar(mi.index, mi.values, color=cols); axs[0].axhline(1, color=LIGHT)
axs[0].set_xlabel("Month"); axs[0].set_ylabel("Index (annual mean = 1)"); axs[0].set_xticks(range(1, 13))
axs[0].set_title(f"Autumn peak: October index {mi[10]:.2f}", fontsize=11, loc="left")
uvp2 = uvp[uvp.index <= 2025]
axs[1].plot(uvp2.index, uvp2.values, color=ACC, lw=2.5, marker="o")
axs[1].set_ylabel("Unit value, US$/kg"); axs[1].set_xticks(uvp2.index)
axs[1].set_title(f"Price per kg {uvp2.iloc[0]:.2f} to {uvp2.iloc[-1]:.2f} ({(uvp2.iloc[-1]/uvp2.iloc[0]-1)*100:+.0f}%)", fontsize=11, loc="left")
fig.tight_layout(); fig.savefig(FIG / "seasonality_unit_value.png"); plt.close(fig)
season = dict(oct_index=float(mi[10]), peak_month=int(mi.idxmax()), peak_index=float(mi.max()), n_countries=len(complete),
              uv_2021=float(uvp2.iloc[0]), uv_2025=float(uvp2.iloc[-1]))
json.dump(season, open(P / "seasonality_summary.json", "w"), indent=2)
print(season)

# %% [markdown]
# ## 5. Money screen, producer / re-export check
# Attractive = a 1% share of yearly imports is worth at least US$1M, i.e. yearly imports >= US$100M. This is a screen, not a rank.

# %%
exa = ex.pivot_table(index="iso3", columns="year", values="exports_usd")
ys = [2023, 2024, 2025]
imp_mean = val[ys]
common = (exa[ys].notna() & imp_mean.notna())
M["exports_2023_25_usd"] = exa[ys].where(common).mean(axis=1).reindex(M.index)
M["imports_same_years"] = imp_mean.where(common).mean(axis=1).reindex(M.index)
M["exp_imp_ratio"] = M.exports_2023_25_usd / M.imports_same_years
M["one_pct_usd"] = M.imports_2023_25_usd * 0.01
M["passes_money_screen"] = M.one_pct_usd >= 1e6
M["hub_flag"] = M.index.isin(HUBS)
M["producer_flag"] = M.exp_imp_ratio >= 1.0
M["producer_discount"] = (M.exp_imp_ratio.clip(upper=1).fillna(0) * 0.20).where(~M.hub_flag, 0.20)
elig = M[M.passes_money_screen].copy()
print("pass money screen:", len(elig), "of", len(M))
print(elig.sort_values("imports_2023_25_usd", ascending=False)[["country", "imports_2023_25_usd", "exp_imp_ratio", "hub_flag"]].head(15).to_string())

# %% [markdown]
# ## 6. Scoring matrix
# Six criteria, each turned into a 0-100 percentile among the eligible markets:
# size (30), growth (20), headroom (15), predictability (15), purchasing power (10), macro risk (10).
# `Score = sum(w_k * pct_k)`; final score = Score x (1 - producer discount).
# Headroom = fitted imports per person at the country's income (H1 line) divided by actual imports per person.

# %%
W = {"size": .30, "growth": .20, "headroom": .15, "predictability": .15, "purchasing_power": .10, "macro_risk": .10}
fit_log = FIT["a"] + FIT["b"] * np.log(elig.gdp_pc_usd)
elig["headroom_ratio"] = np.exp(fit_log) / elig.imp_per_capita_usd
risk_raw = elig.inflation_mean.rank(pct=True) + elig.fx_depreciation_pa.rank(pct=True)     # higher = riskier
raw = pd.DataFrame({
    "size": elig.imports_2023_25_usd,
    "growth": elig.value_cagr,
    "headroom": elig.headroom_ratio,
    "predictability": -elig.volatility,
    "purchasing_power": elig.gdp_pc_usd,
    "macro_risk": -risk_raw}, index=elig.index)
pct = raw.rank(pct=True) * 100
pct = pct.fillna(50)         # missing indicator gets the median, flagged below
elig["n_filled_median"] = raw.isna().sum(axis=1)
S = pd.DataFrame({k: pct[k] for k in W}); S["score_raw"] = sum(W[k] * pct[k] for k in W)
S["producer_discount"] = elig.producer_discount
S["score"] = S.score_raw * (1 - S.producer_discount)
S["rank"] = S.score.rank(ascending=False, method="min").astype(int)
S["country"] = elig.country
S = S.join(elig[["imports_2023_25_usd", "value_cagr", "volatility", "headroom_ratio", "gdp_pc_usd", "exp_imp_ratio", "hub_flag", "yoy_last6", "n_filled_median"]])
S = S.sort_values("score", ascending=False)
S.to_csv(P / "scores_prelim.csv")
M.to_csv(P / "country_metrics.csv")
print(S[["country", "score_raw", "producer_discount", "score", "rank"]].head(15).round(1).to_string())
top = S.index[0]
print("worked example:", top, {k: round(float(S.loc[top, k]), 1) for k in W}, "->", round(float(S.loc[top, 'score_raw']), 1))

# %% [markdown]
# ## 7. Robustness: alternative weights and 5,000 random weight draws

# %%
alts = {"base": W,
        "equal": {k: 1 / 6 for k in W},
        "size_heavy": dict(zip(W, [.45, .15, .10, .10, .10, .10])),
        "growth_heavy": dict(zip(W, [.20, .35, .15, .10, .10, .10])),
        "risk_averse": dict(zip(W, [.25, .10, .10, .25, .10, .20])),
        "headroom_heavy": dict(zip(W, [.20, .15, .30, .10, .15, .10]))}
pm = S[list(W)].values; disc = (1 - S.producer_discount.values)
alt_rank = {}
for nme, w in alts.items():
    sc = (pm * np.array(list(w.values()))).sum(axis=1) * disc
    alt_rank[nme] = pd.Series(sc, index=S.index).rank(ascending=False, method="min")
AR = pd.DataFrame(alt_rank)
corr = AR.corr(method="spearman")["base"].drop("base")
rng = np.random.default_rng(42)
draws = rng.dirichlet(np.ones(6), size=5000)
sc = (pm @ draws.T) * disc[:, None]
rk = (-sc).argsort(axis=0).argsort(axis=0) + 1
R = pd.DataFrame({"top3_share": (rk <= 3).mean(axis=1), "top5_share": (rk <= 5).mean(axis=1), "median_rank": np.median(rk, axis=1)}, index=S.index)
R["country"] = S.country
R = R.join(AR.add_prefix("rank_"))
R.sort_values("top5_share", ascending=False).to_csv(P / "robustness_prelim.csv")
json.dump({"rank_corr_vs_base": corr.round(3).to_dict(), "n_draws": 5000, "seed": 42, "weights": {k: v for k, v in W.items()}},
          open(P / "robustness_summary.json", "w"), indent=2)
print(corr.round(3).to_dict())
print(R.sort_values("top5_share", ascending=False).head(12).round(3).to_string())
fig, ax = plt.subplots(figsize=(7.5, 5))
t = R.sort_values("top5_share", ascending=True).tail(12)
ax.barh(t.country, t.top5_share * 100, color=[ACC if i < 3 else GREY for i in range(len(t) - 3)][::-1] if False else GREY)
ax.set_xlabel("Share of 5,000 random weightings in the top 5, %")
ax.set_title("Which markets stay on top whatever the weights", fontsize=12, loc="left")
fig.tight_layout(); fig.savefig(FIG / "robustness_prelim.png"); plt.close(fig)

# %% [markdown]
# ## 8. Preliminary shortlist chart

# %%
t = S.head(10).iloc[::-1]
fig, ax = plt.subplots(figsize=(7.5, 5))
ax.barh(t.country, t.score, color=[ACC if i >= len(t) - 3 else GREY for i in range(len(t))])
ax.set_xlabel("Preliminary score (0-100, after producer discount)")
ax.set_title("Preliminary ranking, before any forecast", fontsize=12, loc="left")
fig.tight_layout(); fig.savefig(FIG / "prelim_ranking.png"); plt.close(fig)
