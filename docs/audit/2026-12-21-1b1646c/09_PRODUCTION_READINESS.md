# 09 Production Readiness

## Verdict

**CONDITIONAL GO** (staging/limited MVP) / **NO-GO** for “fully verified production-ready” claim.

## Evidence

- Passing: pytest 249, frontend build/lint/typecheck/vitest pass, sandbox core flows pass.
- Blocking/important gaps: ruff fails (QA-001), LLM follow-up env-dependent (AI-001), prod DB migration state unverified (DB-008/DB-004), Vercel/GitHub Actions/prod deploy not confirmed (OPS-003/OPS-009/OPS-012), secrets/env alignment risk (SEC-001/FE-003).

## Readiness by area

| Area | Status | Notes |
|---|---|---|
| Code build/tests | CONDITIONAL | tests/build pass; lint fails |
| DB migrations | UNVERIFIED | no clean Postgres upgrade evidence |
| Env/secrets | UNVERIFIED | .env examples exist; prod values not confirmed |
| Auth/security | PARTIAL | basics work; rate-limit/refresh/dependency scans unverified |
| AI features | PARTIAL | mentor/gap/roadmap worked in sandbox; interview follow-up needs credits; voice not live-verified |
| Integrations | UNVERIFIED | OAuth/GitHub/LinkedIn/Judge0/S3 not live-verified |
| Observability/rollback | UNVERIFIED | docs exist; drills/alerts not evidenced |
| CI/CD | UNVERIFIED | workflows exist; latest remote run not confirmed |

## Required before production claim

1. Fix Ruff and get CI green.
2. Apply/verify Alembic migrations on prod/staging Postgres.
3. Confirm Vercel env vars (`BACKEND_API_URL`, `JWT_SECRET_KEY`, DB/provider keys) match.
4. Run staging smoke: auth, profile, gap, roadmap, mentor, interview start/answer/end, DSA run/submit, uploads.
5. Decide/fund LLM provider for interview follow-ups or ship explicit degraded mode.
6. Run dependency/secret scans.

## Recommended verdict label

- **Staging:** GO after QA-001 fixed.
- **Production:** CONDITIONAL GO after staging smoke + env/migration verification.