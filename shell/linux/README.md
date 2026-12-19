# TLH-strata Linux native shell

A small GTK3 + WebKit2 window around the same local web app. It is the Linux
counterpart of the WinForms + WebView2 shell in `../windows`.

## Requirements (Ubuntu / Debian)

```bash
sudo apt install python3 python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1
# Ubuntu 22.04 uses the older ABI instead:
# sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.0
```

`python3` 3.10+ is enough. The rest of TLH-strata uses only the Python standard
library. No pip package is required for the shell.

Check that this machine has the GUI bindings:

```bash
python3 shell/linux/tlh_strata_shell.py --check
```

Expected output names GTK 3.0 and WebKit2 4.1/4.0 and whether the local backend
is already up.

## Run

```bash
./shell/linux/run.sh
```

* If `http://127.0.0.1:8097/api/state` is down, the shell starts
  `python3 -m tlh_strata --port 8097` detached in the repo root (same backend
  as `start.cmd` / `start.ps1` on Windows). Backend log:
  `data/logs/linux-shell-backend.log`; shell log: `data/logs/linux-shell.log`.
* If the backend says Strata is down, the shell nudges
  `POST /api/strata/start`; progress is shown in the page.
* The single-instance lock lives in `$XDG_RUNTIME_DIR/tlh-strata-shell-$UID.lock`
  (or the temp dir).
* Closing the window stops only the shell. The backend and Strata keep running,
  same as TLH's desktop wrappers. Stop Strata from the page console if needed.
* `--browser-only` opens the same local app in the default browser. If GTK or
  WebKit is unavailable, `run.sh` falls back to the browser rather than showing
  a blank window. `--check` exits non-zero when native bindings are missing.

## What is native about it

* GTK3 `Gtk.Window` + `Gtk.HeaderBar` with close button, app icon and title
  "TLH-strata"; class `tlh-strata`.
* WebKit2 WebView hosts the actual UI. External `http(s)` links go to the
  desktop browser; `file:`, `javascript:`, `data:` and other schemes are blocked
  for navigation. Only the app URL on loopback port 8097 loads in the window.
* F5 reloads, F12 opens the Web inspector if available. The header also has
  "刷新" and "在浏览器打开".
* No Electron, Node, Chromium or extra runtime is required beyond the system
  GTK/WebKit packages.

You can make a local launcher with the helper:

```bash
./shell/linux/install-desktop-entry.sh
```

It writes `~/.local/share/applications/tlh-strata.desktop` pointing at this
checkout's `run.sh` (override the destination with `XDG_DATA_HOME`). The desktop
entry is not required to run the shell.
