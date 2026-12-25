#!/bin/bash
# Stop PortoGraph and remove the login item created by install-autostart.sh.
#   bash scripts/mac/uninstall-autostart.sh
set -euo pipefail

LABEL="com.portograph.ai"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

[ "$(uname)" = "Darwin" ] || { echo "This script is for macOS."; exit 1; }
cd "$ROOT"
"$ROOT/.venv/bin/python" -m app.run --stop || true
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
if [ -f "$PLIST" ]; then
  rm "$PLIST"
  echo "Removed. PortoGraph will no longer start when you log in."
else
  echo "Autostart was not installed."
fi
