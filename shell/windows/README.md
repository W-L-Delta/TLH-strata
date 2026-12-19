# TLH-strata Windows native shell

A native **WinForms + WebView2** window around the same local web UI. It is
modelled on TLH's `chat-app/tlh.exe`: the shell only starts/points at the
ordinary Python backend, it contains no model or engine code.

## Build

Requirements on Windows:

- .NET Framework 4.x (`C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe`
  is enough — no .NET SDK);
- the three build-time WebView2 files in `lib\` (not committed, see
  `lib\README.md`);
- WebView2 Runtime at run time (Windows 11 includes it; install Evergreen
  Runtime on old Windows 10 if missing).

```powershell
# On this machine TLH already has a working WebView2 SDK copy:
powershell -ExecutionPolicy Bypass -File .\build.ps1 -RestoreLib
powershell -ExecutionPolicy Bypass -File .\build.ps1
powershell -ExecutionPolicy Bypass -File .\build.ps1 -Test
```

Outputs (gitignored, like TLH's `chat-app/*.exe` / DLLs):
`shell\windows\TLH-strata.exe`, the two managed WebView2 DLLs and
`WebView2Loader.dll` next to it. Source lives in `src\`.

## What it does

- Starts the normal backend with `pythonw`/`python -m tlh_strata --port 8097`
  (working directory is the repo root) when `/api/state` doesn't identify as
  TLH-strata. `PythonFinder.cs` and `MiniJson.cs` are adapted from TLH (MIT).
- Asks the backend once to launch Strata if it is neither connected nor busy;
  the page shows download/loading progress.
- Loads `http://127.0.0.1:8097/` in WebView2 with a native title bar, app icon,
  and one-instance mutex. There is no native menu strip: the page already has
  settings, console, theme toggle, links and normal browser shortcuts (Ctrl+R /
  Ctrl+Shift+I). Closing the window does not stop backend or Strata.
- Keeps the main frame on `http://127.0.0.1:8097` / `about:blank`; other
  `http(s)` URLs go to the desktop browser, non-web schemes are blocked.
- Remembers window size/position in `%LOCALAPPDATA%\TLH-strata\window.txt`.
  Starts at 1280×860 CSS-like logical size scaled for the display DPI; if it
  won't fit, starts maximized (avoids WinForms `CenterScreen` mixing DIP and
  physical pixels at 150% scaling).
- `AutoScaleMode=None` + explicit DPI scaling keeps the layout predictable.

## State and diagnostics

Normal state directory: `%LOCALAPPDATA%\TLH-strata`
(`shell.log`, `window.txt`, `WebView2\` profile).

Environment overrides:

| Variable | Purpose |
|---|---|
| `TLH_STRATA_ROOT` | repo root (auto-detected by walking up to `tlh_strata\app.py`) |
| `TLH_STRATA_PYTHON` | explicit Python executable (otherwise TLH's PythonFinder order) |
| `TLH_STRATA_STATE_DIR` | state directory instead of LocalAppData (portable/testing) |
| `TLH_STRATA_TRACE` | append optional startup traces to this file |
| `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` | standard WebView2 arg override, e.g. a debugging port for tests |

If LocalAppData is not writable (for example a restricted parent sandbox) the
shell automatically falls back to `<repo>\.cache\native-state`, then the
system temp folder, instead of failing with "访问被拒绝".

Optional startup trace (used for verification): set `TLH_STRATA_TRACE` to a
writable file; Main/MainForm/Boot log only timestamps and milestone names.
No telemetry, no network apart from the loopback app URL.

## Tests

`build.ps1 -Test` compiles `MiniJson.cs`, `PythonFinder.cs` and
`tests\ShellLogicTests.cs` only (no WinForms/WebView2) and runs checks:
nested JSON parse, bool/string fields, invalid/trailing JSON rejected, PATH
fallback, launcher prefix.

Native runtime was tested on this machine with .NET Framework csc output:
WinForms window title `TLH-strata`, WebView2 target `TLH-strata · 本地对话`
at `http://127.0.0.1:8097/`, 6 WebView2 processes, CDP viewport 1266×800 CSS
at devicePixelRatio 1.5 with sidebar visible. Screenshot:
`docs\screenshots\native-windows.png`.
