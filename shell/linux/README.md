# TLH-strata Linux native shell

A small GTK3 + WebKit2 window around the same local web app. It is the Linux
counterpart of the WinForms + WebView2 shell in `../windows`.

## 真机一键安装（推荐）

在真机终端只运行这一条（无需先 clone/装 pip/处理驱动）：

```bash
bash /home/w-l-delta/WinD/TLH-strata/install-linux.sh
```

这个脚本是仓库根的 `install-linux.sh`，默认做完整安装并启动界面：

1. 检查 GTK3/WebKit2 GI 绑定，缺了才用 apt 补系统包；
2. 从 `WinD/StrataLinux/release` 的本地签名源安装 Strata Terminal；
3. 把 TLH-strata **复制到 `~/TLH-strata`**，运行文件不再留在 WinD；
4. 把实测的官方 Qwen4-35B-A3B UD-IQ4_XS 所需的 `Strata/data/models` 和
   `packs` 复制到 **`~/.local/share/strata/data`**（约 50 GB，脚本先检查空间）；
5. 用 Linux Strata 的 `--plan` 确认模型文件齐全（`download_gb=0`），再从
   本地镜像准备 q4-lite CUDA12/13 引擎并在 **8091** 启动 Strata；
6. 为本地 `~/TLH-strata` 写应用菜单项和桌面快捷方式，最后打开 GTK 窗口。

安装后 app、Strata Terminal、引擎、模型、用户数据、快捷方式全部在 Linux
的 ext4/home 下；WinD 只在安装时作为文件来源。Strata 装好后引擎也在本地，
后续双击快捷方式不再需要 WinD 镜像或网络。脚本会保留本地日志
`~/tlh-strata-install-last.log`，并自动复制到 Windows 可读的
`D:\tlh-strata-install-last.log`（诊断用，不影响 app 运行）；失败会记录
出错行、退出码、命令和环境摘要。真机如有错误，把这个日志发回来即可。

支持 `--check-only`（只检查路径/离线包/GTK/空间，不安装）、`--skip-start`
（装好并启动 Strata 但不自动开窗口）。下面保留手动分步说明和排障信息。

## 真机 Linux（w-l-delta）的路径与离线 Strata 安装

TLH 开发交接记录的真机环境是：D 盘挂载 **`/home/w-l-delta/WinD`**，
Windows 仓库 `D:\llama-local-light-harness` 在 Linux 对应
`/home/w-l-delta/WinD/llama-local-light-harness`，已安装的 TLH 在
`/home/w-l-delta/llama-local-light-harness`。真机已经有可用的 Python、NVIDIA
驱动和 TLH，不需要重新做通用 Linux 驱动安装。TLH-strata 的 Windows 仓库在
`D:\TLH-strata`，所以真机上的目录应当是：

```bash
PROJECT=/home/w-l-delta/WinD/TLH-strata
ls "$PROJECT/shell/linux/run.sh"
```

真机 Linux **不访问 GitHub**（TLH 必读与交接的硬规矩），因此不要直接在真机
curl GitHub。Windows 侧已经把 Strata v0.2.34 的离线发布材料放到
**`D:\StrataLinux\release`**，真机对应：

```text
/home/w-l-delta/WinD/StrataLinux/release/
  install.sh
  install-manifest.txt
  latest.json / SHA256SUMS.txt
  strata-feed.json / strata-feed.json.sig
  strata-control-0.1.84-linux-x86_64.tar.gz               # Terminal，已核对 SHA-256
  strata-q4-lite-0.1.84-linux-x86_64-cuda-cuda12.tar.gz   # Qwen4 q4-lite 引擎
  strata-q4-lite-0.1.84-linux-x86_64-cuda-cuda13.tar.gz   # 同左，CUDA13 版
```

在真机终端里从这个共享目录起一个仅回环的 HTTP 发布源，再运行官方安装器：

```bash
cd /home/w-l-delta/WinD/StrataLinux/release
python3 -m http.server 18099 --bind 127.0.0.1 &
STRATA_FEED=http://127.0.0.1:18099 sh install.sh
```

安装器只做用户级安装，应打印 `Checksum ok`、`Signature ok`、
`Installed. Run: .../strata launch`。它把 Terminal 放到
`~/.local/share/strata/terminal/<version>`，更新 `terminal/current`，并在
`~/.local/bin/strata` 建软链；不创建桌面图标，不需要 sudo。这个本地源
方式已在 WSL 用隔离目录实际跑通（exit 0）。安装后：

```bash
export PATH="$HOME/.local/bin:$PATH"
grep -qxF 'export PATH="$HOME/.local/bin:$PATH"' ~/.bashrc || \
  echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
hash -r
strata --version
strata doctor
```

离线镜像只带了 Terminal、签名 feed 和两个 q4-lite 引擎包，**没有带 33.7 GB
的模型权重**。`strata launch` 首次仍需要能取到模型/（如果选了本地兼容文件，
则用该文件）。要使用离线引擎源，启动 Strata 时让命令行或 TLH-strata 的环境
带上：

```bash
export STRATA_UPDATE_FEED=http://127.0.0.1:18099
# 保持上面的 python3 -m http.server 运行；需要时从同一终端启动 TLH-strata
bash "$PROJECT/shell/linux/run.sh"
```

`STRATA_UPDATE_FEED` 指向本地 HTTP 镜像时，Strata 可从 D 盘取得已镜像的
CUDA12/13 q4-lite 引擎；模型若有网络或已有本地可用的 GGUF，再按 Strata 的
选择处理。模型下载需要另算时间/空间。桌面启动不会继承终端临时 export；需要
的话把 export 写进 shell 配置或桌面启动环境。上游说明：
<https://github.com/Niko1221/Strata/blob/main/docs/INSTALL.md>。

GTK 原生窗还需要系统 GI 绑定。真机若只是浏览器版 TLH 已安装，先检查：

```bash
python3 "$PROJECT/shell/linux/tlh_strata_shell.py" --check
```

若提示 GTK/WebKit2 不可用，再补这两个包（不是驱动或 pip）：

```bash
sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1
# Ubuntu 22.04 使用 gir1.2-webkit2-4.0
```

然后生成快捷方式并启动：

```bash
bash "$PROJECT/shell/linux/install-desktop-entry.sh"   # 应用菜单 + 桌面图标
bash "$PROJECT/shell/linux/run.sh"                     # 或双击 TLH-strata 图标
```

快捷方式用 `/bin/bash "<checkout>/shell/linux/run.sh"`，所以仓库位于 NTFS
`WinD`、没有执行位也没问题。脚本通过 `xdg-user-dir DESKTOP` 找本地化桌面目录
（`TLH_STRATA_DESKTOP_DIR` 可覆盖），同时设置 GNOME 的 trusted 元数据；若仍
提示不受信任，右键图标选一次「允许启动」。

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
