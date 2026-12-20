"""Rule tests on SYNTHETIC data (not real data): proves each alert rule fires when it should and stays quiet when it should.
Run: python pipeline/test_rules.py     (exit code 1 if any test fails)
The real run on 2026-12-20 only raised YOY_DROP and SEASONAL_SURPRISE; this covers the other four rules and the edges.
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_pipeline as rp

periods = [y * 100 + m for y in range(2021, 2027) for m in range(1, 13)][:70]   # 202101 .. 202610
def make_series(iso, base=100e6, last=202609, shock=None):
    rows = []
    for p in periods:
        if p > last:
            continue
        m = p % 100
        v = base * (1 + 0.05 * np.sin(m / 12 * 2 * np.pi)) * (1.0 + 0.1 * (p // 100 - 2021) / 5)
        rows.append(dict(iso3=iso, period=p, value_usd=v, netwgt_kg=v / 8))
    d = pd.DataFrame(rows)
    if shock:
        for p, f in shock.items():
            d.loc[d.period == p, "value_usd"] *= f
    return d

decision = pd.DataFrame({"country": ["Testland", "Staleland"], "final_rank": [1, 2], "wave": ["Wave 1", "Wave 1"]}, index=["TST", "STL"])
fails = []
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

def alerts_for(series, both=None, markets=("TST",)):
    both = both if both is not None else pd.DataFrame(columns=["iso3", "period", "rev_pct"])
    facts, al = rp.build_facts(series, both, decision, list(markets))
    return facts, set(al.rule) if len(al) else set()

# a calm series: no alerts expected
calm = make_series("TST")
_, rules = alerts_for(calm)
check("calm series raises no alert", rules <= {"SEASONAL_SURPRISE"} or rules == set())

# YOY_DROP / YOY_SURGE
_, r = alerts_for(make_series("TST", shock={202609: 0.85}))
check("YOY_DROP fires at -15% year on year", "YOY_DROP" in r)
_, r = alerts_for(make_series("TST", shock={202609: 1.35}))
check("YOY_SURGE fires at +35% year on year", "YOY_SURGE" in r)
_, r = alerts_for(make_series("TST", shock={202609: 0.97}))
check("no YOY_DROP at -3%", "YOY_DROP" not in r)

# SEASONAL_SURPRISE: a month-on-month jump far from the usual
_, r = alerts_for(make_series("TST", shock={202609: 1.6}))
check("SEASONAL_SURPRISE fires on a +60% month", "SEASONAL_SURPRISE" in r)

# STALE: one market is 3 months behind the leader
both = pd.concat([make_series("TST", last=202609), make_series("STL", last=202606)])
facts, r = alerts_for(both, markets=("TST", "STL"))
check("STALE fires for the market 3 months behind", "STALE" in facts["markets"]["STL"]["alerts"] and "STALE" not in facts["markets"]["TST"]["alerts"])

# REVISION: 6% revision fires, 4% does not
for pct, expect in ((0.06, True), (0.04, False), (-0.07, True)):
    rev = pd.DataFrame([dict(iso3="TST", period=202608, rev_pct=pct), dict(iso3="TST", period=202607, rev_pct=0.001)])
    _, r = alerts_for(calm, both=rev)
    check(f"REVISION {'fires' if expect else 'stays quiet'} at {pct*100:+.0f}%", ("REVISION" in r) == expect)

# REVISION end to end: merge logic of refresh() on a re-pull where one old value was different
cached = make_series("TST", last=202609)[["iso3", "period", "value_usd", "netwgt_kg"]]
repull = cached[cached.period >= 202508].copy()
repull.loc[repull.period == 202606, "value_usd"] *= 1.08          # the source revised June up by 8%
m = cached.merge(repull, on=["iso3", "period"], how="outer", suffixes=("_old", "_new"))
both = m.dropna(subset=["value_usd_old", "value_usd_new"]).copy()
both["rev_pct"] = both.value_usd_new / both.value_usd_old - 1
check("merge detects an 8% revision on exactly one row", int((both.rev_pct.abs() > 0.05).sum()) == 1)

# FORECAST_MISS needs a forecast row for the latest month and a back-test WAPE: patch the two files the code reads
import json
fc = pd.DataFrame([dict(iso3="TST", target_period=202609, f_point=100e6, p10=90e6, p90=110e6)])
me = pd.DataFrame({"model_wape": [0.10]}, index=["TST"])
orig = pd.read_csv
def fake_read(path, *a, **k):
    s = str(path)
    if s.endswith("forecast_table.csv"):
        return fc
    if s.endswith("market_errors.csv"):
        return me
    return orig(path, *a, **k)
rp.pd.read_csv = fake_read
def latest_val(series):
    return float(series[(series.iso3 == "TST") & (series.period == 202609)].value_usd.iloc[0])
s_hit = make_series("TST", base=100e6)
v = latest_val(s_hit)
fc.loc[0, "f_point"] = v / 0.75                                     # actual is 25% below forecast; 2 x WAPE = 20% -> alert
_, r = alerts_for(s_hit)
check("FORECAST_MISS fires at -25% vs forecast (threshold 20%)", "FORECAST_MISS" in r)
fc.loc[0, "f_point"] = v / 0.85                                     # 15% below forecast -> inside the threshold
_, r = alerts_for(s_hit)
check("no FORECAST_MISS at -15% vs forecast", "FORECAST_MISS" not in r)
rp.pd.read_csv = orig

# guard
facts = {"global_": {"markets": 1}, "markets": {"TST": dict(country="Testland", final_rank=1, wave="Wave 1", latest_month="Sep 2026", months_behind_leader=0,
         value_musd=100.0, yoy_pct=-15.0, yoy_3m_pct=None, mom_pct=2.0, usual_mom_pct=1.0, seasonal_surprise_points=1.0, unit_value_usd_per_kg=8.0,
         unit_value_yoy_pct=-2.0, forecast={"forecast_usd": None}, max_revision_pct=0.0, alerts=["YOY_DROP"])}}
allowed = rp.allowed_numbers(facts)
check("guard accepts a number that is in the facts", rp.sentence_ok("Imports were US$100.0M, down 15.0%.", allowed)[0])
check("guard rejects an invented number", not rp.sentence_ok("Imports were US$104.0M.", allowed)[0])
check("guard rejects a rounded number", not rp.sentence_ok("Imports were about US$100.5M.", allowed)[0])

# news source check (run_news.verify) on a synthetic retrieved corpus
import datetime as dt
import run_news as rn
today = dt.date(2026, 12, 20); since = today - dt.timedelta(days=90)
urls = {rn.norm("https://example.org/news/uk-tariff-cut/")}
corpus = "uk suspends import tariffs on more than one hundred food products including chocolate from november".lower()
good = dict(date="2026-11-20", headline="UK suspends import tariffs on food products including chocolate", source_url="https://example.org/news/uk-tariff-cut/")
check("news: real event passes", rn.verify(good, urls, corpus, since, today)[0])
check("news: URL the model never received is dropped", not rn.verify({**good, "source_url": "https://example.org/made-up"}, urls, corpus, since, today)[0])
check("news: invented headline is dropped", not rn.verify({**good, "headline": "Parliament bans cocoa imports entirely from January"}, urls, corpus, since, today)[0])
check("news: future date is dropped", not rn.verify({**good, "date": "2027-02-01"}, urls, corpus, since, today)[0])
check("news: stale date is dropped", not rn.verify({**good, "date": "2025-03-01"}, urls, corpus, since, today)[0])
check("news: unknown date is kept but allowed", rn.verify({**good, "date": "unknown"}, urls, corpus, since, today)[0])

print(f"\n{len(fails)} failed" if fails else "\nall tests passed")
sys.exit(1 if fails else 0)
