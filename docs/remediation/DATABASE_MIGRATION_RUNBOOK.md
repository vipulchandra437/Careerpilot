# Database Migration Runbook (Stage 2)

Safety rules: no production DB access/modification in this stage. Use disposable DBs for verification. Do not print secrets.

## 1) Fresh local database initialization (backend / SQLAlchemy + Alembic)

Prereqs: Python venv, `backend/requirements.txt` installed, env vars set (do not commit secrets).

SQLite (local/dev quick check):
```powershell
$env:DATABASE_URL='sqlite+aiosqlite:///./career_platform_dev.db'
$env:JWT_SECRET_KEY='replace-with-local-dev-secret'
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Postgres (local disposable or staging pre-check):
```powershell
$env:DATABASE_URL='postgresql+asyncpg://USER:PASSWORD@HOST:5432/DBNAME'
$env:JWT_SECRET_KEY='...'
.\.venv\Scripts\python.exe -m alembic upgrade head
```
Expected head: `020_profile_data_column`.

## 2) Existing database upgrade procedure (safe)

1. Take/confirm backup (operator responsibility).
2. Verify current stamp (read-only):
   ```sql
   SELECT version_num FROM alembic_version;
   ```
3. Run in staging/disposable clone first: `alembic upgrade head`.
4. Run app smoke tests (auth/profile/gap/roadmap/interview/DSA).
5. Apply to production only after staging success and backup confirmation.

## 3) Development Prisma initialization (frontend interview DB)

Use disposable/local DB only.
```powershell
cd frontend
$env:INTERVIEW_DATABASE_URL='file:./dev.db'
npx prisma generate --schema prisma/schema.prisma
# For local disposable DB only: npx prisma migrate dev --schema prisma/schema.prisma
```
Do not run `prisma migrate reset` or `prisma db push` against existing/shared/prod DBs.

## 4) Production migration prerequisites

- Confirm `DATABASE_URL` points to intended target (programmatic check in env/CI; never print secret).
- Confirm backup/snapshot exists.
- Confirm Alembic head in code (`020_profile_data_column` as of Stage 2).
- Run CI `db-migrations` job green (fresh Postgres upgrade + idempotent rerun).
- Run staging migration on a clone.

## 5) Schema verification procedures

After `alembic upgrade head`:
```sql
SELECT version_num FROM alembic_version; -- expect 020_profile_data_column
```
Spot checks (Postgres): tables `users, profile_snapshots, gap_reports, roadmaps, roadmap_milestones, interview_sessions, problems, submissions`; `profile_snapshots.profile_data` column exists.

Automated local checks:
```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/test_migrations.py backend/tests/test_migration_users_is_active.py backend/tests/test_migration_profile_data.py -q
```

## 6) Backup requirements / recovery

- Backup before any non-dev upgrade.
- For managed Postgres (e.g. Neon), use provider snapshot/point-in-time restore before migration.
- Keep backup until post-migration smoke passes.

## 7) Rollback limitations

- Many migrations are no-op/historical baseline-compatible; downgrades are intentionally no-op for several revisions (016/017/020 etc.) to avoid destructive drops.
- Treat schema rollback as "restore backup/snapshot", not `alembic downgrade` in production.

## 8) Post-migration verification

- `alembic_version` == expected head.
- App starts and `/api/health` is OK.
- Smoke: signup/login, profile save, gap analyze, roadmap generate/get, interview start/end, DSA list.
- Verify no 500 from missing-column errors (`profile_data`, `is_active`, roadmap status/error).

## 9) Verify production Alembic revision without modifying production data

Read-only query (operator runs with approved prod read access):
```sql
SELECT version_num FROM alembic_version;
```
Compare with repo head (`alembic heads` in code workspace, or `020_profile_data_column` at Stage 2). Do not run upgrade/downgrade during inspection.
