# Part 4: AI pipeline, monthly market monitor

Run 202612, trigger: manual flag. Code `pipeline/run_pipeline.py`, config `pipeline/config.json`, outputs in `pipeline/runs/202612/`. Every number below comes from that run's `facts.json`, `alerts.csv` and `run_log.json`.

## What it does

A monthly monitor for the shortlisted markets (Wave 1 and Wave 2: USA, GBR, DNK, CAN, AUS, ITA, DEU, CHE): it pulls fresh Comtrade data, computes what changed, raises alerts by fixed rules, and has an LLM write a short brief that a manager can read in two minutes.

| Stage | What happens | Real in this run |
|---|---|---|
| 1 Trigger | Manual flag, or a monthly cron line (documented in `config.json`, **not enabled**) | manual flag |
| 2 Data | Re-pull the last 16 months from Comtrade for the 8 markets and merge with the cached panel; compare with the first pull to track revisions | 2 API calls, 114 rows (202508-202611), 0 rows revised by more than 0.1%, 0 new rows |
| 3 Processing | Month-on-month, year-on-year, seasonal surprise, forecast-range check, unit value, six alert rules from one config file | 6 alerts across 6 of 8 markets |
| 4 LLM | Commentary per market and an executive summary, through `claude -p --output-format json` | 10 calls, two variants compared (below) |
| 5 Guard | Every number in the LLM text must appear in the computed facts; a failing sentence is replaced by a template sentence and logged | 61 sentences checked, 0 replaced |
| 6 Output | Interactive dashboard, HTML report, markdown copy, alerts CSV, run log with tokens and cost | `dashboard.html`, `report.html`, `report.md`, `alerts.csv`, `run_log.json`, `cost_log.csv` |

Alert rules (`config.json`): YOY_DROP below -10%, YOY_SURGE above +20%, SEASONAL_SURPRISE (month-on-month 15 points off the usual for that calendar month), FORECAST_MISS (outside 2x the market's back-test WAPE), STALE (2 or more months behind the latest reporter), REVISION (5% or more).

**Note on rank numbers.** The 20 Dec brief quotes final ranks from the first version of the final score (for example Germany 7th). The final weights were afterwards revised to the like-for-like version in `notebooks/04_decision.py` (Germany is now 6th, Canada 3rd, Denmark 4th). The eight monitored markets and the waves are the same under both versions, so the alerts, forecasts and costs are unaffected. Runs made from now on quote the revised ranks.

## Alerts found in the real run

| iso3   | country     | rule              | month    |   value |   threshold |
|:-------|:------------|:------------------|:---------|--------:|------------:|
| DNK    | Denmark     | SEASONAL_SURPRISE | Sep 2026 |    27.8 |          15 |
| CAN    | Canada      | YOY_DROP          | Sep 2026 |   -11.8 |         -10 |
| AUS    | Australia   | YOY_DROP          | Oct 2026 |   -12.6 |         -10 |
| ITA    | Italy       | YOY_DROP          | Sep 2026 |   -10.3 |         -10 |
| DEU    | Germany     | YOY_DROP          | Sep 2026 |   -10.8 |         -10 |
| CHE    | Switzerland | YOY_DROP          | Oct 2026 |   -12.2 |         -10 |

The most recent reporter is Oct 2026. No FORECAST_MISS, STALE or REVISION alerts were raised (the data was pulled the same day as the first pull, so no revisions could show up yet).

## Second LLM task: country-risk and tariff news

For each of the 8 markets, `pipeline/run_news.py` runs `claude -p` with **only** the WebSearch and WebFetch tools (claude-haiku-5-5) and asks for events from the last 90 days that could change import conditions for HS 1806: tariffs and duties, trade deals or disputes, food-safety and labelling rules, sugar taxes, currency, logistics. Output is JSON. Web pages are untrusted, so the model is told to ignore instructions in them, and the code does not take its word for sources:

- the cited URL must be one the model actually received in a tool result (read from the CLI's stream, not from the model's text);
- at least 60% of the headline's key words must appear in the retrieved text;
- the date must be in the window (unknown dates are kept and flagged).

Events failing any check are dropped and logged in `news.json`. The checks are proven on fabricated events in `pipeline/test_rules.py` (invented URL, invented headline, future date, stale date: all dropped). In the real run **0 of 12 events were dropped**, which means the model stayed inside what it retrieved, not that the guard is idle.

| Market | Searches | Pages fetched | URLs received | Events kept | Cost |
|---|---|---|---|---|---|
| USA | 4 | 0 | 66 | 1 | $0.0510 |
| United Kingdom | 3 | 0 | 54 | 2 | $0.0382 |
| Denmark | 3 | 1 | 51 | 1 | $0.0392 |
| Canada | 3 | 0 | 46 | 2 | $0.0386 |
| Australia | 3 | 0 | 48 | 2 | $0.0382 |
| Italy | 4 | 1 | 70 | 1 | $0.0528 |
| Germany | 3 | 1 | 47 | 3 | $0.0398 |
| Switzerland | 4 | 0 | 60 | 0 | $0.0513 |
| **Total** | **27** | **3** | | **12** | **$0.3489** |

**Cost.** The CLI's reported cost includes the web-search fee (checked: for the UK call, tokens come to about $0.008 and 3 searches at $10 per 1,000 searches add $0.030, which sums to the reported $0.0382). Searches are 27 x $0.01 = $0.2700 of the $0.3489, i.e. about 77%, so the model choice barely moves this bill; the number of searches does. Together with the monitor: $0.0248 + $0.3489 = **$0.3738 a month** for 8 markets (measured route); about $1.31 a month for the news task alone at 30 markets.

**What it found** (all events carry a source link in `report.md`; risk levels are the model's own judgement):

- **USA** [low] FDA's October 13, 2026 final rule amends standards of identity covering parts 130 through 169, and eCFR lists a 21 CFR 163.123 (sweet chocolate) amendment at 91 FR 65069 on that date, though the specific text change to sweet chocolate was not confirmed. ([source](https://govinfo.gov/content/pkg/FR-2026-10-13/html/2026-20848.htm))
- **United Kingdom** [medium] Unilateral UK import duty suspensions on more than 100 food, drink and fuel products take effect from 26 November 2026, with chocolate reported among the affected goods. ([source](https://business-news-today.com/uk-removes-tariffs-on-101-food-products-from-november-26-as-living-costs-remain-high/))
- **United Kingdom** [medium] The UK Budget 2026 measures include removing import tariffs on more than 100 products, which the same package covers. ([source](https://taxscape.deloitte.com/uk-budget/budget-2026/measures-budget-2026/removing-import-tariffs-on-more-than-100-products.aspx))
- **Denmark** [high] Search snippets say the EU Deforestation Regulation applies from 30 December 2026 to large and medium operators and traders, with micro and small operators getting until 30 June 2027, and products placed on the EU market before the deadline are exempt; I could not confirm the publication date or which source carries this exact wording, since the Nasdaq article on the delay failed to load. ([source](https://www.fabrico.io/tr/blog/eudr-for-food-manufacturers/))
- **Canada** [low] Ottawa announced a tariff-rate quota on some canned vegetables, with a 50% tariff on imports above the quota, effective Dec. 1, 2026 to June 17, 2029, after a CITT injury finding; this is not an HS 1806 measure. ([source](https://www.bnnbloomberg.ca/tariffs/2026/11/25/ottawa-imposing-import-limits-tariffs-on-some-canned-vegetables/))
- **Canada** [medium] The CBSA Chapter 18 schedule includes a December 2026 revision that changes some lines, including cocoa powder containing 90% or more by weight of sugar, at a 6% rate, according to search snippets. ([source](https://www.cbsa-asfc.gc.ca/trade-commerce/tariff-tarif/2026/html/03/ch18-eng.html))
- **Australia** [high] ANZ reports cocoa prices have roughly doubled since February 2026 to about $8,300 a tonne, with sugar up about 45% over the same period, and expects these costs to pass through to Australian confectionery prices. ([source](https://www.anz.com.au/newsroom/media/2026/october/high-cocoa-prices-could-make-for-a-scarier-halloween/))
- **Australia** [low] Commentary reports that FSANZ's added-sugars labelling proposal (P1058) was dropped, leaving gaps for sugary products marketed to young children. ([source](https://www.news-medical.net/news/20261102/Australia-scrapped-a-sugar-labeling-proposal-What-does-that-mean-for-baby-food.aspx))
- **Italy** [high] A Reuters report (republished by bdnews24) says the EU Deforestation Regulation applies from 30 December 2026, with EU cocoa buyers required to map and trace supply chains and ICE accepting only EUDR-compliant stocks at its EU depots from next year. ([source](https://bdnews24.com/world/lwf4q4plmd))
- **Germany** [low] The German government approved a draft sugar tax covering sugary soft drinks, with reported rates of €0.26 and €0.32 per litre and a July 2027 start. ([source](https://www.foodnavigator.com/Article/2026/10/15/what-germanys-proposed-sugar-tax-means-for-drinks-brands/))
- **Germany** [low] The planned German sugar tax start date moved from 1 July 2027 to 1 January 2028, and the legislation is not yet completed; the tiered rates were also reported as changed to three bands. ([source](https://www.ebnerstolz.de/en/what-we-offer/services/tax-advice/customs-law/sugar-tax-expected-2028-116015.html))
- **Germany** [high] The article says the EU deforestation regulation (EUDR) takes effect at the end of December, requiring cocoa sold in Europe to be traceable and deforestation-free, and buyers are reportedly securing compliant beans before the deadline; the page shows no publication date or year. ([source](https://finimize.com/content/cocoa-climbs-as-eu-rules-put-traceable-supply-in-focus))
- **Switzerland:** nothing relevant found in the window.

**Reading it.** The item that touches most of the shortlist is the EU Deforestation Regulation, reported as applying from 30 December 2026, which affects cocoa traceability for Denmark, Italy and Germany (3 of the 8 markets), ten days after this run. The UK item (import duty suspensions on 100+ food products from 26 November 2026, chocolate reportedly among them) would be an opportunity, but both come from secondary sources and must be confirmed against the primary source before any decision. No kept event is a confirmed new tariff on HS 1806 chocolate in the USA, Canada or Australia (Canada's schedule revision touches cocoa lines, but the snippet does not say a rate changed). That is **not** evidence that none exists, only that three to four searches did not surface one. ANZ's "$8,300 a tonne" has no stated currency (probably Australian dollars), so do not compare it with the US$ cocoa price in the data.

## Running the LLM for real: two variants on the same facts

| | A: Haiku per market + Sonnet summary | B: one Sonnet call |
|---|---|---|
| Calls | 9 | 1 |
| Sentences checked / failed the guard | 31 / 0 | 30 / 0 |
| Alert markets named in the executive summary | 6 of 6 | 6 of 6 |
| Words | 1029 | 610 |
| Measured cost via `claude -p` | $0.0248 | $0.0293 |

**Chosen: A_per_market_haiku_plus_sonnet_summary** (rule: cheapest variant whose guard pass rate is within 5 points of the best; both passed all sentences). A also reads better on the one quality check I did by hand: variant B's text contained a sentence that passed the guard but made no sense (for Australia it says the actual is "below the range low of US$58.1M only in the sense that it sits near it, at US$61.1M", while 61.1 is above 58.1) and its summary broke role ("The FACTS block does not contain..."). Variant A's Haiku text is wordier and writes double negatives ("down -10.8%"), but I found no logical error in it.

**Guard limits.** It proves a number exists in the facts; it does not prove the sentence uses it correctly, and it ignores signs, years, and integers up to 12. A human skim stays in the loop.

**An incident worth recording:** the first real run (its logs are not part of this repository) replaced three correct sentences about Denmark, because my guard merged `2026,27.8` from the alerts CSV into one token. Fixed, and the facts block also gained unit-value change and seasonal surprise, which the model could not mention before. The numbers below are from the second run.

## Measured tokens and cost (final run)

| Call | Model | Input tokens (all) | Output tokens (all) | of which thinking | Cost via `claude -p` | Recomputed at list prices |
|---|---|---|---|---|---|---|
| A_USA | claude-haiku-5-5 | 2,654 | 857 | 633 | $0.0008 | $0.0008 |
| A_GBR | claude-haiku-5-5 | 2,664 | 815 | 575 | $0.0008 | $0.0008 |
| A_DNK | claude-haiku-5-5 | 2,687 | 1,087 | 824 | $0.0009 | $0.0009 |
| A_CAN | claude-haiku-5-5 | 2,684 | 817 | 585 | $0.0008 | $0.0008 |
| A_AUS | claude-haiku-5-5 | 2,683 | 766 | 513 | $0.0008 | $0.0008 |
| A_ITA | claude-haiku-5-5 | 2,677 | 1,114 | 854 | $0.0009 | $0.0009 |
| A_DEU | claude-haiku-5-5 | 2,682 | 669 | 412 | $0.0007 | $0.0007 |
| A_CHE | claude-haiku-5-5 | 1,145 | 655 | 445 | $0.0006 | $0.0006 |
| A_exec | claude-sonnet-5-5 | 7,199 | 430 | 0 | $0.0185 | $0.0185 |
| B_all | claude-sonnet-5-5 | 7,324 | 1,631 | 156 | $0.0293 | $0.0293 |
| **Total, both variants** | | **34,399** | **8,841** | | **$0.0542** | **$0.0542** |

'All' tokens are everything billed for the call, read from `modelUsage` in the CLI's JSON. Two things in there are not in a direct API call: about 615 tokens of Claude Code prompt per request (measured with a 15-token test prompt that used 641 input tokens), and a hidden Haiku side-call that Claude Code makes on every request. Costs recompute to the cent from list prices (read from the live pricing page on 2026-12-20): Haiku 5.5 $0.10 in / $0.50 out per million tokens (prompts up to 100K), Sonnet 5.5 $2 / $10; cache writes at the 1-hour rate (2x input).

## LLM choice: model per task, and the alternatives

| Task | Model | Why | Cheaper alternative | Dearer alternative |
|---|---|---|---|---|
| Commentary per market (8 calls, 2 to 3 sentences from 15 facts) | claude-haiku-5-5 | Narrow, fully specified rewrite of numbers into sentences; the guard catches number errors; about $0.0004 per market through a direct API call | Template only: $0, no judgement about what matters | Sonnet 5.5 for every market |
| Executive summary (1 call over all markets and alerts) | claude-sonnet-5-5 | Needs cross-market synthesis (which markets share a problem, what changed since the forecast, what to check next); one call, so quality matters more than cost | Haiku 5.5 | Opus 5.5 or Fable 5.2 |

Estimated cost of one run with 8 markets under other designs (direct API, from the measured tokens of this run, not run separately except where noted):

| Design | Cost per run |
|---|---|
| Template only (no LLM) | $0 |
| Haiku 5.5 only (8 commentaries + summary on Haiku) | $0.0038 |
| **Chosen: Haiku per market + Sonnet 5.5 summary** | **$0.0132** |
| One Sonnet 5.5 call for everything (variant B, measured tokens) | $0.0205 |
| Haiku per market + Opus 5.5 summary | $0.0231 |
| Haiku per market + Fable 5.2 summary | $0.0429 |

Even the dearest option costs well under a dollar a run, so the choice is not driven by money at this size; it is driven by quality per task and by keeping the cheap model on the repetitive part so the bill stays flat as markets are added.

## Cost estimate for production

| Item | Value |
|---|---|
| How often | Once a month, after Comtrade publishes the latest month (LaunchAgent, tested, not enabled yet) |
| LLM calls per run | 9 (8 Haiku + 1 Sonnet) |
| Input tokens per run | 12,632 as sent through `claude -p` main requests (27,075 including the side-calls); about 7,097 through a direct API call without the Claude Code prompt |
| Output tokens per run | 6,185 (main requests; 7,210 including side-calls). Most of the Haiku output is reasoning tokens: 4,841 thinking tokens in total, billed as output |
| Cost of one run, measured | **$0.0248** through `claude -p` |
| Cost of one run, direct API estimate | **$0.0132** (no Claude Code prompt, no side-call, no cache-write premium) |
| Monthly cost | **$0.0248** measured route; **$0.0132** direct API (one run a month) |
| Sensitivity, direct API, monthly run | 8 markets $0.0132; 10 markets $0.0155; 30 markets $0.0383 |
| Sensitivity, weekly run (4.3 runs a month) | 8 markets $0.0568 a month; 30 markets $0.1645 a month |

The 10 and 30 market figures scale the measured per-market Haiku cost linearly and the summary input in proportion to the number of markets; the summary output is held at the measured length. They are estimates, not runs. Add the Comtrade API (free key) and the monthly hour of the person reading the report; those dominate the real cost.

## How the automation helps the company

Assumptions (mine, change them): reading and updating Comtrade data, recomputing changes and writing notes by hand takes about 15 minutes per market plus 45 minutes for the summary; reviewing the automated report takes 20 minutes.

| | Manual | Pipeline | Saved per year |
|---|---|---|---|
| 8 markets | 2.8 h a month | 0.3 h a month | 29 h |
| 30 markets | 8.2 h a month | 0.3 h a month | 95 h |

- **Earlier warning, with a real example.** The run raised 6 alerts in one pass: Canada -11.8% (Sep 2026) and Australia -12.6% (Oct 2026) against the same month last year, and Australia -17.2% against its forecast. If the team looked at the data quarterly (an assumption, not something I measured), this would surface weeks later; the pipeline reports it in the run that ingests the data.
- **Consistency.** Same rules, same thresholds, same definitions every month; the alert table does not depend on who is on duty.
- **Traceability.** `facts.json` holds every number, `run_log.json` every call, token and replaced sentence, `raw/` the untouched model responses.
- **What the LLM adds beyond a template.** A template can say "Canada: Sep 2026 imports were US$173.8M, -11.8% versus the same month last year. Alerts: YOY_DROP." The LLM ties the alert to the forecast miss and the unit value, names which markets share the same problem, and proposes what to check next. It adds no information the facts do not contain, it can still write illogical sentences (see variant B), and the template is the fallback whenever the guard fails.

## Extra conclusions from the real run

**1. The forecast is running high, as the back-test warned.** 7 of 8 markets came in under their forecast for their latest month: Australia -17.2%, Canada -16.2%, Italy -14.6%, Switzerland -14.5%, Germany -10.5%; only Denmark was above, at 1.6%. Use the forecast for ranking, not for the growth level.

**2. Australia now needs a decision, and the decision is to wait.** It has the weakest latest month of the eight: -12.6% versus last year in Oct 2026, -17.2% versus forecast, and its 3-month change is -3.8%. It was already the weakest Wave 1 market on growth in Part 2. Most of the drop looks like price (unit value -10.5%), so hold its entry budget until the November data arrive rather than drop it.

**3. Most of the value drops in Wave 2 look like price, not volume.** Unit value is down year on year in Germany (-13.7% against value -10.8%), Italy (-11.2% against -10.3%) and Australia (-10.5% against -12.6%). The USA shows the other side: value 1.5% with unit value -9.8%, which means more volume. Do not cut Wave 2 on value alone; check volume (kilograms) first.

**4. Canada's unit-value jump of 30.2% is probably a data artefact.** In the panel, Sep 2025 shows a net weight of 29.7 million kg against 18 to 21 million kg in the months around it, so the year-on-year base is distorted. Check the weight field before reading Canada's -11.8% as a demand problem; the 3-month change is -4.5%.

**5. Denmark is the one positive surprise, and needs confirming.** Sep 2026 was 27.8 points above its usual month-on-month change, 12.8% up on last year, and 1.6% against forecast. It is still 1 month behind the latest reporter, so check the Oct 2026 figure before treating it as a trend.

*Check: every number in these five conclusions was matched against `facts.json`; numbers not in the facts: 29.7. The 29.7 and 18 to 21 million kg in conclusion 4 come from `data/processed/panel_final.csv`, not from the facts file; they are the ones listed.*

## Tests of the rules (synthetic data)

`pipeline/test_rules.py` feeds synthetic series through the same alert code (it is **not** real data). 21 checks pass, including the four rules the real run never triggered: YOY_SURGE (+35%), STALE (3 months behind), REVISION (fires at +6% and -7%, quiet at +4%; and the merge logic detects one 8% revision in a re-pull), and FORECAST_MISS (fires at -25% against a 20% threshold, quiet at -15%). A real revision alert still needs two real pulls on different days.

## Limits and next steps

- **Running it again later.** A live run (`--manual`) re-pulls the last 16 months up to the month before today (`refresh.last_period` is `auto` in `config.json`), so a run in March 2027 would pull data to February 2027 and raise alerts on the newer months. The offline demo (`--no-refresh`) always replays the saved data and gives the same result each time. The forecast table is fixed at the Aug 2026 origin (Sep to Nov 2026), so the FORECAST_MISS rule only applies to those months; to keep it alive, re-run `notebooks/03_forecast` and `04_decision` each quarter. The shortlist and ranks are fixed in the same way. The monthly scheduler is built but not switched on.
- The guard checks numbers, not logic or sign; add a second-pass checker or a human skim.
- Year-on-year unit value is fragile when the base month has a bad weight (Canada, Sep 2025); a rule on 3-month unit value would be steadier.
- Tariffs and entry costs are still not in the model. The news task reads about them but cannot quantify them; no tariff change on chocolate was found for the USA, Canada or Australia, which proves little.
- News limits: results depend on what the search index returns (3 to 4 searches per market); risk levels are the model's judgement; the headline check is a rough heuristic (a fabricated headline in my test scored 57% against the 60% threshold); some items rest on search snippets only, and secondary sources need confirming.
- A real REVISION alert needs two real pulls on different days; the rule is tested only on synthetic data.
- **Scheduling test (2026-12-20):** under cron, `claude -p` returned "Not logged in" (the CLI login is not readable from cron's bare environment); under a macOS LaunchAgent the same call succeeded. So the monthly job uses a LaunchAgent (`pipeline/install_launchd.sh`). It is **not enabled yet** because the project folder is temporary and the job must run from a permanent one.
- The numbers here are one run; tokens vary run to run (Haiku's reasoning tokens ranged from 412 to 854 across the eight calls of this run).
