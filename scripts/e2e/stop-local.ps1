param([string]$RunDir)
$ErrorActionPreference = 'SilentlyContinue'
if (-not $RunDir) { Write-Error "Provide -RunDir"; exit 1 }
$run = Get-Content (Join-Path $RunDir 'run.json') | ConvertFrom-Json
# stop listeners on known ports
Get-NetTCPConnection -LocalPort 8010,3010 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
if ($run.BackendPid) { Stop-Process -Id $run.BackendPid -Force -ErrorAction SilentlyContinue }
if ($run.FrontendPid) { Stop-Process -Id $run.FrontendPid -Force -ErrorAction SilentlyContinue }
Write-Host "stopped"
