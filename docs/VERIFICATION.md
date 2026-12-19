# TLH-strata 实测记录

- 日期：2026-12-19（本机时间，UTC+8）
- 项目：`TLH-strata` v0.0.2（GitHub：<https://github.com/W-L-Delta/TLH-strata>，仅推送源码/文档，**无 tag、无 Release**；v0.0.1 的流式修复见第 7 节，v0.0.2 的设置/头像/思考强度回归见第 8 节，版本回退与双端原生壳见第 9 节）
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

**v0.0.2 仍然没有 TLH 的「工作区」功能**：没有工作区分组、聊天绑定文件夹、跨会话的系统提示/路径权限或按项目组织。当前左侧只有扁平的历史会话列表。状态里也没有 `workspaces` 字段。数据仍然是 `data\config.json`（含资料）和 `data\conversations.json`。这是后续功能，不在本次三项修改里。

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
