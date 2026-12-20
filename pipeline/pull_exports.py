"""Annual HS 1806 exports (flow X, partner World) per reporter, 2021-2025, for the producer / re-export check."""
import json, time, datetime as dt
from pathlib import Path
import requests
from pull_comtrade import load_key

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "raw" / "comtrade_exports"
OUT.mkdir(parents=True, exist_ok=True)
URL = "https://comtradeapi.un.org/data/v1/get/C/A/HS"

key = load_key()
for year in range(2021, 2026):
    f = OUT / f"{year}.json"
    if f.exists():
        continue
    params = dict(period=year, partnerCode=0, partner2Code=0, motCode=0, customsCode="C00",
                  cmdCode=1806, flowCode="X", includeDesc="true")
    for i in range(5):
        r = requests.get(URL, params=params, headers={"Ocp-Apim-Subscription-Key": key}, timeout=120)
        if r.status_code == 200:
            break
        time.sleep(20 * (i + 1))
    r.raise_for_status()
    d = r.json()
    d["_pulled_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    f.write_text(json.dumps(d))
    print(year, d.get("count"), flush=True)
    time.sleep(3)
