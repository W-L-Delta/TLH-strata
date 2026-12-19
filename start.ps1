#requires -Version 5.1
<#
  Start TLH-strata (web client) and make sure the local Strata engine is up.
  The script is intentionally only a convenience wrapper around two ordinary
  processes; it does not install or modify Strata.
#>
param(
    [int]$Port = 0,
    [switch]$NoBrowser
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $root
if ($Port -le 0) { $Port = if ($env:TLH_STRATA_PORT) { [int]$env:TLH_STRATA_PORT } else { 8097 } }
$base = "http://127.0.0.1:$Port"
$logs = Join-Path $root 'logs'
New-Item -ItemType Directory -Force -Path $logs | Out-Null

$python = if ($env:TLH_STRATA_PYTHON) { $env:TLH_STRATA_PYTHON } else { (Get-Command python.exe -ErrorAction Stop).Source }
if (-not (Test-Path -LiteralPath $python)) { throw "Python not found: $python" }

function Test-Web {
    try {
        $null = Invoke-RestMethod -Uri "$base/api/state" -TimeoutSec 2
        return $true
    } catch { return $false }
}

if (-not (Test-Web)) {
    $outLog = Join-Path $logs 'web.out.log'
    $errLog = Join-Path $logs 'web.err.log'
    $proc = Start-Process -FilePath $python -ArgumentList @('-m', 'tlh_strata', '--port', "$Port") `
        -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput $outLog -RedirectStandardError $errLog -PassThru
    $proc.Id | Set-Content -LiteralPath (Join-Path $logs 'web.pid') -Encoding ASCII
    $ready = $false
    for ($i = 0; $i -lt 60; $i++) {
        Start-Sleep -Milliseconds 200
        if ($proc.HasExited) { break }
        if (Test-Web) { $ready = $true; break }
    }
    if (-not $ready) {
        $tail = ''
        if (Test-Path -LiteralPath $errLog) { $tail = (Get-Content -LiteralPath $errLog -Tail 12 -ErrorAction SilentlyContinue) -join "`n" }
        throw "TLH-strata did not start on $base. See logs\web.err.log`n$tail"
    }
} else {
    Write-Host "TLH-strata is already running: $base"
}

# If Strata is down, the web client can launch it for us.  First-time setup
# (engine download / model preparation) runs in the background and the console
# reports progress; this script does not wait for the model to load.
try {
    $state = Invoke-RestMethod -Uri "$base/api/state" -TimeoutSec 8
    if (-not $state.strata.connected -and -not $state.strata.busy) {
        Write-Host 'Strata is not serving yet; asking TLH-strata to launch it...'
        $null = Invoke-RestMethod -Uri "$base/api/strata/start" -Method Post -ContentType 'application/json' -Body '{}' -TimeoutSec 10
    }
} catch {
    Write-Warning ("Could not check/start Strata: " + $_.Exception.Message + "`nOpen the console in the page for the detailed error.")
}

Write-Host "TLH-strata: $base"
if (-not $NoBrowser) { Start-Process $base }
