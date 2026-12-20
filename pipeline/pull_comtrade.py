"""Pull monthly HS 1806 imports (flow M, partner World) for all reporters from UN Comtrade.

One call per month; raw JSON cached in data/raw/comtrade/<period>.json.
Key is read from env COMTRADE_API_KEY (or ~/.config/hs1806/.env). Never printed.
Usage: python pipeline/pull_comtrade.py [START_YYYYMM] [END_YYYYMM] [--refresh]
"""
import json, os, sys, time, datetime as dt
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "comtrade"
URL = "https://comtradeapi.un.org/data/v1/get/C/M/HS"


def load_key():
    k = os.environ.get("COMTRADE_API_KEY")
    if not k:
        env = Path.home() / ".config" / "hs1806" / ".env"
        if env.exists():
            for line in env.read_text().splitlines():
                if line.startswith("COMTRADE_API_KEY="):
                    k = line.split("=", 1)[1].strip()
    if not k:
        sys.exit("COMTRADE_API_KEY not set")
    return k


def periods(start, end):
    y, m = divmod(start, 100)
    while y * 100 + m <= end:
        yield y * 100 + m
        m += 1
        if m == 13:
            y, m = y + 1, 1


def pull(period, key, tries=5):
    params = dict(period=period, partnerCode=0, partner2Code=0, motCode=0, customsCode="C00",
                  cmdCode=1806, flowCode="M", includeDesc="true")
    for i in range(tries):
        r = requests.get(URL, params=params, headers={"Ocp-Apim-Subscription-Key": key}, timeout=120)
        if r.status_code == 200:
            return r.json()
        if r.status_code == 429:
            time.sleep(30 * (i + 1))
            continue
        time.sleep(5 * (i + 1))
    raise RuntimeError(f"period {period}: last status {r.status_code}")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    refresh = "--refresh" in sys.argv
    start = int(args[0]) if args else 202101
    end = int(args[1]) if len(args) > 1 else 202611
    RAW.mkdir(parents=True, exist_ok=True)
    key = load_key()
    for p in periods(start, end):
        f = RAW / f"{p}.json"
        if f.exists() and not refresh:
            continue
        d = pull(p, key)
        d["_pulled_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        f.write_text(json.dumps(d))
        print(p, d.get("count"), flush=True)
        time.sleep(2)


if __name__ == "__main__":
    main()
