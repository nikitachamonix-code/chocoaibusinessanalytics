"""Pull extra variables: World Bank annual indicators and FRED global cocoa price (monthly).
No keys needed. Raw files go to data/raw/extras/. Pull dates are written to data/raw/extras/pull_dates.json.
"""
import io, json, datetime as dt
from pathlib import Path
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "raw" / "extras"
OUT.mkdir(parents=True, exist_ok=True)

WB = {
    "NY.GDP.MKTP.CD": "gdp_usd",
    "NY.GDP.PCAP.CD": "gdp_pc_usd",
    "SP.POP.TOTL": "population",
    "FP.CPI.TOTL.ZG": "inflation_pct",
    "NY.GDP.MKTP.KD.ZG": "gdp_growth_pct",
    "NE.IMP.GNFS.ZS": "imports_pct_gdp",
    "PA.NUS.FCRF": "fx_lcu_per_usd",
    "LP.LPI.OVRL.XQ": "logistics_index",
    "TM.TAX.MRCH.SM.AR.ZS": "mean_tariff_pct",
}


def wb_indicator(code):
    rows, page = [], 1
    while True:
        r = requests.get(f"https://api.worldbank.org/v2/country/all/indicator/{code}",
                         params=dict(format="json", per_page=20000, date="2018:2026", page=page), timeout=120)
        r.raise_for_status()
        meta, data = r.json()[0], r.json()[1] or []
        rows += [dict(iso3=d["countryiso3code"], year=int(d["date"]), value=d["value"]) for d in data if d["countryiso3code"]]
        if page >= meta["pages"]:
            break
        page += 1
    return pd.DataFrame(rows)


def main():
    pulled = {}
    frames = []
    for code, name in WB.items():
        try:
            df = wb_indicator(code).rename(columns={"value": name})
            frames.append(df.set_index(["iso3", "year"])[name])
            pulled[name] = dict(source=f"World Bank {code}", rows=int(df[name].notna().sum()),
                                pulled=dt.date.today().isoformat())
            print(name, df[name].notna().sum(), flush=True)
        except Exception as e:  # keep going, report in quality report
            pulled[name] = dict(source=f"World Bank {code}", error=str(e))
            print(name, "FAILED", e, flush=True)
    wb = pd.concat(frames, axis=1).reset_index()
    wb.to_csv(OUT / "worldbank_annual.csv", index=False)

    r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": "PCOCOUSDM"},
                     headers={"User-Agent": "Mozilla/5.0 (research-script)"}, timeout=60)
    r.raise_for_status()
    (OUT / "fred_PCOCOUSDM.csv").write_text(r.text)
    pulled["cocoa_price"] = dict(source="FRED PCOCOUSDM", rows=len(r.text.splitlines()) - 1,
                                 pulled=dt.date.today().isoformat())
    (OUT / "pull_dates.json").write_text(json.dumps(pulled, indent=2))
    print("done")


if __name__ == "__main__":
    main()
