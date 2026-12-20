#!/usr/bin/env bash
set -euo pipefail

export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:/usr/sbin:/sbin:/usr/bin:/bin"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WB_HOME="${WARRENBOT_HOME:-$HOME/.warrenbotfett}"
LAUNCH_AGENTS_DIR="$HOME/Library/LaunchAgents"
PLIST_DEST="$LAUNCH_AGENTS_DIR/com.warrenbotfett.pulse.plist"

echo "==> Setting up WarrenBOTfett v2 on Mac Mini (SOPS + age secrets)"
echo "    Repo: $REPO_DIR"
echo "    Persistent State Home: $WB_HOME"

for pkg in uv sops age git-lfs; do
  if ! command -v "$pkg" >/dev/null 2>&1; then
    brew install "$pkg"
  fi
done
git lfs install

mkdir -p "$WB_HOME" "$WB_HOME/logs" "$LAUNCH_AGENTS_DIR"
chmod 700 "$WB_HOME"
rm -f "$WB_HOME/.env"

if [ -f "$WB_HOME/age-key.txt" ]; then
  chmod 600 "$WB_HOME/age-key.txt"
  echo "==> Found age private key at $WB_HOME/age-key.txt (chmod 600)."
else
  echo "==> Note: Place your SOPS age private key at $WB_HOME/age-key.txt (chmod 600)."
fi

cd "$REPO_DIR"
uv sync
uv run --no-sync warrenbot init

sed \
  -e "s|__REPO_DIR__|$REPO_DIR|g" \
  -e "s|__USER_HOME__|$HOME|g" \
  "$REPO_DIR/deploy/com.warrenbotfett.pulse.plist" > "$PLIST_DEST"

DOMAIN="user/$(id -u)"
if launchctl print "gui/$(id -u)" >/dev/null 2>&1; then
  DOMAIN="gui/$(id -u)"
fi

launchctl bootout "$DOMAIN/com.warrenbotfett.pulse" 2>/dev/null || true
launchctl bootstrap "$DOMAIN" "$PLIST_DEST"

echo ""
echo "==> Installed & started macOS launchd daemon: com.warrenbotfett.pulse ($DOMAIN, 60s interval)"
echo "==> Verify SOPS decryption & status with:"
echo "    uv run warrenbot secrets check"
echo "    uv run warrenbot status"
