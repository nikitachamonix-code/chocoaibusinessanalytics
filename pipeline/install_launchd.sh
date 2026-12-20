#!/bin/sh
# Monthly LaunchAgent (07:00 on the 5th, after Comtrade posts the latest month). Prints the plist; installs ONLY with --enable. Remove with --disable.
# Why launchd and not cron: tested on 2026-12-20, `claude -p` could not read its login from cron ("Not logged in") but works from a LaunchAgent.
# Needs: this folder must be permanent (the job runs from here), a .venv in it, ~/.config/hs1806/.env, and the Claude CLI logged in.
REPO="$(cd "$(dirname "$0")/.." && pwd)"
LABEL=com.hs1806.monthly-monitor
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
UIDN="$(id -u)"
PL=$(cat <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>/bin/sh</string><string>$REPO/pipeline/run_monthly.sh</string></array>
  <key>StartCalendarInterval</key><dict><key>Day</key><integer>5</integer><key>Hour</key><integer>7</integer><key>Minute</key><integer>0</integer></dict>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>/usr/bin:/bin</string></dict>
</dict></plist>
EOF
)
case "$1" in
  --enable)  sh "$REPO/pipeline/run_monthly.sh" --check || exit 1
             mkdir -p "$HOME/Library/LaunchAgents"; echo "$PL" > "$PLIST"
             launchctl bootout "gui/$UIDN/$LABEL" 2>/dev/null; launchctl bootstrap "gui/$UIDN" "$PLIST" && echo "Installed $LABEL (monthly, day 5, 07:00). A Mac that is asleep runs it on wake; a Mac that is off skips that month." ;;
  --disable) launchctl bootout "gui/$UIDN/$LABEL" 2>/dev/null; rm -f "$PLIST"; echo "Removed $LABEL" ;;
  *) echo "$PL"; echo; echo "Not installed. Use --enable / --disable." ;;
esac
