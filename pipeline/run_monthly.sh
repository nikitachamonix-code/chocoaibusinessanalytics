#!/bin/sh
# Monthly job: market monitor, then the news task. Used by the LaunchAgent (see install_launchd.sh). Logs to pipeline/runs/monthly.log.
# `--check` only prints what would run. The Claude CLI is found automatically if CLAUDE_BIN is not set: the newest copy bundled with the Claude desktop app.
REPO="$(cd "$(dirname "$0")/.." && pwd)"
if [ -z "$CLAUDE_BIN" ]; then
  CLAUDE_BIN="$(ls -d "$HOME"/Library/Application\ Support/Claude/claude-code/*/*/claude.app/Contents/MacOS/claude 2>/dev/null | sort -V | tail -1)"
  [ -z "$CLAUDE_BIN" ] && CLAUDE_BIN="$(command -v claude)"
fi
export CLAUDE_BIN
cd "$REPO" || exit 1
if [ "$1" = "--check" ]; then
  echo "repo=$REPO"; echo "claude=$CLAUDE_BIN exists=$([ -x "$CLAUDE_BIN" ] && echo yes || echo NO)"
  echo "python=$(.venv/bin/python -c 'import pandas, requests; print("ok")' 2>&1 | tail -1)"
  echo "comtrade_key=$([ -f "$HOME/.config/hs1806/.env" ] && echo file_present || echo MISSING)"
  exit 0
fi
{
  echo "=== monthly run $(date) ==="
  .venv/bin/python pipeline/run_pipeline.py && .venv/bin/python pipeline/run_news.py
  echo "exit=$? at $(date)"
} >> pipeline/runs/monthly.log 2>&1
