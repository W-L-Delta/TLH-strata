#requires -Version 5.1
<# Stop only the TLH-strata web client recorded in logs\web.pid. Strata itself
   is left running; use the console (or `strata launch --stop`) for the engine. #>
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$pidFile = Join-Path $root 'logs\web.pid'
if (-not (Test-Path -LiteralPath $pidFile)) { Write-Host 'No logs\web.pid; nothing to stop.'; exit 0 }
$webPid = [int](Get-Content -LiteralPath $pidFile -TotalCount 1)
$proc = Get-CimInstance Win32_Process -Filter "ProcessId=$webPid" -ErrorAction SilentlyContinue
if (-not $proc) { Write-Host "TLH-strata process $webPid is not running."; Remove-Item -LiteralPath $pidFile -ErrorAction SilentlyContinue; exit 0 }
if ($proc.CommandLine -notmatch 'tlh_strata') { throw "Refusing to stop PID $webPid because it is not the TLH-strata web client." }
Stop-Process -Id $webPid -ErrorAction Stop
Remove-Item -LiteralPath $pidFile -ErrorAction SilentlyContinue
Write-Host "Stopped TLH-strata web client (PID $webPid). Strata keeps running."
