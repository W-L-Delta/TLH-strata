#requires -Version 5.1
<#
  Undo the temporary change made while testing Strata on this machine:
  re-enable TLH's scheduled task "tlh-keepalive" and optionally start TLH's
  existing llama-server immediately.  This does NOT touch Strata.
#>
param([switch]$StartNow)
$ErrorActionPreference = 'Stop'
$task = Get-ScheduledTask -TaskName 'tlh-keepalive' -ErrorAction SilentlyContinue
if (-not $task) { Write-Host 'Scheduled task tlh-keepalive was not found.' }
else {
    Enable-ScheduledTask -TaskName 'tlh-keepalive' | Out-Null
    Write-Host 'tlh-keepalive is enabled again.'
}
if ($StartNow) {
    $launcher = 'D:\llama.cpp\scripts\start-llama.ps1'
    if (Test-Path -LiteralPath $launcher) {
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $launcher -EnsureRunning
    } else { Write-Warning "TLH launcher not found at $launcher; open TLH and start the model from there." }
}
