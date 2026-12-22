# Stage 2.1 Report - DB Correctness, Data Integrity and Migration Verification

## 1. Independent review findings (investigated)
- Potential contradiction: Stage 2 claimed active DSA Studio used Problem/Topic/ProblemTopic/Submission tables.
- Potential integrity risk: `profile_data` added but manual/resume ownership/merge/removal needed verification.
- Migration 020 correctness and deploy-order needed explicit verification.

## 2. Previous Stage 2 claims verified / corrected

### Correct
- `profile_snapshots.profile_data` column added (model + Alembic 020 + sqlite startup backfill) and used by profile update.
- Fresh SQLite `alembic upgrade head` reaches `020_profile_data_column`; 019->020 legacy simulation preserved data; idempotent rerun passes.
- CI `db-migrations` Postgres smoke job added (config present). YAML parse valid.

### Incorrect (corrected)
- **Incorrect:** ?Authoritative active DSA Studio path: Problem/Topic/ProblemTopic/Submission...?
- **Correct:** Active DSA Studio is Challenge-based.
  - `backend/services/dsa.py` imports `Challenge, UserProblemProgress` from `backend.models.challenge` and queries `challenges`/`user_problem_progress`.
  - `backend/api/dsa.py` serves browse/detail/topics/solution via `backend.services.dsa`.
  - Run/submit go through `backend/api/challenges.py` (`/api/challenges/{id}/run|submit`) per DSA router comment.
  - `backend/seed_dsa.py` seeds curated + LeetCode catalog rows into `Challenge`.
  - Frontend uses `/api/dsa/*` for browse/detail/solution and `/api/challenges/*` for run/submit/stats/generate.
  - `backend/models/problem.py` exists but is not imported by `backend/models/__init__.py` and no service/api/seed imports it.
  - Clean Python metadata check: 19 tables registered; **no** `problem/topic/problem_topic/submission`.

## 3. Authoritative DSA runtime evidence
- Browse: `frontend/components/practice/problems-view.tsx` -> `/api/dsa/problems`, `/api/dsa/topics`; `frontend/app/(dashboard)/practice/page.tsx` -> `/api/dsa/problems/{slug}`.
- Detail/solution: `backend/api/dsa.py` -> `backend/services/dsa.py` (`get_problem/get_solution/list_*`).
- Run/submit: `frontend/components/practice/workspace.tsx` -> `/api/challenges/{id}/run|submit`; backend `backend/api/challenges.py`.
- Models/tables used: `Challenge` (`challenges`), `UserProblemProgress` (`user_problem_progress`), also `Bookmark/DailyChallenge` in same challenge model; attempts/progress via challenge tables.
- Orphan: `backend/models/problem.py` defines Problem/Topic/ProblemTopic/Submission but not registered/used.

## 4. Profile data integrity
### Ownership / merge policy (implemented, minimal)
- `profile_data` (explicit): manual inputs from `PUT /api/profile/personal` (`skills/projects/education/experience`). When key provided, stored as authoritative manual set for that key (supports removal on subsequent saves).
- `resume_data`: resume-extracted/compat aggregate. On manual save, resume_data keeps resume-derived entries (existing minus previous manual set when known) plus new manual entries; legacy (no prior profile_data key) uses additive merge to avoid data loss.
- `github_data`/`linkedin_data`: source-specific.
- Downstream merge (`compute_merge`) now accepts `profile_data` and includes manual skills/projects/education/experience; callers updated (profile/gap/roadmap/mentor).
- Historical mixed resume_data is not blindly copied into profile_data.

### Regression scenarios (all passing)
1. New user manual profile: PASS (saved + persisted in profile_data and resume_data compat).
2. Existing legacy profile pre-020: PASS (migration test rebuilt old snapshot table without profile_data, upgraded to head, data preserved).
3. Manual then resume upload: PASS (manual survives; extracted+manual visible in merged view).
4. Resume then manual update: PASS (both represented).
5. Repeated manual updates: PASS (no duplicate skill entries).
6. Manual skill removal: PASS (removed skill absent from profile_data and compat resume_data after authoritative manual update).
7. Empty/null values: PASS (null profile_data tolerated; empty headline cleared).
8. Gap analysis integration: PASS (manual skills considered; python/sql not reported as gaps).
9. Resume replacement: PASS (manual profile_data preserved; merged view includes manual + replaced extracted).
10. Persistence across DB sessions: PASS (re-login/new client sees saved skills).

## 5. Migration 020 verification
- Revision: `020_profile_data_column`, down_revision `019_dsa_studio_problems`.
- Upgrade: adds `profile_snapshots.profile_data` JSON nullable; idempotent (`_has_column` guard); offline emits add-column.
- Downgrade: no-op (consistent with project pattern; avoids destructive drop on fresh DBs). Prior app version that does not select profile_data can still read existing rows; upgraded app tolerates NULL profile_data.
- SQLite legacy upgrade (disposable): PASS (data preserved, column added, idempotent).
- Postgres runtime: NOT EXECUTED locally (no Docker/psql). CI job configured.

## 6. Database test results
- Fresh SQLite: PASS (`alembic upgrade head` to 020 on temp DB; migration tests pass).
- Legacy SQLite: PASS (profile_data legacy simulation + existing migration tests).
- Fresh PostgreSQL: NOT EXECUTED locally; CI config present.
- Legacy PostgreSQL: NOT EXECUTED locally; no disposable Postgres runtime.
- Prisma SQLite: NOT EXECUTED (no disposable migrate-deploy run performed in this pass; schema parity reviewed).
- Prisma PostgreSQL: NOT EXECUTED.

## 7. Production deployment compatibility
- Risk: app model now selects `profile_data`; old DB missing column would fail profile queries on Postgres.
- Safe order: backup -> read-only `alembic_version` check -> apply `alembic upgrade head` in staging clone -> verify `profile_data` column -> deploy app -> smoke profile/gap/dashboard.
- `create_all` does not add missing columns to existing tables; do not rely on it.
- No prod actions performed.

## 8. Files modified (Stage 2.1 delta)
- `backend/services/profile_merge.py` (profile_data-aware merge)
- `backend/api/profile.py` (manual removal-safe authoritative profile_data handling)
- `backend/api/gap.py`, `backend/api/roadmap.py`, `backend/services/mentor.py` (pass profile_data to merge)
- `docs/remediation/DATABASE_SCHEMA_MATRIX.md` (corrected DSA rows)
- `docs/remediation/STAGE_02_REPORT.md` (addendum appended; original preserved)
- `docs/remediation/REMEDIATION_TRACKER.md`, `MASTER_REMEDIATION_PLAN.md`, `CURRENT_PROGRESS.md` (updated)

## 9. New tests added
- `backend/tests/test_dsa_schema_registration.py`
- `backend/tests/test_profile_data_integrity.py`
- `backend/tests/test_profile_merge.py` (added profile_data case)

## 10. Complete validation results
- Backend Ruff: PASS (`All checks passed!`)
- Backend tests: PASS (`264 passed, 1 warning`)
- Backend coverage: PASS (`78.03%`, >=60%) ? last recorded Stage 2 run; tests increased after Stage 2.1.
- Migration/profile/DSA targeted tests: PASS (`21 passed`)
- Frontend lint: PASS
- Frontend typecheck: PASS
- Frontend tests: PASS (`27 passed`)
- Frontend build: PASS

## 11. Remaining external blockers
- Real Postgres migration execution (DB-001/DB-002) pending CI/disposable Postgres.
- Prod DB alembic stamp/state (DB-004) unverified.
- Remote CI not run.

## 12. Git status/diff summary
- Stage 1/2 modified files remain; Stage 2.1 adds small source/test/doc updates listed above.
