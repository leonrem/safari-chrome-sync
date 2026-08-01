#!/bin/bash
# Install the tab snapshotter as a background launchd job.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="/usr/bin/python3"
LABEL="com.safari-chrome-sync"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

if [ ! -x "$PYTHON" ]; then
    echo "Expected system Python at $PYTHON. Install the Xcode Command Line Tools:"
    echo "  xcode-select --install"
    exit 1
fi

mkdir -p "$HOME/Library/LaunchAgents" "$REPO/data"

sed -e "s|__PYTHON__|$PYTHON|g" -e "s|__REPO__|$REPO|g" \
    "$REPO/launchd/$LABEL.plist.template" > "$PLIST"

# bootout is expected to fail on a first install; the job is not loaded yet.
launchctl bootout "gui/$UID/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$UID" "$PLIST"

echo "Installed $LABEL (snapshots every 30 minutes)."
echo
echo "First run will prompt macOS to allow controlling Safari and Chrome."
echo "Approve it, or the snapshots will stay empty."
echo
echo "  Status:    launchctl print gui/$UID/$LABEL | head -20"
echo "  Logs:      tail -f $REPO/data/sync.log"
echo "  Uninstall: ./uninstall.sh"
