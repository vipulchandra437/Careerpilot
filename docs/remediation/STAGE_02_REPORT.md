# Stage 2 Report - Database Consistency and Migration Verification

## 1. Stage objective
Investigate DB-001..DB-004 (and Stage 2 DB scope), make safe/backward-compatible fixes, add migration verification/CI, and document DB architecture/policy without touching production or existing user data.

## 2. Original database findings (from audit registry)
- **DB-001 (P2, CONFIRMED):** Migration strategy mixes create_all helper and Alembic no-op history. Acceptance: clean Postgres `alembic upgrade head` passes in CI.
- **DB-002 (P1, UNVERIFIED):** Fresh Postgres migration not verified. Acceptance: Postgres migration passes.
- **DB-003 (P3, CONFIRMED):** Manual profile skills merged into `resume_data` JSON (schema-less). Acceptance: profile skills stored in explicit schema.
- **DB-004 (P1, UNVERIFIED):** Prod DB Alembic stamp/state unverified. Acceptance: prod DB at safe head.

## 3. Exact root causes
- **DB-001:** `backend/main.py` lifespan runs `Base.metadata.create_all()` + `_apply_lightweight_migrations()` and seeds data; Alembic `001_initial` also uses `Base.metadata.create_all()` while many later revisions are no-ops for historical stamped DBs. This makes Alembic usable but not the sole historical schema reconstruction path and masks drift.
- **DB-002:** No disposable Postgres migration execution evidence in audit/CI.
- **DB-003:** `PUT /api/profile/personal` merged manual skills/projects/education/experience into `profile_snapshots.resume_data` JSON only (no dedicated column). This was intentional for gap-analysis compat but left no explicit schema field.
- **DB-004:** No production DB access in audit; cannot inspect `alembic_version` or migration state.

## 4. Active database architecture (evidence)
- **Backend (authoritative app DB):** SQLAlchemy async models in `backend/models/*`, registered via `backend/models/__init__.py` and imported by `alembic/env.py` / app startup. DB URL from `backend/config.py` (`DATABASE_URL`, asyncpg/sqlite+aiosqlite). Sessions via `backend/database.py`.
- **Alembic:** `alembic.ini` + `alembic/env.py` (imports `backend.models`, uses `Base.metadata`). Revisions 001-020 linearized (002 has branch + 003 merge, then linear through 020).
- **Startup:** `backend/main.py` does create_all + lightweight migrations (idempotent) + DSA/target-role seeding once per process. This supports dev/legacy DBs but means startup can mask missing Alembic migration discipline.
- **Frontend/Next DB:** Prisma (`frontend/prisma/schema.prisma` SQLite dev, `schema.prod.prisma` Postgres prod) for interview sessions/messages/targets/feature progress; separate from FastAPI SQLAlchemy DB.
- **Tests:** backend pytest uses temp sqlite DBs/fixtures (`backend/tests/conftest.py`, migration tests use temp sqlite files).

## 5. Confirmed schema inconsistencies
- Manual profile data had no explicit column (DB-003) ? fixed.
- Migration history is metadata-baseline/no-op hybrid (DB-001) ? documented; CI verification added; startup create_all retained for backward compat.
- No confirmed missing active SQLAlchemy table for registered models; fresh Alembic upgrade head builds all current metadata tables (sqlite verified).

## 6. DSA Studio schema decision
- **Authoritative active implementation for DSA Studio browsing/detail/submission UX:** `backend/models/problem.py` (`Problem`, `ProblemTopic`, `Submission`) + `backend/models/topic.py` (`Topic`, `ChallengeTopic`) + `backend/api/dsa.py` + `backend/services/dsa.py` + `backend/seed_dsa.py`.
- **Also active (practice challenges system):** `backend/models/challenge.py` (`Challenge`, `ChallengeAttempt`, `ChallengeProgress`, `Bookmark`, `UserProblemProgress`, `DailyChallenge`) + `backend/api/challenges.py` + `backend/services/coding_challenges.py`. This is a separate/parallel practice model, not an unused experimental table set.
- **Alembic 017/018/019:** 017 adds DSA Studio fields/tables idempotently for pre-baseline DBs; 018/019 are no-ops because 001_initial already creates current metadata tables. This is consistent with the repo's baseline migration pattern.
- **Decision:** No duplicate tables removed/created. Keep both systems; document ownership. No DSA redesign.

## 7. Alembic ownership policy / startup initialization policy
- **Target policy:** Alembic owns production schema evolution. Production deploys must run `alembic upgrade head` against a disposable/staging-verified target before/with release; never use create_all as prod migration mechanism.
- **Current compat reality:** `create_all` + lightweight migrations remain in startup for dev/legacy/local sqlite compatibility and to avoid breaking existing deployments. This is intentionally retained (risk: startup mask). 
- **Guardrail added:** Postgres CI migration smoke job now runs Alembic upgrade head on a fresh Postgres DB. 
- **Not changed:** no startup behavior removal/gating (would risk existing deployments without proven migration coverage in all environments).

## 8. Files modified (Stage 2)
- `backend/models/profile.py` (added explicit `profile_data` JSON column)
- `backend/api/profile.py` (stores manual profile inputs in `profile_data` and keeps `resume_data` merge for compat)
- `backend/main.py` (SQLite lightweight backfill for `profile_snapshots.profile_data`)
- `.github/workflows/ci.yml` (added `db-migrations` Postgres smoke job)
- `alembic/versions/020_profile_data_column.py` (new migration)

## 9. New migrations
- `alembic/versions/020_profile_data_column.py` ? adds `profile_snapshots.profile_data` JSON nullable; idempotent; offline-safe; downgrade no-op (consistent with project pattern).

## 10. New regression tests
- `backend/tests/test_migration_profile_data.py`
  - `test_profile_data_column_in_model_metadata`
  - `test_upgrade_020_adds_profile_data_and_preserves_rows` (simulates legacy DB missing column, upgrades to head, verifies data preserved, idempotent)

## 11. SQLite migration results
- Fresh temp SQLite `alembic upgrade head`: **PASS** (exit 0), reached `020_profile_data_column`.
- Idempotency (`upgrade head` again): **PASS**.
- Legacy simulation (DB stamped/rebuilt at pre-020 without `profile_data`, data inserted, upgrade to head): **PASS**; row preserved (`user_id`, `full_name`, `resume_data`), `profile_data` null after migration.
- Migration tests: `backend/tests/test_migrations.py`, `test_migration_users_is_active.py`, `test_migration_profile_data.py` => **9 passed**.
- Full backend suite: **251 passed, 1 warning**.

## 12. PostgreSQL migration results
- **Local runtime execution:** NOT RUN (Docker/psql unavailable in environment).
- **Offline/CI config:** GitHub Actions job `db-migrations` added (Postgres 16 service, health check, `alembic upgrade head`, schema/revision verification, idempotent rerun). YAML syntax validated.
- **Status:** CI config implemented, local validation of config done; real Postgres execution pending CI.

## 13. Prisma validation results
- Reviewed `frontend/prisma/schema.prisma` (SQLite dev) and `schema.prod.prisma` (Postgres prod): model sets match (InterviewSession, InterviewMessage, CareerTarget, FeatureProgress + enums). Provider/datasource URL differences are intentional (dev sqlite / prod postgres env). Migrations exist under `frontend/prisma/migrations`.
- No Prisma migration commands run against existing DBs. No reset/db push.
- Frontend build/tests still pass.

## 14. CI changes
- Added `db-migrations` job in `.github/workflows/ci.yml` (Postgres service, upgrade head, schema/revision check, idempotent rerun). Existing backend/frontend jobs unchanged.

## 15. Data preservation evidence
- Legacy simulation script (temp SQLite): pre-020 profile row with `resume_data.skills=["Python"]` preserved after upgrade to 020; user row preserved; `profile_data` added as NULL.
- Migration test `test_upgrade_020_adds_profile_data_and_preserves_rows` asserts same preservation + idempotency.

## 16. Remaining external dependencies / production verification limitations
- No Docker/Postgres locally; real Postgres migration execution pending CI or a disposable Postgres env.
- No production DB access; DB-004 remains UNVERIFIED.
- Staging/prod Alembic stamp must be inspected by authorized operator using runbook (read-only).

## 17. Stage completion verdict
**PARTIALLY COMPLETED (local implementation complete; external Postgres/prod verification pending).**
- DB-001: CI job added + local sqlite verified; real Postgres CI run pending.
- DB-002: same as DB-001.
- DB-003: fixed and verified locally.
- DB-004: remains UNVERIFIED (no prod access by design).


## Stage 2.1 Correction Addendum (2026-12-21)

### Corrected DSA architecture finding
The Stage 2 section "DSA Studio schema decision" incorrectly stated that Problem/Topic/ProblemTopic/Submission were the authoritative active DSA Studio path. Direct source-code/runtime evidence shows the opposite:

- `backend/services/dsa.py` imports `Challenge, UserProblemProgress` from `backend.models.challenge` and queries `challenges` + `user_problem_progress` (browse/list/detail/solution/progress map). No Problem/Topic/Submission import.
- `backend/api/dsa.py` serves `/dsa/problems`, `/dsa/topics`, `/dsa/problems/{slug_or_id}`, `/dsa/problems/{slug_or_id}/solution` via `backend.services.dsa`.
- Execution (run/submit) goes through `backend/api/challenges.py` (`/api/challenges/{id}/run`, `/submit`) as documented by dsa router comment.
- `backend/seed_dsa.py` seeds `Challenge` rows (curated + LeetCode catalog metadata), not Problem/Submission.
- Frontend uses `/api/dsa/*` for browse/detail/solution and `/api/challenges/*` for run/submit/stats/generate (`frontend/components/practice/*`, `frontend/app/(dashboard)/practice/page.tsx`).
- `backend/models/problem.py` exists but is **not imported by `backend/models/__init__.py`** and no service/api/seed imports it.
- Clean Python check: `import backend.models; Base.metadata.tables` contains 19 tables and **does not include** `problem`, `topic`, `problem_topic`, `submission`.
- Therefore Problem/Topic/ProblemTopic/Submission are **orphan/experimental model files (not registered, not active runtime)**. Active DSA Studio uses Challenge-based tables.

### Migration note
- 017 is the real DSA/challenge migration (adds challenge studio columns and creates bookmarks/user_problem_progress/daily_challenges).
- 018/019 are no-ops; their comments mention problem/submission but those models are not registered in metadata. Comments are historical/misleading; behavior is harmless no-op. No migration history rewritten.

### Corrective actions
- Corrected `docs/remediation/DATABASE_SCHEMA_MATRIX.md` DSA rows.
- Added regression test `backend/tests/test_dsa_schema_registration.py`.
- DB-001/DB-002/DB-004 status unchanged (pending Postgres runtime/prod verification).
