# shell/windows/lib

Build-time WebView2 files. They are not committed (same policy as TLH).

| File | Comes from |
|---|---|
| `Microsoft.Web.WebView2.Core.dll` | NuGet `Microsoft.Web.WebView2` → `lib/net45/` |
| `Microsoft.Web.WebView2.WinForms.dll` | same package → `lib/net45/` |
| `WebView2Loader.dll` | same package → `runtimes/win-x64/native/` |

On this machine TLH already keeps a working set in `D:\llama-local\chat-app\lib`.
From `shell\windows`:

```powershell
New-Item -ItemType Directory -Force .\lib | Out-Null
Copy-Item D:\llama-local\chat-app\lib\Microsoft.Web.WebView2*.dll .\lib\
Copy-Item D:\llama-local\chat-app\lib\WebView2Loader.dll .\lib\
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

Or fetch the NuGet package yourself (any recent WebView2 SDK with net45 assemblies works):

```powershell
curl.exe -L -o "$env:TEMP\webview2.zip" https://www.nuget.org/api/v2/package/Microsoft.Web.WebView2/1.0.3405.78
Expand-Archive "$env:TEMP\webview2.zip" "$env:TEMP\webview2" -Force
Copy-Item "$env:TEMP\webview2\lib\net45\Microsoft.Web.WebView2.*.dll" .\lib\
Copy-Item "$env:TEMP\webview2\runtimes\win-x64\native\WebView2Loader.dll" .\lib\
```

The **WebView2 Runtime** (different from these build DLLs) is required at run time. Windows 11 includes it; on Windows 10 install Microsoft Edge WebView2 Runtime if needed. This project doesn't ship Microsoft binaries.
