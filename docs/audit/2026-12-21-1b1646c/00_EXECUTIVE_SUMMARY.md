# 00 Executive Summary

- **Project:** CareerPilot (https://github.com/vipulchandra437/Careerpilot)
- **Audit date:** 2026-12-21
- **Branch/commit:** `main` @ `1b1646c` (“Add project skills, reports, and production checklist”)
- **Mode:** Read-only audit. No source/config/DB/deploy/branch changes.

## Overall health

**Moderate / conditionally deployable with known gaps.** Core backend tests and frontend build pass, and key flows (auth, profile, gap, roadmap, DSA, mentor, interview start) work in isolated sandbox. The main risks are: backend lint/CI cleanliness, environment-dependent LLM follow-ups, dual-database/auth-surface complexity, and documentation drift.

## Critical findings (top)

1. **QA-001 (P1):** `ruff check backend/` fails (3 errors) on current `main` — F401 `ChallengeTopic` unused import (`backend/models/__init__.py:12`), F541 f-string without placeholder (`backend/services/interviews.py:84`, introduced by deterministic interview fallback), F841 unused `total` (`backend/services/interviews.py:487`). This blocks a clean lint gate/CI.
2. **AI-001 (P1, env):** Interview AI follow-ups require funded/working OpenRouter credits; sandbox returned 402. Opening question now has deterministic fallback (works), but follow-up answer path returns 502 and preserves answer. Live AI interview completion is env-dependent.
3. **ARCH-001 (P2):** Dual persistence/auth surfaces (FastAPI SQLAlchemy DB + Next/Prisma interview/target/progress DB) increase config drift risk; dashboard/readiness depend on Prisma DB + matching `JWT_SECRET_KEY`.
4. **DOC-001 (P2):** README stale (claims 226 tests / Ruff clean; actual 249 passed but Ruff fails). Multiple historical audit reports are inconsistent with current HEAD.
5. **GIT-001 (P2):** Long-lived divergent remote branches (`master`/`master1` 159 ahead/20 behind by count, plus welcome/practice/app-theme branches) create consolidation/conflict risk; features outside `main` unverified.

## Major strengths

- Backend automated tests: **249 passed, 1 warning** (isolated temp DB).
- Frontend: **lint pass, typecheck pass, 27 vitest passed, production build pass (28 routes)**.
- Sandbox API smoke (isolated): auth, duplicate signup rejection, wrong-password rejection, profile save/snapshot, gap analyze/report, roadmap generate/get (5 milestones), DSA/challenges list, mentor message, interview sessions list, interview start (fallback), IDOR session access blocked (404).
- Security basics present: JWT auth, password hashing, authz checks on user-owned resources, CORS/security headers middleware, upload bounds checks in code paths.

## Major weaknesses

- Lint not clean on `main`.
- LLM-dependent features degrade by provider/quota; only opening interview question has fallback.
- Docs and prior reports drift from actual state.
- Two DB stacks / two schema systems (Alembic + Prisma) complicate deploy/migration confidence.

## Deployment readiness

**CONDITIONAL GO** (for existing MVP scope) if: env vars/JWT secrets aligned across frontend+backend, DB migrations applied for target DB, OpenRouter credits/model configured for interview follow-ups, and Ruff errors fixed. **NO-GO** for claiming fully verified production AI interview flow without live-provider evidence.

## Top 10 priorities

1. Fix 3 Ruff errors (QA-001).
2. Decide interview follow-up behavior without LLM (fallback vs explicit degraded mode) (AI-001).
3. Verify prod env alignment (`BACKEND_API_URL`, `JWT_SECRET_KEY`, DB URLs) (OPS-001).
4. Reconcile README/PHASE/MEMORY claims with current evidence (DOC-001).
5. Verify Alembic head on clean Postgres and existing prod-stamped DB (DB-001).
6. Add/confirm CI gates for ruff + pytest + frontend build (OPS-002).
7. Review dual Prisma/SQL data ownership and dashboard dependency (ARCH-001).
8. Verify GitHub/LinkedIn/OAuth/Judge0/S3 integrations in staging (API-001).
9. Consolidate/triage stale branches (GIT-001).
10. Add regression tests for interview fallback + profile-skill gap analysis (QA-002).

## Recommended next steps

- Fix lint, push, confirm CI green.
- Run staging smoke with real env (no prod data) for interview/mentor/Judge0/OAuth.
- Update README/MEMORY/PHASE with verified numbers and known env limits.
