# 06 Database Audit

## Scope

- FastAPI: SQLAlchemy models (`backend/models`), Alembic (`alembic/versions`), SQLite dev/test, Postgres intended.
- Next/Prisma: `frontend/prisma/schema.prisma`, `schema.prod.prisma`, migrations.
- No production DB contacted. No migrations applied.

## Alembic revisions (001-019 present)

001_initial, 002_profile_analysis, 002_profile_snapshots, 003_merge_heads, 004_credit_transactions, 005_credit_orders, 006_interview_phase1 (now no-op), 007_remedial_actions, 008_profile_personal_fields, 009_profile_avatar, 010_mentor_messages, 011_mentor_conversations, 012_challenge_language, 013_roadmap_action_id_text, 014_unique_aggregate_rows, 015_roadmap_status_columns, 016_users_is_active, 017_dsa_studio, 018_dsa_studio_models (no-op), 019_dsa_studio_problems (no-op).

## Findings

| ID | Finding | Severity | Evidence | Recommendation |
|---|---|---|---|---|
| DB-001 | Historical no-op revisions and baseline+create_all pattern | P2 | 001 baseline, 006/018/019 no-op, main.py create_all/helper | Document authoritative migration path; prod Alembic-only |
| DB-005 | 006 converted to no-op (fixed) but Postgres historical-stamp upgrade unverified | P2 | `alembic/versions/006_interview_phase1.py` | Test upgrade from stamped DB on Postgres |
| DB-008 | No fresh Postgres `alembic upgrade head` run in audit | P1/P2 | only sqlite tests | Add CI Postgres migration job |
| DB-006 | create_all can mask drift | P2 | `backend/main.py` startup | Gate create_all by dev/test env |
| DB-014 | Dual interview persistence concepts (SQL + Prisma) | P3 | backend interview models + Prisma interview schema | Document ownership |
| DB-003 | Challenge vs Problem/DSA model overlap | P3 | models + 017-019 | Confirm canonical model |
| DB-007 | Manual skills merged into resume_data JSON | P3 | profile PUT handler | Consider explicit typed field/column |
| DB-012 | SQLite tests differ from Postgres | P3 | conftest uses sqlite | Postgres CI |

## Model/table/migration spot checks

- `users`: includes `is_active` and `token_version` (migration 016 adds is_active; baseline has current schema).
- `profile_snapshots`: personal fields/avatar/resume/github/linkedin JSON.
- `gap_reports`, `roadmap_milestones`, `challenges`, `mentor_messages/conversations`, `interview_sessions/turns/feedback/weak_topics`, `problems/topics/submissions` present in code/migrations.
- 018/019 confirmed no-op.

## Verification

- pytest (sqlite temp DB) passed 249 tests.
- Migration chain not executed on clean Postgres in this audit. (UNVERIFIED)
