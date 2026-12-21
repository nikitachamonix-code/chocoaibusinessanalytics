"""Monthly market monitor: Trigger -> Data -> Processing -> LLM -> Guard -> Business output.

Usage (from repo root):
  python pipeline/run_pipeline.py                 # real run: Comtrade refresh + LLM via `claude -p`
  python pipeline/run_pipeline.py --no-llm        # everything except the LLM stage (report is labelled NO LLM RUN)
  python pipeline/run_pipeline.py --no-refresh    # skip the Comtrade re-pull, use the cached panel
Env: COMTRADE_API_KEY (or ~/.config/hs1806/.env), CLAUDE_BIN (path to the claude CLI, default `claude`).
"""
import argparse, csv, html, json, os, re, subprocess, sys, tempfile, time, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd
import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from pull_comtrade import load_key, periods as period_range   # noqa: E402

CFG = json.load(open(HERE / "config.json"))
P = ROOT / "data" / "processed"
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
mname = lambda p: f"{MON[int(p) % 100 - 1]} {int(p) // 100}"


# ------------------------------------------------------------------ 1. trigger
def trigger(args):
    run_month = args.run_month or CFG["run_month"] or dt.date.today().strftime("%Y%m")
    trig = "manual flag" if sys.stdin.isatty() or args.manual else "scheduled (cron)"
    out = HERE / "runs" / str(run_month)
    (out / "raw").mkdir(parents=True, exist_ok=True)
    return str(run_month), trig, out


# ------------------------------------------------------------------ 2. data
def shortlist():
    d = pd.read_csv(ROOT / CFG["markets"]["source"], index_col=0)
    keep = CFG["markets"]["override"] or list(d[d.wave.isin(CFG["markets"]["waves"])].index)
    return keep, d


def refresh(markets, log):
    panel = pd.read_csv(P / "panel_final.csv")
    cached = panel[panel.iso3.isin(markets)][["iso3", "period", "value_usd", "netwgt_kg"]].copy()
    # reporter codes from any cached raw file
    codes = {}
    for f in sorted((ROOT / "data" / "raw" / "comtrade").glob("*.json"))[-3:]:
        for r in json.load(open(f))["data"]:
            codes[r["reporterISO"]] = r["reporterCode"]
    last = CFG["refresh"]["last_period"]
    if last in (None, "auto"):                       # default: the month before the current one, so a run in 3 months pulls 3 months of new data
        t = dt.date.today(); last = (t.year * 100 + t.month - 1) if t.month > 1 else ((t.year - 1) * 100 + 12)
    allp = list(period_range(202101, last))
    pers = allp[-CFG["refresh"]["months"]:]
    key = load_key()
    new = []
    n = CFG["refresh"]["max_periods_per_call"]
    calls = 0
    for i in range(0, len(pers), n):
        chunk = pers[i:i + n]
        params = dict(reporterCode=",".join(str(codes[m]) for m in markets), period=",".join(map(str, chunk)), partnerCode=0, partner2Code=0,
                      motCode=0, customsCode="C00", cmdCode=1806, flowCode="M", includeDesc="true")
        for attempt in range(5):
            r = requests.get("https://comtradeapi.un.org/data/v1/get/C/M/HS", params=params, headers={"Ocp-Apim-Subscription-Key": key}, timeout=120)
            if r.status_code == 200:
                break
            time.sleep(10 * (attempt + 1))
        r.raise_for_status()
        calls += 1
        new += r.json()["data"]
        time.sleep(2)
    nd = pd.DataFrame(new)
    nd = nd.rename(columns={"reporterISO": "iso3", "primaryValue": "value_usd", "netWgt": "netwgt_kg"})[["iso3", "period", "value_usd", "netwgt_kg"]]
    nd["period"] = nd.period.astype(int)
    nd.loc[nd.netwgt_kg <= 0, "netwgt_kg"] = np.nan
    (log["_raw_refresh_path"]).write_text(nd.to_json(orient="records"))
    m = cached.merge(nd, on=["iso3", "period"], how="outer", suffixes=("_old", "_new"))
    both = m.dropna(subset=["value_usd_old", "value_usd_new"]).copy()
    both["rev_pct"] = both.value_usd_new / both.value_usd_old - 1
    newrows = m[m.value_usd_old.isna() & m.value_usd_new.notna()]
    merged = m.assign(value_usd=m.value_usd_new.combine_first(m.value_usd_old), netwgt_kg=m.netwgt_kg_new.combine_first(m.netwgt_kg_old))
    log["data"] = dict(api_calls=calls, rows_pulled=len(nd), periods=f"{pers[0]}-{pers[-1]}", markets=len(markets),
                       rows_compared=len(both), rows_revised_gt_0_1pct=int((both.rev_pct.abs() > 0.001).sum()),
                       rows_new=len(newrows), new_periods=sorted(newrows.period.unique().tolist()),
                       pulled_at=dt.datetime.now(dt.timezone.utc).isoformat())
    return merged[["iso3", "period", "value_usd", "netwgt_kg"]], both


# ------------------------------------------------------------------ 3. processing
def pct(x, d=1):
    return None if x is None or not np.isfinite(x) else round(float(x) * 100, d)

def build_facts(series, both, decision, markets):
    fc = pd.read_csv(P / "forecast_table.csv")
    me = pd.read_csv(P / "market_errors.csv", index_col=0)
    A = CFG["alerts"]
    latest = {}
    for m in markets:
        s = series[(series.iso3 == m) & series.value_usd.notna()]
        latest[m] = int(s.period.max())
    top = max(latest.values())
    facts, alerts = {}, []
    for m in markets:
        s = series[series.iso3 == m].set_index("period")
        v, w = s.value_usd, s.netwgt_kg
        L = latest[m]
        prev, yago = L - 1 if L % 100 > 1 else L - 89, L - 100
        val = float(v[L])
        yoy = val / v[yago] - 1 if yago in v.index and pd.notna(v[yago]) else np.nan
        mom = val / v[prev] - 1 if prev in v.index and pd.notna(v[prev]) else np.nan
        # usual MoM for this calendar month in earlier years
        usual = []
        for y in range(2021, L // 100):
            c, pr = y * 100 + L % 100, (y * 100 + L % 100 - 1) if L % 100 > 1 else ((y - 1) * 100 + 12)
            if c in v.index and pr in v.index and pd.notna(v[c]) and pd.notna(v[pr]):
                usual.append(v[c] / v[pr] - 1)
        usual_mom = float(np.mean(usual)) if len(usual) >= 2 else np.nan
        surprise = (mom - usual_mom) * 100 if np.isfinite(mom) and np.isfinite(usual_mom) else np.nan
        l3 = [L, prev, prev - 1 if prev % 100 > 1 else prev - 89]
        s3 = sum(v.get(p, np.nan) for p in l3); s3p = sum(v.get(p - 100, np.nan) for p in l3)
        yoy3 = s3 / s3p - 1 if np.isfinite(s3) and np.isfinite(s3p) and s3p else np.nan
        uv = val / w[L] if L in w.index and pd.notna(w[L]) else np.nan
        uvp = v[yago] / w[yago] if yago in w.index and pd.notna(w[yago]) and pd.notna(v.get(yago)) else np.nan
        uv_yoy = uv / uvp - 1 if np.isfinite(uv) and np.isfinite(uvp) else np.nan
        f = fc[(fc.iso3 == m) & (fc.target_period == L) & fc.f_point.notna()]
        fcast = dict(forecast_usd=None)
        miss = False
        if len(f):
            f = f.iloc[0]
            err = val / f.f_point - 1
            wp = float(me.loc[m, "model_wape"]) if m in me.index else np.nan
            miss = bool(np.isfinite(wp) and abs(err) > A["FORECAST_MISS_MULT_OF_WAPE"] * wp)
            fcast = dict(forecast_usd=float(f.f_point), forecast_p10=float(f.p10), forecast_p90=float(f.p90), error_pct=pct(err),
                         backtest_wape_pct=pct(wp), miss_threshold_pct=pct(A["FORECAST_MISS_MULT_OF_WAPE"] * wp), outside_p10_p90=bool(val < f.p10 or val > f.p90))
        rv = both[both.iso3 == m].rev_pct.abs() if len(both) else pd.Series(dtype=float)
        maxrev = float(rv.max()) if len(rv) else 0.0
        behind = (top // 100 - L // 100) * 12 + (top % 100 - L % 100)
        rules = []
        if np.isfinite(yoy) and yoy < A["YOY_DROP"]: rules.append(("YOY_DROP", pct(yoy), pct(A["YOY_DROP"])))
        if np.isfinite(yoy) and yoy > A["YOY_SURGE"]: rules.append(("YOY_SURGE", pct(yoy), pct(A["YOY_SURGE"])))
        if np.isfinite(surprise) and abs(surprise) >= A["SEASONAL_SURPRISE_POINTS"]: rules.append(("SEASONAL_SURPRISE", round(surprise, 1), A["SEASONAL_SURPRISE_POINTS"]))
        if miss: rules.append(("FORECAST_MISS", fcast["error_pct"], fcast["miss_threshold_pct"]))
        if behind >= A["STALE_MONTHS_BEHIND"]: rules.append(("STALE", behind, A["STALE_MONTHS_BEHIND"]))
        if maxrev >= A["REVISION_PCT"]: rules.append(("REVISION", pct(maxrev), pct(A["REVISION_PCT"])))
        for r, v_, t_ in rules:
            alerts.append(dict(iso3=m, country=decision.loc[m, "country"], rule=r, month=mname(L), value=v_, threshold=t_))
        facts[m] = dict(country=decision.loc[m, "country"], final_rank=int(decision.loc[m, "final_rank"]), wave=decision.loc[m, "wave"],
                        latest_month=mname(L), months_behind_leader=int(behind), value_musd=round(val / 1e6, 1), yoy_pct=pct(yoy), yoy_3m_pct=pct(yoy3),
                        mom_pct=pct(mom), usual_mom_pct=pct(usual_mom), seasonal_surprise_points=None if not np.isfinite(surprise) else round(float(surprise), 1),
                        unit_value_usd_per_kg=None if not np.isfinite(uv) else round(float(uv), 2), unit_value_yoy_pct=pct(uv_yoy),
                        forecast=fcast, max_revision_pct=pct(maxrev), alerts=[r[0] for r in rules])
    glob = dict(markets=len(markets), alerts_total=len(alerts), markets_with_alerts=len({a["iso3"] for a in alerts}), leader_month=mname(top),
                alert_rules={r: sum(1 for a in alerts if a["rule"] == r) for r in sorted({a["rule"] for a in alerts})})
    return dict(global_=glob, markets=facts), pd.DataFrame(alerts)


# ------------------------------------------------------------------ 4. LLM (claude -p)
SYSTEM = ("You write short, factual market-monitor text for a manager. Use ONLY numbers that appear in the FACTS block, "
          "copied exactly as written (same digits, same decimals). Do not round, convert, or compute new numbers. "
          "Do not add outside knowledge, causes, tariffs, news or predictions. Plain sentences, no bullet points, no markdown.")

def claude_call(prompt, model, tag, out_raw, log):
    bin_ = os.environ.get("CLAUDE_BIN", "claude")
    cmd = [bin_, "-p", "--output-format", "json", "--model", model, "--system-prompt", SYSTEM, "--tools", "", "--strict-mcp-config",
           "--disable-slash-commands", "--no-session-persistence", "--setting-sources", ""]
    t0 = time.time()
    with tempfile.TemporaryDirectory() as td:                          # clean cwd: no project files, no CLAUDE.md
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=td, timeout=CFG["llm"]["timeout_s"])
    try:
        j = json.loads(r.stdout)
    except Exception:
        raise RuntimeError(f"claude -p returned no JSON (exit {r.returncode}): {r.stdout[:300]} {r.stderr[:300]}")
    (out_raw / f"{tag}.json").write_text(json.dumps(j, indent=1))
    if j.get("is_error"):
        raise RuntimeError(f"claude -p error for {tag}: {j.get('result')}")
    u = j["usage"]
    mu = j.get("modelUsage", {})
    tot_in = sum(m["inputTokens"] + m["cacheCreationInputTokens"] + m["cacheReadInputTokens"] for m in mu.values())
    tot_out = sum(m["outputTokens"] for m in mu.values())
    main_in = u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0)
    P_ = CFG["prices_per_mtok"]
    list_cost = sum((m["inputTokens"] * P_[k]["input"] + m["cacheCreationInputTokens"] * P_[k]["cache_write_1h"] + m["cacheReadInputTokens"] * P_[k]["cache_read"]
                     + m["outputTokens"] * P_[k]["output"]) / 1e6 for k, m in mu.items())
    # input_tokens/output_tokens = everything billed for this call (main request + the CLI's hidden Haiku side-call);
    # main_* = the main request only (what a direct API call would send, plus ~630 tokens of Claude Code prompt)
    rec = dict(tag=tag, model=model, input_tokens=tot_in, output_tokens=tot_out, main_input_tokens=main_in, main_output_tokens=u.get("output_tokens", 0),
               main_cache_creation_tokens=u.get("cache_creation_input_tokens", 0), main_cache_read_tokens=u.get("cache_read_input_tokens", 0),
               thinking_tokens=sum(m.get("thinkingTokens", 0) for m in mu.values()), cost_usd=j.get("total_cost_usd", 0.0), cost_list_price_recomputed=round(list_cost, 7),
               by_model={k: dict(input=m["inputTokens"], cache_write=m["cacheCreationInputTokens"], cache_read=m["cacheReadInputTokens"], output=m["outputTokens"], cost=m["costUSD"]) for k, m in mu.items()},
               duration_s=round(time.time() - t0, 1))
    log["llm_calls"].append(rec)
    return j["result"].strip()

def facts_view(facts, only=None):
    """what the model sees: display strings with units, numbers exactly as they may be quoted"""
    def one(m, f):
        fc = f["forecast"]
        d = {"market": f["country"], "latest month": f["latest_month"], "imports that month": f"US${f['value_musd']}M",
             "change vs same month last year": None if f["yoy_pct"] is None else f"{f['yoy_pct']}%",
             "change vs previous month": None if f["mom_pct"] is None else f"{f['mom_pct']}%",
             "usual change for this calendar month": None if f["usual_mom_pct"] is None else f"{f['usual_mom_pct']}%",
             "3-month change vs same 3 months last year": None if f["yoy_3m_pct"] is None else f"{f['yoy_3m_pct']}%",
             "unit value": None if f["unit_value_usd_per_kg"] is None else f"US${f['unit_value_usd_per_kg']} per kg",
             "unit value change vs same month last year": None if f["unit_value_yoy_pct"] is None else f"{f['unit_value_yoy_pct']}%",
             "seasonal surprise (percentage points vs the usual change)": f["seasonal_surprise_points"],
             "months behind the most recent reporter": f["months_behind_leader"], "final rank among 53 screened markets": f["final_rank"],
             "alerts raised": f["alerts"] or "none"}
        if fc.get("forecast_usd"):
            d["forecast for that month"] = f"US${round(fc['forecast_usd']/1e6,1)}M (range US${round(fc['forecast_p10']/1e6,1)}M to US${round(fc['forecast_p90']/1e6,1)}M)"
            d["actual vs forecast"] = f"{fc['error_pct']}%"
        return {k: v for k, v in d.items() if v is not None}
    return {m: one(m, f) for m, f in facts["markets"].items() if only is None or m in only}

def template_market(f):
    s = f"{f['country']}: {f['latest_month']} imports were US${f['value_musd']}M"
    if f["yoy_pct"] is not None: s += f", {f['yoy_pct']}% versus the same month last year"
    s += f". Alerts: {', '.join(f['alerts']) if f['alerts'] else 'none'}."
    return s

def template_exec(facts, alerts):
    g = facts["global_"]
    return f"{g['alerts_total']} alerts were raised across {g['markets_with_alerts']} of {g['markets']} monitored markets; the most recent reporter is {g['leader_month']}."

# ---- guard
NUM = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")
def numbers_in(text):
    out = []
    for m in NUM.finditer(text):
        raw = m.group(0).rstrip(".").replace(",", "")
        if not raw:
            continue
        out.append(raw)
    return out
def allowed_numbers(facts, extra=""):
    txt = json.dumps(facts_view(facts)) + " " + json.dumps(facts["global_"]) + " " + extra.replace(",", " ")
    return {n for n in numbers_in(txt)}
def sentence_ok(sentence, allowed):
    for raw in numbers_in(sentence):
        v = float(raw)
        if 2000 <= v <= 2035 and "." not in raw: continue                   # years
        if "." not in raw and v <= 12: continue                              # small counts / month numbers are not checked
        if raw in allowed or any(abs(float(a) - v) < 1e-9 for a in allowed):
            continue
        return False, raw
    return True, None
def split_sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text.strip()) if s.strip()]
def guard(text, allowed, fallback, where, glog):
    sents, kept, bad = split_sentences(text), [], []
    for s in sents:
        ok, num = sentence_ok(s, allowed)
        (kept if ok else bad).append(s if ok else (s, num))
    for s, num in bad:
        glog.append(dict(where=where, sentence=s, offending_number=num, replaced_by="template"))
    if bad:
        kept.append(fallback)
    return " ".join(kept), len(sents), len(bad)

def llm_variants(facts, alerts, out_raw, log):
    V = CFG["llm"]
    view = facts_view(facts)
    results = {}
    alert_txt = alerts.to_csv(index=False) if len(alerts) else "no alerts"
    if "A_per_market_haiku_plus_sonnet_summary" in V["variants"]:
        t0 = len(log["llm_calls"]); comm = {}
        for m, d in view.items():
            p = ("FACTS:\n" + json.dumps(d, indent=1) + "\n\nWrite 2 or 3 sentences of commentary on this market for a manager: what the latest month shows, "
                 "whether the alerts (if any) matter, and what to check next. Use only the numbers in FACTS, exactly as written.")
            comm[m] = claude_call(p, V["cheap_model"], f"A_{m}", out_raw, log)
        p = ("FACTS (all monitored markets):\n" + json.dumps(view, indent=1) + "\n\nALERTS:\n" + alert_txt +
             "\n\nWrite an executive summary of 4 to 6 sentences: which markets need a decision this month, what changed since the Sep-Nov 2026 forecast, and what to check next. "
             "Use only the numbers in FACTS and ALERTS, exactly as written.")
        ex = claude_call(p, V["strong_model"], "A_exec", out_raw, log)
        results["A_per_market_haiku_plus_sonnet_summary"] = dict(commentary=comm, exec=ex, calls=log["llm_calls"][t0:])
    if "B_single_sonnet_call" in V["variants"]:
        t0 = len(log["llm_calls"])
        p = ("FACTS (all monitored markets):\n" + json.dumps(view, indent=1) + "\n\nALERTS:\n" + alert_txt +
             "\n\nProduce this exact layout. First a line '## EXEC' followed by an executive summary of 4 to 6 sentences (which markets need a decision this month, what changed since the "
             "Sep-Nov 2026 forecast, what to check next). Then for EACH market a line '## <market name exactly as in FACTS>' followed by 2 or 3 sentences of commentary. "
             "Use only the numbers in FACTS and ALERTS, exactly as written.")
        txt = claude_call(p, V["strong_model"], "B_all", out_raw, log)
        parts = re.split(r"^##\s*", txt, flags=re.M)
        ex, comm = "", {}
        names = {f["country"]: m for m, f in facts["markets"].items()}
        for part in parts:
            if not part.strip(): continue
            head, _, body = part.partition("\n")
            if head.strip().upper() == "EXEC": ex = body.strip()
            elif head.strip() in names: comm[names[head.strip()]] = body.strip()
        results["B_single_sonnet_call"] = dict(commentary=comm, exec=ex, calls=log["llm_calls"][t0:])
    return results

def evaluate_variant(name, res, facts, alerts, glog):
    allowed = allowed_numbers(facts, extra=alerts.to_csv(index=False) if len(alerts) else "")
    tot = bad = 0; out_comm = {}
    for m, f in facts["markets"].items():
        txt = res["commentary"].get(m, "")
        g, n, b = guard(txt, allowed, template_market(f), f"{name}/{m}", glog) if txt else (template_market(f), 0, 0)
        out_comm[m] = g; tot += n; bad += b
    g_exec, n, b = guard(res["exec"], allowed, template_exec(facts, alerts), f"{name}/exec", glog) if res["exec"] else (template_exec(facts, alerts), 0, 0)
    tot += n; bad += b
    need = [f["country"] for f in facts["markets"].values() if f["alerts"]]
    mention = sum(1 for c in need if c.lower() in g_exec.lower())      # alert markets named in the executive summary
    cost = sum(c["cost_usd"] for c in res["calls"])
    return dict(variant=name, sentences=tot, failed=bad, guard_pass_rate=round(1 - bad / tot, 3) if tot else 0, alert_markets=len(need), alert_markets_named_in_exec=int(mention),
                calls=len(res["calls"]), input_tokens=sum(c["input_tokens"] for c in res["calls"]),
                output_tokens=sum(c["output_tokens"] for c in res["calls"]), cost_usd=round(cost, 5),
                words=sum(len(t.split()) for t in out_comm.values()) + len(g_exec.split())), out_comm, g_exec


# ------------------------------------------------------------------ 6. outputs
def write_outputs(out, run_month, trig, facts, alerts, comm, exec_txt, log, label):
    alerts.to_csv(out / "alerts.csv", index=False)
    (out / "facts.json").write_text(json.dumps(facts, indent=1))
    (out / "run_log.json").write_text(json.dumps(log, indent=1, default=str))
    g = facts["global_"]
    md = [f"# Market monitor, run {run_month}", f"*Trigger: {trig}. LLM stage: {label}. Data refreshed {log['data'].get('pulled_at', 'n/a')[:10] if 'data' in log else 'n/a'}.*", "",
          "## Executive summary", exec_txt, "", "## Alerts"]
    md.append(alerts.to_markdown(index=False) if len(alerts) else "No alerts.")
    md += ["", "## Markets", "| Market | Latest month | Imports (US$M) | YoY | MoM | Unit value US$/kg | Alerts |", "|---|---|---|---|---|---|---|"]
    for m, f in facts["markets"].items():
        md.append(f"| {f['country']} | {f['latest_month']} | {f['value_musd']} | {f['yoy_pct']}% | {f['mom_pct']}% | {f['unit_value_usd_per_kg']} | {', '.join(f['alerts']) or '-'} |")
    md += ["", "## Commentary"] + [f"**{facts['markets'][m]['country']}.** {t}" for m, t in comm.items()]
    (out / "report.md").write_text("\n".join(md))
    rows = "".join(f"<tr><td>{html.escape(f['country'])}</td><td>{f['latest_month']}</td><td>{f['value_musd']}</td><td>{f['yoy_pct']}%</td><td>{f['mom_pct']}%</td><td>{f['unit_value_usd_per_kg']}</td>"
                   f"<td class='{'a' if f['alerts'] else ''}'>{html.escape(', '.join(f['alerts']) or '-')}</td></tr>" for f in facts["markets"].values())
    cards = "".join(f"<div class='c'><b>{html.escape(facts['markets'][m]['country'])}</b><p>{html.escape(t)}</p></div>" for m, t in comm.items())
    al = "".join(f"<tr><td>{html.escape(a.country)}</td><td>{a.rule}</td><td>{a.month}</td><td>{a.value}</td><td>{a.threshold}</td></tr>" for a in alerts.itertuples()) or "<tr><td colspan=5>No alerts</td></tr>"
    page = f"""<!doctype html><meta charset=utf-8><title>Market monitor {run_month}</title><style>
body{{font:16px/1.5 -apple-system,Segoe UI,sans-serif;max-width:980px;margin:32px auto;color:#111827;padding:0 16px}}h1{{font-size:26px}}h2{{margin-top:28px;font-size:18px}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #e5e7eb;padding:6px 8px;text-align:left}}.a{{color:#d9480f;font-weight:600}}.c{{border-left:3px solid #d1d5db;padding:2px 12px;margin:10px 0}}
.n{{color:#6b7280;font-size:13px}}</style><h1>Market monitor, {run_month}</h1><p class=n>Trigger: {trig}. LLM stage: {label}. Alerts: {g['alerts_total']} across {g['markets_with_alerts']} of {g['markets']} markets.</p>
<h2>Executive summary</h2><p>{html.escape(exec_txt)}</p><h2>Alerts</h2><table><tr><th>Market</th><th>Rule</th><th>Month</th><th>Value</th><th>Threshold</th></tr>{al}</table>
<h2>Markets</h2><table><tr><th>Market</th><th>Latest month</th><th>US$M</th><th>YoY</th><th>MoM</th><th>US$/kg</th><th>Alerts</th></tr>{rows}</table><h2>Commentary</h2>{cards}
<p class=n>Every number in the commentary was checked against the computed facts; failing sentences were replaced by a template (see run_log.json).</p>"""
    (out / "report.html").write_text(page)
    try:                                             # interactive dashboard next to the report (self-contained, opens in any browser)
        from make_dashboard import make_dashboard
        print("dashboard:", make_dashboard(out))
    except Exception as e:                           # never let the dashboard break a run
        print("dashboard skipped:", e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-llm", action="store_true"); ap.add_argument("--no-refresh", action="store_true"); ap.add_argument("--manual", action="store_true")
    ap.add_argument("--variants", default=None)
    ap.add_argument("--run-month", default=None, help="name of the output folder under pipeline/runs/ (default: current YYYYMM)")
    args = ap.parse_args()
    if args.variants:
        CFG["llm"]["variants"] = args.variants.split(",")
    run_month, trig, out = trigger(args)
    log = dict(run_month=run_month, trigger=trig, started=dt.datetime.now().isoformat(), llm_calls=[], guard_log=[], _raw_refresh_path=out / "raw" / "comtrade_refresh.json")
    markets, decision = shortlist()
    print("markets:", markets)
    if args.no_refresh:
        panel = pd.read_csv(P / "panel_final.csv")
        series = panel[panel.iso3.isin(markets)][["iso3", "period", "value_usd", "netwgt_kg"]]
        both = pd.DataFrame(columns=["iso3", "period", "rev_pct"]); log["data"] = dict(note="refresh skipped, cached panel only")
    else:
        series, both = refresh(markets, log)
    log.pop("_raw_refresh_path")
    print("data:", log["data"])
    facts, alerts = build_facts(series, both, decision, markets)
    print("alerts:", facts["global_"])
    if args.no_llm:
        comm = {m: template_market(f) for m, f in facts["markets"].items()}
        write_outputs(out, run_month, trig, facts, alerts, comm, template_exec(facts, alerts), log, "NO LLM RUN (template text only)")
        print("wrote", out)
        return
    results = llm_variants(facts, alerts, out / "raw", log)
    evals = {}
    for name, res in results.items():
        ev, c, e = evaluate_variant(name, res, facts, alerts, log["guard_log"])
        evals[name] = (ev, c, e)
    best = max(v[0]["guard_pass_rate"] for v in evals.values())
    ok = [n for n, v in evals.items() if v[0]["guard_pass_rate"] >= best - 0.05]
    chosen = min(ok, key=lambda n: evals[n][0]["cost_usd"])
    log["variant_comparison"] = [v[0] for v in evals.values()]
    log["chosen_variant"] = chosen
    log["llm_total"] = dict(calls=len(log["llm_calls"]), input_tokens=sum(c["input_tokens"] for c in log["llm_calls"]),
                            output_tokens=sum(c["output_tokens"] for c in log["llm_calls"]), main_input_tokens=sum(c["main_input_tokens"] for c in log["llm_calls"]),
                            main_output_tokens=sum(c["main_output_tokens"] for c in log["llm_calls"]), cost_usd=round(sum(c["cost_usd"] for c in log["llm_calls"]), 5),
                            cost_list_price_recomputed=round(sum(c["cost_list_price_recomputed"] for c in log["llm_calls"]), 5))
    log["finished"] = dt.datetime.now().isoformat()
    write_outputs(out, run_month, trig, facts, alerts, evals[chosen][1], evals[chosen][2], log, f"claude -p, variant {chosen}")
    with open(HERE / "runs" / "cost_log.csv", "a", newline="") as f:
        w = csv.writer(f)
        if f.tell() == 0:
            w.writerow(["run_month", "tag", "model", "input_tokens_all", "output_tokens_all", "main_input_tokens", "main_output_tokens", "thinking_tokens", "cost_usd", "cost_recomputed_list_price", "duration_s"])
        for c in log["llm_calls"]:
            w.writerow([run_month, c["tag"], c["model"], c["input_tokens"], c["output_tokens"], c["main_input_tokens"], c["main_output_tokens"], c["thinking_tokens"], c["cost_usd"], c["cost_list_price_recomputed"], c["duration_s"]])
    print(json.dumps(log["variant_comparison"], indent=1)); print("chosen:", chosen, "| total:", log["llm_total"]); print("wrote", out)


if __name__ == "__main__":
    main()
