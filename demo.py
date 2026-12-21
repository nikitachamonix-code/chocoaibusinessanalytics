#!/usr/bin/env python3
"""One-command demo for examiners. No account, no API key, about a minute the first time.

  python3 demo.py          set up a private environment (first time only), run the offline pipeline demo, open the dashboard
  python3 demo.py --real   just open the dashboard of the saved real run (20 Dec 2026, real AI text), nothing is installed or run
  python3 demo.py --live   LIVE data: re-pull the latest months from the UN Comtrade API (needs a free Comtrade key), no AI call

On Windows use:  py demo.py
"""
import argparse, os, subprocess, sys, venv, webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def open_page(path):
    print("\nOpening:", path)
    if not webbrowser.open(path.as_uri()):
        print("Could not open a browser automatically. Open this file by hand:", path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--real", action="store_true", help="open the saved real run's dashboard without installing or running anything")
    ap.add_argument("--live", action="store_true", help="re-pull live data from UN Comtrade (needs COMTRADE_API_KEY), template text, no AI call")
    args = ap.parse_args()
    if args.real:
        return open_page(ROOT / "pipeline" / "runs" / "202612" / "dashboard.html")
    if args.live and not (os.environ.get("COMTRADE_API_KEY") or (Path.home() / ".config" / "hs1806" / ".env").exists()):
        sys.exit("--live needs a free UN Comtrade key.\n  1. Register at https://comtradeplus.un.org and create a free key (Subscriptions).\n"
                 "  2. Run:  COMTRADE_API_KEY=your_key python3 demo.py --live      (Windows PowerShell:  $env:COMTRADE_API_KEY='your_key'; py demo.py --live)")
    if sys.version_info < (3, 10):
        sys.exit("Python 3.10 or newer is needed (you have %d.%d). Install it from python.org, or just run: python3 demo.py --real" % sys.version_info[:2])
    env = ROOT / ".venv"
    py = env / ("Scripts/python.exe" if sys.platform.startswith("win") else "bin/python")
    if not py.exists():
        print("1/3 Creating a private Python environment in .venv (first time only)...")
        venv.EnvBuilder(with_pip=True).create(env)
        print("2/3 Installing the packages from requirements.txt (about a minute)...")
        subprocess.check_call([str(py), "-m", "pip", "install", "-q", "-r", str(ROOT / "requirements.txt")])
    else:
        print("1/3 Environment found (.venv).")
    if args.live:
        print("3/3 Running the pipeline with LIVE data from UN Comtrade (a few calls, about a minute), template text, no AI call...\n")
        run = "live"; extra = ["--manual", "--no-llm"]
    else:
        print("3/3 Running the pipeline offline: saved data, template text, no keys needed (about 15 seconds)...\n")
        run = "demo"; extra = ["--manual", "--no-llm", "--no-refresh"]
    subprocess.check_call([str(py), str(ROOT / "pipeline" / "run_pipeline.py"), *extra, "--run-month", run], cwd=ROOT)
    open_page(ROOT / "pipeline" / "runs" / run / "dashboard.html")
    print("\nAlso in that folder: report.html, report.md, alerts.csv, facts.json, run_log.json.")
    print("The real run with AI-written text is in pipeline/runs/202612/ (open its dashboard.html, or run: python3 demo.py --real).")


if __name__ == "__main__":
    main()
