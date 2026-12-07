# Database Operations (Neon/Postgres)

## Schema & migrations
- ORM models: `backend/models/*`
- App startup creates/verifies tables and applies small ad-hoc column migrations (`backend/main.py`).
- For production schema changes: add Alembic migration, test on staging DB, then deploy.

## Backup & recovery (Neon)
- Backups: enable/verify Neon automatic backups/PITR in Neon project settings.
- Retention: set per Neon plan (record chosen retention here): `RETENTION_DAYS=__`.
- RPO target: `__ minutes/hours` (set in ops). RTO target: `__ minutes/hours`.
- Restore test: quarterly restore drill into a new Neon branch/database, run `GET /api/health` and smoke tests, record result/date.
- Backup storage/encryption: managed by Neon/provider; verify encryption-at-rest enabled.
- Disaster recovery: restore latest PITR/backup to new DB, set `DATABASE_URL` in Vercel env, redeploy API, run smoke.

## Replication / failover
- Neon handles storage durability; read replicas/failover depend on plan. If enabled: monitor replication lag, test failover, verify read replica consistency.

## Verification commands
```powershell
$env:PYTHONPATH='.'; .\.venv\Scripts\python.exe scripts/db_check.py
$env:PYTHONPATH='.'; .\.venv\Scripts\python.exe scripts/benchmark_api.py
```
