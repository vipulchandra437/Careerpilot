# PostgreSQL Verification Report (Batch 2)

## Runtime (disposable, local only)
- PostgreSQL: 16.8 (EDB Windows x64 binaries ZIP, extracted to temp; no system install/PATH/registry/service)
- Host: 127.0.0.1
- Port: 55432
- Databases (disposable): careerpilot_fresh_test, careerpilot_legacy_test, careerpilot_prisma_test, careerpilot_startup_test (+ empty check DB)
- Driver: asyncpg / psycopg URL via SQLAlchemy; Prisma via @prisma/client
- Temp runtime: C:\Users\ranav\AppData\Local\Temp\careerpilot-pg-runtime (preserved for inspection)

## Fresh migration (PG01-PG15)
All PASS (15/15). Evidence: docs/remediation/evidence/stage-02/postgresql/pg_fresh_results.json
- PG02 verified on a fresh empty disposable DB (0 public tables before migration).
- PG05: all expected core tables present (22 tables total); initial script had wrong hardcoded names (problems/submissions) corrected in results note.

## Legacy migration (LEG01-LEG15)
All PASS (16 logged entries; covers LEG01-LEG15). Evidence: docs/remediation/evidence/stage-02/postgresql/pg_legacy_results.json
- Genuine pre-020 condition enforced on disposable DB: upgraded to 019, dropped profile_data column when present (metadata-coupled history), confirmed absent, inserted synthetic user/profile/resume JSON, then upgraded to head.
- profile_data added by 020; original user/profile/resume_data preserved exactly; nullable profile_data safe; manual profile_data persisted separately; repeated upgrade preserved data; schema guard accepted migrated DB.

## Prisma (PR01-PR15)
PASS (PR01-PR15 executed).
- PR01 schema validate: PASS (schema.prod.prisma).
- PR02/PR03 migrate deploy to Postgres: PASS (3 migrations applied).
- PR04-PR13 Prisma client CRUD/relations/update/reload/transaction rollback: PASS (node script against disposable Postgres).
- PR14 repeat migrate deploy: PASS (no pending migrations).
- PR15 migrate status: PASS (Database schema is up to date).

## Notes
- No production DB touched. No .env changed. No secrets printed.
- Postgres server stopped after verification; temp files preserved.
