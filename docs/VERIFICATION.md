# TLH-strata 实测记录

- 日期：2026-12-19（本机时间，UTC+8）
- 项目：`TLH-strata` v0.0.4（GitHub：<https://github.com/W-L-Delta/TLH-strata>，仅推送源码/文档，**无 tag、无 Release**；v0.0.1 的流式修复见第 7 节，v0.0.2 的设置/头像/思考强度回归见第 8 节，版本回退与双端原生壳见第 9 节，v0.0.3 的分级工作区、首次选择与验证见第 10 节，**v0.0.4 的本地模型文件选择见第 11 节**）
- 机器：AMD Ryzen 9 8945HX，32 GB 单通道内存，NVIDIA RTX 5060 Laptop **8 GB**，Windows 11
- 推理：**Strata 0.2.34 / engine 0.1.84**
- 模型：**Qwen4-35B-A3B · Unsloth UD-IQ4_XS**，由 Strata 官方发布清单下载到 **D 盘**
- 客户端地址：<http://127.0.0.1:8097/>；Strata 上游：<http://127.0.0.1:8091/v1>

> 图片都是本机实际上跑的界面截图：`docs/screenshots/welcome.png`、`chat.png`、`console.png`。
> 其中 `chat.png` 是真实 Qwen4 的流式回答，不是 mock 的固定文本。

## 1. 安装与下载

| 动作 | 结果 |
|---|---|
| GitHub API `releases/latest` | `v0.2.34`，发布于 2026-12-18T07:00:04Z |
| 下载官方 `install.ps1` 并核对安装 | Terminal 0.2.34 / build 0.1.84；输出 `Checksum ok.`、`Signature ok.` |
| 安装目录 | `D:\Strata\terminal\current`（安装时设 `STRATA_DATA_DIR=D:\Strata`，`STRATA_NO_PATH=1`） |
| 命令自检 | `strata 0.2.34 (build 0.1.84; ...)` |
| `strata doctor` | `terminal_cli`、`monitor_tui` 为 ok；未选 run config 时显示 `PROFILE_NOT_SELECTED` 信息 |
| 首次官方下载计划 | `strata launch --plan --family qwen4-35b-a3b --model UD-IQ4_XS --data-dir D:\Strata\data ...` → `download.gb=33.7`（32.0 权重 + 1.7 MTP；另有 mmproj 0.84 GB） |
| 模型实际落盘 | `D:\Strata\data\models\qwen4-35b-a3b`；含 `Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf`、共享的 `...UD-Q4_K_XL-00002-of-00002.gguf`、`trunk40-UD-IQ4_XS.gguf`、`mmproj-BF16.gguf`、`mtp-rt/` |
| 预处理产物（Strata 自动） | `D:\Strata\data\packs\qwen4-35b-a3b-ud-iq4_xs`（dense.bin 约 0.75 GiB、tokenizer、模板等）、`expert-profile-40x256.bin`、MTP runtime 约 0.88 GiB |
| Strata 组件位置 | `C:\Users\33697\AppData\Local\Strata\components\...\0.1.84-windows-x86_64-cuda-cuda13`（Strata 自己的安装规则，未手工移动） |

模型和它的数据/prepared pack 都在 D 盘；没有把模型放到项目目录或 C 盘。

旧 UD-Q4_K_M 文件仍留在 `C:\Temp\Qwen4-35B-A3B`，本次**没有使用也没有删除**。开始按 Q4_K_M 的下载计划没有进入实际下载阶段就被取消；实际落盘的是官方 `UD-IQ4_XS`。

## 2. 启动与真实推理

Strata 启动命令见 README。首次启动完成模型准备后，`/health` 返回：

```json
{"status":"ok","max_context":32768,"model":"qwen4-35b-a3b-ud-iq4_xs","family":"qwen4","images":false,"api_key":false,"image_generation":false,"loaded":true,"service":"strata"}
```

`/v1/models` 的主模型 id 是 `qwen4-35b-a3b-ud-iq4_xs`，`/props.build_info` 是 `Strata 0.1.84`。TLH-strata 的 `/api/state` 正确识别它（`connected=true, context=32768, service=strata`）。

实测时的资源占位（`nvidia-smi` / Strata 日志）：

- GPU 显存使用约 **6461 MiB / 8151 MiB**；
- 系统 31.2 GiB 可见内存，模型加载后 Win32 `FreePhysicalMemory` 约 7.9 GB（还会被 Strata 的固定内存和 page cache 占一部分）；
- Strata 日志：**948 个专家槽 / 1.50 GiB VRAM 专家缓存**；
- 这个 32 GB 机器上 Strata 走低内存模式：**7.25 GiB 的专家页锁定在 RAM**，GPU 缓存之外的其余专家从（D 盘上的）文件/系统缓存读取；`FileExpertSource` 警告部分 prompt lend 槽会读盘；
- `mtp auto` 最终确实启用了草稿（下面响应里有 `draft_n` / `draft_n_accepted`）；日志显示 12-token 验证窗口和 1–5 token 的窗口已捕获；
- 服务只有一个 slot（`parallel=1`），`--vision off`。这台机器不保证更大上下文或更大并发，本次没有测 64K/128K。

### 2.1 第一次简单对话（真实）

`POST /api/chat`，消息「你好，请用一句话介绍你自己。」；默认 `temperature`（Strata 该模型默认 1.0/0.95/20）、`reasoning_effort` 跟随模型（high）、`max_tokens=4096`：

| 指标 | 实测 |
|---|---:|
| HTTP 响应头 | +0.069 s |
| 第一段 reasoning | +1.895 s |
| 第一段正文 content | +5.634 s |
| 完成 | +8.435 s（客户端全程） |
| usage | prompt 29 / completion 121 / total 150；reasoning_tokens 80 |
| Strata timings | prompt_ms 1726.2（16.8 tok/s，29 token）；predicted_ms 6619.5（**18.3 tok/s**，121 token） |
| MTP 草稿 | offered 84，accepted 72 |
| 结果 | `finish_reason=stop`，无 error；正文 74 字符，reasoning 358 字符，正确落库 |

原始数据：`TLH-strata\.cache\real-response-1.json`（运行时缓存，gitignore）。

### 2.2 实际 UI 流式长回答

通过浏览器真实点击发送（CDP 自动化浏览器操作）：

> 请用简短的 Markdown 回答：1）给一个 5 行以内的 Python 代码块；2）给出行内公式 $E=mc^2$；3）给一个两列表格对比 temperature 和 max_tokens。最后用一句话总结。

| 指标 | 实测 |
|---|---:|
| 从点击到结束（前台 UI 轮询计时） | 70.2 s |
| 流式状态 | `sawStreaming=true`；中途已看到部分 `.assistant-content` |
| 客户端采集 | `.cache\ui-real-rich-result.json`（流式观察标志、DOM 指标、最终 stored message）；完整会话在 `data\conversations.json` |
| usage | prompt 76 / completion 710 / total 786；reasoning_tokens 485 |
| Strata timings | prompt 3099.7 ms（24.5 tok/s）；predicted 66238.5 ms（**10.7 tok/s**，710 token） |
| MTP 草稿 | offered 526，accepted 351 |
| 结果 | `finish_reason=stop`，无 error；正文 429 字符，reasoning 1770 字符；有代码块、表格、KaTeX 公式 |
| JSON/JS 错误 | 0；网络请求全部 200（除正常 keepalive 除外） |

长回答因为有 485 个 reasoning token，实际解码吞吐 10.7 tok/s 比简单问题的 18.3 tok/s 低；这组数字只是本次模型的观测，不是严格 benchmark。UI 能正常增量渲染文字、代码块、表格、公式和最终 tokens / tok/s。截图 `docs/screenshots/chat.png`。

### 2.3 上下文改动并重启的真实测试

通过网页控制台的同一接口测试 `POST /api/settings/runtime`：

| 操作 | 结果 |
|---|---|
| 32K → 16K | 返回 `restart_started=true`；约 111.4 s 后 `connected=true, busy=false, context=16384`；关闭→启动期间 `/api/state` 显示 `busy=true`，完成后恢复 |
| 16K → 32K（恢复） | 约 119.8 s 后 `connected=true, busy=false, context=32768, build_info="Strata 0.1.84"` |
| 重启后用真实对话验证 | 发送「重启后测试：请只回复“正常”两个字。」→ 正文 `正常`，完成 4.04 s；usage prompt 93 / completion 22，大模型思考 20 token；timings prompt 2474.3 ms（37.6 tok/s），predicted 1462.7 ms（**15.0 tok/s**），MTP 18 offered / 11 accepted；`finish_reason=stop` |

两次重启均成功；重启慢主要是 Strata 重新加载/固定模型的耗时，不是网页挂掉。最后保持在 **32K**。

## 3. 控制台与参数的真实联动（v0.0.1 及以前）

> v0.0.2 起，思考强度已经从控制台移到输入框下方，设置也改为只放资料；本节的思考强度联动后来仍由同一后端接口工作。最新状态以第 8 节为准。

已通过真实页面/真实 API 验证：

- 在控制台保存 `temperature=0.55 / max_tokens=1024 / reasoning_effort=low / system_prompt="你是一个简洁的测试助手。"`；
- 下一次发往 Strata 的 JSON 确实含 `system` 消息、`temperature:0.55`、`reasoning_effort:"low"`、`max_tokens:1024`（先用 mock 上游记录到 `tests/mock-last-request.json`，后清除该文件；真实请求验证了其他默认值）。
- 非法的 temperature（>2）、max_tokens（<64）、思考档位、系统提示词过长会被后端 400 拒绝（单测覆盖）。
- 思考强度 `off` 会被 API 层规范为 `none`；对 Qwen4，`strata` 自己的 `EFFORT_TEMPLATE_VALUE` 映射为模板 off。
- 保存后页面 hint 从「默认」变「高」，刷新后设置恢复（`data/config.json`）。
- 空温度确实不会出现在上游请求中，让模型使用 Strata 自己的默认值。最后恢复默认：temperature=null、max_tokens=4096、effort=null、system_prompt 为空。

## 4. 自动化和单元测试

```text
python -m unittest discover -s tests -v   → 16 tests OK（v0.0.2 + 原生壳；其中 5 项是 Linux 壳 URL 策略）
node --check web/assets/app.js             → OK
python -m compileall tlh_strata             → OK
```

单元测试覆盖配置持久化、会话 CRUD/自动标题/持久化、设置校验/规范化、资料 `name/avatar` 校验与持久化、资料不进入上游 payload、上游 payload 白名单、Strata 启动参数不含 llama.cpp 私有 flag、SSE 分片/UTF-8 拆分/CRLF。v0.0.1 当时是 10 项。

浏览器端（CDP/headless Edge）验证过：无 JS 异常；等待流式完成；Markdown 标题/粗体/代码高亮/表格/KaTeX/链接全部出现（先 mock，后用真实回答再现）；控制台打开/关闭、保存按钮、状态卡、字段值；浅色/深色主题；侧栏计数与标题；Abort 时保存半截 assistant 并在 UI 呈现「已停止」。

## 5. 现有 llama-server / TLH 保活的处理

- 开始测试时 8080 端口已有一个 `llama-server.exe`（PID 3180，`D:\llama.cpp\bin\cuda\llama-server.exe` 载入 `D:\llama.cpp\models\Qwen3.5-9B-Q4_K_M.gguf`，alias `test`，占用约 6.6 GB 显存）。它没有运行在 TLH-strata 的端口即 8091；若同时保留，8 GB 卡无法启动 Strata。
- 按您的「允许终止 llama-serve」指示结束该进程；它随后被计划任务 **`tlh-keepalive`** 自动拉起（PID 29972），所以同时**临时禁用**了该计划任务。
- 结束后确认：`llama-server` 没有进程，8080 不再 Listen，GPU 回到约 26 MiB，`tlh-keepalive` 状态 `Disabled`。原命令保存在 `.cache/llama-server-before-strata.json`。
- 当前 Strata 运行使用约 6.4 GB 显存，空闲约 0.7 GB；**不要再同时恢复 llama-server**。
- 恢复 TLH：见 `restore-tlh-keepalive.ps1`（详见 README）。

## 6. 还没做 / 没验证

- 没有对 Qwen4 的 64K/128K 上下文、`--parallel >1`、`vision on`、`mtp off` 做实测，也不承诺在这台 8 GB 机器上能跑。
- 没有跑严格 benchmark；上面的 tokens/s 来自 Strata 的 `timings.predicted_per_second`，受模型回答长度、思考 token、缓存命中、后台负载影响，不能直接与之前 TLH 25.7 tok/s 的测量做同条件结论。之前本地 Qwen4 手册的「Strata 33–41 tok/s」没有实测依据；本次没有复现该预测，本次小问题观测为 18.3 tok/s，长回答 10.7 tok/s。
- 没有做工具调用、MCP、图片、附件上传、多模型选择、自动精调等（这版有意不做）。
- 以上是前几轮本地开发阶段的记录；v0.0.2 时已按要求创建并推送到 GitHub 的 `W-L-Delta/TLH-strata`，仍然没有创建 tag 或 Release。

## 7. v0.0.1：界面修正与「流式不闪烁」回归

### 修改

1. **侧栏底部入口改为「设置」**：右上角的「控制台」保持不变，两者都打开同一个滑出面板。底部现在是齿轮图标 +「设置」（参考 TLH 的设置入口），去掉了「控制台 / 少量设置」。`docs/screenshots/*.png` 已用新版界面重截。
2. **流式输出不再重建整页消息**：
   - 旧实现 `scheduleRender()` 每 55 ms 调一次 `renderMessages()`，后者重设 `#messages.innerHTML`，同时 `.msg` 的 `animation: messageIn .26s` 每次都被重新触发。所以每个增量都会让整条回答先变透明再出现，形成闪烁。
   - 新实现移除消息的入场动画；新增 `updateStreamingMessage()` 只原地更新当前 assistant 气泡：思考文本用 `textContent` 追加，正文只更新它自己的 `.assistant-content`，其它消息、用户气泡和整个列表的节点都不动。
   - 流式代码块只回收当前气泡的 code-copy id，避免反复生成 Markdown 时泄漏映射；思考详细区自动展开/随正文出现自动折叠，用户手动再打开后不会被强行关掉。
   - `done` 事件不再先做一次中间全量重绘，统一在流式循环退出后做一次最终渲染。

### 真机回归（真实 Qwen4，不是 mock）

发送「请用中文写一首四行短诗，主题是秋天，不要解释。」并在内容生成期间每约 32 ms 采样 DOM，同时挂 MutationObserver 观察 `#messages` 的直接子节点：

| 观测 | 结果 |
|---|---:|
| 整个流式到结束 | 8.975 s |
| 采样次数 | 237 |
| 最后回答 / 调用 | completion 140（reasoning 103），21.4 tok/s，stop，无 error |
| **有正文期间的 assistant 节点身份变化** | **0**（同一 DOM 节点从第一段正文一直用到结束；`minOpacity=1`） |
| 流式期间 `#messages` 直接子节点更替 | 仅 1 次：本地即时气泡被服务器 `start` 同步的正式 id 替换（约 105 ms，尚未出现正文）；之后正文阶段 0 次替换 |
| `#messages` 全流程重建次数 | 3 次（发送时、start 同步、最终落盘）；**不是每帧** |
| 计算样式动画 | `animationName = none`，不再重放入场淡入 |
| 正文长度增长采样 | 13 次增长，说明确实在逐段出字 |
| JS 错误 / 失败请求 | 0 / 0 |

原始结果：`.cache\flicker-after-result.json`。测试用的短诗会话已删除，原有会话（包括读取到的「你好，你是？」）没有动。

自动化：`node --check web/assets/app.js` 通过；`web/assets/app.js` 的 HTML/JS id 交叉检查无缺失；`python -m unittest discover -s tests` 仍为 10/10 通过。服务状态 `connected=true, context=32768, build_info="Strata 0.1.84"`，网页进程已用 `start.ps1` 重新启动为 v0.0.1。

## 8. v0.0.2：居中设置 / 用户头像名字 / 内联思考强度

### 改动与设计

- **设置**：侧栏底部齿轮「设置」不再打开右侧控制台，而是打开一个居中的模态框（`role=dialog aria-modal=true`）。当前框内只有「我的资料」：名字（最多 20 字，空 = 「我」）和头像（上传 PNG / JPG / WebP / GIF，浏览器居中裁剪缩为 128×128 PNG data URL；可「使用默认」「取消」「保存设置」）。文案明确告知仅用于界面显示。
- **用户消息**：按 TLH 的 QQ 群聊气泡样式，右侧现在有用户头像、名字，气泡在其下；左侧 assistant 保持原来的头像/名字/模型标签。名字和头像取自 `state.profile`，仅用于 DOM 显示。
- **后端**：`GET /api/state` 增加 `profile:{name,avatar}`；新增 `POST /api/settings/profile`，校验名字长度、data URL MIME、base64 与大小（≤256 KiB 二进制 / ≤400k data URL），存入 `data/config.json` 的 `profile`。头像请求体上限仍是 2 MB。模型请求组装函数 `_chat_payload()` 不读取 `profile`（单测断言名字与 `data:image` 不出现在上游 payload 中）。
- **思考强度**：从右侧控制台移除 `effortInput`；改为输入框下方 `思考强度：默认 ⌄` 的 `<button id="effortTrigger">`，点开向上弹出的自定义菜单，五项：跟随模型默认 / 关闭 / 低 / 高 / 超高。选中后 `POST /api/settings/chat {"reasoning_effort": ...}`，提示文字、勾选、高亮、吐司即时更新并写入配置；`温度 / 最大输出 / 系统提示词` 保存时不再携带 `reasoning_effort`，不会覆盖内联选择。
- 控制台（右上角）仍是抽屉，只留：温度、最大输出、系统提示词、上下文。**v0.0.1 的增量流式更新代码没动**。

### 真机 / 浏览器回归

用 headless Edge（CDP）打开实际 <http://127.0.0.1:8097/>，真实 Strata 0.1.84 在 8091 运行，`app.version=0.0.2`：

| 检查 | 结果 |
|---|---:|
| HTML/JS id 交叉检查 | JS 引用 67 个 id，缺失 0；`effortInput`/`sideConsole` 旧引用 0 |
| Python 单测 | **11/11 OK**（新增资料校验、持久化、不进模型请求） |
| 初始用户消息 | 读到 3 条用户消息；名字 `我`，头像 `/assets/avatars/user.png`（256×256 实际加载成功），气泡 opacity=1 |
| 设置弹窗位置 | 1440×1000 视口：dialog rect `left=470, top=244, width=500, height=513`，**水平/垂直居中均为 true** |
| 设置是否是独立弹窗 | `settingsOpen=true` 时 `consolePanel` 的 class 无 `open`、`aria-hidden=true`；`role=dialog aria-modal=true`；初始焦点在 `settingsUserName` |
| 设置中的字段 | 可见非文件控件仅 `settingsUserName`（名字）一个；头像走上传/默认；`onlyProfileFields=true`；文件选择 accept 限定 PNG/JPEG/WebP/GIF |
| 资料上传与保存 | 在页面里生成真实 320×200 PNG → 通过 `userAvatarFile` 的 change 事件进入；预览为 `data:image/png;base64,...`（17974 字符），naturalSize **128×128**；保存名字「测试用户」后 `/api/state.profile.name` 一致、头像长度 17974；弹窗关闭；页面 3 个 `.user-avatar` 的 src 都等于保存值并实际加载为 128×128；`.user-name` 全为「测试用户」；`toast="设置已保存"`；JS 错误 0 |
| 头像/名字是否影响模型 | 保存资料后 `state.chat` 仍是 `{system_prompt:"",temperature:null,max_tokens:4096,reasoning_effort:null}`；单测确认上游 payload 无用户名/头像 |
| 测试资料清理 | 测完已用 `POST /api/settings/profile {"name":"","avatar":""}` 恢复默认（「我」+ 默认头像）；`data/config.json` 回到 574 字节；**没有把「测试用户」或测试头像留给你** |
| 思考强度入口类型 | `effortHint` 所在元素是 `<button id=effortTrigger>`，`aria-haspopup=listbox`，初始 `aria-expanded=false`，菜单 hidden |
| 打开菜单 | 点击 trigger 后 `aria-expanded=true`、`effortMenu.hidden=false`；菜单 rect `left=447, top=596, width=252, height=270`；trigger rect `top=930`，`rect.bottom(866) <= trigger.top(930)` → **向上弹出**；5 个选项，初始选中 `""`（跟随默认） |
| 菜单选项文字 | 跟随模型默认 / 关闭 / 低 / 高 / 超高；当前模型提示 Qwen4 defaults High（来自 `/props` 的模型默认） |
| 选中「低」 | 点击后 `state.chat.reasoning_effort="low"` 已落盘；`effortHint="思考强度：低"`；trigger `.active=true`；菜单关闭；`.selected` 为 low；`max_tokens=4096` 未被改；toast「思考强度已设为：低」；JS 错误 0 |
| 恢复思考默认 | 测试后 `POST /api/settings/chat {"reasoning_effort":null}`，配置回到 null |
| 右上角控制台仍正常 | `topConsole.click()` → console open、settings 未开；build `Strata 0.1.84`、model/context 正常；可见 fields = `tempInput,maxTokensInput,systemPromptInput,contextInput`；`effortInput` 不存在；思考强度仍在内联 trigger 显示「默认」；主题 default light |
| 页面截图重截 | `docs/screenshots/chat.png`（右侧默认「我」+ 默认头像、内联思考强度）、`settings.png`（居中设置）、`console.png`（已无思考强度）、`welcome.png`、新增 `effort-menu.png` |

原始结果保存在 `.cache\v002-*-result.json` 与 `.cache\v002-*.png`。没有删除或改动你已有的任何会话；仅用页面回滚了测试资料。

**v0.0.2 再跑一次真实流式**（同一套短诗 prompt，真实 Qwen4）：11.433 s，307 次采样，completion 226（reasoning 185），21.7 tok/s，prompt cache reuse 33；`rootListMutationsTotal=3`，有正文期间 assistant 节点变化 **0**，`minOpacity=1`，`animationName=none`，可见内容增长 12 次，JS 错误 0，`finish_reason=stop`。本次测试会话同样已删除；最后 profile 为空（显示「我」+ 默认头像）、chat reasoning_effort 为 null。原始结果：`.cache\v002-streaming-result.json`。

### 工作区说明

**v0.0.2 仍然没有 TLH 的「工作区」功能**：没有工作区分组、聊天绑定文件夹、跨会话的系统提示/路径权限或按项目组织。当时左侧只有扁平的历史会话列表，状态里也没有 `workspaces` 字段。以上是 v0.0.2 阶段的历史状态；**v0.0.3 已加入分级工作区与首次选择，见第 10 节**。

## 9. v0.0.2：版本回退到 0.0.x、GitHub 仓库与双端原生壳

### 9.1 版本命名与发布状态

- 按要求把 TLH-strata 自己的版本从较高的 `0.1.x` 系列全部按同尾号回退为 `0.0.x`，当前 `tlh_strata.__version__ = "0.0.2"`；`/api/state.app.version`、页面「关于」、README、本记录、原生壳标题/关于均一致。历史段落也统一为 `v0.0.1` / `v0.0.2`。
- 文档提到上游的 Strata `0.2.34`、engine `0.1.84` 是第三方版本，不属本项目版本体系，未改。
- 创建并推送 GitHub 公有仓库 `W-L-Delta/TLH-strata`（`main`）。**没有 `git tag`，没有 GitHub Release，没有上传模型、WebView2 SDK 二进制、运行数据或 `.cache`**。
- `.gitignore` 排除 `/data/ /logs/ /.cache/ /shell/windows/*.exe *.dll /shell/windows/lib/*.dll /shell/windows/tests/*.exe`；仓库只提交源码、说明、图标、截图。模型权重仍在 D 盘 Strata 目录，不在仓库。

### 9.2 Windows 原生壳（WinForms + WebView2）

实现沿用 TLH 的思路：`Program.cs` 负责进程/后端；`MainForm.cs` 是窗口；`PythonFinder.cs`/`SingleInstance.cs`/`MiniJson.cs` 从 TLH 适配。构建脚本 `shell/windows/build.ps1` 使用系统 .NET Framework 4 的 `csc.exe`，无 .NET SDK 依赖。

| 检查 | 结果 |
|---|---|
| Windows 纯逻辑单测 `build.ps1 -Test` | **ALL OK**（嵌套 JSON、bool、字符串转义、拒绝坏 JSON、PATH python 回退、launcher 前缀等） |
| 完整编译 | `Built: ...\shell\windows\TLH-strata.exe`，exit 0；本机约 105 KB 的 exe + 3 个 WebView2 构建 DLL 放在 exe 旁（DLL 不入库） |
| 实际启动 | WinForms 窗口出现，标题 `TLH-strata`，`Responding=true`；自身图标为新生成的蓝白叠层 ico；原生菜单「文件 / 查看 / 帮助」可见 |
| 真实 WebView2 | CDP (port 9334) `/json/version` → `Edg/159.0.4402.55`；唯一 page → title `TLH-strata · 本地对话`，url `http://127.0.0.1:8097/`；直连产生 6 个 WebView2 子进程 |
| 页面与视口 | `innerWidth=1266, innerHeight=800, devicePixelRatio=1.5`，`document.title` 正确；侧栏 `position=relative`（媒体断点显示桌面侧栏，不是手机汉堡布局）；页面由真实 Python 后端 v0.0.2 驱动 |
| 真实渲染证据 | `docs/screenshots/native-windows.png`：1700/1920 物理像素的实际 WinForms 窗口截图（带标题栏、菜单、WebView2 内的真实会话、用户头像/名字、内联思考强度、设置/控制台入口） |
| 启动路径 | GUI 无独立 console；后端已运行则复用，否则 `pythonw/python -m tlh_strata --port 8097` 隐藏启动并等待 `/api/state.app.name=TLH-strata`；随后 `POST /api/strata/start` 仅在未连接/未 busy 时发一次 |
| 导航策略 | 主框架仅 `http://127.0.0.1:8097`（`IsLoopback && port==8097`）及 about:blank；`NewWindowRequested` 标记 handled，外链 `UseShellExecute=true` 交默认浏览器；非 http scheme 拒绝 |
| 单实例 | 从 TLH 适配的命名 Mutex `Global\TLH-strata.Shell` / `Local\TLH-strata.Shell`，重复启动 WakeExisting 后退出 |
| 窗口记忆与 DPI | 本机 150% 缩放（物理 2560×1600，`devicePixelRatio=1.5`）下最初 `CenterScreen + 1280×860` 混用 DIP 导致窗口左偏/挤压；改为 `AutoScaleMode=None`、按 `Graphics.DpiX` 乘 desired logical size、放不下直接 Maximized 后，1266×800 CSS 视口居中且侧栏可见。窗口位置保存到 `%LOCALAPPDATA%\TLH-strata\window.txt`（若不可写自动回退到 `TLH-strata\.cache\native-state`） |
| 访问被拒绝的修正 | 在受限父进程/沙箱下 %LOCALAPPDATA% 可能拒绝创建。`StateDir` 先写探针，失败回退 `<repo>\.cache\native-state`，再失败用系统 Temp；带 `TLH_STRATA_STATE_DIR` / `TLH_STRATA_TRACE` 可复现诊断。trace 记录 Main→MainForm→Load→BootAsync→Shown，WebView2 初始化成功，日志样例见 `.cache\native-boot.log`（仅本机） |
| 关闭行为 | 只关窗口，不杀 Python 后端/Strata（与 TLH 外置控制面思路一致；页面控制台可停止 Strata） |

### 9.3 Linux 原生壳（GTK3 + WebKit2）

`shell/linux/tlh_strata_shell.py`（Python 标准库 + PyGObject，单文件），`run.sh` 启动，另有 `install-desktop-entry.sh`、图标、`--check`、`--browser-only`。

- 实测环境：**WSL2 Ubuntu 24.04**（用户名 wzc-lfy），WSLg 提供 `DISPLAY=:0` / `WAYLAND_DISPLAY=wayland-0`，Windows 11 桌面出现标题为 `TLH-strata (Ubuntu-24.04)` 的 WSLg 原生窗口。为此在 WSL 内（root）安装了系统依赖 `gir1.2-gtk-3.0 gir1.2-webkit2-4.1`（WebKitGTK 2.52.6）；验证结束已删除下载到 `~/.local/share/tlh-webkit` 的临时用户态包与测试数据。这些包是验证环境的依赖，不是仓库内容。
- `python3 shell/linux/tlh_strata_shell.py --check` 输出：
  ```
  GTK 3.0: available
  WebKit2 4.1: available
  TLH-strata backend on http://127.0.0.1:8097/: running 0.0.2
  Strata: not connected; context 32768
  ```
- 实际运行：脚本用 `sys.executable` 在 WSL 里启动 `python3 -m tlh_strata --port 8097`（独立进程组、隐藏日志 `data/logs/linux-shell-backend.log`），后端返回 `app.version=0.0.2`；创建 GTK `Gtk.Window`（默认 1280×860，最小 900×600，设置 `tlh-strata` WMCLASS、PNG 图标、HeaderBar 的「刷新」「在浏览器打开」），加载 `http://127.0.0.1:8097/`。真实进程树：`python3 tlh_strata_shell.py` → `WebKitNetworkProcess` + `WebKitWebProcess`，通过 WSLg `msrdc` 窗口画面确认加载了完整 TLH-strata 界面（欢迎页、侧栏、控制台/设置入口、内联思考强度均正常）。
- 截图：`docs/screenshots/native-linux.png`（1332×959，WSLg 窗口含 GTK HeaderBar / 关闭按钮）。**画面显示「Strata 未连接」是预期的**：WSL 里没有安装 Linux 版 Strata engine/model，这一轮只验证了 Linux 原生壳和后端页面；真实 Qwen4 推理仍只在 Windows Strata 上验证，不要把 Windows 的推理结果说成 Linux 实测。
- 错误处理：WebKit `create` 只允许应用自身 URL（在同 View 打开）或 external（交 `Gio.AppInfo.launch_default_for_uri`）；`decide-policy` 拒绝其它 scheme；`load-failed` 最多 20 次/2s 重试等后端；缺 GTK/WebKit 时打印依赖说明并 `webbrowser.open` 回退（可能返回非零，视桌面默认浏览器）。在 WSL 未装依赖时确实观察到该回退尝试；装齐后原生窗口成功。
- 自动化：`python -m py_compile shell/linux/tlh_strata_shell.py` 通过；`tests/test_shell_linux.py` 5 项 URL 策略测试并入总单测，**16/16 OK**。`tlh_strata_shell.py --check` 在系统 GTK/WebKit 2.52.6 下通过。
- 说明：F12 Web Inspector 是可选调用（某些 WebKit 构建没有 inspector），仅当存在时才打开；F5/HeaderBar刷新在任何情况可用。字体/EGL 的 WSL 驱动警告是 WSLg 的软件渲染提示，不影响窗口加载；实际 Ubuntu 桌面通常没有这些警告，也未验证所有发行版。

### 9.4 当前本机运行状态

- Windows：网页后端 v0.0.2 `127.0.0.1:8097` 正常；Strata 0.1.84 `127.0.0.1:8091` 仍连接（32K），网页和原生壳共用。原生 Windows 窗口已实际打开过；`TLH-strata.exe` 留在 `shell/windows/`（忽略，不入库）。
- Linux：验证用 WSL 后端/窗口已停止并清理测试数据；WSL 系统 apt 包保留以支持以后复测/使用 Linux 壳；WSL 里没有安装 Strata 模型。

## 10. v0.0.3：按 TLH 加分级工作区结构与首次使用选取

### 10.1 对照 TLH 的设计与范围

- 参考了 TLH 的 `web/assets/chat/workspaces.js`（总工作区 / 工作区目录 / askRoot / applyRoot / createDefaultWorkspace / createWorkspace / legacy）、`render-sidebar.js`（工作区列表、切换、新建/重命名/删除、当前工作区作用域）、`state.js`（wsNameText / 默认哨兵 / 初次 normalize）、`dialogs.js` 的 `pickFolder` 与 `panel/core/panelfs.py` 的只读目录浏览/安全子目录规则。
- TLH-strata 沿用 **总工作区 → 工作区 → 对话** 三级关系、首次必须先看到选总工作区向导（可「稍后设置」/TLH 的「退出」）、自动建「默认工作区」、根下子目录命名清理与去重、重命名只改显示名、以及 legacy 旧路径语义。
- 适配而非照搬：TLH 的会话/工作区是整棵 UI state 由前端保存，还带工具权限、目录清单、模型池等；TLH-strata 继续用自己的服务端权威原子 JSON。文件系统工具、权限、把目录清单注入模型、工具沙箱、自动迁移勾选流程**没有**移植（见边界）。工作区目前只分组对话与组织文件夹。
- 改动文件：新增 `tlh_strata/workspaces.py`；扩展 `tlh_strata/store.py`（v2 schema/工作区方法）、`tlh_strata/app.py`（state/API/chat workspace_id）；前端 `web/index.html`、`web/assets/app.js`、`web/assets/app.css`；测试 `tests/test_workspaces.py`；文档和 screenshots。版本代码统一到 **0.0.3**（`tlh_strata.__init__`、Windows `Program.cs`/manifest、Linux shell `VERSION`、页面关于、测试断言），仍是 `0.0.x`，无 tag/Release。

### 10.2 数据模型、兼容迁移与边界

- `data/conversations.json` 升级为 `version: 2`，顶层：`root_workspace`（字符串，唯一根）、`workspaces`（数组：`id,name,folder,created`；API 输出再算 `legacy` 与 `conversation_count`）、`conversations`（每条新加 `workspace_id`）。仍原子写临时文件 + `os.replace`，旧消息原样保留。
- v1 文件载入为「未归入」会话（内存 `workspace_id=""`，不主动写盘）。首次 `POST /api/workspaces/root` 成功后创建根目录与 `<root>/默认工作区`，旧会话**原地**归到该工作区 id，随后原子保存 v2。未选前刷新仍提醒，旧会话不丢不删；真实用户数据由用户自己选择，不替用户预设根路径。选盘符根/文件系统根、相对路径、已有文件会被拒绝；根若不存在则 `mkdir(parents=True)`。
- 目录名清洗 `[\\/:*?"<>|]` 和控制字符为 `_`，压空白、去首尾点空格，空名回退，最长 80，Windows 保留名前置 `_`。在总工作区下创建不冲突的目录（已存在名称大小写不敏感，冲突加 `-2` 等）。显示名最多 40 字符，保留原文。重命名只改 `name`。新建工作区必须在已设置 root 后，成功才写 metadata。
- 删除工作区：拒绝删最后一个；拒绝删有正在 SSE 生成会话的工作区（`WorkspaceBusy`→HTTP 409）；否则移除该工作区和服务端会话记录，**不删除磁盘文件夹**。App 当前 active 在内存态，后端不依赖它；前端删 active 后回落到其他工作区。
- 修改 root 只更新 `root_workspace`，不搬任何目录、不重写已有 folder；API 动态算 `legacy = folder 不在 root 下`。若无工作区则创建默认；已有工作区不重复。新建工作区总在当前 root 下（非 legacy）。TLH 的自动迁移（勾选 move）在本版刻意未做，仅保留 legacy；不会删除/移动用户已有文件。
- `POST /api/chat`：若不带 `conversation_id`，按请求 `workspace_id` 创建会话并归该组（缺少/空则第一个工作区；无工作区时允许未归入，保证「稍后设置」仍可用）；坏 id 返回 400。已有会话照常 id 全局唯一，属于哪个工作区由存储字段决定。校验消息/健康在创建前，失败不会留下空会话。
- 目录浏览 `GET /api/fs?path=`：只读、仅返回 `dir:true` 的子目录（不暴露文件名/大小/内容）；空路径返回 Windows 盘符根/E:\ 类或 POSIX `/` 与 home；拒绝相对路径、缺失路径、文件、不可读目录。UI 只能选择当前有效目录；输入不存在的新绝对路径由提交 root 时创建。安全边界仍是本机可信用户 loopback 服务，不是面向公网的多用户权限系统。

### 10.3 界面与交互

- 侧栏：总工作区卡片（路径省略可悬停；未设置为虚线强调，点击弹首次向导或设置）→ 工作区列表（名称、N 个对话、旧路径 badge、重命名/删除行内按钮、当前 active 高亮）→ 分隔线 → 当前工作区会话计数/列表。顶部原会话标题下方副标题显示 `当前工作区名 · 轮数 · 模型`。无工作区时显示「尚未设置工作区」。
- 首次向导：居中 570×557（1600×1000 截图）、遮罩使背景模糊，标题「先选一个总工作区」，展示三级示意、输入框、浏览…、说明、稍后设置、使用这个目录、错误区。键盘：Enter 提交、Esc 等同稍后设置；浏览弹窗打开时 Esc 只关浏览。稍后设置后应用可用（旧 v1 会话按未归入显示），可点侧栏卡片重新打开；下次进入仍提醒直到选定。选择中按钮禁用防重复。
- 文件夹选择弹窗：面包屑感路径输入 + 转到 + 根列表/子目录列表 + 上一级 + 取消/选择此文件夹；读取中/无目录/错误状态；只读。主输入框也可直接输入尚不存在的新绝对路径（提交才 mkdir），说明文案明确不会移动/删除已有文件。
- 工作区管理：`+` 用 prompt 输入名称（默认「工作区 N」）；新建后自动成为 active 并显示空欢迎页，真实创建子目录；重命名 prompt 只改显示名且当前副标题立即更新；删除 confirm 明确「磁盘上的文件夹会保留，只删除应用里的工作区记录和对话」；至少保留一个由后端+前端双重拦截；流式回答时阻止切换/新建/删除工作区，避免跨组中途状态错位。
- 设置弹窗：上半「总工作区」路径输入 + 浏览… + 保存总工作区；有旧路径时显示黄色提示列出数量/名称（最多列前三个），保存后显示「已保存 / 已创建默认工作区」。下半原「我的资料」名字/头像不变、独立保存按钮（保存资料不碰根，保存根不碰资料）。改根且已有工作区时 confirm 明确不搬目录。初始空 root 也可从设置补选。
- 主题沿用变量，浅/深色均可；小屏沿用原侧栏抽屉断点，弹窗有移动端 padding/宽度适配规则。无外部依赖/CDN。

### 10.4 自动化与真实验证（v0.0.3）

- `python -m unittest discover -s tests -v`：**27/27 OK**（原 16 + 新增 11）。新增 `tests/test_workspaces.py`：
  - helper：安全目录名、保留名、根路径绝对/非根/文件拒绝、`is_under_root` 组件边界、只读浏览只返目录/排序/缺失报错。
  - store：v1 fixture 选根后创建唯一默认目录并完整归入 2 条旧会话（消息内容/id保留）、写盘/重载/重复选根幂等；新建安全目录+去重（含冲突名）、改名不改 folder、按 workspace 过滤与错误目标拒绝；删除只清记录保留目录、其他组不受影响、最后一个拒绝；改根保留旧目录并标 legacy、新建在当前根；均在 `tempfile.TemporaryDirectory` 隔离，不碰真实用户数据。
  - App/HTTP：onboarding 状态、root/new/rename/delete API、active 流式删除拒绝、真实 `make_server` 的 `/api/state`、`/api/fs`、`/api/workspaces/*`、`/` HTML 包含向导/文件夹/设置节点。
- `node --check web/assets/app.js` 通过；HTML 共 98 个 id 无重复，JS `$("...")` 引用无缺失。`python -m py_compile` app/store/workspaces 通过。
- **真实浏览器 UI 端到端**（Edge headless CDP，1600×1000；测试服务 `127.0.0.1:8098`，隔离数据 `.cache/ws-ui-data`，临时根 `.cache/ws-test-root*`；结果 `.cache/ws-ui-result.json`，截图已复制到 docs）：**38 项检查全部通过，0 未捕获 JS 异常**。覆盖：
  1. 初次打开 onboarding 自动出现（aria-hidden=false、自动聚焦输入、居中/视口内/无横向溢出），背景仍有 3 条 v1 旧会话；「稍后设置」关闭不改状态，点侧栏总工作区卡片重开。
  2. 浏览…打开 root 列表（C:\ D:\ E:\），输入真实 `.cache` 路径转到后列出全部子文件夹（含 ws-ui-data、无文件）；取消回到向导。
  3. 提交隔离根后自动创建 `默认工作区` 实际目录；三条旧会话完好归入该 id、unfiled=0、onboarding=false；侧栏 active/路径/计数正确、标题副标题显示默认工作区。
  4. `+` 新建「研究笔记」：真实 mkdir、切 active、列表空且显示欢迎；改名「论文研究」：显示与副标题更新、folder 不变；同名再新建得到独立的「论文研究」目录（因旧目录仍是 研究笔记，无冲突）；删除 active 回落到其他工作区且**磁盘目录仍在**、会话计数准确。
  5. 切换「论文研究」后发送真实短句「请只回复：工作区连接正常」给本机真实 Strata Qwen4。**3.161 s 完成**，回复「工作区连接正常」，finish_reason=stop；新会话 id `624420ea9fa54c8d` 的 workspace_id 为论文研究 id、只出现在该组（默认组仍 3、该组 1），UI 显示回复且无异常。该会话只在隔离测试数据中，已随 fixture 删除，不属于真实用户数据。
  6. 打开设置：根输入等于持久化 root、legacy 提示隐藏、含「总工作区」和「我的资料」、759px 高居中无滚动；截图 workspace-settings.png。
  7. 设置根改到 `.cache/ws-test-root-2`：两个旧组均保留 folder、API legacy=true、侧栏 2 个旧路径 badge、设置警告含 2；关闭设置后新建「新根项目」落在新 root 下且 legacy=false；删除它后重新设置回原 root，两组 legacy 恢复 false、警告消失。
  8. 全页 reload 不再出现 onboarding；root、两工作区、active「论文研究」、其 1 条会话和至少 2 条消息、副标题与 localStorage 选择全部恢复。
- 截图（1600×1000，均隔离测试数据，不包含真实用户会话）：`docs/screenshots/workspace-onboarding.png`、`workspace-folder-picker.png`、`workspace-hierarchy.png`（真实 Qwen4 短答，两个工作区/计数/旧会话归组）、`workspace-settings.png`。原始结果 `.cache/ws-ui-result.json`（含真实回复、耗时、38 项名称）；测试服务/Edge profile/fixture 已在结束后清理。

### 10.5 本机真实数据与更新后的运行状态

- 代码升级后重启真实 `127.0.0.1:8097` 后端为 **v0.0.3**；真实 `data\conversations.json` 仍是原有 3 条用户会话，**未替用户选择根目录、未写 workspace_id**，`/api/state` 显示 `onboarding_required=true`、`root_workspace=""`、`workspaces=[]`、`unfiled_conversations=3`。这是有意行为：用户第一次打开新版本时亲自在向导里选总工作区，后端才创建默认目录并把 3 条旧会话原样归入。不得为了测试把真实数据选到一个随便的目录。
- 原生 Windows 壳重新编译为 0.0.3 并打开后同样显示新的首次向导；Linux 壳的版本常量/单测同步到 0.0.3（Linux GUI 上一轮已实测；本轮为纯后端/浏览器功能，不重复声称 Linux 推理）。
- GitHub 以普通 `main` 提交推送本轮改动；依然 **0 个 tag、0 个 Release**，所有 TLH-strata 自身版本为 0.0.x（v0.0.3 当时；v0.0.4 见第 11 节）。

## 11. v0.0.4：在控制台选择本地模型文件

### 11.1 用户看到的功能

- 控制台由两组扩为三组：`01 对话参数` → **`02 模型文件`** → `03 Strata 运行`。模型区域显示「当前配置」卡片（官方或本地）、路径输入、**浏览…**、显示名称、检测按钮、应用按钮、以及仅在使用本地模型时出现的「恢复官方默认」。
- 默认仍是 Strata 官方模型 `qwen4-35b-a3b / UD-IQ4_XS`，行为不变。新功能让用户选择本地的 `.gguf`、`.strata` 单文件，或包含分片的文件夹；也可以直接输入绝对路径。文件选择器进入模型模式后同时列出子文件夹和这两种模型文件（名称、大小），其它文件不显示，也不读取/上传模型内容。当前文件夹也可作为 `--model-path` 的分片目录。
- **先检测，后应用**：从文件选择器点「使用此文件」返回后会自动检测；手填路径则点「检测文件」。检测期间显示进度、按钮禁用。通过后显示 Strata 识别出的系列/基础规格、提示信息；用户可改显示名称；「使用此模型并重启 Strata」才可用。不通过时显示 Strata 的原始原因，应用按钮保持禁用。
- 点击应用会再次确认（明确要重启、首次可能需要准备/下载对应引擎），POST `/api/settings/model`，成功后显示重启进度；可随时「恢复官方默认」，清空本地配置并用原官方模型重启。官方模型文件/设置不被覆盖；本地文件不复制、不移动、不删除。
- 如果正在生成回答或 Strata 正在启动/重启，前后端都会阻止切换（HTTP 409 / 按钮状态），不会把运行中的对话弄断。失败/忙碌时不会保存半套配置；异步重启失败沿用控制台现有错误展示与日志。

### 11.2 Strata 能力调研与实现边界

- 本机 Strata Terminal **0.2.34 / engine 0.1.84** 的 `strata launch --help` 明确有 `--model-path PATH`（已有分片文件夹，或一个 `.gguf` / `.strata`）与 `--custom-label NAME`，说明自定义 fine-tune / merge / quantization 原地使用、独立 run config、不替换官方 build。
- 但只给 `--model-path` 不够：`strata models import --plan --json PATH` 的 `plan.candidate_selection` 会推断基础 `family` / `model`（同时返回 `messages`、`issues`、`plain_issues`、`file_set_status`）；`strata launch` 对自定义文件仍须 `--family` 和 `--model` 指认它按哪个已发布规格运行。因此后端**不信任/不接受前端自选的基础系列**：先调用导入预检取得 Strata 推断值，再用这些值执行 `strata launch ... --plan --output json` 完整预检，成功后只存这组值。
- 真实只读探测（未启动/替换模型）：对 `D:\llama.cpp\models\Qwen3.6-35B-A3B-UD-Q4_K_M.gguf`（20.61 GB）`models import --plan` 返回 `ok=true`、`custom=true`、`file_set_status=plausible`，候选 `family=qwen36, model=UD-Q4_K_XL, family_title=Qwen3.6-35B-A3B`，并提示这些文件不是 Strata 精确测试过的 build、布局与 qwen36 UD-Q4_K_XL 一致。随后 `launch ... --plan` 返回 `ok=true`、plan `.model.title=Qwen3.6-35B-A3B UD-Q4_K_XL`、`model.own_files=true`、`download.gb=0`、`download.engine_missing=true`。说明可以按此选择，但首次实际启动可能需要先下载匹配引擎/做检查；UI 会把这条提示展示给用户。一次完整 `inspect_model_file` 在本机约 12.1 秒（导入预检 + launch plan 两个只读 CLI 调用）。
- 另一个真实文件 `D:\llama.cpp\models\Qwen3.5-9B-Q4_K_M.gguf` 的导入计划 `ok=false`，原因是 Qwen3.5 类型不受 Strata 引擎支持（其提示可用 llama-server Custom model API），UI 的红框据此显示拒绝原因且禁用应用。官方已安装的 `trunk40-UD-IQ4_XS.gguf` 直接当 `--model-path` 会被 Strata 拒绝（`not a model size Strata knows`），所以官方模式继续走原 `--family qwen4-35b-a3b --model UD-IQ4_XS`，不把官方内部 trunk 当成自定义文件；不是所有 GGUF 都能被这个功能运行，最终判据是 Strata 预检。
- 配置 `data/config.json` 的 `strata` 只新增可选键：`model_path`、`custom_label`、`custom_family`、`custom_model`，默认均空；原 `family/model/data_dir/context/...` 保留（官方 fallback）。本地模式 `StrataManager.launch_args` 发 `launch --family <custom_family> --model <custom_model> --model-path <path> --custom-label <label>`，仍附原 `--data-dir/--context/--vision/--tune skip/--mtp/...`；`model_path` 为空时与原官方参数完全一致。context 更新仍可用，重启时会沿用已选本地模型配置。
- 新 API：`POST /api/models/inspect {path}`（只读预检，返回 accepted/candidate/launch_plan/messages/issues）、`POST /api/settings/model {model_path, custom_label}`（空路径=恢复官方；成功返回 changed/restart_started，忙碌返回 409）。`GET /api/fs?path=&files=models` 才列 `.gguf/.strata` 文件；不带 `files=models` 的工作区文件夹选择仍只返回文件夹。
- TLH 的参考是 `panel/core/pickfile.py`（原生 OpenFileDialog / zenity / kdialog，只回传主动选的路径）、`panel/assets/ui/pick-file.js`、`panel/assets/ui/actions.js`（浏览填入输入框后需保存；应用并重启生效）。TLH-strata 没有 WebView2 C# `postMessage` 文件桥，所以沿用已经验证过的本机后端只读文件浏览器实现同样的「浏览 → 路径进入表单 → 检测/保存 → 重启」流程；没有照搬原生 PowerShell 对话框，也没有加入 TLH 的模型卡、多模型或自动发现附件功能。

### 11.3 自动化与真实验证

- Python 单测：**36/36 OK**（v0.0.3 的 27 项 + 新增 `tests/test_models.py` 9 项）。覆盖：绝对路径/扩展名/缺失/相对/根目录拒绝、本地标签清洗、模型模式文件列表只列两种文件且有大小；自定义 launch args 使用推断的 family/model/path/label 而不含官方值、`--plan` 不含 `--restart`、恢复官方后回到原 args；mock CLI 的导入计划+launch plan 调用顺序和参数、候选/提示/不支持返回；App apply 保存四字段并 `start(restart=True)`、第二次相同值 no-op、恢复官方重启并清空且保留原官方 model、忙碌/活动会话不调用预检或重启、预检失败/计划失败不改配置、CLI 不可用映射 400。
- Windows 原生壳重新编译到 0.0.4（`build.ps1` 成功、`build.ps1 -Test` ALL OK）；Linux 壳 `VERSION=0.0.4` 单测通过。前端 `node --check`、Python py_compile 通过；HTML 112 个 id 无重复，JS `$()` 引用 105 个无缺失。
- **真实浏览器 UI 验证**：Edge headless CDP，1600×1000；隔离的已 onboarded fixture 服务 `127.0.0.1:8098`（v0.0.4，默认官方模型，真实 Strata 连接）。**20 项 UI 检查全部通过，0 个未捕获 JS 异常**：
  1. 初始控制台模型区正确显示官方 `Qwen4-35B-A3B · UD-IQ4_XS`、路径/标签空、检测可用、应用禁用、恢复默认隐藏、来源标注官方；面板宽 455 无横向溢出。
  2. 点浏览打开标题「选择模型文件」、kicker `MODEL FILE BROWSER` 的文件选择器，空起点显示 C:\ D:\ E:\。转到真实 `D:\llama.cpp\models` 后显示 7 个 `.gguf` 文件及各自大小（目标 Qwen3.6 文件 20.61 GB）与上一级行；非模型文件不出现。选择行高亮，按钮变「使用此文件」。
  3. 点击使用后自动调用真实后端预检；约十几秒后绿色提示「Strata 已识别：Qwen3.6-35B-A3B UD-Q4_K_XL」「基础规格：qwen36 / UD-Q4_K_XL」及原始未实测 build 提示、可能需要准备引擎的提示；标签自动建议 `Qwen3.6-35B-A3B`；应用按钮启用，而当前配置卡仍是官方。**检测本身不写 config、不重启，真实 Strata 仍 connected / busy=false / model_path=""**。
  4. 改显示名「我的 Qwen3.6 微调」保持可用；改路径立即清除检测并禁用应用。真实选择不支持的 Qwen3.5 文件并检测，红色提示 Strata 原文（model type isn't supported / unsupported architecture），应用保持禁用。缺失路径也得到红色「不存在」；API 相对路径返回 HTTP 400「模型文件需要绝对路径」。
  5. 在官方配置上 POST 清空模型的恢复接口为安全 no-op：HTTP 200、changed=false、restart_started=false。流程结束真实 fixture 配置仍是官方且引擎已连接。
- 截图（1600×1000）：`docs/screenshots/model-file-panel.png`（控制台新增的模型文件组）、`model-file-picker.png`（真实模型文件浏览，含大小）、`model-file-detected.png`（真实 Strata 预检通过提示）。原始结果 `.cache/model-ui-result.json`；测试服务、Edge profile、隔离数据已清理。
- **没有做的操作 / 严格说明**：没有在真实引擎上点「使用此模型并重启」或「恢复官方默认」执行实际重启。当前真实配置仍为官方 Qwen4（`/api/state.runtime.model_path=""`，3 条真实会话与数据哈希未变，Strata connected）。成功应用后的配置持久化、`start(restart=True)` 调用和恢复官方由 mock 单测验证；真实 `launch --plan` 已验证 Strata 接受该 Qwen3.6 文件的参数组合，但首次真正切换可能触发引擎下载/硬件兼容检查，不能把预检通过说成已完成真实 qwen36 推理。
- README 保持用户要求的极简（只说明姊妹项目与源码安装），本文件的本地细节不写回 README。v0.0.4 改动提交并推送到当前 `linux` 分支，main 不动，仍无 tag/Release。

### 11.4 Linux 真机准备：per-user 数据目录与桌面快捷方式

- 调研 TLH 的 `linux` 分支（本地检出 `D:\llama-local-light-harness` 的 `linux` 提交 `0e5e794`，只读检查，未切分支）中的 `scripts/linux/README.md`：Windows 磁盘在 Linux 自动挂载、通常可读写，找盘示例 `/run/media/*/* /home/*/WinD /mnt/* /media/*/*`；NTFS 上脚本无执行位可用 `bash 文件路径` 直接运行。真机上的 `/mnt/d/TLH-strata` 是预期位置，但应先用该找盘循环确认。当前 WSL 里见到 `/mnt/d/TLH-strata`、`/mnt/d/Strata`（WSL 只是说明，不等于真机挂载名）。
- 上游 Strata 官方仓库 `Niko1221/Strata` 的 [Linux 安装说明](https://github.com/Niko1221/Strata/blob/main/docs/INSTALL.md)：推荐 Terminal 用户级安装脚本 `https://github.com/Niko1221/Strata/releases/latest/download/install.sh`，不含 sudo，解到 `${XDG_DATA_HOME:-~/.local/share}/strata/terminal/<version>` 并更新 `current`，在 `~/.local/bin/strata` 建软链；没有桌面入口。当前查询到的 latest Release 是 **v0.2.34**（资产有 linux-x86_64 Terminal/Control、CUDA12/CUDA13/HIP/SYCL 引擎）。安装脚本本身只装 Terminal/签验 feed，引擎和模型在 `strata launch`（或 TLH-strata 启动请求）时由 Strata 自己下载。桌面 AppImage 是另一个产品，不等同于 Terminal CLI；TLH-strata 需要 Terminal 的 `strata` 命令。
- Linux 上双系统共用仓库时，仓库里的 `data/config.json` 可能存的是 Windows 的 `D:\Strata\...` CLI/data 路径。为避免 Linux 误读，`shell/linux/tlh_strata_shell.py` 在 POSIX 且未显式设 `TLH_STRATA_DATA` 时，把传给后端的默认数据目录设为 `${XDG_DATA_HOME:-~/.local/share}/tlh-strata`。于是 Linux 是独立的 per-user 配置/会话/日志（首次仍需选总工作区），不会改 Windows 的 data 或把 Windows 聊天带过来；显式 `TLH_STRATA_DATA` 仍优先。WSL 中已验证 `XDG_DATA_HOME=/tmp/...` 时模块设置默认目录正确；原有纯 URL 单测/36 项总测试通过。
- `shell/linux/install-desktop-entry.sh` 已改写为同时写 `~/.local/share/applications/tlh-strata.desktop` 和真实桌面目录（`xdg-user-dir DESKTOP` / user-dirs.dirs / 回退 `~/Desktop`；兼容本地化目录，`TLH_STRATA_DESKTOP_DIR` 可覆盖）。`Exec=/bin/bash "<绝对 run.sh>"`、`Path` 指向仓库根、`Icon=shell/linux/assets/TLH-strata.png`、`StartupWMClass=tlh-strata`；通过 bash 启动所以 NTFS 无执行位也不怕。尝试 `gio set ... metadata::trusted true`，GNOME 若仍提示不受信任，右键允许启动一次。应用菜单和桌面两个文件都 chmod +x。WSL 临时目录实际生成并用 `desktop-file-validate` 验证，exit0、无警告；`bash -n` 通过。README 根文件未改。
- 使用步骤（面向真机）写进 `shell/linux/README.md`：先安装系统 GTK/WebKit 依赖与官方 Strata Terminal → `export PATH="$HOME/.local/bin:$PATH"`、`strata --version`/`strata doctor` → 从找盘结果 `bash shell/linux/install-desktop-entry.sh` 生成图标 → 双击或 `bash shell/linux/run.sh` → 首次选 Linux 上的总工作区（如 `~/TLH-strata-workspaces`）→ 控制台看 Strata 状态/启动或选择本地模型文件。TLH-strata 的 Linux 默认配置要求 Strata 在 **127.0.0.1:8091**；原生壳发现未连接会请求后端在该端口启动。若先自行 guided launch，需要注意端口不是官方默认8080，而是8091。日志在 `~/.local/share/tlh-strata/logs/`。
- 真机 NVIDIA 驱动/实际引擎下载未在本次 Windows/WSL 会话来验证，不能声称真机已跑通；实际按 [Strata INSTALL](https://github.com/Niko1221/Strata/blob/main/docs/INSTALL.md) 的驱动/显卡要求先 `nvidia-smi` 检查。
- **真机挂载以 TLH 开发交接为准（纠正上一条推断）**：`TLH-开发会话必读.md`、`v0.3.1-交接-2026-12-19.md` §13.3、`v0.3-开发进度表.md` §0.4 写明真机 D 盘挂载是 `/home/w-l-delta/WinD`，不是 `/mnt/d`；Windows 仓库 `D:\llama-local-light-harness` 对应 `/home/w-l-delta/WinD/llama-local-light-harness`，Linux 安装目录在 `/home/w-l-delta/llama-local-light-harness`。真机已经装好 TLH、系统 Python/驱动，不需要按通用 Linux 教程再要求安装驱动/Python；WSL 只是测试环境，不是真机。该文档还明确 **Linux 不访问 GitHub，D 盘挂载就是发布通道**。所以给真机的 Strata 安装指引应走本地镜像，不能只给 GitHub curl。后续 Windows 下载的离线包放在 `D:\StrataLinux\release`（Linux 对应 `/home/w-l-delta/WinD/StrataLinux/release`）；不改 TLH 任何文件。
- **用户反馈后的 Windows 壳收尾**：WinForms 顶部「文件 / 查看 / 帮助」MenuStrip 没有实际作用，整条删除；`MainForm.cs` 去掉字段、菜单构建、`Controls.Add(menu)`、仅菜单使用的 ReloadPage/OpenDevTools 方法。现在窗口只有原生标题栏+最大化/关闭+WebView2 页面。`shell/windows/README.md` 同步；旧第9节和旧 `native-windows.png` 是历史记录，保留不改。重新 csc 构建、`build.ps1 -Test`、启动并截图（`.cache/native-no-menu.png`）确认无菜单条。根 README 继续极简不动。

### 11.5 真机一键脚本（`install-linux.sh`，真机挂载纠正）

- 用户指出真机信息在 `D:\deepseek harness工作区\折腾区-AI许愿池\TLH-开发会话必读.md` 等 TLH 交接记录里，重新只读核对：真机 D 盘挂载 **`/home/w-l-delta/WinD`**；Windows `D:\llama-local-light-harness` 对应 `/home/w-l-delta/WinD/llama-local-light-harness`；TLH Linux 安装目录 `/home/w-l-delta/llama-local-light-harness`；真机已装好 TLH、Python/GPU驱动环境；**Linux 不访问 GitHub，D盘挂载是发布通道**。因此之前 `/mnt/d` 及驱动/Python通用说明对这不是正确建议。TLH 文件未修改。
- Windows 已准备离线发布目录 `D:\StrataLinux\release`（真机 `/home/w-l-delta/WinD/StrataLinux/release`）：官方 v0.2.34 `install.sh`、manifest、latest.json、SHA256SUMS、strata-feed.json + sig，以及 `strata-control-0.1.84-linux-x86_64.tar.gz`（96,857,790B）、`strata-q4-lite-0.1.84-linux-x86_64-cuda-cuda12.tar.gz`（875,716,206B）、`...cuda13.tar.gz`（562,491,703B）。三包 Get-FileHash 对照官方 SHA256SUMS 全部 OK。WSL 里用 `python3 -m http.server --directory /mnt/d/StrataLinux/release` + `STRATA_FEED=http://127.0.0.1:18099` 在隔离前缀实际安装 Terminal：`Checksum ok`、`Signature ok`、`Installed` exit0；随后清理临时安装与测试 HTTP server。镜像**不含模型权重**；官方 Linux launch plan 对新数据目录需下载33.7GB，D盘当时仅剩约20GB，不能把整套模型放到 WinD。
- 检查本机实测模型组成：Windows `D:\Strata\data` 的 models 目录约50.09GiB、packs 目录约0.76GiB，合计约50.85GiB；运行配置 actual native=`trunk40-UD-IQ4_XS.gguf` 18.55GB、PLE=`Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf` 10.73GB、expert-profile、mtp-rt0.861GB、pack0.763GB；还带官方原始分片 `...UD-IQ4_XS-00001-of-00002.gguf` 等。sidecar `.prepared.json` 只存大小/摘要/时间，无 Windows 绝对路径。WSL 用刚安装的 Linux Terminal 执行只读 `strata launch ... --data-dir /mnt/d/Strata/data --feed localhost --plan --output json`：**ok=True、title Qwen Qwen4-35B-A3B UD-IQ4_XS、download_gb=0**、提示 “the model is already on this computer”，仅 engine_missing=true；证实 Linux Strata 认这套 Windows 模型/pack 数据，脚本复制整个 data 目录到本地后不依赖 WinD。没有在 WSL 真正启动第二份大模型（Windows 真 Strata 正在占8GB显存，避免抢卡），也没有直接访问真机；真机实际启动由脚本执行并自动记日志。
- 新增根脚本 **`install-linux.sh`** 一条命令完成：GTK绑定检查（缺才 apt）、本地回环临时 HTTP 离线源、官方安装器装 Terminal（本地 `~/.local/share/strata/terminal`，`~/.local/bin/strata`）、复制运行所需项目到 `~/TLH-strata`（不含 `.git/.cache/data`，写 `.tlh-strata-installed` marker，重跑原子换旧版）、把 `WinD/Strata/data` rsync/cp 到 `~/.local/share/strata/data`（50GB，重跑 marker 幂等、断点续传 rsync --partial，4GB空间余量预检）、Linux `--plan` 断言 download_gb=0、带 `--feed` `STRATA_UPDATE_FEED` 首次 launch 安装 Linux 引擎/启动8091并查 `/health`、调用本地项目 desktop helper生成快捷方式、验证应用菜单项不含 WinD、最后无 `STRATA_UPDATE_FEED` 启动本地 GTK app。app 数据走既有 per-user `~/.local/share/tlh-strata`，与 Windows 配置隔离。
- 自动诊断：脚本 `tee` 全部 stdout/stderr 到 `~/tlh-strata-install-last.log`，ERR trap 记退出码/出错行/命令，EXIT trap 无论成功失败复制到 **`D:\tlh-strata-install-last.log`**（Linux 写 `/home/w-l-delta/WinD/tlh-strata-install-last.log`）供我们读；复制失败只提示保留本地日志，不影响安装。脚本 `--check-only` 在 WSL 以 `TLH_STRATA_WIN_ROOT=/mnt/d` 只读预检通过（7个离线文件+模型源+GTK4.1+Python3.12+磁盘信息，exit0），`bash -n` 通过。未在 WSL 跑完整安装避免复制50GB/第二个模型抢 GPU。真机需要运行后发回日志才能确认最终实际结果。
- `shell/linux/README.md` 已改为真机 `/home/w-l-delta/WinD` 路径和离线镜像现实，推荐一键脚本，只有 GTK GI 检查失败才装 apt 包，不再要求驱动/Python/pip，也不让真机 curl GitHub。根 README 仍原文不动。
- **最新用户指令（取代上面的 model copy/provision 设计）**：「不要复制模型文件。我自己弄。相关检测也不用了。」`install-linux.sh` 已重写为只安装应用+Strata Terminal+快捷方式：完全移除 SOURCE_MODELS/MODEL_DEST、模型/`.gguf`/packs 存在性检查、约50GB空间检查、模型 rsync、`strata launch --plan`、`download_gb` 断言、首次 `strata launch`/引擎 provision、`/health` 检查和自动打开 app。脚本不会启动 Strata（避免原生壳自动 nudge 默认模型而触网/下载）；`--skip-start` 旧选项改为提示无需使用。安装结束仅保留本地 `~/TLH-strata`、`~/.local/share/strata/terminal`/`~/.local/bin/strata`、快捷方式和诊断日志。模型、是否复制、引擎和首次启动完全由用户处理。WSL `bash -n` + `--check-only` exit0，日志明示 no model operations；全文搜索脚本无 `SOURCE_MODELS|MODEL_DEST|strata launch|rsync|download_gb|Qwen4|.gguf` 等模型操作。离线镜像文件仍留在 D 供用户自取，但脚本不碰。README 根仍未改。
