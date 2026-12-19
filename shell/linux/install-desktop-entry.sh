#!/usr/bin/env bash
# Install an application-menu entry AND a desktop shortcut for this checkout.
# Works when the checkout is on an NTFS/Windows drive: the launcher runs through
# /bin/bash, so run.sh itself does not need an executable bit on that filesystem.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$APPS"

# The desktop directory can be localized (for example ~/桌面). Prefer the
# XDG helper/configuration; TLH_STRATA_DESKTOP_DIR overrides it for tests or
# unusual desktop setups.
DESKTOP_DIR="${TLH_STRATA_DESKTOP_DIR:-}"
if [ -z "$DESKTOP_DIR" ] && command -v xdg-user-dir >/dev/null 2>&1; then
  DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || true)"
  if [ "$DESKTOP_DIR" = "$HOME" ] || [ "$DESKTOP_DIR" = "/" ]; then DESKTOP_DIR=""; fi
fi
if [ -z "$DESKTOP_DIR" ]; then
  CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
  if [ -f "$CONFIG_HOME/user-dirs.dirs" ]; then
    DESKTOP_DIR="$(sed -n 's/^XDG_DESKTOP_DIR="\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' "$CONFIG_HOME/user-dirs.dirs" | head -n 1)"
    DESKTOP_DIR="${DESKTOP_DIR/\$HOME/$HOME}"
  fi
fi
DESKTOP_DIR="${DESKTOP_DIR:-$HOME/Desktop}"
mkdir -p "$DESKTOP_DIR"

# Desktop Entry Exec quoting: escape backslashes/quotes; %% is a literal %.
QUOTED="$(printf '%s' "$HERE/run.sh" | sed 's/\\/\\\\/g; s/"/\\"/g; s/%/%%/g')"

write_entry() {
  local target="$1"
  cat > "$target" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=TLH-strata
Comment=本地对话 · Strata 引擎
Exec=/bin/bash "$QUOTED"
Path=$ROOT
Icon=$HERE/assets/TLH-strata.png
Terminal=false
Categories=Utility;
StartupNotify=true
StartupWMClass=tlh-strata
EOF
  chmod +x "$target" 2>/dev/null || true
}

APP_ENTRY="$APPS/tlh-strata.desktop"
DESKTOP_ENTRY="$DESKTOP_DIR/tlh-strata.desktop"
write_entry "$APP_ENTRY"
write_entry "$DESKTOP_ENTRY"

# GNOME may otherwise show "Untrusted application launcher" for a newly written
# desktop file. Newer GNOME versions may still ask once; "Allow Launching" is OK.
if [ "$DESKTOP_ENTRY" != "$APP_ENTRY" ] && command -v gio >/dev/null 2>&1; then
  gio set "$DESKTOP_ENTRY" metadata::trusted true >/dev/null 2>&1 || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APPS" >/dev/null 2>&1 || true
fi
echo "Application menu entry: $APP_ENTRY"
echo "Desktop shortcut:       $DESKTOP_ENTRY"
echo "Next: double-click TLH-strata on the desktop, or run: bash \"$HERE/run.sh\""
