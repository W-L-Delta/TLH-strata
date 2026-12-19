# 来源与第三方声明

TLH-strata 是一个独立的本地聊天客户端，不是 TLH 的改名版本，也不是 Strata 官方产品。

## 设计与来源

- 界面布局、白底蓝色调、参数分组和 session 交互参考了作者自己的
  [TLH / llama-local-light-harness](https://github.com/W-L-Delta/llama-local-light-harness)（MIT）。
  本仓库的 HTML、CSS、JavaScript 和 Python 后端为新写的轻量实现，没有复制 TLH 的控制面。
- `web/assets/avatars/user.png` 是从 TLH 仓库复用的默认用户头像图（作者自己的资产，随 TLH 以 MIT 发布）。
- Windows 原生壳中 `shell/windows/src/PythonFinder.cs`、`SingleInstance.cs`、`MiniJson.cs` 由 TLH `chat-app/src/` 的对应文件适配（命名空间/互斥锁名改成 TLH-strata，并补了单实例/启动诊断用途的少量注释）；依赖的 MIT 条件保留。
- v0.0.3 的分级工作区与首次选择按 TLH 的 `web/assets/chat/workspaces.js`、`render-sidebar.js`、`state.js`、`dialogs.js` 和 `panel/core/panelfs.py` 的设计/规则**重新实现**（复用总工作区→工作区→会话结构、首次 root 选择、默认工作区、目录名去重、legacy 旧路径语义、只读文件夹浏览规则；没有复制 TLH 的完整会话状态或工具权限代码）。TLH 由 `Copyright (c) 2026 llama-local-chat contributors` 以 MIT 发布；相应适配部分同样遵循 [`licenses/TLH-MIT.txt`](licenses/TLH-MIT.txt)。
- v0.0.4 的本地模型文件选择参考了 TLH 的 `panel/core/pickfile.py`、`panel/assets/ui/pick-file.js`、`panel/assets/ui/actions.js` 的交互（浏览只回填路径、保存后重启生效、取消不算错误）；TLH-strata 用自己已有的本机后端只读文件浏览接口实现，没有复制其原生对话框实现或模型卡逻辑。相应设计思路同样按 TLH 的 MIT 许可使用。
- TLH 的原许可全文：`Copyright (c) 2026 llama-local-chat contributors`，MIT。上游仓库的 [LICENSE](https://github.com/W-L-Delta/llama-local-light-harness/blob/main/LICENSE)；完整副本也保存在 [`licenses/TLH-MIT.txt`](licenses/TLH-MIT.txt)。

## Microsoft WebView2 SDK（仅 Windows 构建）

- Windows 壳使用 **Microsoft.Web.WebView2** 的托管 DLL 作为构建依赖，并调用系统自带的 WebView2 Runtime。
- 这些 Microsoft 二进制文件**不随本仓库提交**（`.gitignore` 排除了 exe 和 DLL，和 TLH 的做法一致）。构建者需从官方 NuGet 包或本机已安装的 TLH 获得，说明见 `shell/windows/lib/README.md`。
- Microsoft 的软件许可属于 Microsoft；这里仅列出依赖来源，不重新分发它们的二进制。Linux 壳不需要它们。

## KaTeX

本仓库的 `web/vendor/katex/` 来自 TLH 仓库的离线 KaTeX 包，用于公式渲染。它是第三方软件，不属于本项目原创部分。

- 项目：https://katex.org/
- 许可：MIT，`Copyright (c) 2013-2020 Khan Academy and other contributors`
- 许可全文保留在 [`web/vendor/katex/LICENSE`](web/vendor/katex/LICENSE)。

## Strata

- 项目：https://github.com/Niko1221/Strata
- 本项目**不打包** Strata 的源码、引擎或模型；运行时依赖用户另行安装的 Strata Terminal 与 Strata 自己取得的模型。
- Strata 是 Niko1221 及贡献者的 MIT 项目；其发行包还包含各自的第三方组件与模型许可，详见上游仓库的 `LICENSE`、`notices/` 和所用模型卡。
- TLH-strata 与 Strata 项目没有隶属关系，也没有得到其官方背书。“Strata”仅用于事实性说明所调用的推理引擎。

## 模型

Qwen4-35B-A3B 等模型权重及其量化包遵循各自许可，不属于本项目。模型由 Strata Terminal 下载、校验和管理，放在 D 盘 Strata 数据目录，不进入本仓库。
