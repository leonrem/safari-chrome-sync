#!/bin/bash
# Remove the launchd job. Snapshot data in data/ is left alone.
set -euo pipefail

LABEL="com.safari-chrome-sync"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

launchctl bootout "gui/$UID/$LABEL" 2>/dev/null || true
rm -f "$PLIST"

echo "Removed $LABEL. Your snapshots in data/ were not deleted."
