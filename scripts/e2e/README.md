# Careerpilot M6 Browser E2E (local isolated)

## Prereqs
- Python venv at `.venv` with backend deps
- Node/npm in `frontend/`
- System Chrome (or set `CHROME_PATH`)
- Playwright installed in an isolated dir (not committed): `npm init -y && npm i playwright` in a temp folder, set `PLAYWRIGHT_DIR` to that folder

## Safety
- Uses disposable SQLite DBs in a temp run dir
- Sets matching `JWT_SECRET_KEY` for backend and frontend (test-only)
- Empties `OPENROUTER_API_KEY`
- Do not point at production DB/services

## Run
```powershell
$env:PLAYWRIGHT_DIR="C:\path\to\temp\pw"
$env:CHROME_PATH="C:\Program Files\Google\Chrome\Application\chrome.exe"  # optional
powershell -ExecutionPolicy Bypass -File scripts/e2e/start-local.ps1
# in another shell (or after start): node scripts/e2e/browser-auth.mjs
powershell -ExecutionPolicy Bypass -File scripts/e2e/stop-local.ps1
```

`browser-auth.mjs` prints JSON results and writes `m6-batch-a-results.json` to the run dir.
