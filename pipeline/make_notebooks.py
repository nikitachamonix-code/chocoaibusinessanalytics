"""Turn notebooks/02_eda.py (cells split by '# %%') into executed notebooks; write a short 01_data notebook."""
import re
from pathlib import Path
import nbformat as nbf
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parent.parent
NB = ROOT / "notebooks"

def build(src, out):
    text = (NB / src).read_text()
    nb = nbf.v4.new_notebook()
    for chunk in re.split(r"^# %%\s*", text, flags=re.M):
        if not chunk.strip():
            continue
        if chunk.startswith("[markdown]"):
            md = "\n".join(l[2:] if l.startswith("# ") else l.lstrip("#") for l in chunk.split("\n")[1:])
            nb.cells.append(nbf.v4.new_markdown_cell(md.strip()))
        else:
            nb.cells.append(nbf.v4.new_code_cell(chunk.strip()))
    NotebookClient(nb, timeout=600, kernel_name="python3", resources={"metadata": {"path": str(NB)}}).execute()
    nbf.write(nb, NB / out)
    print("wrote", out, len(nb.cells), "cells")

data_cells = '''# %% [markdown]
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
'''
(NB / "01_data.py").write_text(data_cells)
build("01_data.py", "01_data.ipynb")
build("02_eda.py", "02_eda.ipynb")
build("03_forecast.py", "03_forecast.ipynb")
build("04_decision.py", "04_decision.ipynb")
