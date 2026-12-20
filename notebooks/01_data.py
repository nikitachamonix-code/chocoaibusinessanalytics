# %% [markdown]
# # 01 Data (Part 1)
# Raw pulls: `pipeline/pull_comtrade.py`, `pull_extras.py`, `pull_exports.py`; panel: `pipeline/build_panel.py`. Full report: `docs/data_quality_report.md`.

# %%
from pathlib import Path
import pandas as pd, json
P = Path("..") / "data" / "processed"
print(pd.read_csv(P / "funnel.csv").to_string(index=False))
panel = pd.read_csv(P / "panel_final.csv")
print(panel.dtypes)
print("rows", len(panel), "countries", panel.iso3.nunique(), "months", panel.period.nunique())

# %%
print(json.dumps(json.load(open(P / "quality_stats.json")), indent=1)[:1500])
print(pd.read_csv(P / "coverage_by_month.csv").tail(10).to_string(index=False))
print(pd.read_csv(P / "exclusions.csv").reason.value_counts())
