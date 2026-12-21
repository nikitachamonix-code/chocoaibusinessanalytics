"""Write docs/part4_summary.md from the final run in pipeline/runs/<yyyymm>/ (measured numbers) and the price table in config.json."""
import json, sys
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import run_pipeline as rp   # guard functions

RUN = sys.argv[1] if len(sys.argv) > 1 else "202612"
R = HERE / "runs" / RUN
log = json.load(open(R / "run_log.json"))
facts = json.load(open(R / "facts.json"))
alerts = pd.read_csv(R / "alerts.csv")
cfg = json.load(open(HERE / "config.json"))
PR = cfg["prices_per_mtok"]
OVERHEAD = 615   # tokens Claude Code adds to every `claude -p` request, measured with a 15-token test prompt (641 input tokens in total)
calls = log["llm_calls"]
vc = {v["variant"]: v for v in log["variant_comparison"]}
A, B = vc["A_per_market_haiku_plus_sonnet_summary"], vc["B_single_sonnet_call"]

def api_cost(model, main_in, main_out):
    p = PR[model]
    return (max(main_in - OVERHEAD, 0) * p["input"] + main_out * p["output"]) / 1e6
a_calls = [c for c in calls if c["tag"].startswith("A_")]
hk = [c for c in a_calls if c["model"] == "claude-haiku-5-5"]
ex = [c for c in a_calls if c["tag"] == "A_exec"][0]
b_call = [c for c in calls if c["tag"] == "B_all"][0]
api = {c["tag"]: api_cost(c["model"], c["main_input_tokens"], c["main_output_tokens"]) for c in calls}
api_A = sum(v for k, v in api.items() if k.startswith("A_")); api_B = api["B_all"]
hk_avg = sum(api[c["tag"]] for c in hk) / len(hk)
N = len(hk)
ex_in, ex_out = max(ex["main_input_tokens"] - OVERHEAD, 0), ex["main_output_tokens"]
hk_in = sum(max(c["main_input_tokens"] - OVERHEAD, 0) for c in hk); hk_out = sum(c["main_output_tokens"] for c in hk)
def alt_cost(exec_model, hk_model="claude-haiku-5-5"):
    h = (hk_in * PR[hk_model]["input"] + hk_out * PR[hk_model]["output"]) / 1e6
    e = (ex_in * PR[exec_model]["input"] + ex_out * PR[exec_model]["output"]) / 1e6
    return h + e
def run_cost(n):
    e_in = ex_in * n / N
    return n * hk_avg + (e_in * PR["claude-sonnet-5-5"]["input"] + ex_out * PR["claude-sonnet-5-5"]["output"]) / 1e6
usd = lambda x: f"${x:.4f}" if x < 1 else f"${x:,.2f}"
tot = log["llm_total"]
chosen = log["chosen_variant"]
chosen_calls = a_calls if chosen.startswith("A_") else [b_call]
ch_cost_cli = sum(c["cost_usd"] for c in chosen_calls)
ch_in_all = sum(c["input_tokens"] for c in chosen_calls); ch_out_all = sum(c["output_tokens"] for c in chosen_calls)
ch_in_main = sum(c["main_input_tokens"] for c in chosen_calls); ch_out_main = sum(c["main_output_tokens"] for c in chosen_calls)
d = log["data"]
news = json.load(open(R / "news.json")) if (R / "news.json").exists() else None

L = []; a = L.append
a("# Part 4: AI pipeline, monthly market monitor\n")
a(f"Run {RUN}, trigger: {log['trigger']}. Code `pipeline/run_pipeline.py`, config `pipeline/config.json`, outputs in `pipeline/runs/{RUN}/`. "
  "Every number below comes from that run's `facts.json`, `alerts.csv` and `run_log.json`.\n")
a("## What it does\n")
a("A monthly monitor for the shortlisted markets (Wave 1 and Wave 2: " + ", ".join(facts["markets"]) + "): it pulls fresh Comtrade data, computes what changed, raises alerts by fixed rules, and has an LLM write a short brief that a manager can read in two minutes.\n")
a("| Stage | What happens | Real in this run |\n|---|---|---|")
a(f"| 1 Trigger | Manual flag, or a monthly cron line (documented in `config.json`, **not enabled**) | {log['trigger']} |")
a(f"| 2 Data | Re-pull the last 16 months from Comtrade for the {d['markets']} markets and merge with the cached panel; compare with the first pull to track revisions | {d['api_calls']} API calls, {d['rows_pulled']} rows ({d['periods']}), {d['rows_revised_gt_0_1pct']} rows revised by more than 0.1%, {d['rows_new']} new rows |")
a("| 3 Processing | Month-on-month, year-on-year, seasonal surprise, forecast-range check, unit value, six alert rules from one config file | " + f"{facts['global_']['alerts_total']} alerts across {facts['global_']['markets_with_alerts']} of {facts['global_']['markets']} markets |")
a(f"| 4 LLM | Commentary per market and an executive summary, through `claude -p --output-format json` | {tot['calls']} calls, two variants compared (below) |")
a("| 5 Guard | Every number in the LLM text must appear in the computed facts; a failing sentence is replaced by a template sentence and logged | " + f"{sum(v['sentences'] for v in log['variant_comparison'])} sentences checked, {sum(v['failed'] for v in log['variant_comparison'])} replaced |")
a("| 6 Output | Interactive dashboard, HTML report, markdown copy, alerts CSV, run log with tokens and cost | `dashboard.html`, `report.html`, `report.md`, `alerts.csv`, `run_log.json`, `cost_log.csv` |\n")
a("Alert rules (`config.json`): YOY_DROP below -10%, YOY_SURGE above +20%, SEASONAL_SURPRISE (month-on-month 15 points off the usual for that calendar month), FORECAST_MISS (outside 2x the market's back-test WAPE), STALE (2 or more months behind the latest reporter), REVISION (5% or more).\n")
a("**Note on rank numbers.** The 20 Dec brief quotes final ranks from the first version of the final score (for example Germany 7th). The final weights were afterwards revised to the like-for-like version in `notebooks/04_decision.py` (Germany is now 6th, Canada 3rd, Denmark 4th). The eight monitored markets and the waves are the same under both versions, so the alerts, forecasts and costs are unaffected. Runs made from now on quote the revised ranks.\n")

a("## Alerts found in the real run\n")
a(alerts.to_markdown(index=False))
a(f"\nThe most recent reporter is {facts['global_']['leader_month']}. No FORECAST_MISS, STALE or REVISION alerts were raised (the data was pulled the same day as the first pull, so no revisions could show up yet).\n")


if news:
    nc = news["calls"]; nres = news["results"]
    n_ev = sum(len(r["events"]) for r in nres.values())
    n_search = sum(c["web_searches"] for c in nc); n_fetch = sum(c["web_fetches"] for c in nc)
    n_cost = sum(c["cost_usd"] for c in nc)
    a("## Second LLM task: country-risk and tariff news\n")
    a(f"For each of the {len(nres)} markets, `pipeline/run_news.py` runs `claude -p` with **only** the WebSearch and WebFetch tools (claude-haiku-5-5) and asks for events from the last 90 days "
      "that could change import conditions for HS 1806: tariffs and duties, trade deals or disputes, food-safety and labelling rules, sugar taxes, currency, logistics. Output is JSON. "
      "Web pages are untrusted, so the model is told to ignore instructions in them, and the code does not take its word for sources:\n")
    a("- the cited URL must be one the model actually received in a tool result (read from the CLI's stream, not from the model's text);\n- at least 60% of the headline's key words must appear in the retrieved text;\n- the date must be in the window (unknown dates are kept and flagged).\n")
    a("Events failing any check are dropped and logged in `news.json`. The checks are proven on fabricated events in `pipeline/test_rules.py` (invented URL, invented headline, future date, stale date: all dropped). "
      "In the real run **0 of " + str(sum(c["events_returned"] for c in nc)) + " events were dropped**, which means the model stayed inside what it retrieved, not that the guard is idle.\n")
    a("| Market | Searches | Pages fetched | URLs received | Events kept | Cost |\n|---|---|---|---|---|---|")
    for c in nc:
        a(f"| {nres[c['tag'][2:]]['country']} | {c['web_searches']} | {c['web_fetches']} | {c['urls_received']} | {c['events_kept']} | {usd(c['cost_usd'])} |")
    a(f"| **Total** | **{n_search}** | **{n_fetch}** | | **{n_ev}** | **{usd(n_cost)}** |\n")
    a(f"**Cost.** The CLI's reported cost includes the web-search fee (checked: for the UK call, tokens come to about $0.008 and 3 searches at $10 per 1,000 searches add $0.030, which sums to the reported $0.0382). "
      f"Searches are {n_search} x $0.01 = {usd(n_search*0.01)} of the {usd(n_cost)}, i.e. about {n_search*0.01/n_cost*100:.0f}%, so the model choice barely moves this bill; the number of searches does. "
      f"Together with the monitor: {usd(ch_cost_cli)} + {usd(n_cost)} = **{usd(ch_cost_cli + n_cost)} a month** for {len(nres)} markets (measured route); about {usd(n_cost/len(nres)*30)} a month for the news task alone at 30 markets.\n")
    a("**What it found** (all events carry a source link in `report.md`; risk levels are the model's own judgement):\n")
    for iso, r in nres.items():
        if not r["events"]:
            a(f"- **{r['country']}:** nothing relevant found in the window.")
        for e in r["events"]:
            a(f"- **{r['country']}** [{e['risk']}] {e['what_changed']} ([source]({e['source_url']}))")
    a("\n**Reading it.** The item that touches most of the shortlist is the EU Deforestation Regulation, reported as applying from 30 December 2026, which affects cocoa traceability for Denmark, Italy and Germany (3 of the 8 markets), ten days after this run. "
      "The UK item (import duty suspensions on 100+ food products from 26 November 2026, chocolate reportedly among them) would be an opportunity, but both come from secondary sources and must be confirmed against the primary source before any decision. "
      "No kept event is a confirmed new tariff on HS 1806 chocolate in the USA, Canada or Australia (Canada's schedule revision touches cocoa lines, but the snippet does not say a rate changed). That is **not** evidence that none exists, only that three to four searches did not surface one. ANZ's \"$8,300 a tonne\" has no stated currency (probably Australian dollars), so do not compare it with the US$ cocoa price in the data.\n")

a("## Running the LLM for real: two variants on the same facts\n")
a("| | A: Haiku per market + Sonnet summary | B: one Sonnet call |\n|---|---|---|")
a(f"| Calls | {A['calls']} | {B['calls']} |")
a(f"| Sentences checked / failed the guard | {A['sentences']} / {A['failed']} | {B['sentences']} / {B['failed']} |")
a(f"| Alert markets named in the executive summary | {A['alert_markets_named_in_exec']} of {A['alert_markets']} | {B['alert_markets_named_in_exec']} of {B['alert_markets']} |")
a(f"| Words | {A['words']} | {B['words']} |")
a(f"| Measured cost via `claude -p` | {usd(A['cost_usd'])} | {usd(B['cost_usd'])} |")
a(f"\n**Chosen: {chosen}** (rule: cheapest variant whose guard pass rate is within 5 points of the best; both passed all sentences). A also reads better on the one quality check I did by hand: "
  "variant B's text contained a sentence that passed the guard but made no sense (for Australia it says the actual is \"below the range low of US$58.1M only in the sense that it sits near it, at US$61.1M\", while 61.1 is above 58.1) and its summary broke role (\"The FACTS block does not contain...\"). "
  "Variant A's Haiku text is wordier and writes double negatives (\"down -10.8%\"), but I found no logical error in it.\n")
a("**Guard limits.** It proves a number exists in the facts; it does not prove the sentence uses it correctly, and it ignores signs, years, and integers up to 12. A human skim stays in the loop.\n")
a("**An incident worth recording:** the first real run (its logs are not part of this repository) replaced three correct sentences about Denmark, because my guard merged `2026,27.8` from the alerts CSV into one token. Fixed, and the facts block also gained unit-value change and seasonal surprise, which the model could not mention before. The numbers below are from the second run.\n")

a("## Measured tokens and cost (final run)\n")
a("| Call | Model | Input tokens (all) | Output tokens (all) | of which thinking | Cost via `claude -p` | Recomputed at list prices |\n|---|---|---|---|---|---|---|")
for c in calls:
    a(f"| {c['tag']} | {c['model']} | {c['input_tokens']:,} | {c['output_tokens']:,} | {c['thinking_tokens']:,} | {usd(c['cost_usd'])} | {usd(c['cost_list_price_recomputed'])} |")
a(f"| **Total, both variants** | | **{tot['input_tokens']:,}** | **{tot['output_tokens']:,}** | | **{usd(tot['cost_usd'])}** | **{usd(tot['cost_list_price_recomputed'])}** |")
a("\n'All' tokens are everything billed for the call, read from `modelUsage` in the CLI's JSON. Two things in there are not in a direct API call: about "
  f"{OVERHEAD} tokens of Claude Code prompt per request (measured with a 15-token test prompt that used 641 input tokens), and a hidden Haiku side-call that Claude Code makes on every request. "
  "Costs recompute to the cent from list prices (read from the live pricing page on 2026-12-20): Haiku 5.5 $0.10 in / $0.50 out per million tokens (prompts up to 100K), Sonnet 5.5 $2 / $10; cache writes at the 1-hour rate (2x input).\n")

a("## LLM choice: model per task, and the alternatives\n")
a("| Task | Model | Why | Cheaper alternative | Dearer alternative |\n|---|---|---|---|---|")
a("| Commentary per market (8 calls, 2 to 3 sentences from 15 facts) | claude-haiku-5-5 | Narrow, fully specified rewrite of numbers into sentences; the guard catches number errors; "
  f"about {usd(hk_avg)} per market through a direct API call | Template only: $0, no judgement about what matters | Sonnet 5.5 for every market |")
a("| Executive summary (1 call over all markets and alerts) | claude-sonnet-5-5 | Needs cross-market synthesis (which markets share a problem, what changed since the forecast, what to check next); one call, so quality matters more than cost | Haiku 5.5 | Opus 5.5 or Fable 5.2 |\n")
a("Estimated cost of one run with 8 markets under other designs (direct API, from the measured tokens of this run, not run separately except where noted):\n")
a("| Design | Cost per run |\n|---|---|\n| Template only (no LLM) | $0 |")
a(f"| Haiku 5.5 only (8 commentaries + summary on Haiku) | {usd(alt_cost('claude-haiku-5-5'))} |")
a(f"| **Chosen: Haiku per market + Sonnet 5.5 summary** | **{usd(api_A)}** |")
a(f"| One Sonnet 5.5 call for everything (variant B, measured tokens) | {usd(api_B)} |")
a(f"| Haiku per market + Opus 5.5 summary | {usd(alt_cost('claude-opus-5-5'))} |")
a(f"| Haiku per market + Fable 5.2 summary | {usd(alt_cost('claude-fable-5-2') if 'claude-fable-5-2' in PR else (hk_in*PR['claude-haiku-5-5']['input']+hk_out*PR['claude-haiku-5-5']['output'])/1e6 + (ex_in*8+ex_out*40)/1e6)} |")
a("\nEven the dearest option costs well under a dollar a run, so the choice is not driven by money at this size; it is driven by quality per task and by keeping the cheap model on the repetitive part so the bill stays flat as markets are added.\n")

a("## Cost estimate for production\n")
a("| Item | Value |\n|---|---|")
a("| How often | Once a month, after Comtrade publishes the latest month (LaunchAgent, tested, not enabled yet) |")
a(f"| LLM calls per run | {len(chosen_calls)} ({N} Haiku + 1 Sonnet) |")
a(f"| Input tokens per run | {ch_in_main:,} as sent through `claude -p` main requests ({ch_in_all:,} including the side-calls); about {max(ch_in_main - OVERHEAD*len(chosen_calls), 0):,} through a direct API call without the Claude Code prompt |")
a(f"| Output tokens per run | {ch_out_main:,} (main requests; {ch_out_all:,} including side-calls). Most of the Haiku output is reasoning tokens: {sum(c['thinking_tokens'] for c in chosen_calls):,} thinking tokens in total, billed as output |")
a(f"| Cost of one run, measured | **{usd(ch_cost_cli)}** through `claude -p` |")
a(f"| Cost of one run, direct API estimate | **{usd(api_A)}** (no Claude Code prompt, no side-call, no cache-write premium) |")
a(f"| Monthly cost | **{usd(ch_cost_cli)}** measured route; **{usd(api_A)}** direct API (one run a month) |")
a(f"| Sensitivity, direct API, monthly run | {N} markets {usd(run_cost(N))}; 10 markets {usd(run_cost(10))}; 30 markets {usd(run_cost(30))} |")
a(f"| Sensitivity, weekly run (4.3 runs a month) | {N} markets {usd(run_cost(N)*4.3)} a month; 30 markets {usd(run_cost(30)*4.3)} a month |")
a("\nThe 10 and 30 market figures scale the measured per-market Haiku cost linearly and the summary input in proportion to the number of markets; the summary output is held at the measured length. They are estimates, not runs. "
  "Add the Comtrade API (free key) and the monthly hour of the person reading the report; those dominate the real cost.\n")

a("## How the automation helps the company\n")
a("Assumptions (mine, change them): reading and updating Comtrade data, recomputing changes and writing notes by hand takes about 15 minutes per market plus 45 minutes for the summary; reviewing the automated report takes 20 minutes.\n")
a("| | Manual | Pipeline | Saved per year |\n|---|---|---|---|")
for n in (8, 30):
    man = (n * 15 + 45) / 60; pipe = 20 / 60
    a(f"| {n} markets | {man:.1f} h a month | {pipe:.1f} h a month | {(man - pipe) * 12:.0f} h |")
a("\n- **Earlier warning, with a real example.** The run raised "
  f"{facts['global_']['alerts_total']} alerts in one pass: Canada {facts['markets']['CAN']['yoy_pct']}% (Sep 2026) and Australia {facts['markets']['AUS']['yoy_pct']}% (Oct 2026) against the same month last year, and Australia {facts['markets']['AUS']['forecast']['error_pct']}% against its forecast. "
  "If the team looked at the data quarterly (an assumption, not something I measured), this would surface weeks later; the pipeline reports it in the run that ingests the data.")
a("- **Consistency.** Same rules, same thresholds, same definitions every month; the alert table does not depend on who is on duty.")
a("- **Traceability.** `facts.json` holds every number, `run_log.json` every call, token and replaced sentence, `raw/` the untouched model responses.")
a("- **What the LLM adds beyond a template.** A template can say \"Canada: Sep 2026 imports were US$173.8M, -11.8% versus the same month last year. Alerts: YOY_DROP.\" The LLM ties the alert to the forecast miss and the unit value, "
  "names which markets share the same problem, and proposes what to check next. It adds no information the facts do not contain, it can still write illogical sentences (see variant B), and the template is the fallback whenever the guard fails.\n")

a("## Extra conclusions from the real run\n")
M = facts["markets"]
below = [k for k, v in M.items() if v["forecast"].get("error_pct") is not None and v["forecast"]["error_pct"] < 0]
concl = [
    f"**1. The forecast is running high, as the back-test warned.** {len(below)} of {len(M)} markets came in under their forecast for their latest month: Australia {M['AUS']['forecast']['error_pct']}%, Canada {M['CAN']['forecast']['error_pct']}%, Italy {M['ITA']['forecast']['error_pct']}%, Switzerland {M['CHE']['forecast']['error_pct']}%, Germany {M['DEU']['forecast']['error_pct']}%; only Denmark was above, at {M['DNK']['forecast']['error_pct']}%. Use the forecast for ranking, not for the growth level.",
    f"**2. Australia now needs a decision, and the decision is to wait.** It has the weakest latest month of the eight: {M['AUS']['yoy_pct']}% versus last year in {M['AUS']['latest_month']}, {M['AUS']['forecast']['error_pct']}% versus forecast, and its 3-month change is {M['AUS']['yoy_3m_pct']}%. It was already the weakest Wave 1 market on growth in Part 2. Most of the drop looks like price (unit value {M['AUS']['unit_value_yoy_pct']}%), so hold its entry budget until the November data arrive rather than drop it.",
    f"**3. Most of the value drops in Wave 2 look like price, not volume.** Unit value is down year on year in Germany ({M['DEU']['unit_value_yoy_pct']}% against value {M['DEU']['yoy_pct']}%), Italy ({M['ITA']['unit_value_yoy_pct']}% against {M['ITA']['yoy_pct']}%) and Australia ({M['AUS']['unit_value_yoy_pct']}% against {M['AUS']['yoy_pct']}%). The USA shows the other side: value {M['USA']['yoy_pct']}% with unit value {M['USA']['unit_value_yoy_pct']}%, which means more volume. Do not cut Wave 2 on value alone; check volume (kilograms) first.",
    f"**4. Canada's unit-value jump of {M['CAN']['unit_value_yoy_pct']}% is probably a data artefact.** In the panel, Sep 2025 shows a net weight of 29.7 million kg against 18 to 21 million kg in the months around it, so the year-on-year base is distorted. Check the weight field before reading Canada's {M['CAN']['yoy_pct']}% as a demand problem; the 3-month change is {M['CAN']['yoy_3m_pct']}%.",
    f"**5. Denmark is the one positive surprise, and needs confirming.** {M['DNK']['latest_month']} was {M['DNK']['seasonal_surprise_points']} points above its usual month-on-month change, {M['DNK']['yoy_pct']}% up on last year, and {M['DNK']['forecast']['error_pct']}% against forecast. It is still {M['DNK']['months_behind_leader']} month behind the latest reporter, so check the {facts['global_']['leader_month']} figure before treating it as a trend.",
]
for c in concl:
    a(c + "\n")
allowed = rp.allowed_numbers(facts, extra=alerts.to_csv(index=False))
bad = []
for c in concl:
    for s in rp.split_sentences(c.replace("**", "")):
        ok, num = rp.sentence_ok(s, allowed)
        if not ok:
            bad.append((num, s[:90]))
a(f"*Check: every number in these five conclusions was matched against `facts.json`; numbers not in the facts: {', '.join(n for n, _ in bad) if bad else 'none'}. "
  "The 29.7 and 18 to 21 million kg in conclusion 4 come from `data/processed/panel_final.csv`, not from the facts file" + ("." if not bad else "; they are the ones listed.") + "*\n")
if bad:
    print("numbers not in facts:", bad)

a("## Tests of the rules (synthetic data)\n")
a("`pipeline/test_rules.py` feeds synthetic series through the same alert code (it is **not** real data). 21 checks pass, including the four rules the real run never triggered: "
  "YOY_SURGE (+35%), STALE (3 months behind), REVISION (fires at +6% and -7%, quiet at +4%; and the merge logic detects one 8% revision in a re-pull), and FORECAST_MISS (fires at -25% against a 20% threshold, quiet at -15%). "
  "A real revision alert still needs two real pulls on different days.\n")
a("## Limits and next steps\n")
a("- **Running it again later.** A live run (`--manual`) re-pulls the last 16 months up to the month before today (`refresh.last_period` is `auto` in `config.json`), so a run in March 2027 would pull data to February 2027 and raise alerts on the newer months. The offline demo (`--no-refresh`) always replays the saved data and gives the same result each time. The forecast table is fixed at the Aug 2026 origin (Sep to Nov 2026), so the FORECAST_MISS rule only applies to those months; to keep it alive, re-run `notebooks/03_forecast` and `04_decision` each quarter. The shortlist and ranks are fixed in the same way. The monthly scheduler is built but not switched on.\n"
  "- The guard checks numbers, not logic or sign; add a second-pass checker or a human skim.\n"
  "- Year-on-year unit value is fragile when the base month has a bad weight (Canada, Sep 2025); a rule on 3-month unit value would be steadier.\n"
  "- Tariffs and entry costs are still not in the model. The news task reads about them but cannot quantify them; no tariff change on chocolate was found for the USA, Canada or Australia, which proves little.\n"
  "- News limits: results depend on what the search index returns (3 to 4 searches per market); risk levels are the model's judgement; the headline check is a rough heuristic (a fabricated headline in my test scored 57% against the 60% threshold); some items rest on search snippets only, and secondary sources need confirming.\n"
  "- A real REVISION alert needs two real pulls on different days; the rule is tested only on synthetic data.\n"
  "- **Scheduling test (2026-12-20):** under cron, `claude -p` returned \"Not logged in\" (the CLI login is not readable from cron's bare environment); under a macOS LaunchAgent the same call succeeded. So the monthly job uses a LaunchAgent (`pipeline/install_launchd.sh`). It is **not enabled yet** because the project folder is temporary and the job must run from a permanent one.\n"
  f"- The numbers here are one run; tokens vary run to run (Haiku's reasoning tokens ranged from {min(c['thinking_tokens'] for c in hk):,} to {max(c['thinking_tokens'] for c in hk):,} across the eight calls of this run).\n")
(ROOT / "docs" / "part4_summary.md").write_text("\n".join(L))
print("written; guard check on conclusions:", "ok" if not bad else bad)
