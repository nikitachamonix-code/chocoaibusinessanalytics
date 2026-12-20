"""Build the country x month panel from raw files. Missing months stay NaN and are flagged, never zero.
Outputs in data/processed/. Run from repo root: python pipeline/build_panel.py
"""
import json, glob
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW, PROC = ROOT / "data" / "raw", ROOT / "data" / "processed"
PROC.mkdir(parents=True, exist_ok=True)

START, END = 202101, 202611
COV_THRESHOLD = 0.80          # keep reporters present in >= 80% of settled months
SETTLED_END = 202606          # months up to here are treated as settled for the coverage test (>= 4 months old)
MAX_GAP = 2                   # interpolate interior gaps of <= 2 months only
LAG_MAX = 3                   # World Bank lag 1..3 years

# ---------- 1. load raw monthly ----------
rows, pulled = [], {}
for f in sorted(glob.glob(str(RAW / "comtrade" / "*.json"))):
    d = json.load(open(f))
    pulled[Path(f).stem] = d.get("_pulled_at")
    rows += d["data"]
raw = pd.DataFrame(rows)
raw["period"] = raw["period"].astype(int)
raw = raw.rename(columns={"reporterISO": "iso3", "reporterDesc": "country", "primaryValue": "value_usd", "netWgt": "netwgt_kg"})
raw = raw[["iso3", "country", "period", "value_usd", "netwgt_kg", "qty", "qtyUnitAbbr", "isReported", "isAggregate"]]
n_zero_wt = int((raw.netwgt_kg <= 0).sum())
raw.loc[raw.netwgt_kg <= 0, "netwgt_kg"] = np.nan   # a reported weight of 0 kg with a positive value is missing, not zero
names = raw.drop_duplicates("iso3").set_index("iso3")["country"]

months = pd.period_range("2021-01", "2026-11", freq="M")
period_int = [int(str(m).replace("-", "")) for m in months]
reporters = sorted(raw.iso3.unique())
grid = pd.MultiIndex.from_product([reporters, period_int], names=["iso3", "period"]).to_frame(index=False)
panel = grid.merge(raw[["iso3", "period", "value_usd", "netwgt_kg"]], how="left", on=["iso3", "period"])
panel["reported"] = panel.value_usd.notna()
panel["country"] = panel.iso3.map(names)
panel["date"] = pd.to_datetime(panel.period.astype(str), format="%Y%m")

# ---------- 2. completeness ----------
settled = panel[panel.period <= SETTLED_END]
cov = settled.groupby("iso3").reported.mean().rename("coverage_settled")
n_months = settled.groupby("iso3").reported.sum().rename("months_reported_settled")
first_last = panel[panel.reported].groupby("iso3").period.agg(first_period="min", last_period="max")
cov_country = pd.concat([cov, n_months, first_last], axis=1)
cov_country["country"] = names
cov_country.to_csv(PROC / "coverage_by_country.csv")

by_month = panel.groupby("period").reported.sum().rename("n_reporters").to_frame()
core = cov[cov >= COV_THRESHOLD].index
by_month["n_core_reported"] = panel[panel.iso3.isin(core)].groupby("period").reported.sum()
by_month["share_of_core"] = (by_month.n_core_reported / len(core)).round(3)
by_month.to_csv(PROC / "coverage_by_month.csv")

# forecast origin = last month at which >= ORIGIN_SHARE of the core markets have reported ("most markets")
ORIGIN_SHARE = 2 / 3
ok = by_month[by_month.share_of_core >= ORIGIN_SHARE]
origin = int(ok.index.max())
last_data = int(by_month[by_month.n_reporters > 0].index.max())
origin_table = pd.DataFrame({f"share>={t:.0%}": [int(by_month[by_month.share_of_core >= t].index.max())]
                             for t in (0.5, 0.6, 2 / 3, 0.7, 0.75, 0.8, 0.9)})
origin_table.to_csv(PROC / "origin_options.csv", index=False)

# ---------- 3. extras: World Bank (lagged), cocoa ----------
wb = pd.read_csv(RAW / "extras" / "worldbank_annual.csv")
wb_cols = [c for c in wb.columns if c not in ("iso3", "year")]
wb_idx = wb.set_index(["iso3", "year"])
def wb_lagged(iso, year, col):
    for lag in range(1, LAG_MAX + 1):
        v = wb_idx[col].get((iso, year - lag), np.nan)
        if pd.notna(v):
            return v
    return np.nan
panel["year"] = panel.date.dt.year
cache = {}
for col in wb_cols:
    cache[col] = {(i, y): wb_lagged(i, y, col) for i in reporters for y in panel.year.unique()}
    panel[col] = [cache[col][(i, y)] for i, y in zip(panel.iso3, panel.year)]
cocoa = pd.read_csv(RAW / "extras" / "fred_PCOCOUSDM.csv")
cocoa.columns = ["date", "cocoa_usd_t"]
cocoa["date"] = pd.to_datetime(cocoa["date"])
cocoa["cocoa_usd_t"] = pd.to_numeric(cocoa["cocoa_usd_t"], errors="coerce")
panel = panel.merge(cocoa, on="date", how="left")

# ---------- 4. exclusions funnel ----------
excl = []
all_rep = set(reporters)
low_cov = set(cov[cov < COV_THRESHOLD].index)
for iso in sorted(low_cov):
    excl.append((iso, names[iso], "coverage < 80% of settled months",
                 f"{int(n_months[iso])} of {int(settled[settled.iso3 == iso].shape[0])} months"))
passed = all_rep - low_cov
no_macro = {i for i in passed if wb.loc[wb.iso3 == i, ["gdp_pc_usd", "population"]].dropna().empty}
for iso in sorted(no_macro):
    excl.append((iso, names[iso], "no World Bank GDP per capita / population", ""))
passed2 = passed - no_macro
annual = panel[panel.year.isin([2023, 2024, 2025])].groupby(["iso3", "year"]).value_usd.sum(min_count=12).groupby("iso3").mean()
tiny = {i for i in passed2 if not (annual.get(i, 0) >= 5e6)}
for iso in sorted(tiny):
    excl.append((iso, names[iso], "mean annual imports 2023-25 below US$5M (noise floor)", f"{annual.get(iso, np.nan):,.0f}"))
final = sorted(passed2 - tiny)
funnel = pd.DataFrame([
    ("All reporters with any HS 1806 import data", len(all_rep)),
    ("Reporting in >= 80% of settled months (Jan 2021 - Jun 2026)", len(passed)),
    ("... with World Bank GDP per capita and population", len(passed2)),
    ("... with mean annual imports >= US$5M (2023-25)", len(final)),
], columns=["step", "n_countries"])
funnel.to_csv(PROC / "funnel.csv", index=False)
pd.DataFrame(excl, columns=["iso3", "country", "reason", "detail"]).to_csv(PROC / "exclusions.csv", index=False)

# ---------- 5. final panel with gap handling and flags ----------
fp = panel[panel.iso3.isin(final) & (panel.period <= last_data)].sort_values(["iso3", "period"]).copy()
fp["post_origin"] = fp.period > origin
fp["value_filled"] = fp.value_usd
fp["interpolated"] = False
for iso, g in fp.groupby("iso3"):
    s = g.value_usd.copy()
    isna = s.isna().values
    # identify interior NaN runs
    first, last = s.first_valid_index(), s.last_valid_index()
    idx = list(g.index)
    i = 0
    while i < len(idx):
        if isna[i] and idx[i] > first and idx[i] < last:
            j = i
            while j < len(idx) and isna[j]:
                j += 1
            if j - i <= MAX_GAP:
                interp = s.interpolate(limit_area="inside").iloc[i:j]
                fp.loc[idx[i:j], "value_filled"] = interp.values
                fp.loc[idx[i:j], "interpolated"] = True
            i = j
        else:
            i += 1
fp["missing_flag"] = fp.value_filled.isna()
last_rep = fp[fp.value_usd.notna()].groupby("iso3").period.max()
fp["trailing_gap"] = fp.missing_flag & (fp.period > fp.iso3.map(last_rep))
fp["unit_value_usd_per_kg"] = fp.value_usd / fp.netwgt_kg
# outlier flag: |log value - rolling 13m median| > 4 * MAD-scale, per country
def flag_out(g):
    x = np.log(g.value_usd.where(g.value_usd > 0))
    med = x.rolling(13, center=True, min_periods=6).median()
    resid = x - med
    mad = resid.abs().median()
    return (resid.abs() > 4 * 1.4826 * mad) if mad and mad > 0 else pd.Series(False, index=g.index)
fp["outlier_flag"] = fp.groupby("iso3", group_keys=False).apply(flag_out).fillna(False)
fp.to_csv(PROC / "panel_final.csv", index=False)
panel.to_csv(PROC / "panel_all_reporters.csv", index=False)

# ---------- 6. exports (producer check) ----------
ex = []
for f in sorted(glob.glob(str(RAW / "comtrade_exports" / "*.json"))):
    ex += json.load(open(f))["data"]
ex = pd.DataFrame(ex)[["reporterISO", "period", "primaryValue", "netWgt"]].rename(
    columns={"reporterISO": "iso3", "period": "year", "primaryValue": "exports_usd", "netWgt": "exports_kg"})
ex.to_csv(PROC / "exports_annual.csv", index=False)

# ---------- 7. quality stats for report ----------
stats = dict(
    n_reporters=len(all_rep), n_core=len(core), n_final=len(final), origin=origin,
    last_months=by_month.tail(5).reset_index().to_dict("records"),
    last_data=last_data,
    cells_to_origin=int((~fp.post_origin).sum()), missing_raw=int(fp[~fp.post_origin].value_usd.isna().sum()),
    interpolated=int(fp[~fp.post_origin].interpolated.sum()), still_missing=int(fp[~fp.post_origin].missing_flag.sum()),
    trailing_gap_cells=int(fp[~fp.post_origin].trailing_gap.sum()),
    outliers=int(fp[~fp.post_origin].outlier_flag.sum()), pull_min=min(pulled.values()), pull_max=max(pulled.values()),
    zero_values=int((fp.value_usd == 0).sum()), zero_weight_set_missing=n_zero_wt, value_without_weight=int((fp.value_usd.notna() & fp.netwgt_kg.isna()).sum()),
)
json.dump(stats, open(PROC / "quality_stats.json", "w"), indent=2, default=str)
print(json.dumps(stats, indent=2, default=str))
print(funnel.to_string(index=False))
