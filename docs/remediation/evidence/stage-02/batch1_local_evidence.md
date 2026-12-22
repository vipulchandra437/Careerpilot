# Stage 2 local evidence (sanitized)

## Pytest collection (fresh)
- 313 tests collected (includes backend/tests/test_startup_schema_ownership.py: 12 tests, backend/tests/test_migration_020_profile_data.py: 1 test)

## Startup schema ownership tests (fresh)
- 12 passed (DBT defaults/override, uninitialized, empty revision, outdated, unknown, missing critical column, valid migrated pass, no-mutation, missing critical table, repeated idempotency, no credentials in error)

## Migration 020 genuine pre-020 fixture (fresh)
- 1 passed
- Precondition asserted: revision 019_dsa_studio_problems, profile_data column absent, synthetic user/profile with resume_data existed.
- After upgrade head: revision at current Alembic head, profile_data column exists, user/profile/resume_data preserved, profile_data NULL for existing row (safe).
- Idempotency: second upgrade head preserved revision/row counts/data.

## Read-only DB checker (scripts/verify_prod_db_readonly.py) (fresh, disposable DBs only)
- Correct migrated DB: RESULT OK exit 0
- Missing migration table / missing alembic_version: RESULT FAIL exit 1 (missing alembic_version table reported)
- Empty revision: RESULT FAIL exit 1 (alembic_version is empty reported)
- Outdated revision (019_dsa_studio_problems): RESULT FAIL exit 1 (outdated revision reported)
- Unknown revision (bogus_rev): RESULT FAIL exit 1 (unknown revision reported)
- Missing profile_data column: RESULT FAIL exit 1 (missing column reported)
- Missing DATABASE_URL env: ERROR + exit 2
- Connection failure: exception/nonzero exit (not run against external host; script does not mutate)
- No schema/data mutation observed (read-only inspect/SELECT only).

## Tracker validation (fresh)
- scripts/validate_remediation_tracker.py: RESULT OK
- original IDs: 28, tracker rows: 28, missing: [], extra: [], duplicates: none
- status counts: OPEN=10, UNVERIFIED=7, VERIFIED_RESOLVED=4, PARTIALLY_RESOLVED=7 (sum=28)

## Postgres/DB-004
- PostgreSQL local runtime: BLOCKED (docker/psql/pg_ctl absent; no embedded PG packages).
- Production DB: UNVERIFIED (no access). Read-only checker only exercised on disposable local DBs.
