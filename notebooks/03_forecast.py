# %% [markdown]
# # 03 Forecast and ML (Part 3)
# Horizon: the 3 months after the forecast origin (Aug 2026): Sep, Oct, Nov 2026, for the 53 markets in the screen.
# Target: log(y[t+h]) - log(y[t+h-12]), i.e. year-on-year change of the target month; forecast = same month last year x exp(prediction).
# Time-aware: tuned on the training window only (targets up to Dec 2024); rolling origins Jan 2025 - May 2026 (17 origins);
# at each origin the model is refit on rows whose target month is already known at that origin (no look-ahead).

# %%
from pathlib import Path
import json, warnings
import numpy as np, pandas as pd
from scipy import stats
from sklearn.linear_model import Ridge
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
warnings.filterwarnings("ignore")

ROOT = Path("..").resolve() if (Path("..") / "data").exists() else Path(".").resolve()
P, FIG = ROOT / "data" / "processed", ROOT / "slides" / "figures"
GREY, ACC, LIGHT = "#6b7280", "#d9480f", "#d1d5db"
plt.rcParams.update({"font.size": 12, "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 130})

ORIGIN, CUTOFF, HMAX = 202608, 202412, 3
fp = pd.read_csv(P / "panel_final.csv")
scr = pd.read_csv(P / "scores_prelim.csv", index_col=0)
SCREEN = list(scr.index)                      # 53 markets that pass the money screen
met = pd.read_csv(P / "country_metrics.csv", index_col=0)

periods = sorted(fp.period.unique())          # 202101 ... 202610
pidx = {p: i for i, p in enumerate(periods)}
ISO = sorted(fp.iso3.unique())
def wide(col):
    return fp.pivot(index="period", columns="iso3", values=col).reindex(index=periods, columns=ISO)
Y = wide("value_usd").values                  # observed values only; interpolated cells are treated as missing here
INFL, GGR, GPC = wide("inflation_pct").values, wide("gdp_growth_pct").values, np.log(wide("gdp_pc_usd").values)
COCOA = fp.groupby("period").cocoa_usd_t.first().reindex(periods).values
N = len(ISO)
T_ORIGIN = pidx[ORIGIN]
print("markets in panel", N, "| months", len(periods), "| origin index", T_ORIGIN, "| screen", len(SCREEN))

# %% [markdown]
# ## Features and baselines (everything at origin t uses data up to t only)

# %%
def ssum(a, lo, hi):
    """sum of a[lo:hi+1] per column, NaN if any month missing or out of range"""
    if lo < 0:
        return np.full(a.shape[1], np.nan)
    w = a[lo:hi + 1]
    return np.where(np.isnan(w).any(axis=0), np.nan, w.sum(axis=0))
def lg(x):
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.log(np.where(x > 0, x, np.nan))
def lag_yoy(t, k):
    return lg(Y[t - k]) - lg(Y[t - k - 12]) if t - k - 12 >= 0 else np.full(N, np.nan)

FEATS = (["yoy0", "yoy1", "yoy2", "yoy3m", "yoy12m", "logsize", "seas", "h", "cocoa", "cocoa_chg6", "infl", "gdp_g", "gdp_pc"]
         + [f"m{m}" for m in range(2, 13)])

def rows_at(t, h, with_target=True):
    """one row per market for origin t (index), horizon h"""
    tt = t + h
    base = Y[tt - 12] if tt - 12 >= 0 else np.full(N, np.nan)
    s3, s3p, s12, s12p = ssum(Y, t - 2, t), ssum(Y, t - 14, t - 12), ssum(Y, t - 11, t), ssum(Y, t - 23, t - 12)
    win = Y[max(t - 11, 0): t + 1]
    mean12 = np.where((~np.isnan(win)).sum(axis=0) >= 10, np.nanmean(win, axis=0), np.nan) if t >= 11 else np.full(N, np.nan)
    sw = Y[max(tt - 23, 0): tt - 11] if tt - 23 >= 0 else None
    seasmean = (np.where((~np.isnan(sw)).sum(axis=0) >= 10, np.nanmean(sw, axis=0), np.nan) if sw is not None else np.full(N, np.nan))
    d = pd.DataFrame({
        "iso3": ISO, "origin_idx": t, "h": h, "target_idx": tt,
        "yoy0": lag_yoy(t, 0), "yoy1": lag_yoy(t, 1), "yoy2": lag_yoy(t, 2),
        "yoy3m": lg(s3) - lg(s3p), "yoy12m": lg(s12) - lg(s12p), "logsize": lg(mean12), "seas": lg(base) - lg(seasmean),
        "cocoa": np.log(COCOA[t]), "cocoa_chg6": np.log(COCOA[t]) - np.log(COCOA[t - 6]) if t >= 6 else np.nan,
        "infl": INFL[t], "gdp_g": GGR[t], "gdp_pc": GPC[t]})
    mo = int(str(periods[tt])[4:]) if tt < len(periods) else (int(str(periods[-1])[4:]) + (tt - len(periods) + 1) - 1) % 12 + 1
    for m in range(2, 13):
        d[f"m{m}"] = float(mo == m)
    d["base"] = base
    d["actual"] = Y[tt] if tt < len(periods) else np.nan
    # baselines
    last = np.full(N, np.nan)
    for k in range(0, 3):                                   # last observed value within 3 months
        last = np.where(np.isnan(last), Y[t - k] if t - k >= 0 else np.nan, last)
    d["b_last"] = last
    d["b_sn"] = base
    with np.errstate(divide="ignore", invalid="ignore"):
        d["b_sn_drift12"] = np.where(np.isnan(s12 / s12p), base, base * s12 / s12p)
        d["b_sn_drift3"] = np.where(np.isnan(s3 / s3p), base, base * s3 / s3p)
    d["y_target"] = lg(d.actual.values) - lg(base) if with_target else np.nan
    return d

def build(t_lo, t_hi):
    return pd.concat([rows_at(t, h) for t in range(t_lo, t_hi + 1) for h in range(1, HMAX + 1) if t + h < len(periods)], ignore_index=True)

ALL = build(12, len(periods) - 2)            # origins from Jan 2022
ALL["target_period"] = [periods[i] for i in ALL.target_idx]
ALL["origin_period"] = [periods[i] for i in ALL.origin_idx]
obs = ALL.base.notna() & ALL.y_target.notna() & np.isfinite(ALL.y_target) & ALL.actual.notna()
ALL["usable_eval"] = obs                                   # scored if actual and last-year base both observed (no trimming)
ALL["usable"] = obs & (ALL.y_target.abs() < 3)             # TRAINING rows only: drop absurd ratios (>20x year on year)
print("rows", len(ALL), "| scoreable", int(obs.sum()), "| usable for training", int(ALL.usable.sum()))

# %% [markdown]
# ## Tuning on the training window only (targets up to Dec 2024; validate on 2024 targets, fit on targets up to Dec 2023)

# %%
def wape(a, f):
    return np.abs(a - f).sum() / np.abs(a).sum()
def make_model(kind, **kw):
    if kind == "ridge":
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=kw["alpha"]))
    return HistGradientBoostingRegressor(max_depth=kw["max_depth"], learning_rate=kw["lr"], max_iter=kw["iters"],
                                         min_samples_leaf=60, l2_regularization=1.0, random_state=0)
def fit_pred(kind, kw, tr, te):
    m = make_model(kind, **kw).fit(tr[FEATS], tr.y_target)
    return m.predict(te[FEATS])

tr_in = ALL[ALL.usable & (ALL.target_period <= 202312)]
va = ALL[ALL.usable_eval & ALL.iso3.isin(SCREEN) & ALL.target_period.between(202401, CUTOFF) & (ALL.origin_period >= 202301)]
grid = {"ridge": [dict(alpha=a) for a in (0.1, 1, 10, 100, 1000, 3000, 10000, 30000)],
        "hgb": [dict(max_depth=d, lr=l, iters=i) for d in (2, 3) for l in (0.05, 0.1) for i in (100, 200)]}
tuned, valres = {}, []
for kind, cands in grid.items():
    best = None
    for kw in cands:
        f = va.base * np.exp(fit_pred(kind, kw, tr_in, va))
        w = wape(va.actual, f)
        valres.append(dict(model=kind, params=json.dumps(kw), val_wape=w))
        if best is None or w < best[0]:
            best = (w, kw)
    tuned[kind] = best
sn_val = wape(va.actual, va.base)
print({k: (round(v[0], 4), v[1]) for k, v in tuned.items()}, "| seasonal naive on the same validation rows:", round(sn_val, 4))
pd.DataFrame(valres).to_csv(P / "tuning_validation.csv", index=False)
PRIMARY = min(tuned, key=lambda k: tuned[k][0])     # primary ML model chosen on VALIDATION, not on the test window
print("primary ML model (chosen on validation):", PRIMARY)

# %% [markdown]
# ## Rolling-origin backtest: origins Jan 2025 - May 2026 (17), models refit at every origin

# %%
test_origins = [i for i, p in enumerate(periods) if 202501 <= p <= 202605]
preds = []
for t in test_origins:
    tr = ALL[ALL.usable & (ALL.target_idx <= t)]               # only rows whose target is known at origin t
    te = ALL[(ALL.origin_idx == t) & ALL.iso3.isin(SCREEN) & ALL.usable_eval].copy()
    for kind in ("ridge", "hgb"):
        te[f"f_{kind}"] = te.base * np.exp(fit_pred(kind, tuned[kind][1], tr, te))
    preds.append(te)
BT = pd.concat(preds, ignore_index=True)
BT["f_ens"] = (BT.f_ridge + BT.f_hgb) / 2
BT["year"] = BT.target_period // 100
print("test origins:", len(test_origins), "| backtest rows:", len(BT), "| markets:", BT.iso3.nunique())

MODELS = {"Last value": "b_last", "Seasonal naive": "b_sn", "Seasonal naive x drift (12m)": "b_sn_drift12",
          "Seasonal naive x drift (3m)": "b_sn_drift3", "Ridge": "f_ridge", "Gradient boosting": "f_hgb", "Ridge + GB average": "f_ens"}
def metrics(d, col):
    dd = d[d[col].notna()]
    e = dd[col] - dd.actual
    return dict(wape=np.abs(e).sum() / dd.actual.sum(), bias=e.sum() / dd.actual.sum(), mae_usd=np.abs(e).mean(), n=len(dd))
rows = []
for name, col in MODELS.items():
    for lab, sub in (("all", BT), ("2025 targets", BT[BT.year == 2025]), ("2026 targets", BT[BT.year == 2026])):
        rows.append(dict(model=name, period=lab, **metrics(sub, col)))
MT = pd.DataFrame(rows)
MT.to_csv(P / "backtest_metrics.csv", index=False)
print(MT.pivot(index="model", columns="period", values="wape").round(4).loc[list(MODELS)].to_string())

base_names = ["Last value", "Seasonal naive", "Seasonal naive x drift (12m)", "Seasonal naive x drift (3m)"]
allw = MT[MT.period == "all"].set_index("model").wape
BEST_BASE = allw[base_names].idxmin()
PRIM_NAME = {"ridge": "Ridge", "hgb": "Gradient boosting"}[PRIMARY]
print("best baseline (on the test window, i.e. the toughest comparison):", BEST_BASE, round(allw[BEST_BASE], 4))
gain = {lab: 1 - MT[(MT.period == lab) & (MT.model == PRIM_NAME)].wape.item() / MT[(MT.period == lab) & (MT.model == BEST_BASE)].wape.item()
        for lab in ("all", "2025 targets", "2026 targets")}
print("gain of", PRIM_NAME, "vs best baseline:", {k: f"{v*100:.1f}%" for k, v in gain.items()})
yr_best, yr_gain = {}, {}
for lab in ("2025 targets", "2026 targets"):
    sub = MT[(MT.period == lab) & MT.model.isin(base_names)]
    yr_best[lab] = sub.loc[sub.wape.idxmin(), "model"]
    yr_gain[lab] = 1 - MT[(MT.period == lab) & (MT.model == PRIM_NAME)].wape.item() / sub.wape.min()
print("best baseline within each year:", yr_best, "| gain vs that:", {k: f"{v*100:.1f}%" for k, v in yr_gain.items()})

# %% [markdown]
# ## Error analysis

# %%
PCOL = MODELS[PRIM_NAME]; BCOL = MODELS[BEST_BASE]
def per_market(col):
    g = BT.groupby("iso3")
    return g.apply(lambda d: pd.Series({"wape": np.abs(d[col] - d.actual).sum() / d.actual.sum(), "bias": (d[col] - d.actual).sum() / d.actual.sum(), "n": len(d)}), include_groups=False)
PM = per_market(PCOL).add_prefix("model_").join(per_market(BCOL).add_prefix("base_"))
PM["country"] = scr.country
PM["size_usd"] = met.imports_2023_25_usd
PM["volatility"] = met.volatility
PM = PM[PM.model_n >= 15]
PM.to_csv(P / "market_errors.csv")
best5, worst5 = PM.nsmallest(5, "model_wape"), PM.nlargest(5, "model_wape")
print("best 5:", [(i, round(r.model_wape, 3)) for i, r in best5.iterrows()])
print("worst 5:", [(i, round(r.model_wape, 3)) for i, r in worst5.iterrows()])
wil = stats.wilcoxon(PM.model_wape, PM.base_wape, alternative="less")
wins = int((PM.model_wape < PM.base_wape).sum())
B26 = BT[BT.year == 2026]
g26 = B26.groupby("iso3").apply(lambda d: pd.Series({"m": np.abs(d[PCOL] - d.actual).sum() / d.actual.sum(), "b": np.abs(d[BCOL] - d.actual).sum() / d.actual.sum(), "sn": np.abs(d.b_sn - d.actual).sum() / d.actual.sum(), "n": len(d)}), include_groups=False)
g26 = g26[g26.n >= 8]
wil26 = stats.wilcoxon(g26.m, g26.sn, alternative="less"); wins26 = int((g26.m < g26.sn).sum())
print(f"2026 targets: model beats seasonal naive in {wins26} of {len(g26)} markets, Wilcoxon one-sided p={wil26.pvalue:.3f}")
print(f"model beats best baseline in {wins} of {len(PM)} markets; Wilcoxon one-sided p={wil.pvalue:.4f}")

BT["size_grp"] = BT.iso3.map(pd.qcut(met.loc[SCREEN, "imports_2023_25_usd"], 3, labels=["small", "medium", "large"]))
BT["vol_grp"] = BT.iso3.map(pd.qcut(met.loc[SCREEN, "volatility"], 3, labels=["stable", "medium", "volatile"]))
def grp_table(by):
    out = []
    for k, d in BT.groupby(by):
        m, b = metrics(d, PCOL), metrics(d, BCOL)
        out.append({by: k, "model_wape": m["wape"], "best_base_wape": b["wape"], "model_bias": m["bias"], "n": m["n"]})
    return pd.DataFrame(out)
ERR = {"size": grp_table("size_grp"), "volatility": grp_table("vol_grp"), "horizon": grp_table("h")}
for k, v in ERR.items():
    print(k); print(v.round(4).to_string(index=False))
    v.to_csv(P / f"errors_by_{k}.csv", index=False)

# bias correction using only past errors (rows whose target month is already known at each origin)
BT = BT.sort_values(["origin_idx", "h"]).reset_index(drop=True)
corr = []
for (t, h), d in BT.groupby(["origin_idx", "h"]):
    past = BT[(BT.h == h) & (BT.target_idx <= t)]
    f = past[PCOL].sum()
    corr.append(((d.index), past.actual.sum() / f if len(past) >= 150 else np.nan))
BT["factor"] = np.nan
for idx, fct in corr:
    BT.loc[idx, "factor"] = fct
ok = BT.factor.notna()
BT["f_corr"] = BT[PCOL] * BT.factor
w_raw, w_cor = wape(BT[ok].actual, BT[ok][PCOL]), wape(BT[ok].actual, BT[ok].f_corr)
b_raw, b_cor = (BT[ok][PCOL] - BT[ok].actual).sum() / BT[ok].actual.sum(), (BT[ok].f_corr - BT[ok].actual).sum() / BT[ok].actual.sum()
print(f"bias correction (past-only), {ok.sum()} rows: WAPE {w_raw:.4f} -> {w_cor:.4f}; bias {b_raw*100:+.1f}% -> {b_cor*100:+.1f}%")
# variant 2: trailing 6-month bias (rows whose target month is within the last 6 months known at the origin, all horizons pooled)
f6 = {}
for t in sorted(BT.origin_idx.unique()):
    past = BT[(BT.target_idx <= t) & (BT.target_idx > t - 6)]
    f6[t] = past.actual.sum() / past[PCOL].sum() if len(past) >= 150 else np.nan
BT["factor6"] = BT.origin_idx.map(f6)
ok6 = BT.factor6.notna()
BT["f_corr6"] = BT[PCOL] * BT.factor6
w6_raw, w6_cor = wape(BT[ok6].actual, BT[ok6][PCOL]), wape(BT[ok6].actual, BT[ok6].f_corr6)
b6_raw, b6_cor = (BT[ok6][PCOL] - BT[ok6].actual).sum() / BT[ok6].actual.sum(), (BT[ok6].f_corr6 - BT[ok6].actual).sum() / BT[ok6].actual.sum()
print(f"trailing-6m bias correction (past-only), {ok6.sum()} rows: WAPE {w6_raw:.4f} -> {w6_cor:.4f}; bias {b6_raw*100:+.1f}% -> {b6_cor*100:+.1f}%")
by_year_corr = {int(y): dict(raw=float(wape(d.actual, d[PCOL])), corrected=float(wape(d.actual, d.f_corr6))) for y, d in BT[ok6].groupby("year")}
print("by target year:", by_year_corr)
USE_CORR = bool(w6_cor < w6_raw)
print("bias correction used for the published forecast:", USE_CORR)
BT.to_csv(P / "backtest_predictions.csv", index=False)

# Wilcoxon + effect of pooled vs size groups is in the tables above
sig = dict(wins=wins, n_markets=len(PM), wilcoxon_p=float(wil.pvalue), best_baseline=BEST_BASE, primary=PRIM_NAME,
           wins_2026_vs_sn=wins26, n_2026=len(g26), wilcoxon_2026_p=float(wil26.pvalue), best_baseline_by_year=yr_best, gain_by_year_vs_year_best=yr_gain, use_correction=USE_CORR, trailing6=dict(wape_raw=float(w6_raw), wape_corrected=float(w6_cor), bias_raw=float(b6_raw), bias_corrected=float(b6_cor), n=int(ok6.sum()), by_year=by_year_corr), expanding_corr=dict(wape_raw=float(w_raw), wape_corrected=float(w_cor)),
           all_wape={m: float(allw[m]) for m in MODELS}, gain_all=gain["all"], gain_2025=gain["2025 targets"], gain_2026=gain["2026 targets"],
           bias_raw=float(b_raw), bias_corrected=float(b_cor), wape_raw_corr_window=float(w_raw), wape_corrected=float(w_cor),
           best5=list(best5.index), worst5=list(worst5.index), n_origins=len(test_origins), n_rows=len(BT))
json.dump(sig, open(P / "backtest_summary.json", "w"), indent=2)

# charts
fig, ax = plt.subplots(figsize=(8.5, 4.8))
order = [m for m in MODELS]
x = np.arange(len(order)); wd = 0.38
for j, (lab, col) in enumerate((("2025 targets", GREY), ("2026 targets", ACC))):
    vals = [MT[(MT.model == m) & (MT.period == lab)].wape.item() * 100 for m in order]
    ax.bar(x + (j - .5) * wd, vals, wd, color=col, label=lab)
ax.set_xticks(x); ax.set_xticklabels([o.replace(" x ", "\nx ").replace("Seasonal naive", "Seas.\nnaive").replace("Gradient boosting", "Gradient\nboosting") for o in order], fontsize=8)
ax.set_ylabel("WAPE, % (lower is better)"); ax.legend(frameon=False)
ax.set_title("Backtest WAPE by model and test year", fontsize=12, loc="left")
fig.tight_layout(); fig.savefig(FIG / "backtest_wape.png"); plt.close(fig)
t = pd.concat([best5, worst5]).sort_values("model_wape")
fig, ax = plt.subplots(figsize=(7.5, 4.6))
ax.barh(t.country, t.model_wape * 100, color=[GREY] * 5 + [ACC] * 5)
ax.set_xlabel("WAPE, %"); ax.set_title("Five best and five worst markets", fontsize=12, loc="left")
fig.tight_layout(); fig.savefig(FIG / "best_worst_markets.png"); plt.close(fig)

# %% [markdown]
# ## Forecast Sep-Nov 2026 at origin Aug 2026

# %%
t0 = T_ORIGIN
tr = ALL[ALL.usable & (ALL.target_idx <= t0)]
FC = []
for h in range(1, HMAX + 1):
    d = rows_at(t0, h, with_target=False)
    d = d[d.iso3.isin(SCREEN)].copy()
    for kind in ("ridge", "hgb"):
        d[f"f_{kind}"] = d.base * np.exp(fit_pred(kind, tuned[kind][1], tr, d))
    d["target_period"] = periods[t0] + 0
    FC.append(d)
FC = pd.concat(FC, ignore_index=True)
tp = {1: 202609, 2: 202610, 3: 202611}
FC["target_period"] = FC.h.map(tp)
FC["f_point_raw"] = FC[PCOL]
last_obs = {i: max([periods[k] for k in range(t0 + 1) if not np.isnan(Y[k, ISO.index(i)])] or [0]) for i in SCREEN}
FC["last_reported"] = FC.iso3.map(last_obs)
FC["stale"] = FC.last_reported < periods[t0 - 2]
FC.loc[FC.stale | FC.base.isna(), "f_point_raw"] = np.nan
# correction factor per horizon from ALL back-test rows
past6 = BT[(BT.target_idx <= t0) & (BT.target_idx > t0 - 6)]
FAC6 = past6.actual.sum() / past6[PCOL].sum()          # trailing 6 target months (Mar-Aug 2026), all horizons
fac = {h: FAC6 for h in range(1, HMAX + 1)}              # corrected factor, always computed
print(f"trailing-6m factor at the origin: {FAC6:.3f} (the model has been over-forecasting by {(1/FAC6-1)*100:.1f}%)")
FC["factor"] = FC.h.map(fac)
FC["f_adjusted"] = FC.f_point_raw * FC.factor
FC["f_point"] = FC.f_adjusted if USE_CORR else FC.f_point_raw
# p10-p90 from back-test log errors, per horizon x volatility group
BT["lr"] = np.log(BT.actual / (BT.f_corr6 if USE_CORR else BT[PCOL]))
q = BT[ok6 if USE_CORR else BT.index == BT.index].groupby(["h", "vol_grp"]).lr.quantile([.1, .9]).unstack()
vg = pd.qcut(met.loc[SCREEN, "volatility"], 3, labels=["stable", "medium", "volatile"])
FC["vol_grp"] = FC.iso3.map(vg)
FC["p10"] = [fv * np.exp(q.loc[(h, g), 0.1]) if fv == fv else np.nan for fv, h, g in zip(FC.f_point, FC.h, FC.vol_grp)]
FC["p90"] = [fv * np.exp(q.loc[(h, g), 0.9]) if fv == fv else np.nan for fv, h, g in zip(FC.f_point, FC.h, FC.vol_grp)]
FC["actual_so_far"] = [Y[pidx[p], ISO.index(i)] if p in pidx else np.nan for i, p in zip(FC.iso3, FC.target_period)]
out = FC[["iso3", "h", "target_period", "base", "b_sn", "b_sn_drift12", "f_ridge", "f_hgb", "f_point_raw", "factor", "f_adjusted", "f_point", "p10", "p90", "last_reported", "stale", "actual_so_far", "vol_grp"]].rename(columns={"base": "same_month_last_year"})
out["country"] = out.iso3.map(scr.country)
out.to_csv(P / "forecast_table.csv", index=False)
agg = out.groupby("iso3").agg(f_adj_sum=("f_adjusted", lambda s: s.sum(min_count=3)), f_raw_sum=("f_point_raw", lambda s: s.sum(min_count=3)), f_sum=("f_point", lambda s: s.sum(min_count=3)), base_sum=("same_month_last_year", lambda s: s.sum(min_count=3)),
                              p10=("p10", lambda s: s.sum(min_count=3)), p90=("p90", lambda s: s.sum(min_count=3)), stale=("stale", "first"), last_reported=("last_reported", "first"))
agg["fcst_growth"] = agg.f_sum / agg.base_sum - 1
agg["fcst_growth_raw"] = agg.f_raw_sum / agg.base_sum - 1
agg["fcst_growth_adj"] = agg.f_adj_sum / agg.base_sum - 1
agg["country"] = scr.country
agg.to_csv(P / "forecast_growth.csv")
print("stale markets (no forecast):", list(agg[agg.stale].index))
print(agg.sort_values("f_sum", ascending=False).head(12)[["country", "f_sum", "base_sum", "fcst_growth"]].round(3).to_string())
print("correction factors:", {h: round(v, 3) for h, v in fac.items()})

# live check: forecasts for Sep and Oct 2026 vs the actuals that arrived after the origin (partial months)
live = out[out.actual_so_far.notna() & out.f_point.notna()]
liv = {}
for h, d in live.groupby("h"):
    e = d.f_point - d.actual_so_far
    liv[int(h)] = dict(n=len(d), wape=float(np.abs(e).sum() / d.actual_so_far.sum()), bias=float(e.sum() / d.actual_so_far.sum()),
                       sn_wape=float(np.abs(d.same_month_last_year - d.actual_so_far).sum() / d.actual_so_far.sum()))
print("live check:", liv)
json.dump(dict(live=liv, factors={int(k): float(v) for k, v in fac.items()}), open(P / "forecast_live_check.json", "w"), indent=2)

sel = agg[~agg.stale].join(scr[["rank"]]).sort_values("rank").head(10).iloc[::-1]
fig, ax = plt.subplots(figsize=(7.5, 4.8))
ax.barh(sel.country, sel.fcst_growth * 100, color=GREY)
ax.errorbar(sel.fcst_growth * 100, range(len(sel)), xerr=[(sel.fcst_growth - (sel.p10 / sel.base_sum - 1)) * 100, ((sel.p90 / sel.base_sum - 1) - sel.fcst_growth) * 100], fmt="none", ecolor=ACC, capsize=3)
ax.axvline(0, color=LIGHT); ax.set_xlabel("Forecast Sep-Nov 2026 vs Sep-Nov 2025, % (bar: point, whisker: p10-p90)")
ax.set_title("Forecast growth, top 10 preliminary markets", fontsize=12, loc="left")
fig.tight_layout(); fig.savefig(FIG / "forecast_growth.png"); plt.close(fig)
