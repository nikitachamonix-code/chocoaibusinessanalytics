"""Build an interactive, self-contained dashboard.html for one pipeline run (no internet, no libraries needed to view it).

Usage (from the repo root):
  python pipeline/make_dashboard.py pipeline/runs/202612      # rebuild the dashboard of a finished run
It is also called automatically at the end of every pipeline run, so each run folder gets a dashboard.html next to report.html.

Reads from the run folder: facts.json, alerts.csv, run_log.json, report.md (commentary text), news.json (optional).
Reads from data/processed: panel_final.csv (monthly imports), forecast_table.csv (Sep-Nov 2026 forecast and ranges).
"""
import html, json, re, sys
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
P = ROOT / "data" / "processed"
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
mname = lambda p: f"{MON[int(p) % 100 - 1]} {int(p) // 100}"
RULES = {
    "YOY_DROP": "Imports fell by more than 10% against the same month last year",
    "YOY_SURGE": "Imports rose by more than 20% against the same month last year",
    "SEASONAL_SURPRISE": "Month-on-month change was 15+ points away from the usual change for this calendar month",
    "FORECAST_MISS": "Actual imports landed outside twice the market's back-test error around the forecast",
    "STALE": "The market is 2 or more months behind the latest reporter",
    "REVISION": "A figure was revised by 5% or more since the previous pull",
}


def _section(md, title):
    m = re.search(r"^## " + re.escape(title) + r"[^\n]*\n(.*?)(?=^## |\Z)", md, re.S | re.M)
    return m.group(1).strip() if m else ""


def load_run(run_dir):
    run_dir = Path(run_dir)
    facts = json.loads((run_dir / "facts.json").read_text())
    log = json.loads((run_dir / "run_log.json").read_text())
    md = (run_dir / "report.md").read_text()
    alerts = pd.read_csv(run_dir / "alerts.csv") if (run_dir / "alerts.csv").exists() else pd.DataFrame()
    news = json.loads((run_dir / "news.json").read_text()) if (run_dir / "news.json").exists() else None
    head = re.search(r"^\*(.*)\*$", md, re.M)
    label = re.search(r"LLM stage: ([^.]*)", head.group(1)).group(1) if head and "LLM stage:" in head.group(1) else ""
    trigger = re.search(r"Trigger: ([^.]*)", head.group(1)).group(1) if head and "Trigger:" in head.group(1) else ""
    name2iso = {f["country"]: iso for iso, f in facts["markets"].items()}
    comm = {}
    for line in _section(md, "Commentary").split("\n"):
        m = re.match(r"\*\*(.+?)\.\*\* (.*)", line.strip())
        if m and m.group(1) in name2iso:
            comm[name2iso[m.group(1)]] = m.group(2)
    return run_dir, facts, log, md, alerts, news, label, trigger, comm


def monthly_series(run_dir, isos):
    panel = pd.read_csv(P / "panel_final.csv", usecols=["iso3", "period", "value_usd"])
    panel = panel[panel.iso3.isin(isos) & (panel.period >= 202401)]
    ref = run_dir / "raw" / "comtrade_refresh.json"
    if ref.exists():                                    # a refreshed run: newer pull overrides the cached panel
        r = pd.DataFrame(json.loads(ref.read_text()))
        if len(r):
            r = r[r.iso3.isin(isos)][["iso3", "period", "value_usd"]]
            panel = pd.concat([panel[~panel.set_index(["iso3", "period"]).index.isin(r.set_index(["iso3", "period"]).index)], r]).sort_values(["iso3", "period"])
    out = {}
    for iso, g in panel.groupby("iso3"):
        g = g.drop_duplicates("period", keep="last").set_index("period").value_usd
        allp = [p for p in range(202401, int(g.index.max()) + 1) if 1 <= p % 100 <= 12]
        out[iso] = [[p, (None if p not in g.index or pd.isna(g[p]) else round(float(g[p]) / 1e6, 2))] for p in allp]
    return out


def make_dashboard(run_dir):
    run_dir, facts, log, md, alerts, news, label, trigger, comm = load_run(run_dir)
    isos = list(facts["markets"])
    series = monthly_series(run_dir, isos)
    ft = pd.read_csv(P / "forecast_table.csv")
    dec = pd.read_csv(P / "decision_before_after.csv", index_col=0)
    markets = {}
    for iso, f in facts["markets"].items():
        fc = ft[(ft.iso3 == iso) & (~ft.f_point.isna())].sort_values("target_period")
        a = alerts[alerts.iso3 == iso] if len(alerts) else alerts
        markets[iso] = dict(
            iso=iso, country=f["country"], rank=(int(dec.loc[iso, "final_rank"]) if iso in dec.index else f.get("final_rank")), wave=(dec.loc[iso, "wave"] if iso in dec.index else f.get("wave")), latest=f["latest_month"], behind=f.get("months_behind_leader"),
            value=f["value_musd"], yoy=f["yoy_pct"], yoy3=f.get("yoy_3m_pct"), mom=f.get("mom_pct"), usual=f.get("usual_mom_pct"), surprise=f.get("seasonal_surprise_points"),
            uv=f.get("unit_value_usd_per_kg"), uvyoy=f.get("unit_value_yoy_pct"), fc=f.get("forecast"),
            series=series.get(iso, []), forecast=[[int(r.target_period), round(r.f_point / 1e6, 1), round(r.p10 / 1e6, 1), round(r.p90 / 1e6, 1)] for r in fc.itertuples()],
            alerts=[dict(rule=r.rule, month=r.month, value=r.value, threshold=r.threshold) for r in a.itertuples()],
            text=comm.get(iso, ""))
    chosen = log.get("chosen_variant")
    vc = next((v for v in log.get("variant_comparison", []) if v.get("variant") == chosen), None)
    g = facts["global_"]
    data = dict(
        run=log.get("run_month", run_dir.name), trigger=trigger, label=label or "template text", llm=bool(vc), exec=_section(md, "Executive summary"),
        kpi=dict(markets=g["markets"], alerts=g["alerts_total"], with_alerts=g["markets_with_alerts"], leader=g["leader_month"],
                 cost=(vc["cost_usd"] if vc else 0.0), sentences=(vc["sentences"] if vc else None), failed=(vc["failed"] if vc else None),
                 pulled=(log.get("data", {}).get("pulled_at", "") or "")[:10], rows=log.get("data", {}).get("rows_pulled")),
        order=sorted(isos, key=lambda i: (markets[i]["rank"] or 99)), markets=markets, rules=RULES,
        news=None if not news else dict(window=news.get("window"), items=[dict(iso=i, country=v["country"], **e) for i, v in news["results"].items() for e in v.get("events", [])]),
    )
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    page = TEMPLATE.replace("__DATA__", blob).replace("__TITLE__", html.escape(f"Market monitor {data['run']}"))
    (run_dir / "dashboard.html").write_text(page)
    return run_dir / "dashboard.html"


TEMPLATE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>__TITLE__</title>
<style>
:root{--cocoa:#2B1810;--acc:#D9480F;--bg:#F6F3F0;--card:#fff;--muted:#6B6560;--line:#E6E0DA;--good:#1F7A4D;--bad:#C2410C}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:#1F1B18;font:15px/1.5 -apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
header{background:var(--cocoa);color:#fff;padding:26px 0 70px}.wrap{max-width:1180px;margin:0 auto;padding:0 22px}
h1{margin:0;font-size:27px;letter-spacing:-.01em}.sub{color:#D9C9BF;margin-top:6px;font-size:14px}.chip{display:inline-block;background:rgba(255,255,255,.14);border-radius:99px;padding:3px 12px;margin:10px 8px 0 0;font-size:13px}
.kpis{display:grid;grid-template-columns:repeat(5,1fr);gap:14px;margin-top:-48px}.kpi{background:var(--card);border-radius:16px;padding:16px 18px;box-shadow:0 2px 10px rgba(43,24,16,.08)}
.kpi b{display:block;font-size:28px;line-height:1.1;color:var(--cocoa)}.kpi span{color:var(--muted);font-size:13px}.kpi.hot b{color:var(--acc)}
section{margin-top:22px}h2{font-size:17px;margin:0 0 10px;letter-spacing:.01em}.card{background:var(--card);border-radius:16px;padding:18px 20px;box-shadow:0 2px 10px rgba(43,24,16,.06)}
.exec{font-size:16px;line-height:1.6}.exec small{display:block;color:var(--muted);margin-top:8px}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}.mc{all:unset;cursor:pointer;display:block;background:var(--card);border:2px solid transparent;border-radius:14px;padding:12px 14px;box-shadow:0 2px 8px rgba(43,24,16,.06);transition:.15s}
.mc:hover{transform:translateY(-2px)}.mc.on{border-color:var(--acc);box-shadow:0 4px 14px rgba(217,72,15,.18)}.mc .t{display:flex;justify-content:space-between;align-items:center;font-weight:700}.mc .w{font-size:11px;font-weight:700;border-radius:99px;padding:2px 8px;background:#EFE9E4;color:var(--muted)}
.mc .w.w1{background:var(--acc);color:#fff}.mc .v{font-size:22px;font-weight:700;margin-top:6px}.mc .v small{font-size:12px;font-weight:400;color:var(--muted)}.mc .y{font-size:14px;font-weight:600}.up{color:var(--good)}.dn{color:var(--bad)}
.tag{display:inline-block;font-size:11px;font-weight:700;border-radius:6px;padding:1px 7px;margin:6px 4px 0 0;background:#FDE9DF;color:var(--bad)}
.detail{display:grid;grid-template-columns:1.55fr 1fr;gap:16px}.detail h3{margin:0 0 4px;font-size:20px}.muted{color:var(--muted);font-size:13px}
.chartwrap{position:relative}svg text{font:12px -apple-system,Segoe UI,Arial,sans-serif;fill:#6B6560}.tip{position:absolute;pointer-events:none;background:var(--cocoa);color:#fff;border-radius:10px;padding:8px 11px;font-size:13px;line-height:1.4;display:none;white-space:nowrap;z-index:5}
.legend{display:flex;gap:18px;flex-wrap:wrap;font-size:13px;color:var(--muted);margin-top:6px;align-items:center}.legend i{display:inline-block;width:18px;height:3px;border-radius:2px;margin-right:6px;vertical-align:middle}.legend label{cursor:pointer;margin-left:auto}
dl{margin:0;display:grid;grid-template-columns:auto 1fr;gap:6px 14px}dt{color:var(--muted);font-size:13px}dd{margin:0;font-weight:600;text-align:right}.commentary{border-left:3px solid var(--acc);padding:2px 0 2px 12px;margin:14px 0 0;color:#2B2622}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);font-size:14px}th{font-size:12px;letter-spacing:.05em;text-transform:uppercase;color:var(--muted);cursor:pointer;user-select:none}th:hover{color:var(--acc)}
.pills{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px}.pill{all:unset;cursor:pointer;font-size:13px;font-weight:600;padding:4px 12px;border-radius:99px;background:#EFE9E4;color:var(--muted)}.pill.on{background:var(--acc);color:#fff}
.news{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}.ev{border:1px solid var(--line);border-radius:12px;padding:11px 14px}.ev b{display:block;margin-bottom:2px}.ev p{margin:4px 0;font-size:13.5px;color:#3a3430}.risk{font-size:11px;font-weight:700;border-radius:6px;padding:1px 7px;margin-right:6px;text-transform:uppercase}.risk.low{background:#E6F2EC;color:var(--good)}.risk.medium{background:#FFF1D6;color:#9A5B00}.risk.high{background:#FDE0DA;color:#B42318}
footer{margin:30px 0 40px;color:var(--muted);font-size:13px}footer a{color:var(--acc)}a{color:var(--acc)}
@media(max-width:900px){.kpis{grid-template-columns:repeat(2,1fr)}.cards{grid-template-columns:repeat(2,1fr)}.detail,.news{grid-template-columns:1fr}}
@media print{header{padding-bottom:30px}.kpis{margin-top:-20px}.mc{box-shadow:none}.pill,.legend label{display:none}}
</style></head><body>
<header><div class="wrap"><h1 id="title"></h1><div class="sub" id="sub"></div><div id="chips"></div></div></header>
<div class="wrap"><div class="kpis" id="kpis"></div>
<section><h2>Executive summary</h2><div class="card exec" id="exec"></div></section>
<section><h2>The monitored markets <span class="muted">(click one to see its chart)</span></h2><div class="cards" id="cards"></div></section>
<section><div class="card" id="detail"></div></section>
<section><h2>Alerts</h2><div class="card"><div class="pills" id="pills"></div><table id="alerts"></table></div></section>
<section id="newsec" style="display:none"><h2>Country risk and tariff news <span class="muted" id="newswin"></span></h2><div class="news" id="news"></div></section>
<footer id="foot"></footer></div>
<div class="tip" id="tip"></div>
<script>
const D=__DATA__;
const MON=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"],$=id=>document.getElementById(id);
const ml=p=>MON[p%100-1]+" "+Math.floor(p/100),esc=s=>String(s==null?"":s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const f=(v,d=1)=>v==null?"n/a":Number(v).toLocaleString("en-US",{minimumFractionDigits:d,maximumFractionDigits:d});
const sg=(v,d=1)=>v==null?"n/a":(v>0?"+":v<0?"−":"")+f(Math.abs(v),d)+"%",cl=v=>v==null?"":v>=0?"up":"dn";
let sel=D.order.find(i=>D.markets[i].alerts.length)||D.order[0],showLY=true,rule="ALL",sortKey="month",sortDir=1;
$("title").textContent="Market monitor, run "+D.run;
$("sub").textContent="Monthly chocolate (HS 1806) imports for the shortlisted markets: what changed, what needs a decision, and why.";
$("chips").innerHTML=[ "Trigger: "+D.trigger, (D.llm?"Text written by an AI model, every number checked":"Template text: no AI model was called in this run"), D.kpi.pulled?"Data pulled "+D.kpi.pulled:"Saved data, no refresh"].map(t=>'<span class="chip">'+esc(t)+'</span>').join("");
const k=D.kpi;
$("kpis").innerHTML=[[k.markets,"markets monitored (wave 1 + wave 2)",""],[k.alerts,"alerts raised, in "+k.with_alerts+" markets","hot"],[k.leader,"latest month any market has reported",""],
 [D.llm?"US$"+f(k.cost,3):"US$0","cost of this run"+(D.llm?" (measured)":" (no AI call)"),""],[D.llm?k.sentences+" / "+(k.sentences-k.failed):"n/a","sentences checked / passed the number guard",""]].map(a=>'<div class="kpi '+a[2]+'"><b>'+esc(a[0])+'</b><span>'+esc(a[1])+'</span></div>').join("");
$("exec").innerHTML=esc(D.exec)+"<small>Read this first. Everything below is the evidence for it.</small>";
function cards(){$("cards").innerHTML=D.order.map(i=>{const m=D.markets[i];return '<button class="mc'+(i==sel?" on":"")+'" data-i="'+i+'"><div class="t"><span>'+esc(m.country)+'</span><span class="w '+(m.wave=="Wave 1"?"w1":"")+'">'+esc(m.wave||"")+' #'+m.rank+'</span></div><div class="v">US$'+f(m.value)+'M <small>'+esc(m.latest)+'</small></div><div class="y '+cl(m.yoy)+'">'+sg(m.yoy)+' vs last year</div>'+m.alerts.map(a=>'<span class="tag">'+esc(a.rule.replace("_"," "))+'</span>').join("")+'</button>'}).join("");
 document.querySelectorAll(".mc").forEach(b=>b.onclick=()=>{sel=b.dataset.i;cards();detail()})}
function detail(){const m=D.markets[sel],fc=m.fc||{};
 const stats=[["Latest month",m.latest+(m.behind?" ("+m.behind+" month behind the leader)":"")],["Imports","US$"+f(m.value)+"M"],["vs same month last year",'<span class="'+cl(m.yoy)+'">'+sg(m.yoy)+"</span>"],["Last 3 months vs last year",'<span class="'+cl(m.yoy3)+'">'+sg(m.yoy3)+"</span>"],
 ["Change vs previous month",sg(m.mom)+" (usual for this month: "+sg(m.usual)+")"],["Unit value","US$"+f(m.uv,2)+"/kg ("+sg(m.uvyoy)+" yoy)"],["Forecast for this month","US$"+f(fc.forecast_usd/1e6)+"M (range "+f(fc.forecast_p10/1e6,0)+" to "+f(fc.forecast_p90/1e6,0)+")"],
 ["Actual vs forecast",'<span class="'+cl(fc.error_pct)+'">'+sg(fc.error_pct)+"</span>"+(fc.outside_p10_p90?" (outside the range)":"")],["Model back-test error","WAPE "+f(fc.backtest_wape_pct)+"%"]];
 $("detail").innerHTML='<div class="detail"><div><h3>'+esc(m.country)+'</h3><div class="muted">Monthly imports, US$ million. The shaded band is the likely range of the forecast (10th to 90th percentile of past errors).</div><div class="chartwrap" id="cw"></div>'+
 '<div class="legend"><span><i style="background:#D9480F"></i>actual imports</span><span><i style="background:#B9AFA7"></i>same month a year earlier</span><span><i style="background:#2B1810"></i>forecast</span><span><i style="background:#F2B697"></i>forecast range</span><label><input type="checkbox" id="ly" '+(showLY?"checked":"")+'> show last year</label></div></div>'+
 '<div><dl>'+stats.map(s=>"<dt>"+s[0]+"</dt><dd>"+s[1]+"</dd>").join("")+'</dl><div class="commentary">'+esc(m.text)+'</div></div></div>';
 chart(m);$("ly").onchange=e=>{showLY=e.target.checked;chart(m)}}
function chart(m){const W=800,H=340,L=54,R=14,T=14,B=36,ser=m.series.slice(),fc=m.forecast,tip=$("tip");
 const periods=ser.map(d=>d[0]);fc.forEach(r=>{if(!periods.includes(r[0]))periods.push(r[0])});periods.sort((a,b)=>a-b);
 const val=new Map(ser.map(d=>[d[0],d[1]])),n=periods.length,x=i=>L+(W-L-R)*i/(n-1);
 const ly=p=>val.get(p-100)??null;let mx=0;periods.forEach(p=>{[val.get(p),ly(p)].forEach(v=>{if(v>mx)mx=v})});fc.forEach(r=>{if(r[3]>mx)mx=r[3]});mx*=1.1;
 const y=v=>T+(H-T-B)*(1-v/mx),ix=p=>periods.indexOf(p);let s='<svg viewBox="0 0 '+W+' '+H+'" width="100%" id="svg">';
 const step=Math.pow(10,Math.floor(Math.log10(mx)))*(mx/Math.pow(10,Math.floor(Math.log10(mx)))>5?2:1)*(mx/Math.pow(10,Math.floor(Math.log10(mx)))>2?1:.5);
 for(let v=0;v<=mx;v+=step){s+='<line x1="'+L+'" x2="'+(W-R)+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="#EEE8E3"/><text x="'+(L-8)+'" y="'+(y(v)+4)+'" text-anchor="end">'+f(v,0)+'</text>'}
 periods.forEach((p,i)=>{if(p%100==1||p%100==7)s+='<text x="'+x(i)+'" y="'+(H-12)+'" text-anchor="middle">'+MON[p%100-1]+" "+(String(Math.floor(p/100)).slice(2))+'</text>'});
 if(fc.length){const a=fc.map(r=>x(ix(r[0]))+","+y(r[3])).join(" "),b=fc.slice().reverse().map(r=>x(ix(r[0]))+","+y(r[2])).join(" ");s+='<polygon points="'+a+" "+b+'" fill="#F2B697" opacity=".55"/>'}
 const path=(get,col,w,dash)=>{let d="",open=false;periods.forEach((p,i)=>{const v=get(p);if(v==null){open=false;return}d+=(open?"L":"M")+x(i)+","+y(v);open=true});return d?'<path d="'+d+'" fill="none" stroke="'+col+'" stroke-width="'+w+'" '+(dash?'stroke-dasharray="5 5"':"")+' stroke-linejoin="round" stroke-linecap="round"/>':""};
 if(showLY)s+=path(ly,"#B9AFA7",2,true);s+=path(p=>val.get(p)??null,"#D9480F",3);
 if(fc.length){s+=path(p=>{const r=fc.find(q=>q[0]==p);return r?r[1]:null},"#2B1810",2,true);fc.forEach(r=>{s+='<path d="M'+x(ix(r[0]))+","+(y(r[1])-6)+" l6,6 l-6,6 l-6,-6z\" fill=\"#2B1810\"/>"})}
 periods.forEach((p,i)=>{const v=val.get(p);if(v!=null)s+='<circle cx="'+x(i)+'" cy="'+y(v)+'" r="3.5" fill="#D9480F"/>'});
 m.alerts.forEach(a=>{const p=periods.find(q=>ml(q)==a.month);if(p!=null&&val.get(p)!=null){const i=ix(p);s+='<circle cx="'+x(i)+'" cy="'+y(val.get(p))+'" r="9" fill="none" stroke="#B42318" stroke-width="2.5"/><text x="'+x(i)+'" y="'+(y(val.get(p))-15)+'" text-anchor="'+(x(i)>W-110?"end":"middle")+'" style="fill:#B42318;font-weight:700">'+esc(a.rule.replace("_"," "))+'</text>'}});
 s+='<line id="cur" y1="'+T+'" y2="'+(H-B)+'" stroke="#2B1810" stroke-opacity=".25" style="display:none"/></svg>';$("cw").innerHTML=s;
 const svg=$("svg"),cur=$("cur");svg.onmousemove=e=>{const r=svg.getBoundingClientRect(),px=(e.clientX-r.left)/r.width*W;let i=Math.round((px-L)/(W-L-R)*(n-1));i=Math.max(0,Math.min(n-1,i));const p=periods[i],v=val.get(p),l=ly(p),q=fc.find(z=>z[0]==p);
  cur.setAttribute("x1",x(i));cur.setAttribute("x2",x(i));cur.style.display="";let t="<b>"+ml(p)+"</b>";if(v!=null)t+="<br>Imports US$"+f(v)+"M"+(l?" ("+sg((v/l-1)*100)+" vs last year)":"");else t+="<br>no data yet";
  if(l!=null)t+="<br>Year earlier US$"+f(l)+"M";if(q)t+="<br>Forecast US$"+f(q[1])+"M (range "+f(q[2],0)+" to "+f(q[3],0)+")";tip.innerHTML=t;tip.style.display="block";const cr=$("cw").getBoundingClientRect();tip.style.left=(e.clientX-cr.left+14)+"px";tip.style.top=(e.clientY-cr.top-10)+"px";$("cw").appendChild(tip)};
 svg.onmouseleave=()=>{tip.style.display="none";cur.style.display="none"}}
function alerts(){const rows=[];D.order.forEach(i=>D.markets[i].alerts.forEach(a=>rows.push({m:D.markets[i].country,iso:i,rule:a.rule,month:a.month,value:a.value,thr:a.threshold})));
 const rs=["ALL",...new Set(rows.map(r=>r.rule))];$("pills").innerHTML=rs.map(r=>'<button class="pill '+(r==rule?"on":"")+'" data-r="'+r+'">'+(r=="ALL"?"All alerts":r.replace("_"," "))+"</button>").join("");
 document.querySelectorAll(".pill").forEach(b=>b.onclick=()=>{rule=b.dataset.r;alerts()});
 let sh=rows.filter(r=>rule=="ALL"||r.rule==rule);sh.sort((a,b)=>{const A=a[sortKey],B=b[sortKey];return (A>B?1:A<B?-1:0)*sortDir});
 const th=(l,kk)=>'<th data-k="'+kk+'">'+l+(sortKey==kk?(sortDir>0?" ▲":" ▼"):"")+"</th>";
 $("alerts").innerHTML="<tr>"+th("Market","m")+th("Rule","rule")+th("Month","month")+th("Value","value")+th("Threshold","thr")+"<th>What it means</th></tr>"+(sh.map(r=>'<tr style="cursor:pointer" data-i="'+r.iso+'"><td><b>'+esc(r.m)+"</b></td><td>"+esc(r.rule.replace("_"," "))+"</td><td>"+esc(r.month)+"</td><td>"+f(r.value)+"</td><td>"+f(r.thr)+'</td><td class="muted">'+esc(D.rules[r.rule]||"")+"</td></tr>").join("")||'<tr><td colspan="6">No alerts in this run.</td></tr>');
 document.querySelectorAll("#alerts th[data-k]").forEach(h=>h.onclick=()=>{if(sortKey==h.dataset.k)sortDir*=-1;else{sortKey=h.dataset.k;sortDir=1}alerts()});
 document.querySelectorAll("#alerts tr[data-i]").forEach(r=>r.onclick=()=>{sel=r.dataset.i;cards();detail();window.scrollTo({top:document.getElementById("cards").offsetTop-10,behavior:"smooth"})})}
function news(){if(!D.news)return;$("newsec").style.display="";if(D.news.window)$("newswin").textContent="(window "+D.news.window.since+" to "+D.news.window.until+", sources checked)";
 $("news").innerHTML=D.news.items.map(e=>'<div class="ev"><b><span class="risk '+esc(e.risk)+'">'+esc(e.risk)+"</span>"+esc(e.country)+" · "+esc(e.date&&e.date!="unknown"?e.date:"date not given")+"</b><p>"+esc(e.headline)+'</p><p class="muted">'+esc(e.why_it_matters)+'</p><p><a href="'+esc(e.source_url)+'" target="_blank" rel="noopener">Source</a></p></div>').join("")||'<div class="card">No relevant events found.</div>'}
$("foot").innerHTML='Built from the files in this folder: <a href="report.html">report.html</a>, <a href="report.md">report.md</a>, <a href="alerts.csv">alerts.csv</a>, <a href="facts.json">facts.json</a>, <a href="run_log.json">run_log.json</a>. Alerts come from fixed rules in <code>pipeline/config.json</code>; the forecast ranges come from the model’s back-test errors. Alerts say "go and look", not "the house is on fire". Ranks and waves come from the current decision file (<code>data/processed/decision_before_after.csv</code>); the commentary was written on the run date.';
cards();detail();alerts();news();
</script></body></html>"""


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python pipeline/make_dashboard.py pipeline/runs/<run folder>")
    print("wrote", make_dashboard(sys.argv[1]))
