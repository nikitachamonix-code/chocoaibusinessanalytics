# %% [markdown]
# # 04 Decision: the forecast enters the score (Part 3 integration)
# Preliminary score (Part 2, six criteria) -> final score (eight criteria, two of them from the forecast) -> "without forecast" score.
# New criteria: **forecast growth** (Sep-Nov 2026 forecast vs Sep-Nov 2025 actual) and **forecast reliability** (back-test WAPE of the market).
# A market with no current forecast (stale reporter) gets percentile 0 on both forecast criteria: if we cannot see it now, we cannot monitor it.

# %%
from pathlib import Path
import json
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path("..").resolve() if (Path("..") / "data").exists() else Path(".").resolve()
P, FIG = ROOT / "data" / "processed", ROOT / "slides" / "figures"
GREY, ACC, LIGHT = "#6b7280", "#d9480f", "#d1d5db"
plt.rcParams.update({"font.size": 12, "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 130})
S = pd.read_csv(P / "scores_prelim.csv", index_col=0)
G = pd.read_csv(P / "forecast_growth.csv", index_col=0)
E = pd.read_csv(P / "market_errors.csv", index_col=0)

# %%
# Like-for-like integration: each Part-2 concept keeps its weight. Only growth (20) and predictability (15) depend on how imports move over time,
# so only those two are split 50/50 between past data and forecast data: growth = 10 historical + 10 forecast; predictability = 7.5 volatility + 7.5 forecast reliability.
# Size, headroom, purchasing power and macro risk are not affected by a 3-month forecast and keep their Part-2 weights (30, 15, 10, 10).
W_PRELIM = {"size": .30, "growth": .20, "headroom": .15, "predictability": .15, "purchasing_power": .10, "macro_risk": .10}
W_FINAL = {"size": .30, "growth": .10, "forecast_growth": .10, "headroom": .15, "predictability": .075,
           "forecast_reliability": .075, "purchasing_power": .10, "macro_risk": .10}
assert abs(sum(W_FINAL.values()) - 1) < 1e-9
D = S[["country", "size", "growth", "headroom", "predictability", "purchasing_power", "macro_risk", "producer_discount", "score", "rank", "hub_flag", "exp_imp_ratio"]].copy()
D = D.rename(columns={"score": "prelim_score", "rank": "prelim_rank"})
D["fcst_growth"] = G.fcst_growth
D["stale"] = G.stale.fillna(True)
D["model_wape"] = E.model_wape.reindex(D.index)
fg = D.fcst_growth.where(~D.stale)
rel = (-D.model_wape).where(~D.stale)
D["forecast_growth"] = fg.rank(pct=True) * 100
D["forecast_reliability"] = rel.rank(pct=True) * 100
D.loc[D.stale, ["forecast_growth", "forecast_reliability"]] = 0.0           # no current forecast -> lowest
D["forecast_reliability"] = D.forecast_reliability.fillna(50.0)              # not stale but too few back-test points -> median
D["forecast_growth"] = D.forecast_growth.fillna(50.0)
crit = list(W_FINAL)
D["final_raw"] = sum(W_FINAL[k] * D[k] for k in crit)
D["final_score"] = D.final_raw * (1 - D.producer_discount)
base_w = W_PRELIM                                 # "without forecast" = the Part-2 weights on the same markets (equals the preliminary score)
D["nofc_score"] = sum(base_w[k] * D[k] for k in base_w) * (1 - D.producer_discount)
assert (D.nofc_score - D.prelim_score).abs().max() < 1e-9
D["final_rank"] = D.final_score.rank(ascending=False, method="min").astype(int)
D["nofc_rank"] = D.nofc_score.rank(ascending=False, method="min").astype(int)
D["rank_change_vs_prelim"] = D.prelim_rank - D.final_rank
D["rank_change_vs_nofc"] = D.nofc_rank - D.final_rank
D = D.sort_values("final_score", ascending=False)
D.to_csv(P / "decision_before_after.csv")
print(D[["country", "prelim_rank", "nofc_rank", "final_rank", "fcst_growth", "model_wape", "stale", "final_score"]].head(15).round(3).to_string())

# %% [markdown]
# ## Robustness of the final ranking

# %%
pm = D[crit].values; disc = (1 - D.producer_discount.values)
rng = np.random.default_rng(42)
draws = rng.dirichlet(np.ones(len(crit)), size=5000)
sc = (pm @ draws.T) * disc[:, None]
rk = (-sc).argsort(axis=0).argsort(axis=0) + 1
R = pd.DataFrame({"country": D.country, "top3_share": (rk <= 3).mean(axis=1), "top5_share": (rk <= 5).mean(axis=1), "median_rank": np.median(rk, axis=1),
                  "final_rank": D.final_rank}, index=D.index)
alts = {"base": W_FINAL,
        "equal": {k: 1 / 8 for k in crit},
        "size_heavy": dict(zip(crit, [.40, .08, .10, .10, .05, .10, .07, .10])),
        "forecast_heavy": dict(zip(crit, [.15, .05, .30, .08, .05, .22, .05, .10])),
        "risk_averse": dict(zip(crit, [.20, .05, .10, .08, .12, .20, .05, .20])),
        "no_forecast": {k: (0 if k.startswith("forecast") else base_w[k]) for k in crit}}
AR = pd.DataFrame({n: pd.Series((pm * np.array(list(w.values()))).sum(axis=1) * disc, index=D.index).rank(ascending=False, method="min") for n, w in alts.items()})
corr = AR.corr(method="spearman")["base"].drop("base").round(3).to_dict()
R = R.join(AR.add_prefix("rank_"))
R.sort_values("top5_share", ascending=False).to_csv(P / "robustness_final.csv")
print(corr)
print(R.sort_values("top5_share", ascending=False).head(10).round(3)[["country", "top3_share", "top5_share", "median_rank", "final_rank"]].to_string())

# wave plan (rule): Wave 1 = in the top 5 in >= 50% of random weightings AND a current forecast; Wave 2 = final top 8 or top-5 share >= 20% (current forecast);
# Hold = everything else, and any market without a current forecast.
def wave(i):
    r = R.loc[i]
    if D.loc[i, "stale"]:
        return "Hold (no current data)"
    if r.top5_share >= 0.5:
        return "Wave 1"
    if D.loc[i, "final_rank"] <= 8 or r.top5_share >= 0.2:
        return "Wave 2"
    return "Hold"
D["wave"] = [wave(i) for i in D.index]
D.to_csv(P / "decision_before_after.csv")
print(D[D.wave != "Hold"][["country", "final_rank", "wave"]].to_string())
json.dump(dict(weights=W_FINAL, rank_corr_vs_base=corr, n_draws=5000, seed=42, base_weights_nofc=base_w), open(P / "decision_summary.json", "w"), indent=2)

# %%
t = D.head(10).iloc[::-1]
fig, ax = plt.subplots(figsize=(8, 5))
y = np.arange(len(t))
ax.barh(y + .2, t.prelim_rank, .4, color=LIGHT, edgecolor=GREY, label="Preliminary rank (Part 2)")
ax.barh(y - .2, t.final_rank, .4, color=[ACC if r <= 3 else GREY for r in t.final_rank], label="Final rank (with forecast)")
ax.set_yticks(y); ax.set_yticklabels(t.country); ax.invert_xaxis() if False else None
ax.set_xlabel("Rank (1 = best; shorter bar = better)"); ax.legend(frameon=False, fontsize=9, loc="upper right", bbox_to_anchor=(1.0, 0.92))
ax.set_title("Before and after the forecast", fontsize=12, loc="left")
fig.tight_layout(); fig.savefig(FIG / "before_after_rank.png"); plt.close(fig)
t = R.sort_values("top5_share").tail(10)
fig, ax = plt.subplots(figsize=(7.5, 4.8))
ax.barh(t.country, t.top5_share * 100, color=[ACC if v >= .5 else GREY for v in t.top5_share])
ax.set_xlabel("Share of 5,000 random weightings in the top 5, %"); ax.set_title("Final ranking: stability under random weights", fontsize=12, loc="left")
fig.tight_layout(); fig.savefig(FIG / "robustness_final.png"); plt.close(fig)
