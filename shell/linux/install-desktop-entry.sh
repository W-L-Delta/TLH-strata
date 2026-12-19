#!/usr/bin/env bash
# Install a per-user .desktop launcher for this checkout (idempotent).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$APPS"
DESKTOP="$APPS/tlh-strata.desktop"
# Quote Exec for paths containing spaces per the desktop-entry spec.
QUOTED="$(printf '%s' "$HERE/run.sh" | sed 's/\\/\\\\/g; s/"/\\"/g')"
cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=TLH-strata
Comment=本地对话 · Strata 引擎
Exec="$QUOTED"
Path=$ROOT
Icon=$HERE/assets/TLH-strata.png
Terminal=false
Categories=Utility;Network;
StartupNotify=true
StartupWMClass=tlh-strata
EOF
chmod +x "$HERE/run.sh" "$HERE/tlh_strata_shell.py" "$DESKTOP" 2>/dev/null || true
echo "Installed: $DESKTOP"
