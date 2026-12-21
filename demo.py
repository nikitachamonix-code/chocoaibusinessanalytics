#!/usr/bin/env python3
"""One-command demo for examiners. No account, no API key, about a minute the first time.

  python3 demo.py          set up a private environment (first time only), run the offline pipeline demo, open the dashboard
  python3 demo.py --real   just open the dashboard of the saved real run (20 Dec 2026, real AI text), nothing is installed or run

On Windows use:  py demo.py
"""
import argparse, subprocess, sys, venv, webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def open_page(path):
    print("\nOpening:", path)
    if not webbrowser.open(path.as_uri()):
        print("Could not open a browser automatically. Open this file by hand:", path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--real", action="store_true", help="open the saved real run's dashboard without installing or running anything")
    args = ap.parse_args()
    if args.real:
        return open_page(ROOT / "pipeline" / "runs" / "202612" / "dashboard.html")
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
    print("3/3 Running the pipeline offline: saved data, template text, no keys needed (about 15 seconds)...\n")
    subprocess.check_call([str(py), str(ROOT / "pipeline" / "run_pipeline.py"), "--manual", "--no-llm", "--no-refresh", "--run-month", "demo"], cwd=ROOT)
    open_page(ROOT / "pipeline" / "runs" / "demo" / "dashboard.html")
    print("\nAlso in that folder: report.html, report.md, alerts.csv, facts.json, run_log.json.")
    print("The real run with AI-written text is in pipeline/runs/202612/ (open its dashboard.html, or run: python3 demo.py --real).")


if __name__ == "__main__":
    main()
