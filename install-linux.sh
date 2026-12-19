#!/usr/bin/env bash
# TLH-strata one-shot installer for the real Linux machine (w-l-delta).
#
# Run on Linux (the file itself is on the shared WinD mount):
#     bash /home/w-l-delta/WinD/TLH-strata/install-linux.sh
#
# Optional:
#     --check-only   only inspect the environment / required offline files
#     --skip-start   install + provision Strata, but do not open the app at the end
#
# What it does:
#   1. checks/installs the GTK3 + WebKit2 GI bindings if they are missing;
#   2. installs the official Strata Terminal from the local signed offline feed;
#   3. copies TLH-strata to ~/TLH-strata (a real Linux filesystem);
#   4. copies the existing Windows Strata models/packs (the tested Qwen4 UD-IQ4_XS)
#      to ~/.local/share/strata/data;
#   5. lets the Linux Strata validate the copied models, then provisions its
#      Linux q4-lite engine from the local feed and starts Strata on 8091;
#   6. installs the local app-menu entry and desktop shortcut, then opens the
#      installed GTK app.
#
# After it returns, the app, Strata, models, engines, data and shortcuts all live
# on Linux storage. The WinD copy is only the installation source. A diagnostic
# log is written locally and copied to D:/tlh-strata-install-last.log for the
# developer to inspect; that diagnostic copy is not used by the installed app.
set -Eeuo pipefail
umask 022

SOURCE_REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
HOME_DIR="${HOME:?HOME is not set}"
DATA_ROOT="${XDG_DATA_HOME:-$HOME_DIR/.local/share}"
INSTALL_DIR="${TLH_STRATA_INSTALL_DIR:-$HOME_DIR/TLH-strata}"
APP_DATA="${TLH_STRATA_APP_DATA:-$DATA_ROOT/tlh-strata}"
STRATA_HOME="${STRATA_DATA_DIR:-$DATA_ROOT/strata}"
WIN_ROOT="${TLH_STRATA_WIN_ROOT:-/home/w-l-delta/WinD}"
PAYLOAD="${TLH_STRATA_PAYLOAD:-$WIN_ROOT/StrataLinux/release}"
SOURCE_MODELS="${TLH_STRATA_MODEL_SOURCE:-$WIN_ROOT/Strata/data}"
MODEL_DEST="$STRATA_HOME/data"
LOG_LOCAL="${TLH_STRATA_INSTALL_LOG:-$HOME_DIR/tlh-strata-install-last.log}"
LOG_WIN="${TLH_STRATA_WIN_LOG:-$WIN_ROOT/tlh-strata-install-last.log}"
CHECK_ONLY=0
SKIP_START=0
FEED_PID=""

for arg in "$@"; do
  case "$arg" in
    --check-only) CHECK_ONLY=1 ;;
    --skip-start) SKIP_START=1 ;;
    -h|--help)
      awk 'NR > 1 && /^set -Eeuo pipefail$/ { exit } NR > 1 { print }' "$0"
      exit 0 ;;
    *) echo "Unknown option: $arg (try --help)" >&2; exit 2 ;;
  esac
done

mkdir -p "$HOME_DIR"
: > "$LOG_LOCAL"
# Show the log live while retaining it for error diagnosis.
exec > >(tee -a "$LOG_LOCAL") 2>&1

STEP="startup"
log() { printf '[%s] [%s] %s\n' "$(date '+%F %T')" "$STEP" "$*"; }
die() { log "ERROR: $*"; exit 1; }
on_error() {
  local rc=$? line="$1" cmd="${2:-}"
  log "ERROR: command failed (exit $rc) at line $line: $cmd"
}
trap 'on_error "$LINENO" "$BASH_COMMAND"' ERR

stop_feed() {
  if [ -n "${FEED_PID:-}" ]; then
    kill "$FEED_PID" >/dev/null 2>&1 || true
    wait "$FEED_PID" >/dev/null 2>&1 || true
    FEED_PID=""
    log "local offline HTTP feed stopped"
  fi
}
on_exit() {
  local rc=$?
  trap - ERR EXIT
  set +e
  stop_feed
  if [ "$rc" -eq 0 ]; then
    log "===== SUCCESS (exit 0) ====="
  else
    log "===== FAILED (exit $rc) — send the log file for diagnosis ====="
  fi
  log "local log: $LOG_LOCAL"
  if [ -d "$WIN_ROOT" ] && [ "$LOG_LOCAL" != "$LOG_WIN" ]; then
    if cp -f "$LOG_LOCAL" "$LOG_WIN" 2>/dev/null; then
      log "Windows-readable copy: D:\\tlh-strata-install-last.log"
    else
      log "could not copy log to WinD; keep the local log above"
    fi
  fi
  exit "$rc"
}
trap on_exit EXIT

log "TLH-strata one-shot Linux installer"
log "source repo: $SOURCE_REPO"
log "requested install: $INSTALL_DIR"
log "user=$(id -un) uid=$(id -u) home=$HOME_DIR"
log "date=$(date -Is) kernel=$(uname -srm)"
log "WIN_ROOT=$WIN_ROOT"
log "PAYLOAD=$PAYLOAD"
log "SOURCE_MODELS=$SOURCE_MODELS"
log "DATA_ROOT=$DATA_ROOT"

STEP="preflight"
if [ -z "${HOME:-}" ]; then die "HOME is empty"; fi
if [ "$(id -u)" -eq 0 ]; then die "Run this as the desktop user, not with sudo/root."; fi
if [ ! -d "$WIN_ROOT" ]; then
  shopt -s nullglob
  for candidate in "$HOME_DIR/WinD" /mnt/WinD /media/*/WinD /run/media/*/WinD; do
    if [ -d "$candidate/StrataLinux/release" ]; then
      WIN_ROOT="$candidate"
      PAYLOAD="${TLH_STRATA_PAYLOAD:-$WIN_ROOT/StrataLinux/release}"
      SOURCE_MODELS="${TLH_STRATA_MODEL_SOURCE:-$WIN_ROOT/Strata/data}"
      LOG_WIN="${TLH_STRATA_WIN_LOG:-$WIN_ROOT/tlh-strata-install-last.log}"
      break
    fi
  done
  shopt -u nullglob
fi
[ -d "$WIN_ROOT" ] || die "Windows D: mount not found. Expected /home/w-l-delta/WinD (set TLH_STRATA_WIN_ROOT to override)."
[ -f "$SOURCE_REPO/tlh_strata/app.py" ] || die "install-linux.sh must run from the TLH-strata checkout."
for command_name in python3 sh tar tee du df cp mv rm mkdir chmod dirname; do
  command -v "$command_name" >/dev/null 2>&1 || die "required command not found: $command_name"
done
if ! command -v curl >/dev/null 2>&1 && ! command -v wget >/dev/null 2>&1; then
  die "the Strata installer needs curl or wget; neither was found"
fi

REQUIRED_FILES=(
  install.sh
  install-manifest.txt
  strata-feed.json
  strata-feed.json.sig
  strata-control-0.1.84-linux-x86_64.tar.gz
  strata-q4-lite-0.1.84-linux-x86_64-cuda-cuda12.tar.gz
  strata-q4-lite-0.1.84-linux-x86_64-cuda-cuda13.tar.gz
)
for name in "${REQUIRED_FILES[@]}"; do
  [ -f "$PAYLOAD/$name" ] || die "missing offline Strata file: $PAYLOAD/$name"
done
for name in \
  "$SOURCE_MODELS/models/qwen4-35b-a3b/trunk40-UD-IQ4_XS.gguf" \
  "$SOURCE_MODELS/models/qwen4-35b-a3b/Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf" \
  "$SOURCE_MODELS/models/qwen4-35b-a3b/expert-profile-40x256.bin" \
  "$SOURCE_MODELS/models/qwen4-35b-a3b/mtp-rt/experts.bin" \
  "$SOURCE_MODELS/packs/qwen4-35b-a3b-ud-iq4_xs/.strata-prepared.json"; do
  [ -f "$name" ] || die "missing tested Qwen4 IQ4_XS component: $name"
done
log "offline Strata release files present: ${#REQUIRED_FILES[@]}"
log "Qwen4 UD-IQ4_XS model/pack source present"

gtk_ok() {
  local ver
  for ver in 4.1 4.0; do
    if python3 - "$ver" >/dev/null 2>&1 <<'PY'
import gi, sys
gi.require_version('Gtk', '3.0')
gi.require_version('WebKit2', sys.argv[1])
from gi.repository import Gtk, WebKit2
PY
    then log "GTK 3.0 + WebKit2 $ver: available"; return 0; fi
  done
  return 1
}

if [ "$CHECK_ONLY" -eq 1 ]; then
  log "python3: $(python3 --version 2>&1)"
  if gtk_ok; then :; else log "GTK/WebKit2 GI bindings are not available yet (the normal run will try apt)"; fi
  if [ -d "$MODEL_DEST" ]; then log "existing local model data: $(du -sh "$MODEL_DEST" 2>/dev/null | cut -f1)"; fi
  df -h "$HOME_DIR" "$WIN_ROOT" | sed -n '1,3p'
  log "CHECK_ONLY OK: preflight files and paths are present; nothing was installed"
  exit 0
fi

STEP="gtk-bindings"
if ! gtk_ok; then
  log "GTK3/WebKit2 GI bindings missing; installing Ubuntu packages (sudo may ask for your password)..."
  command -v sudo >/dev/null 2>&1 || die "sudo not found; install python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1"
  command -v apt-get >/dev/null 2>&1 || die "apt-get not found; install GTK3/WebKit2 GI bindings for your distro"
  if ! sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1; then
    log "first apt install attempt failed; refreshing package lists once"
    sudo env DEBIAN_FRONTEND=noninteractive apt-get update
    if ! sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1; then
      die "could not install GTK3/WebKit2 bindings; see apt output above"
    fi
  fi
  gtk_ok || die "GTK/WebKit2 still unavailable after apt install"
fi

STEP="space-check"
MODEL_COMPLETE="$MODEL_DEST/.tlh-strata-windows-model-copied"
APP_COMPLETE="$INSTALL_DIR/.tlh-strata-installed"
if [ ! -f "$MODEL_COMPLETE" ]; then
  model_kb=$(du -sk "$SOURCE_MODELS" | awk '{print $1}')
  existing_kb=0
  [ -d "$MODEL_DEST" ] && existing_kb=$(du -sk "$MODEL_DEST" | awk '{print $1}')
  missing_kb=$((model_kb - existing_kb))
  [ "$missing_kb" -lt 0 ] && missing_kb=0
  margin_kb=$((4 * 1024 * 1024))
  avail_kb=$(df -Pk "$HOME_DIR" | awk 'NR==2 {print $4}')
  log "model source: $((model_kb / 1024 / 1024)) GiB; existing local: $((existing_kb / 1024 / 1024)) GiB; free: $((avail_kb / 1024 / 1024)) GiB; margin: 4 GiB"
  if [ "$avail_kb" -lt $((missing_kb + margin_kb)) ]; then
    die "not enough free space in $HOME_DIR for the copied Qwen4 model data plus Strata engine/runtime. Free some space and rerun (the copy is resumable if already started)."
  fi
fi

mkdir -p "$APP_DATA/logs"

STEP="install-app"
if [ "$SOURCE_REPO" = "$INSTALL_DIR" ]; then
  log "already running from the installed local copy; keeping it in place"
else
  if [ -e "$INSTALL_DIR" ] && [ ! -f "$APP_COMPLETE" ]; then
    die "$INSTALL_DIR already exists and was not created by this installer; move it aside or set TLH_STRATA_INSTALL_DIR"
  fi
  STAGE_DIR="$INSTALL_DIR.staging.$$"
  OLD_DIR="$INSTALL_DIR.old.$$"
  rm -rf "$STAGE_DIR"
  mkdir -p "$STAGE_DIR/shell"
  for item in tlh_strata web licenses tests LICENSE THIRD_PARTY_NOTICES.md README.md install-linux.sh; do
    [ -e "$SOURCE_REPO/$item" ] || die "source checkout is missing $item"
    cp -a "$SOURCE_REPO/$item" "$STAGE_DIR/"
  done
  cp -a "$SOURCE_REPO/shell/linux" "$STAGE_DIR/shell/linux"
  find "$STAGE_DIR" -type d -name '__pycache__' -prune -exec rm -rf {} +
  find "$STAGE_DIR" -type f -name '*.pyc' -delete
  printf 'TLH-strata installed from %s at %s\n' "$SOURCE_REPO" "$(date -Is)" > "$STAGE_DIR/.tlh-strata-installed"
  if [ -e "$INSTALL_DIR" ]; then mv "$INSTALL_DIR" "$OLD_DIR"; fi
  mv "$STAGE_DIR" "$INSTALL_DIR"
  if [ -e "$OLD_DIR" ]; then rm -rf "$OLD_DIR"; fi
  log "local app installed: $INSTALL_DIR"
fi
python3 -m py_compile "$INSTALL_DIR/tlh_strata/app.py" "$INSTALL_DIR/tlh_strata/strata.py" "$INSTALL_DIR/tlh_strata/workspaces.py" "$INSTALL_DIR/shell/linux/tlh_strata_shell.py"
find "$INSTALL_DIR" -type d -name '__pycache__' -prune -exec rm -rf {} +
log "installed app version: $(python3 "$INSTALL_DIR/shell/linux/tlh_strata_shell.py" --version)"

STEP="offline-feed"
FEED_PORT="${TLH_STRATA_FEED_PORT:-}"
if [ -z "$FEED_PORT" ]; then
  FEED_PORT="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1]); s.close()')"
fi
case "$FEED_PORT" in ''|*[!0-9]*) die "invalid TLH_STRATA_FEED_PORT: $FEED_PORT" ;; esac
python3 -m http.server "$FEED_PORT" --bind 127.0.0.1 --directory "$PAYLOAD" >> "$APP_DATA/logs/offline-feed-server.log" 2>&1 &
FEED_PID=$!
FEED_URL="http://127.0.0.1:$FEED_PORT"
feed_ready=0
for _ in {1..50}; do
  if python3 - "$FEED_URL/install-manifest.txt" >/dev/null 2>&1 <<'PY'
import sys, urllib.request
with urllib.request.urlopen(sys.argv[1], timeout=1) as r:
    if r.status != 200:
        raise SystemExit(1)
PY
  then feed_ready=1; break; fi
  sleep 0.2
done
[ "$feed_ready" -eq 1 ] || die "local offline HTTP feed failed to start on $FEED_URL (see $APP_DATA/logs/offline-feed-server.log)"
log "offline Strata feed: $FEED_URL (pid $FEED_PID)"

STEP="install-strata-terminal"
export PATH="$HOME_DIR/.local/bin:$PATH"
export STRATA_DATA_DIR="$STRATA_HOME"
STRATA_BIN="$HOME_DIR/.local/bin/strata"
if [ -x "$STRATA_BIN" ]; then
  log "existing Strata Terminal found: $("$STRATA_BIN" --version 2>&1)"
else
  STRATA_FEED="$FEED_URL" sh "$PAYLOAD/install.sh"
fi
[ -x "$STRATA_BIN" ] || die "Strata installer did not create executable $STRATA_BIN"
log "Strata Terminal: $("$STRATA_BIN" --version 2>&1)"
if [ -f "$HOME_DIR/.bashrc" ]; then
  grep -qxF 'export PATH="$HOME/.local/bin:$PATH"' "$HOME_DIR/.bashrc" || \
    printf '\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$HOME_DIR/.bashrc"
fi

STEP="copy-model"
mkdir -p "$MODEL_DEST"
if [ -f "$MODEL_COMPLETE" ]; then
  log "tested Qwen4 UD-IQ4_XS data was already copied; keeping local copy"
else
  log "copying the tested Windows Strata data (Qwen4 UD-IQ4_XS + packs) to Linux storage..."
  log "source: $SOURCE_MODELS"
  log "destination: $MODEL_DEST"
  if command -v rsync >/dev/null 2>&1; then
    rsync -a --partial "$SOURCE_MODELS/" "$MODEL_DEST/"
  else
    cp -a "$SOURCE_MODELS/." "$MODEL_DEST/"
  fi
  printf 'source=%s copied_at=%s\n' "$SOURCE_MODELS" "$(date -Is)" > "$MODEL_COMPLETE"
  log "model/pack copy complete"
fi
du -sh "$MODEL_DEST" | awk '{print "local model data size: " $1}'

STEP="validate-model-plan"
PLAN_FILE="$APP_DATA/logs/strata-linux-model-plan.json"
if ! "$STRATA_BIN" launch --family qwen4-35b-a3b --model UD-IQ4_XS \
    --data-dir "$MODEL_DEST" --context 32768 --vision off --tune skip --mtp auto \
    --parallel 1 --access local --port 8091 --no-api-key --yes --no-tui \
    --feed "$FEED_URL" --plan --output json > "$PLAN_FILE"; then
  die "Linux Strata launch --plan failed; see $PLAN_FILE"
fi
python3 - "$PLAN_FILE" <<'PY'
import json, sys
raw=open(sys.argv[1],encoding='utf-8').read().strip().splitlines()
data=None
for line in reversed(raw):
    try:
        data=json.loads(line); break
    except Exception:
        pass
if not isinstance(data,dict):
    raise SystemExit('plan output is not JSON')
print('plan.ok =',data.get('ok'))
if not data.get('ok'):
    print('plan.error =',data.get('error')); raise SystemExit(1)
p=data.get('plan') or {}; d=p.get('download') or {}; m=p.get('model') or {}
print('plan.title =',m.get('title')); print('plan.model_gb =',m.get('model_gb'))
print('plan.download_gb =',d.get('gb')); print('plan.engine_missing =',d.get('engine_missing'))
print('plan.download_text =',d.get('text'))
if float(d.get('gb') or 0) > 0:
    raise SystemExit('Linux Strata does not see all copied model files yet; download_gb is not zero')
PY

STEP="provision-strata-linux"
export STRATA_UPDATE_FEED="$FEED_URL"
log "starting Linux Strata from the local offline engine feed; first start can take a while..."
if ! "$STRATA_BIN" launch --family qwen4-35b-a3b --model UD-IQ4_XS \
    --data-dir "$MODEL_DEST" --context 32768 --vision off --tune skip --mtp auto \
    --parallel 1 --access local --port 8091 --no-api-key --yes --no-tui \
    --feed "$FEED_URL" --output json; then
  die "Strata first launch failed; engine/model logs are in $APP_DATA/logs and $STRATA_HOME"
fi
python3 - <<'PY'
import time, urllib.request
last=None
for _ in range(40):
    try:
        with urllib.request.urlopen('http://127.0.0.1:8091/health', timeout=1.5) as r:
            body=r.read().decode('utf-8','replace')
            print('Strata /health HTTP', r.status, body[:300])
            raise SystemExit(0 if r.status == 200 else 1)
    except SystemExit:
        raise
    except Exception as exc:
        last=exc; time.sleep(0.5)
print('Strata health check failed:', last); raise SystemExit(1)
PY
log "Strata Linux is running on 127.0.0.1:8091; Linux engine/model are local now"

STEP="desktop-shortcut"
bash "$INSTALL_DIR/shell/linux/install-desktop-entry.sh"
APPS_ENTRY="$DATA_ROOT/applications/tlh-strata.desktop"
[ -f "$APPS_ENTRY" ] || die "desktop entry was not written: $APPS_ENTRY"
if grep -qF "$WIN_ROOT" "$APPS_ENTRY"; then die "desktop entry still points at WinD"; fi
log "shortcut/menu entry point to the local install only"

STEP="launch-app"
unset STRATA_UPDATE_FEED
log "WinD is no longer needed by the installed runtime; local app data: $APP_DATA"
if [ "$SKIP_START" -eq 0 ]; then
  (
    export TLH_STRATA_DATA="$APP_DATA"
    export STRATA_DATA_DIR="$STRATA_HOME"
    nohup bash "$INSTALL_DIR/shell/linux/run.sh" >> "$APP_DATA/logs/installed-app-launch.log" 2>&1 &
    echo $! > "$APP_DATA/installed-app.pid"
  )
  sleep 2
  LAUNCHED_PID="$(cat "$APP_DATA/installed-app.pid" 2>/dev/null || true)"
  if [ -n "$LAUNCHED_PID" ] && kill -0 "$LAUNCHED_PID" 2>/dev/null; then
    log "installed GTK app launched (pid $LAUNCHED_PID). If its window is not visible, read $APP_DATA/logs/installed-app-launch.log"
  else
    log "launcher exited quickly; see $APP_DATA/logs/installed-app-launch.log (the installation itself is complete)"
  fi
else
  log "--skip-start requested; not opening the app"
fi

STEP="done"
log "app: $INSTALL_DIR"
log "desktop shortcut: see install-desktop-entry.sh output above"
log "Linux app data: $APP_DATA"
log "Strata home: $STRATA_HOME"
log "Strata model data: $MODEL_DEST"
log "Strata API: http://127.0.0.1:8091"
log "After this script returns, normal use no longer reads the WinD mount."
exit 0
