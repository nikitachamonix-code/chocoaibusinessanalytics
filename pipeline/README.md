# pipeline/

**To see it working, run `python3 demo.py` from the repository root** (one command, about 30 seconds, no keys; it opens the dashboard). The pipeline itself is `run_pipeline.py` (see the front-page README). The rest are either its helpers or the scripts that built the data and the written results.

| File | What it does |
|---|---|
| `run_pipeline.py` | The monthly monitor: trigger, data refresh, processing and alert rules, LLM brief, number guard, report |
| `make_dashboard.py` | Builds the interactive `dashboard.html` of a run (called automatically at the end of each run; or `python pipeline/make_dashboard.py pipeline/runs/202612`) |
| `config.json` | Alert thresholds, model names, shortlist rule, list prices used for the cost figures |
| `run_news.py` | Optional second LLM task: country-risk and tariff news, with a check that every source was really retrieved |
| `test_rules.py` | 21 tests of the six alert rules and both guards, on synthetic data |
| `run_monthly.sh`, `install_launchd.sh` | Monthly scheduling on macOS (not switched on) |
| `runs/` | Outputs. `202612/` is the real sample run; `cost_log.csv` has every LLM call's tokens and cost |

## Rebuilding the data and results (Parts 1 to 3)

Only needed to reproduce everything from scratch. Needs `COMTRADE_API_KEY`; run from the repository root, in this order:

| Step | Script | Produces |
|---|---|---|
| 1 | `pull_comtrade.py`, `pull_extras.py`, `pull_exports.py` (run the last one from inside `pipeline/`) | `data/raw/` |
| 2 | `build_panel.py` | `data/processed/panel_final.csv`, funnel, exclusions |
| 3 | `make_quality_report.py` | `docs/data_quality_report.md` |
| 4 | `notebooks/02_eda.py`, `03_forecast.py`, `04_decision.py` (run from inside `notebooks/`) | scores, forecast, decision tables and charts |
| 5 | `make_part2_summary.py`, `make_part3_summary.py`, `make_part4_summary.py` | `docs/part*_summary.md` |
| 6 | `make_notebooks.py` | executed `notebooks/*.ipynb` (needs `nbformat`, `nbclient`, `ipykernel`) |
