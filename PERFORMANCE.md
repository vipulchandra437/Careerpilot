# Performance Baseline

Local ASGI smoke benchmark (`scripts/benchmark_api.py`, 2026-03-11, local Windows dev, SQLite, warm process):

| Endpoint | n | avg | p95 | p99 | ok |
|---|---:|---:|---:|---:|---:|
| `/api/health` | 30 | 1209.9 ms | 1433.3 ms | 2356.7 ms | 30/30 |
| concurrent `/api/health` | 50 | - | - | - | 50/50 |

## SLA targets (initial)
- Public/health endpoints: p95 < 2000 ms, p99 < 3000 ms (cold/warm serverless may spike).
- Authenticated read APIs: p95 < 1500 ms.
- LLM/sandbox endpoints: excluded from strict SLA (external dependency); enforce timeouts/rate limits.

## Notes / limits
- Baseline is local smoke (ASGITransport), not production load. Production P95/P99 should be measured from Vercel/Neon logs or APM.
- DB safeguards in place: connection pre-ping/pool recycle/timeout, query timeout, slow-query logging (>500ms), indexes.
- Rate limits: global 120/min/IP, login 10/min/IP+email, signup 5/min/IP, sandbox 20/min/user.
- Concurrent smoke: 50 parallel health requests succeeded (no 5xx/429 in local test transport).

## Run
```powershell
$env:PYTHONPATH='.'; .\.venv\Scripts\python.exe scripts/benchmark_api.py
```
