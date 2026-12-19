# TLH-strata Linux native shell

A small GTK3 + WebKit2 window around the same local web app. It is the Linux
counterpart of the WinForms + WebView2 shell in `../windows`.

## Fresh Linux machine: quick setup

TLH-strata does not bundle Strata. Install the **Strata Terminal** first (the
desktop chat app is separate and does not provide the `strata` CLI):

```bash
# Ubuntu/Debian prerequisites; Python 3.10+ comes with the distro
sudo apt update
sudo apt install python3 python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1 git curl

# Official Strata Terminal installer (user-level, no sudo, no desktop entry)
curl -fsSL --connect-timeout 15 --max-time 120 \
  https://github.com/Niko1221/Strata/releases/latest/download/install.sh -o /tmp/strata-install.sh
sh /tmp/strata-install.sh

# The installer normally links ~/.local/bin/strata and ~/.local/share/strata/terminal/current
export PATH="$HOME/.local/bin:$PATH"
grep -qxF 'export PATH="$HOME/.local/bin:$PATH"' ~/.bashrc || \
  echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
strata --version
strata doctor
```

The Terminal includes its own Python. Its engine and model weights are not in
the installer; `strata launch` downloads them for the detected GPU. On NVIDIA
install a working driver first (`nvidia-smi`); the latest Strata docs list
CUDA 13 for driver 580+ and CUDA 12 for older cards. Upstream instructions:
<https://github.com/Niko1221/Strata/blob/main/docs/INSTALL.md>.

On a dual-boot machine the Windows D: drive is normally mounted read-write as
`/mnt/d` (or under `/run/media/$USER/...`). TLH's Linux docs describe finding
Windows disks with a path loop. From that checkout:

```bash
bash shell/linux/install-desktop-entry.sh   # menu entry + real desktop shortcut
bash shell/linux/run.sh                     # or double-click TLH-strata on desktop
```

The shortcut calls `/bin/bash "<checkout>/shell/linux/run.sh"`, so it also works
when the checkout is on NTFS and the executable bit is ignored. The helper
honours a localized Desktop folder (through `xdg-user-dir`) and supports
`TLH_STRATA_DESKTOP_DIR=/some/path` for unusual setups. On GNOME, if the icon
still says "untrusted", right-click it and choose **Allow Launching** once.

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
  as `start.cmd` / `start.ps1` on Windows).
* Linux data/config/chats stay in **`${XDG_DATA_HOME:-~/.local/share}/tlh-strata`**
  by default (override with `TLH_STRATA_DATA`), not in the repository's `data/`.
  This keeps a dual-boot NTFS checkout from reading the Windows config (whose
  `strata.cli` and model paths are D:\... paths). Logs:
  `$XDG_DATA_HOME/tlh-strata/logs/linux-shell-backend.log` and `linux-shell.log`.
  The first Linux launch is a fresh TLH-strata profile: choose a workspace on
  the Linux filesystem (for example `~/TLH-strata-workspaces`), then open the
  control panel and choose/start the model.
* If the backend says Strata is down, the native shell nudges
  `POST /api/strata/start`; progress is shown in the page. This starts Strata
  on **127.0.0.1:8091** with this client's saved model configuration. Strata's
  engine download/preparation can take time on the first run. If you start
  Strata yourself with the guided `strata launch`, use port **8091** (or
  `--restart --port 8091 --no-api-key --access local`) so TLH-strata can connect;
  the guided default 8080 is not what this client checks.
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

Make the menu entry and desktop shortcut with the helper (run it through bash if
the checkout is on NTFS):

```bash
bash shell/linux/install-desktop-entry.sh
```

It writes both `~/.local/share/applications/tlh-strata.desktop` and
`<Desktop>/tlh-strata.desktop`, executable and pointing at this checkout's
`run.sh` via `/bin/bash`. `XDG_DATA_HOME` / `TLH_STRATA_DESKTOP_DIR` override the
two directories. The icon comes from `shell/linux/assets/TLH-strata.png`.
Neither shortcut is required to run the shell. The Strata Terminal installer
creates no desktop entry of its own; TLH-strata's shortcut is the GUI entry.

## Using it on the Linux machine

1. Find the checkout: normally `/mnt/d/TLH-strata` on dual boot. TLH's Linux
   docs confirm Windows disks are auto-mounted read-write and scripts can be
   invoked directly with `bash`.
2. Run the desktop helper above, then double-click the TLH-strata icon.
3. On first use pick a total workspace (or 稍后设置). Use the native GTK window;
   closing it does not stop the Python backend or Strata.
4. Press **控制台**. Status shows whether Strata is connected. The new Linux
   profile starts with the official `qwen4-35b-a3b / UD-IQ4_XS` config on
   **port 8091**; the first start may download an engine/model. Or use
   **02 模型文件 → 浏览… → 检测文件 → 使用此模型并重启 Strata** to pick a local
   compatible file (Strata decides whether it is supported).
5. If the window does not appear, read
   `~/.local/share/tlh-strata/logs/linux-shell.log` and `linux-shell-backend.log`;
   run `bash shell/linux/run.sh` in a terminal to see the native PyGObject error.
   If `strata` is not found, check `~/.local/bin/strata --version` and PATH.
