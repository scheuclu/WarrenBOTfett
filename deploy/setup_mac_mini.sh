#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WB_HOME="${WARRENBOT_HOME:-$HOME/.warrenbotfett}"
LAUNCH_AGENTS_DIR="$HOME/Library/LaunchAgents"
PLIST_DEST="$LAUNCH_AGENTS_DIR/com.warrenbotfett.pulse.plist"

echo "==> Setting up WarrenBOTfett v2 on Mac Mini"
echo "    Repo: $REPO_DIR"
echo "    Persistent State Home: $WB_HOME"

mkdir -p "$WB_HOME" "$WB_HOME/logs" "$LAUNCH_AGENTS_DIR"
chmod 700 "$WB_HOME"

if [ ! -f "$WB_HOME/.env" ]; then
  cp "$REPO_DIR/.env.example" "$WB_HOME/.env"
  chmod 600 "$WB_HOME/.env"
  echo "==> Created $WB_HOME/.env (chmod 600). Fill in your Trading 212 API Key/Secret and GEMINI_API_KEY!"
else
  chmod 600 "$WB_HOME/.env"
  echo "==> Existing $WB_HOME/.env found (permissions verified 600)."
fi

cd "$REPO_DIR"
uv sync
uv run --no-sync warrenbot init

sed \
  -e "s|__REPO_DIR__|$REPO_DIR|g" \
  -e "s|__USER_HOME__|$HOME|g" \
  "$REPO_DIR/deploy/com.warrenbotfett.pulse.plist" > "$PLIST_DEST"

launchctl bootout "gui/$(id -u)/com.warrenbotfett.pulse" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST_DEST"
launchctl enable "gui/$(id -u)/com.warrenbotfett.pulse"

echo ""
echo "==> Installed & started macOS launchd daemon: com.warrenbotfett.pulse (60s interval)"
echo "==> Recommended Mac Mini power settings (run once with sudo):"
echo "    sudo pmset -a sleep 0 disksleep 0 autorestart 1"
echo "==> Verify status anytime with:"
echo "    uv run warrenbot status"
