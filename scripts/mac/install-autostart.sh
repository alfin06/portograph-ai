#!/bin/bash
# Start PortoGraph (bot + worker + dashboard) automatically when you log in to this Mac,
# and restart it if it crashes. No admin rights needed: it runs as you, while logged in.
#
#   bash scripts/mac/install-autostart.sh      # install and start now
set -euo pipefail

LABEL="com.portograph.ai"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="$ROOT/.venv/bin/python"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"

[ "$(uname)" = "Darwin" ] || { echo "This script is for macOS. On Windows use scripts\\windows\\install-autostart.ps1."; exit 1; }
[ -x "$PY" ] || { echo "No virtual environment at $ROOT/.venv - create it first (see README)."; exit 1; }
[ -f "$ROOT/.env" ] || { echo "No .env in $ROOT - copy it there first."; exit 1; }
case "$ROOT/" in
  "$HOME/Desktop/"*|"$HOME/Documents/"*|"$HOME/Downloads/"*)
    echo "macOS stops background apps from reading Desktop, Documents and Downloads."
    echo "Move the project somewhere else, e.g. $HOME/portograph-ai, recreate .venv there and run this again."
    exit 1 ;;
esac

cd "$ROOT"
mkdir -p "$HOME/Library/LaunchAgents" logs
chmod 600 .env                 # only your account can read the bot token,
chmod 700 database logs        # the portfolio and the logs

# Stop a running copy first, so the new one isn't refused as a second copy
"$PY" -m app.run --stop
for _ in $(seq 1 40); do
  "$PY" -m app.run --status | grep -q "not running" && break
  sleep 1
done
launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true

"$PY" - "$LABEL" "$ROOT" "$PY" "$PLIST" <<'PYEOF'
import plistlib, sys
label, root, py, path = sys.argv[1:]
with open(path, "wb") as f:
    plistlib.dump({
        "Label": label,
        "ProgramArguments": [py, "-m", "app.run"],
        "WorkingDirectory": root,
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},   # restart after a crash, not after --stop
        "ThrottleInterval": 60,
        "ExitTimeOut": 60,                        # time to stop the three processes cleanly
        "StandardOutPath": "/dev/null",           # the app writes its own logs
        "StandardErrorPath": root + "/logs/launchd.log",
    }, f)
PYEOF

# launchd can need a moment to let go of the old copy
for try in 1 2 3 4 5; do
  if launchctl bootstrap "$DOMAIN" "$PLIST"; then break; fi
  [ "$try" = 5 ] && { echo "macOS would not load $PLIST"; exit 1; }
  sleep 2
done

echo "Installed: PortoGraph starts when you log in. Logs: $ROOT/logs"
for _ in $(seq 1 20); do
  STATUS="$("$PY" -m app.run --status)"
  case "$STATUS" in *"not running"*) sleep 1 ;; *) echo "$STATUS"; exit 0 ;; esac
done
echo "It has not started yet. Look in $ROOT/logs/launchd.log and $ROOT/logs/run.log"
exit 1
