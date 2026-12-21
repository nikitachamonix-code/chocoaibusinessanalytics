# Where should a chocolate maker enter next? HS 1806 market entry

HSE University · Business Analytics & AI · final project, 2026–27

**Authors:** Nikita Rawlins, Muhammad Luthfi Agam, Eva Barthule, Julien Pierre Charles Comte, Joldasbaeva Shakhnozabonu Kurbanbaevna

**Answer.** Wave 1: the USA (anchor), the UK and Canada (scale), Denmark and Australia (pilot). Wave 2: Italy, Germany, Switzerland. Built from UN Comtrade monthly imports of chocolate and cocoa preparations (HS 1806), 2021 to 2026.

## Start here

**Live dashboard (no install, click and look): https://nikitachamonix-code.github.io/chocoaibusinessanalytics/**  ·  **Live animated deck: https://nikitachamonix-code.github.io/chocoaibusinessanalytics/slides/HS1806_Market_Entry_Final.html**

### Try it yourself, three ways (no experience needed)

1. **Just look (10 seconds).** Click the live dashboard link above. Nothing to install.
2. **Run it on your computer (about 2 minutes).**
   1. On this page click the green **Code** button, then **Download ZIP**, and unzip it.
   2. Open a terminal *in that folder*. Mac: open the Terminal app, type `cd ` (with a space), drag the unzipped folder into the Terminal window and press Enter. Windows: open the folder in File Explorer, click the address bar, type `cmd` and press Enter.
   3. Type `python3 demo.py` and press Enter (Windows: `py demo.py`). It needs Python 3.10 or newer (python.org). It sets itself up, runs the pipeline on the saved data with no keys, and opens the dashboard in your browser (about 30 seconds the first time).
3. **No Python? Still no problem.** In the unzipped folder, double-click `pipeline/runs/202612/dashboard.html`. It is the saved real run (with AI-written text) and opens in any browser.

| I want to… | Open |
|---|---|
| See the presentation | [`slides/HS1806_Market_Entry_Final.pdf`](slides/HS1806_Market_Entry_Final.pdf), or the animated [`.html`](slides/HS1806_Market_Entry_Final.html) in a browser (press `N` for speaker notes) |
| Read the analysis, part by part | [`docs/`](docs/): `data_quality_report.md` (Part 1), `part2_summary.md`, `part3_summary.md`, `part4_summary.md` |
| Check where any number comes from | [`docs/number_sources.md`](docs/number_sources.md) |
| **See the pipeline working (interactive dashboard)** | Run `python3 demo.py` (Windows: `py demo.py`, or double-click `demo.command` / `demo.bat`): about 30 seconds, no account or key, opens the dashboard in your browser. Or just open [`pipeline/runs/202612/dashboard.html`](pipeline/runs/202612/dashboard.html) after downloading the repo (the saved real run with AI-written text): `python3 demo.py --real` |
| See the calculations | [`notebooks/`](notebooks/): `01_data` to `04_decision` (already executed, readable on GitHub) |
| Run the AI pipeline | [Run it](#run-the-pipeline) below |

## The four parts at a glance

| Part | What we did | Headline result | Details |
|---|---|---|---|
| 1 Data | Monthly HS 1806 imports (UN Comtrade) plus World Bank indicators and the cocoa price | 81 markets × 68 months, 2.5% of cells missing | `docs/data_quality_report.md`, `notebooks/01_data` |
| 2 Analysis | Three hypotheses (income, growth persistence, tariffs), a money screen, a six-criterion score, 5,000 random weightings | 53 markets pass; the USA is in the top 5 in 100% of weightings | `docs/part2_summary.md`, `notebooks/02_eda` |
| 3 Forecast | One pooled model, 17 rolling test origins, fed into the decision score | Beats the best baseline in 2025 (+17.8%), not in 2026 (−15.4%) | `docs/part3_summary.md`, `notebooks/03_forecast`, `04_decision` |
| 4 Pipeline | Monthly monitor: fresh data, alert rules, an LLM brief checked against the numbers | 6 alerts in the real run; US$0.025 a run (about US$0.37 with the news scan) | `docs/part4_summary.md`, `pipeline/` |

## Run the pipeline

Needs Python 3.10 or newer.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

**Offline demo, one command:** `python3 demo.py` creates the environment, runs the pipeline on the saved data with template text (no keys, no LLM) and opens the dashboard. The same thing by hand, once the environment above is installed:

```bash
.venv/bin/python pipeline/run_pipeline.py --no-llm --no-refresh --run-month demo
```

It writes `pipeline/runs/demo/` with `dashboard.html` (interactive: click a market, hover the chart, filter the alerts), `report.html`, `report.md`, `alerts.csv`, `facts.json` and `run_log.json`. For comparison, `pipeline/runs/202612/` is the real run with live data and real LLM calls (tokens and cost are in its `run_log.json`).

**Full run.** Live Comtrade refresh plus real LLM calls:

1. A free Comtrade key from https://comtradeplus.un.org, saved as `COMTRADE_API_KEY=...` in the environment or in `~/.config/hs1806/.env`.
2. The Claude Code CLI installed and logged in (set `CLAUDE_BIN` to its path if `claude` is not on your PATH).

```bash
.venv/bin/python pipeline/run_pipeline.py --manual     # the monthly monitor
.venv/bin/python pipeline/run_news.py                  # optional: country-risk and tariff news scan
.venv/bin/python pipeline/test_rules.py                # 21 tests of the alert rules and guards
```

Alert thresholds, models and the shortlist rule are in `pipeline/config.json`. Scheduling: the monthly trigger is a macOS LaunchAgent (`pipeline/install_launchd.sh`), **not switched on**; plain cron cannot read the CLI login, which we tested.

## Folder map

```
README.md            you are here
requirements.txt     Python packages
slides/              the presentation (PDF and animated HTML) and the chart images
docs/                written results for each part, data quality report, number sources
notebooks/           01 to 04, executed notebooks (.ipynb) and the .py scripts they come from
pipeline/            the monitor (run_pipeline.py), data pulls, builders; see pipeline/README.md
  runs/202612/       the real sample run: report, alerts, facts, raw model responses, tokens and cost
data/raw/            untouched API pulls; data/processed/ the tables behind every number; see data/README.md
```

Left out on purpose: API keys, the Python environment, and build and debugging leftovers.
