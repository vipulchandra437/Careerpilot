param(
  [string]$RunDir = (Join-Path $env:TEMP ("careerpilot-m6-run-" + (Get-Date -Format yyyyMMdd-HHmmss))),
  [int]$BackendPort = 8010,
  [int]$FrontendPort = 3010
)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
New-Item -ItemType Directory -Force -Path $RunDir | Out-Null
$backendDb = Join-Path $RunDir 'backend.db'
$interviewDb = Join-Path $RunDir 'interview.db'
$jwt = "m6-test-secret-not-for-production" # test-only, not a real secret

# Backend DB
$env:DATABASE_URL = "sqlite+aiosqlite:///$($backendDb -replace '\\','/')"
$env:JWT_SECRET_KEY = $jwt
$env:OPENROUTER_API_KEY = ''
$env:APP_ENV = 'development'
Push-Location $repo
.\.venv\Scripts\python.exe -m alembic upgrade head | Out-Null
Pop-Location

# Prisma DB
Push-Location (Join-Path $repo 'frontend')
$env:INTERVIEW_DATABASE_URL = "file:$($interviewDb -replace '\\','/')"
npx --no-install prisma migrate deploy --schema prisma/schema.prisma | Out-Null
Pop-Location

# Launchers
$be = @"
@echo off
set DATABASE_URL=sqlite+aiosqlite:///$($backendDb -replace '\\','/')
set JWT_SECRET_KEY=$jwt
set OPENROUTER_API_KEY=
set APP_ENV=development
set CORS_ORIGINS=http://127.0.0.1:$FrontendPort
set FRONTEND_URL=http://127.0.0.1:$FrontendPort
cd /d $repo
\".\\.venv\\Scripts\\python.exe\" -m uvicorn backend.main:app --host 127.0.0.1 --port $BackendPort
"@
$fe = @"
@echo off
set BACKEND_API_URL=http://127.0.0.1:$BackendPort
set INTERVIEW_DATABASE_URL=file:$($interviewDb -replace '\\','/')
set JWT_SECRET_KEY=$jwt
set NODE_ENV=development
cd /d $repo\frontend
npm run dev -- --hostname 127.0.0.1 --port $FrontendPort
"@
Set-Content (Join-Path $RunDir 'start-backend.cmd') $be -Encoding ascii
Set-Content (Join-Path $RunDir 'start-frontend.cmd') $fe -Encoding ascii
$bp = Start-Process -FilePath (Join-Path $RunDir 'start-backend.cmd') -WorkingDirectory $repo -PassThru -WindowStyle Hidden
$fp = Start-Process -FilePath (Join-Path $RunDir 'start-frontend.cmd') -WorkingDirectory (Join-Path $repo 'frontend') -PassThru -WindowStyle Hidden
@{RunDir=$RunDir;BackendPid=$bp.Id;FrontendPid=$fp.Id;BackendUrl="http://127.0.0.1:$BackendPort";FrontendUrl="http://127.0.0.1:$FrontendPort"} | ConvertTo-Json | Set-Content (Join-Path $RunDir 'run.json') -Encoding UTF8
Write-Host "RunDir=$RunDir"
Write-Host "BackendPid=$($bp.Id) FrontendPid=$($fp.Id)"
