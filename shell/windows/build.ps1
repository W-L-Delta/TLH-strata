#requires -Version 5.1
<#
  Build the TLH-strata native window on Windows.

  Needs only what Windows already has: the .NET Framework 4.x C# compiler and
  the three WebView2 files described in .\lib\README.md.  The output is
  shell\windows\TLH-strata.exe plus those DLLs beside it.

  Usage:
      powershell -ExecutionPolicy Bypass -File .\build.ps1
      powershell -ExecutionPolicy Bypass -File .\build.ps1 -RestoreLib   # copy WebView2 DLLs from a TLH checkout
#>
param(
    [switch]$Test,
    [switch]$RestoreLib,
    [string]$TlhCheckout = 'D:\llama-local'
)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $csc)) { throw 'csc.exe not found (needs .NET Framework 4.x on Windows)' }
$lib = Join-Path $here 'lib'
$coreDll = Join-Path $lib 'Microsoft.Web.WebView2.Core.dll'
$formDll = Join-Path $lib 'Microsoft.Web.WebView2.WinForms.dll'
$loaderDll = Join-Path $lib 'WebView2Loader.dll'
if ($RestoreLib) {
    $sourceLib = Join-Path $TlhCheckout 'chat-app\lib'
    if (-not (Test-Path -LiteralPath (Join-Path $sourceLib 'Microsoft.Web.WebView2.Core.dll'))) {
        throw "WebView2 DLLs not found in $sourceLib; see lib\README.md."
    }
    New-Item -ItemType Directory -Force -Path $lib | Out-Null
    Copy-Item (Join-Path $sourceLib '*.dll') $lib -Force
    Write-Host "Copied WebView2 DLLs from $sourceLib"
}
if (-not $Test) {
    foreach ($d in @($coreDll, $formDll, $loaderDll)) {
        if (-not (Test-Path -LiteralPath $d)) {
            throw ("Missing dependency: {0}`nSee shell\windows\lib\README.md (or run build.ps1 -RestoreLib with a local TLH checkout)." -f $d)
        }
    }
}

if ($Test) {
    # Only pure logic: PythonFinder/MiniJson have no WinForms or WebView2 dependency.
    $testOut = Join-Path $here 'tests\shell-logic-tests.exe'
    New-Item -ItemType Directory -Force -Path (Join-Path $here 'tests') | Out-Null
    & $csc /nologo /codepage:65001 /target:exe "/out:$testOut" `
        /r:System.dll `
        (Join-Path $here 'src\MiniJson.cs') `
        (Join-Path $here 'src\PythonFinder.cs') `
        (Join-Path $here 'tests\ShellLogicTests.cs')
    if ($LASTEXITCODE -ne 0) { throw "test compile failed (exit $LASTEXITCODE)" }
    & $testOut
    exit $LASTEXITCODE
}

$exe = Join-Path $here 'TLH-strata.exe'
$ico = Join-Path $here 'assets\TLH-strata.ico'
$man = Join-Path $here 'app.manifest'
$src = @(Get-ChildItem (Join-Path $here 'src\*.cs') | Sort-Object Name | ForEach-Object { $_.FullName })
if ($src.Count -eq 0) { throw 'No C# source files in src\' }

$running = @(Get-Process -Name 'TLH-strata' -ErrorAction SilentlyContinue | Where-Object {
    $procPath = $null
    try { $procPath = $_.Path } catch { }
    $procPath -eq $exe
})
if ($running.Count -gt 0) { throw 'TLH-strata.exe is running; close the window before rebuilding.' }

$args = @(
    '/nologo', '/codepage:65001', '/target:winexe', '/platform:x64', '/optimize+',
    "/out:$exe", "/win32icon:$ico", "/win32manifest:$man",
    '/r:System.Windows.Forms.dll', '/r:System.Drawing.dll',
    "/r:$coreDll", "/r:$formDll"
) + $src
Write-Host 'Compiling TLH-strata.exe...' -ForegroundColor Cyan
& $csc @args
if ($LASTEXITCODE -ne 0) { throw "compile failed (exit $LASTEXITCODE)" }

Copy-Item -LiteralPath $coreDll -Destination $here -Force
Copy-Item -LiteralPath $formDll -Destination $here -Force
Copy-Item -LiteralPath $loaderDll -Destination $here -Force
Write-Host "Built: $exe" -ForegroundColor Green
