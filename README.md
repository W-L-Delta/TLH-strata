# TLH-strata

**一个独立立项的本地聊天客户端：沿用 TLH 那种白底蓝色、轻量顺手的交互感觉，把推理交给 Strata。**  
它不是 TLH 改名，也不是 TLH 的完整控制台移植；当前是一个 **v0.0.2 的聊天 MVP**。  
最新一版：增加了 **Windows 原生壳（WinForms + WebView2）** 和 **Linux 原生壳（GTK3 + WebKit2）**；设置改为居中的资料弹窗（名字 / 头像）；右侧用户消息显示自己的头像和名字；思考强度移到输入框下方的提示处，点击即可调整。

![Windows 原生壳 TLH-strata](docs/screenshots/native-windows.png)

*Windows 原生窗口：WinForms 标题栏/菜单 + WebView2 里的真实 TLH-strata 页面。Linux 原生壳见 [docs/screenshots/native-linux.png](docs/screenshots/native-linux.png)（WSL Ubuntu 24.04 + WSLg 实截）。*

![TLH-strata 真实 Qwen4 对话界面](docs/screenshots/chat.png)

*上图：本机真实 Qwen4-35B-A3B · UD-IQ4_XS 的流式回答（代码、表格、KaTeX 公式与折叠思考），右侧是带「我」和默认头像的用户消息。  
[欢迎页](docs/screenshots/welcome.png) · [精简控制台](docs/screenshots/console.png) · [居中的设置](docs/screenshots/settings.png) · [思考强度菜单](docs/screenshots/effort-menu.png)*

- 前端：重新写的轻量 HTML / CSS / JS，无构建步骤，无外部 CDN。
- 后端：纯 Python 标准库（`http.server` + `urllib`），不装 pip 包也能跑。
- 推理：独立安装的 **Strata 0.2.34**（Terminal / engine 0.1.84），通过它自己的 OpenAI 兼容服务通信。
- 模型：**Qwen4-35B-A3B · Unsloth UD-IQ4_XS**，由 Strata 官方安装渠道下载到 **D 盘**。
- 原生壳：Windows 的 WinForms + WebView2（`shell/windows`），Linux 的 GTK3 + WebKit2（`shell/linux`）。两者都只是窗口，页面仍旧由同一个 Python 后端提供。
- GitHub：<https://github.com/W-L-Delta/TLH-strata>。已推送到 `main`；**没有创建 tag，也没有创建任何 GitHub Release**。

## 版本与发布状态

- TLH-strata 自己的版本号全部使用 **`0.0.x`**，当前为 **v0.0.2**。此前误用的较高 `0.1.x` 标签已经按同尾号全部回退到 `0.0.x`（文档历史段落里的 `v0.0.1` / `v0.0.2` 已同步改写）。
- 只是版本号回到早期 `0.0.x`，不代表发版；仓库没有 tag/Release，也没有发布安装包。
- 文档里的 **Strata 0.2.34 / engine 0.1.84** 是上游推理引擎的版本，不属于 TLH-strata 的版本体系，保持不变。

## 当前已经有什么

| 区域 | 能力 |
|---|---|
| 聊天 | 流式正文、折叠的思考过程、停止生成、发送快捷键、自动滚动、错误提示 |
| 消息身份 | 右侧的用户消息带头像、名字（默认「我」+ 默认头像）；左侧 Assistant 保持自己的头像与模型标签 |
| 内容渲染 | 安全转义的 Markdown、代码块、轻量语法高亮、表格、引用、链接、KaTeX 公式、代码块复制 |
| 会话 | 左侧历史列表、自动标题、重命名、删除、本地保存、刷新后恢复上次会话 |
| 原生壳 | **Windows**：WinForms + WebView2，原生标题栏、菜单（文件/查看/帮助）、图标、单实例、记住窗口位置；需要时隐藏启动 Python 后端。<br>**Linux**：GTK3 + WebKit2，HeaderBar（刷新 / 在浏览器打开）、图标、单实例、只允许回环应用地址；缺 GI 绑定时回退默认浏览器 |
| 外观 | 默认 TLH 式白底蓝色，可切换深色并记住选择；窄屏把侧栏收成抽屉 |
| 设置 | 侧栏底部「设置」打开**居中的资料弹窗**；目前只改显示用的名字 / 头像（可上传图片，自动居中裁成 128×128）；不会进入模型上下文 |
| 思考强度 | 输入框下方「思考强度：默认 ⌄」可直接点开菜单，可选跟随默认 / 关闭 / 低 / 高 / 超高；改动即时保存、下一条请求生效 |
| 控制台 | 右上角入口；只留温度、最大输出、系统提示词 3 个对话参数 + 上下文运行参数（需重启引擎） |
| 状态 | Strata 是否连接、服务地址、模型、当前上下文、build 信息；一键启动 / 停止 / 重新检测 |

控制台没有 GPU 层数、CPU MoE、KV 类型、线程、flash-attn、MTP 开关、Engram 或自动精调。那些是 llama.cpp/TLH 自己的调优领域；在这个客户端里由 Strata 自己管理。

## 快速开始

前提：已经安装 Strata、Python 3.10+ 在 PATH。Windows 还需要 WebView2 Runtime（Windows 11 自带）；Linux 见下文 GTK/WebKit 依赖。

### Windows 原生壳（推荐）

本机 `shell\windows\TLH-strata.exe` 已构建好（产物按 TLH 惯例不入库）：

```powershell
.\shell\windows\TLH-strata.exe
```

从仓库重新构建（系统自带 .NET Framework 4.x 的 `csc.exe`，无需 .NET SDK）：

```powershell
# 本机已有 TLH 时，可以直接复用其 WebView2 构建 DLL（不入库）
powershell -ExecutionPolicy Bypass -File .\shell\windows\build.ps1 -RestoreLib
# 或按 shell\windows\lib\README.md 从 NuGet 手动准备三个 DLL；然后：
powershell -ExecutionPolicy Bypass -File .\shell\windows\build.ps1
powershell -ExecutionPolicy Bypass -File .\shell\windows\build.ps1 -Test   # 纯逻辑单测
```

窗口行为：加载 `http://127.0.0.1:8097/` 的页面；后端没起会用 `pythonw` 隐藏启动；Strata 没起会向后端发一次启动请求（不阻塞窗口）；外部链接交默认浏览器，主框架只允许回环应用地址；重复启动只会唤醒已有窗口；关闭窗口不停止后端/引擎。文件菜单可在浏览器打开/退出，查看菜单有刷新(F5)/开发者工具(F12)，帮助有关于。窗口默认尺寸按高 DPI 缩放，屏幕放不下时最大化；首次位置异常时的状态目录回退见 `shell/windows/README.md`。此机 150% 缩放 2560×1600 上 CSS 视口 1266×800，侧栏正常显示。

### Linux 原生壳

```bash
sudo apt install python3 python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1
# Ubuntu 22.04: ... gir1.2-webkit2-4.0
python3 shell/linux/tlh_strata_shell.py --check
./shell/linux/run.sh
```

- 桌面环境需要 GTK3 + WebKit2（Debian/Ubuntu 包名如上）。没有 Electron/Node/Chromium。
- 没有 GTK/WebKit 时 `run.sh` 自动回退到默认浏览器；也可以 `--browser-only`。
- 会先确保本地 Python 后端在 8097 跑起来（隐藏启动，日志 `data/logs/linux-shell-backend.log`）；然后弹出 GTK 窗口加载同一个页面。F5 刷新、F12 检查器（若可用）。
- `./shell/linux/install-desktop-entry.sh` 可写一个用户级 `.desktop` 启动项。
- **验证范围**：在本机 WSL Ubuntu 24.04 + WSLg 上实际安装系统 GTK/WebKit 包、启动了真实窗口并加载页面（截图 `docs/screenshots/native-linux.png`，显示「Strata 未连接」是因为 WSL 里没有装 Linux 版 Strata 引擎）。没有在 Linux 里跑通模型推理；推理仍由 Windows 上的 Strata 验证。详见 `docs/VERIFICATION.md` 第 9 节和 `shell/linux/README.md`。

### Windows 浏览器入口（不使用原生壳时）

双击 `start.cmd`，或者：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
```

脚本会：

1. 如果网页后端没运行，用隐藏窗口启动它，并写入 `logs\web.pid`；
2. 如果 Strata 没在服务，调用本客户端的启动接口，让 Strata Terminal 以默认设置开始服务；
3. 打开 <http://127.0.0.1:8097/>。

不自动打开浏览器：`.\start.ps1 -NoBrowser`。

停止网页客户端：

```powershell
.\stop.ps1
```

> 停止网页客户端不会停止 Strata 推理引擎。需要卸载模型时到页面「控制台 → 停止 Strata 引擎」，或者运行 `strata launch --stop`。

## 本机当前的安装位置（2026-12-19）

| 内容 | 位置 / 版本 |
|---|---|
| Strata Terminal | `D:\Strata\terminal\current`，**0.2.34**，内置 Python 3.12 |
| Strata / engine build | **0.1.84**；已安装组件在 `%LOCALAPPDATA%\Strata\components`（Strata 自己的路径规则） |
| 模型与模型运行数据 | `D:\Strata\data`（**在 D 盘**） |
| 模型 | `D:\Strata\data\models\qwen4-35b-a3b\`，Unsloth **UD-IQ4_XS**，四舍五入约 32 GB 权重 + 1.7 GB MTP 草稿层 |
| Strata 服务 | `http://127.0.0.1:8091/v1`（刻意避开 llama.cpp 常用的 8080） |
| TLH-strata 网页 | `http://127.0.0.1:8097/` |
| 客户端数据 | `TLH-strata\data\`（`config.json`、`conversations.json`） |
| 启动日志 | `TLH-strata\logs\`、`TLH-strata\data\logs\` |

第一次由 Strata 启动这个 GGUF 时，它还会在 D 盘做模型准备（trunk view、expert profile / pack、MTP runtime 等）。这是 Strata 自己管理的文件，不在本项目的 `data` 里，也不由本客户端修改。

### 当前使用的 Strata 启动命令

等价于 `StrataManager.launch_args()` 生成的内容：

```powershell
D:\Strata\terminal\current\bin\strata.cmd launch `
  --family qwen4-35b-a3b --model UD-IQ4_XS `
  --data-dir D:\Strata\data --context 32k --vision off `
  --tune skip --mtp auto --parallel 1 `
  --access local --port 8091 --no-api-key `
  --yes --no-tui --output json
```

- 只监听 `127.0.0.1`，不需要 API key。
- `--vision off`：先省显存，这一版没有图片附件。
- `--tune skip`：先不花时间在 Strata 的自动调优上，直接启动看效果。
- `vision`、`mtp`、`parallel` 等高级项目前没有放到 UI 里；可以改 `data\config.json` 后重启客户端，再用控制台的「应用上下文并重启 Strata」或 `strata launch --restart` 重置。
- TLH-strata 只通过命令行与 HTTP 使用 Strata，**不修改 Strata 的代码、引擎或模型文件**。

## 配置了哪几个参数

| 入口 | 参数 | 何时生效 | 范围 / 默认 |
|---|---|---|---|
| 输入框下方 · 思考强度菜单 | 思考强度 `reasoning_effort` | 下一次请求 | 跟随模型 / `none`（关闭）/ `low` / `high` / `xhigh`；只对 Qwen4 有效 |
| 控制台 · 对话参数 | 温度 `temperature` | 下一次请求 | 0–2；留空 = 不发送，用 Strata 模型默认值 |
| 控制台 · 对话参数 | 最大输出 `max_tokens` | 下一次请求 | 512–32768；默认 4096，给思考过程留出空间 |
| 控制台 · 对话参数 | 系统提示词 `system_prompt` | 下一次请求 | 可选；作为最前面的 system 消息 |
| 控制台 · Strata 运行 | 上下文 `context` | **重启 Strata** | 8K / 16K / 32K / 64K / 128K；默认 32K |
| 设置 · 我的资料 | 名字 / 头像 | 只影响界面显示 | 名字最多 20 字，默认「我」；头像可在 PNG/JPG/WebP/GIF 中选，自动裁成 128×128 存在本机；**不进入模型请求** |

说明：

- 思考强度现在只在输入框下方的菜单里调；控制台里已经不再重复这一项，保存控制台表单也不会覆盖它。它通过每条请求的 `reasoning_effort` 传给 Strata；Qwen4 的 `off` 在 API 层写作 `none`。
- 设置是居中弹窗，不是右侧控制台。名字和头像只写在 `data\config.json` 的 `profile` 里，后端 `_chat_payload()` 从不读取它们，因此不会浪费 token 或影响权限。
- 改上下文会调用 `strata launch --restart`，模型重新加载；8 GB 显存的机器上不保证 64K/128K 能放下全部专家缓存。先看 Strata 日志或它自己的界面。
- 请求里没有传 `top_p/top_k` 等，留给 Strata 自己的采样默认值（可在它的服务设置里改）。
- 本客户端不是参数越多越好：要深度调 llama.cpp 请用 TLH；要调 Strata 的专家缓存、MTP、内核或视觉，请用 Strata 自己的 Terminal / App。

## 它和 TLH 的关系

- UI 语言、布局思路和「聊天 + 左侧会话 + 一个控制台抽屉」来自作者自己的 TLH；HTML/CSS/JS/后端是重新写的，不是把 TLH 的 `panel/` 拷过来。
- TLH 的工具执行、权限审批、**工作区**、自动精调、模型卡、多模型池都不在这一版里。以后若需要工具/审批，可以作为一个**新的**后端无关层再加回来；当前只做「能聊天、能流式、能调少量参数」。
- 关于「工作区」：**当前 TLH-strata 没有 TLH 的工作区功能**。左侧只有扁平的「最近对话」，没有工作区分组、目录绑定、跨会话工作区设置或工具路径权限。所有会话和显示资料都只存在项目本地 `data\`，不会按项目目录划分。
- `web/vendor/katex/` 是从 TLH 仓库随带的离线 KaTeX 包，MIT，许可文件保留在包内；`web/assets/avatars/user.png` 也是从 TLH 复用的默认用户头像图。
- 详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 验证方式

```powershell
cd TLH-strata
python -m unittest discover -s tests -v
node --check web\assets\app.js
```

原生壳的测试另外包括：

```powershell
powershell -ExecutionPolicy Bypass -File .\shell\windows\build.ps1 -Test   # Windows 纯逻辑（JSON/PythonFinder）
python3 .\shell\linux\tlh_strata_shell.py --check                           # Linux：GTK3 / WebKit2 可用性
```

Windows 的 `build.ps1 -Test` 需要已存在 `lib\Microsoft.Web.WebView2*.dll` 吗？不需要：该测试只编译纯逻辑文件；完整 GUI 构建才需要 SDK DLL。
Linux URL 白名单（只允许 `127.0.0.1/localhost/[::1]:8097`，外部 http(s) 交给桌面浏览器，拒绝 file/javascript/data 等）在 `tests\test_shell_linux.py` 中，Windows 上也能跑这些纯函数测试。

`tests\mock_strata.py` 是一个只用于前端/流式联调的假上游（提供 `/health`、`/v1/models`、`/props`、`/v1/chat/completions`），**不是**正常功能的一部分；不要在真实 Strata 占用 8091 时同时开它。

已验证的点、截图和实际延迟见 `docs\VERIFICATION.md`。

## 目录

```text
TLH-strata/
├─ start.cmd / start.ps1 / stop.ps1    启动、停止网页客户端
├─ restore-tlh-keepalive.ps1            测试期间临时让出 GPU 后的恢复脚本
├─ tlh_strata/
│  ├─ app.py        HTTP 服务、静态资源、SSE 转发、设置/会话 API
│  ├─ config.py     少量默认配置、路径发现
│  ├─ store.py      会话 JSON 原子持久化
│  └─ strata.py     启动 Strata、健康检查、OpenAI 上游客户端
├─ shell/
│  ├─ windows/      WinForms + WebView2 原生壳（C# 源码、build.ps1、图标；exe/DLL 不入库）
│  │  ├─ src/Program.cs / MainForm.cs / 从 TLH 适配的 MiniJson、PythonFinder、SingleInstance
│  │  ├─ lib/README.md   WebView2 构建依赖说明（DLL 不入库）
│  │  └─ tests/ShellLogicTests.cs
│  └─ linux/        GTK3 + WebKit2 原生壳（tlh_strata_shell.py、run.sh、图标、.desktop 安装脚本）
├─ docs/
│  ├─ VERIFICATION.md   实测记录（含 v0.0.2 原生壳章节）
│  └─ screenshots/native-windows.png · native-linux.png · 其它 UI 截图
├─ licenses/TLH-MIT.txt  从 TLH 适配/复用部分所遵循的 MIT 许可全文
├─ web/
│  ├─ index.html
│  ├─ assets/app.css / app.js / theme-boot.js / logo.svg / app-icon-512.png
│  ├─ assets/avatars/user.png  默认用户头像（从 TLH 复用，MIT）
│  └─ vendor/katex/  第三方离线 KaTeX（MIT）
├─ tests/           标准库单测 + 仅用于 UI 的 mock 上游
├─ data/            运行后生成：配置/历史/日志（gitignore）
├─ logs/            start.ps1 的网页进程日志（gitignore）
└─ LICENSE, THIRD_PARTY_NOTICES.md, README.md
```

## HTTP API（只绑定回环）

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/api/state` | 应用设置、会话摘要、Strata 状态 |
| GET | `/api/conversations/<id>` | 一条会话完整消息 |
| POST | `/api/conversations/new`、`/rename`、`/delete` | 会话管理 |
| POST | `/api/settings/chat` | 部分更新对话参数（温度 / 最大输出 / 系统提示词 / 思考强度，校验范围）；思考强度内联菜单也调用它 |
| POST | `/api/settings/profile` | 保存界面显示资料 `{name, avatar}`；头像为经校验的 data URL，不进模型请求 |
| POST | `/api/settings/runtime` | 保存 context 并后台重启 Strata |
| POST | `/api/strata/start`、`/restart`、`/stop` | 引擎生命周期（调 Strata CLI） |
| POST | `/api/chat` | 服务端向 Strata 发流式请求，再以 SSE 回传浏览器；带推理/正文增量、usage、timings、错误 |

浏览器不会直连 Strata，也不持有 API key；Strata 只监听回环。

## 本机为运行 Strata 做的两项临时变更

测试时发现 8080 有一个测试用的 `llama-server.exe`（Qwen3.5-9B，占用约 6.6 GB 显存），并且 TLH 的计划任务 `tlh-keepalive` 会在它被结束后自动重启它。8 GB 显存无法同时放下两套引擎，所以在您的许可下：

1. 结束了那个 `llama-server.exe`（命令行保存在 `.cache\llama-server-before-strata.json`）；
2. **临时禁用了计划任务 `tlh-keepalive`**，避免它再次把 llama-server 拉起来占满显存。

恢复 TLH 原有行为：

```powershell
# 只重新启用计划任务
powershell.exe -ExecutionPolicy Bypass -File .\restore-tlh-keepalive.ps1

# 重新启用并立即按 TLH 的脚本启动原来的 llama-server（会占回显存）
powershell.exe -ExecutionPolicy Bypass -File .\restore-tlh-keepalive.ps1 -StartNow
```

也可以直接在 TLH 或它的计划任务管理里重新开启。**Strata 运行时不要把 llama-server 一起拉起**；先在控制台停止 Strata 引擎，再恢复 TLH。

## 已知边界

- 模型、架构、量化包受 Strata 支持范围限制；这不是通用 GGUF 客户端。
- 只支持一版模型设置；没有模型下拉、下载面板、Prompt 模板管理、附件/视觉、工具调用、MCP、agent 自动化。
- 思考过程是 `reasoning_content` 折叠显示，不是可编辑思考预算；要严格预算上限请用 Strata 的 `reasoning_budget_tokens` 或自己的 App。
- 停止生成会保留已经收到的半截回答；如果还在 prompt 预处理阶段，Strata 可能要等第一批输出/超时才彻底感知断开。
- SSE 是服务端代理，不是浏览器直连；页面刷新或关闭不会终止已经在执行的 Strata 请求（会按断开处理并保存已有内容）。
- 不是生产级多用户服务：默认只监听本机一个端口、无登录、无 TLS。不要直接暴露到公网。
