# Stage 2 Final Report (DB consistency / migrations) - Local completion pass

## Scope
Completed locally achievable Stage 2 work after pausing Stage 4.2 M6 Batch A. No production DB accessed. No migrations rewritten.

## Original outstanding DB issues (this pass)
- DB-001: migration consistency / real migration evidence.
- DB-002: Alembic vs runtime schema ownership.
- DB-003: profile_data migration/data integrity (already implemented; re-verified).
- DB-004: production DB revision/schema verification (external).

## PostgreSQL runtime discovery (actual attempts)
- `docker --version` / `docker compose version`: FAILED (`docker` not recognized).
- `Get-Command psql,pg_ctl,postgres,initdb,pg_config`: none found.
- Checked `C:\Program Files\PostgreSQL` and `C:\Program Files (x86)\PostgreSQL`: not present.
- Checked Python packages for embedded/test PG runtimes: `testing.postgresql`, `pgserver`, `pytest_postgresql`, `psycopg2` not installed; `asyncpg` installed (client driver only).
- Result: **No local PostgreSQL server/runtime available**. Real Postgres fresh/legacy execution remains blocked locally.

## Migration/schema verification executed (local)
Disposable SQLite (temp dirs, Alembic only; no `Base.metadata.create_all`):
- Fresh: `alembic upgrade head` on empty SQLite DB succeeded to `020_profile_data_column`.
- Idempotency: second `alembic upgrade head` succeeded (no failure).
- Legacy smoke: upgraded to `019_dsa_studio_problems`, inserted synthetic user/profile row, then upgraded to head; data survived and `profile_snapshots.profile_data` column present.

Existing automated tests re-run: `pytest -q` => 300 passed, 1 warning. Coverage run in progress during report writing (see final response).

## Startup/schema ownership
- `backend/main.py`: production/staging startup now verifies Alembic-managed schema (`alembic_version` present with revision, core tables present) and fails with actionable message if not migrated.
- Development keeps auto-create + lightweight legacy-dev migrations for convenience.
- `backend/config.py`: added `DB_AUTO_CREATE` override (`true` for legacy/dev compatibility, default dev=true/prod=false by environment).
- Seed operations remain data initialization (separate from schema DDL ownership).

## CI workflow
- `.github/workflows/ci.yml` db-migrations job reviewed: Postgres 16 service, readiness healthcheck, temp creds, Python 3.11, installs deps, runs `alembic upgrade head`, dynamic head verification against Alembic script heads, schema/table/column/FK assertions, idempotent rerun.
- Added legacy-upgrade smoke step (upgrade to 019, insert synthetic row, upgrade head, assert survival/column).
- Prisma Postgres CI verification not added (schema provider split sqlite/prod schema); Prisma SQLite migration verification remains in frontend job.
- Remote CI not triggered.

## DB-004 preparation (no prod access)
- Added read-only verification script: `scripts/verify_prod_db_readonly.py`.
- Script checks only: `alembic_version`, required tables, required columns (`profile_snapshots.profile_data`, `roadmaps.status/last_error/last_attempt_at`, `users.token_version/is_active`). No mutation SQL.
- Production DB not inspected; DB-004 remains UNVERIFIED.

## Database verification matrix
| Check | Status | Evidence |
|---|---|---|
| SQLite fresh migration | PASS | temp DB `alembic upgrade head` to 020 |
| SQLite legacy upgrade | PASS (smoke) | 019 -> insert synthetic user/profile -> head; data survived |
| SQLite idempotency | PASS | second `alembic upgrade head` on same DB |
| PostgreSQL fresh migration | BLOCKED | no local Postgres runtime (docker/psql/pg_ctl absent) |
| PostgreSQL legacy upgrade | BLOCKED | no local Postgres runtime |
| PostgreSQL idempotency | BLOCKED | no local Postgres runtime |
| Prisma SQLite | PASS (prior/CI path) | `prisma migrate deploy --schema prisma/schema.prisma` previously passed; frontend job keeps it |
| Prisma PostgreSQL | UNVERIFIED | no disposable Postgres runtime; schema.prod.prisma not executed locally |
| Startup migration ownership | PASS (local code/tested by unit run) | prod-mode verify path added; dev auto-create preserved |
| Remote GitHub Actions | UNVERIFIED | not triggered |
| Production revision | UNVERIFIED | no prod access |

## Remaining external dependencies
- Real PostgreSQL runtime/CI/prod for DB-001/DB-004 closure.
- Authorized read-only production DB inspection for DB-004.

## Final Stage 2 verdict
**Locally PARTIAL / externally BLOCKED.** All independent local Stage 2 tasks completed (discovery evidence, sqlite migration evidence, startup ownership guard, CI review/improvement, DB-004 read-only script, docs). Postgres runtime and production verification remain external blockers.

## Batch 1 addendum (local, this session)
- Test count: pytest --collect-only -q = 313. Full run = 313 passed, 1 warning, 83.01% coverage. Prior 300 count predated new tests.
- Startup guard (ackend/main.py): now validates dynamic Alembic head, missing/empty/outdated/unknown revision, missing critical tables/columns (profile_snapshots.profile_data included), no mutation. Dev auto-create preserved; DB_AUTO_CREATE override supported.
- New tests: ackend/tests/test_startup_schema_ownership.py (12), ackend/tests/test_migration_020_profile_data.py (1).
- Genuine pre-020 fixture: 019 + profile_data removed + synthetic data inserted -> upgrade head added profile_data, preserved data, nullable-safe; idempotent rerun OK.
- scripts/verify_prod_db_readonly.py: fixed schema names; detects missing/empty/outdated/unknown revision and missing table/column; exit codes 0/1/2; read-only. Disposable DB checks passed.
- Tracker reconciled/validated: 28 original IDs, no dupes/missing/extra, statuses normalized; scripts/validate_remediation_tracker.py PASS. Counts: OPEN=10 UNVERIFIED=7 VERIFIED_RESOLVED=4 PARTIALLY_RESOLVED=7 (sum 28).
- Blockers unchanged: no local Postgres runtime; no prod DB access.
