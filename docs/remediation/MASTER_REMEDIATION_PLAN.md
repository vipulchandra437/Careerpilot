# Master Remediation Plan

Project: CareerPilot (main@1b1646c audit baseline). Source: docs/audit/2026-12-21-1b1646c/02_ISSUE_REGISTRY.csv (28 issues). This plan is implementation sequencing only; Stages 2-8 are not implemented in this session.

## Stage mapping (all 28 issues)

| Stage | Issue IDs |
|---|---|
| Stage 1 - Backend lint and CI stabilization | QA-001 |
| Stage 2 - Database consistency and migration verification | DB-001, DB-002, DB-003, DB-004 |
| Stage 3 - AI reliability and fallback handling | AI-001, AI-002, API-001 |
| Stage 4 - Core functionality and business logic | API-002, LOGIC-001 |
| Stage 5 - Authentication, privacy and configuration consistency | ARCH-001, SEC-001, SEC-002, SEC-003 |
| Stage 6 - Frontend, responsiveness and UX improvements | FE-001, FE-002, UX-001, UX-002 |
| Stage 7 - Regression testing and performance optimization | QA-002, QA-003, PERF-001 |
| Stage 8 - Documentation and production readiness | DOC-001, DOC-002, DOC-003, GIT-001, GIT-002, OPS-001, OPS-002 |

## Stage 1 - Backend lint and CI stabilization
- Objective: Make backend lint-clean and restore CI-equivalent local confidence.
- Related issue IDs: QA-001
- Priority: P1
- Dependencies: none
- Affected modules: ackend/models/__init__.py, ackend/services/interviews.py, .github/workflows/ci.yml (verify only)
- Recommended implementation order: inspect model registration -> fix F401 by __all__ export -> fix F541 remove f-prefix -> fix F841 remove unused assignment -> ruff -> pytest -> coverage -> frontend regression.
- Required regression tests: admin/model import tests, migration tests, interview tests, full backend suite, frontend lint/typecheck/test/build.
- Acceptance criteria: 
uff check backend/ passes; 249+ existing tests pass; coverage >=60%; no behavior regression.
- Exit criteria: All Stage 1 checklist items in STAGE_01_REPORT pass with evidence.
- Current status: COMPLETED (local). Remote GitHub Actions pending verification on next push.

## Stage 2 - Database consistency and migration verification
- Objective: Make Alembic/Postgres migration path trustworthy.
- Related issue IDs: DB-001, DB-002, DB-003, DB-004
- Priority: P1/P2
- Dependencies: Postgres runtime/CI for DB-001/002; prod read access for DB-004.
- Affected modules: `backend/main.py`, `backend/database.py`, `alembic/versions/*`, `backend/api/profile.py`, CI workflow.
- Recommended implementation order: DB-001 policy/CI -> DB-002 clean Postgres migration CI -> DB-003 schema migration -> DB-004 prod stamp inspection.
- Required regression tests: `alembic upgrade head` on clean Postgres; upgrade from historical stamp; existing migration tests; profile/gap workflow.
- Acceptance criteria: clean Postgres migration passes in CI; prod migration plan documented/verified.
- Exit criteria: DB-001/002/004 verified; DB-003 resolved.
- Current status: PARTIALLY COMPLETED (local). DB-003 verified resolved (explicit `profile_data` column + migration 020 + tests). DB-001/DB-002 partially resolved (CI `db-migrations` Postgres smoke job added; local sqlite fresh/legacy/idempotent verified; real Postgres CI run pending, no local Docker). DB-004 remains UNVERIFIED (no prod DB access).

## Stage 3 - AI reliability and fallback handling
- Objective: Make LLM-dependent flows degrade safely without credits/provider.
- Related issue IDs: AI-001, AI-002, API-001
- Priority: P1/P2
- Dependencies: product decision for degraded-mode contract (AI-001/API-001), provider config/budget.
- Affected modules: ackend/services/interviews.py, ackend/api/interviews.py, ackend/ai/orchestrator.py, frontend interview UI/client.
- Recommended implementation order: define degraded contract -> implement follow-up fallback or structured degraded response -> align API + frontend -> add tests per feature.
- Required regression tests: interview start/answer/end with orchestrator exceptions; existing interview tests; frontend interview flow tests.
- Acceptance criteria: interview answer flow continues without paid LLM or returns explicit degraded mode handled by UI; no lost answers.
- Exit criteria: AI-001/API-001 verified; AI-002 has per-feature policy/tests.
- Current status: NOT STARTED.

## Stage 4 - Core functionality and business logic
- Objective: Verify/repair remaining core flows and stale findings.
- Related issue IDs: API-002, LOGIC-001
- Priority: P2/P3
- Dependencies: staging credentials (API-002), test fixtures.
- Affected modules: admin routes, GitHub/LinkedIn/file storage/sandbox services, roadmap services.
- Recommended implementation order: LOGIC-001 regression test -> admin role smoke -> external integration staging smoke.
- Required regression tests: roadmap first-gen regression, admin authz tests, integration smoke checklist.
- Acceptance criteria: LOGIC-001 closed with test; admin/integration smokes pass or issues filed.
- Exit criteria: no unverified core-flow blocker remains.
- Current status: NOT STARTED.

## Stage 5 - Authentication, privacy and configuration consistency
- Objective: Remove env/auth drift and confirm basic abuse protections.
- Related issue IDs: ARCH-001, SEC-001, SEC-002, SEC-003
- Priority: P2/P3
- Dependencies: env management/infra decisions for rate limits.
- Affected modules: frontend env/auth helpers/actions, backend config/auth/orchestrator, CI.
- Recommended implementation order: SEC-001 env check/docs -> ARCH-001 boundary doc/smoke -> SEC-002 rate-limit/token tests -> SEC-003 dependency/secret scans in CI.
- Required regression tests: env mismatch detection script/check; auth refresh/revocation tests; rate-limit tests; pip-audit/npm audit.
- Acceptance criteria: misaligned env detected; abuse scans run; auth flows verified.
- Exit criteria: SEC-001/003 verified; SEC-002/ARCH-001 resolved or accepted with evidence.
- Current status: NOT STARTED.

## Stage 6 - Frontend, responsiveness and UX improvements
- Objective: Improve UX clarity and remove known frontend debt.
- Related issue IDs: FE-001, FE-002, UX-001, UX-002
- Priority: P2/P3
- Dependencies: Stage 3 contract for UX-001; backend profile contract for UX-002.
- Affected modules: rontend/package.json lint config, dashboard actions/components, interview UI, profile page.
- Recommended implementation order: FE-001 ESLint CLI migration -> FE-002 env diagnostics -> UX-002 skills/projects UI -> UX-001 degraded badge.
- Required regression tests: frontend lint/typecheck/test/build, dashboard degraded-state test, profile-gap E2E.
- Acceptance criteria: supported lint command; dashboard misconfig visible; profile skills/projects editable; degraded interview labeled.
- Exit criteria: all four issues verified in UI/E2E.
- Current status: NOT STARTED.

## Stage 7 - Regression testing and performance optimization
- Objective: Lock fixes with regression tests and measure performance.
- Related issue IDs: QA-002, QA-003, PERF-001
- Priority: P2/P3
- Dependencies: CI capacity for Playwright.
- Affected modules: ackend/tests, frontend Playwright/e2e, practice page bundling.
- Recommended implementation order: QA-002 regression tests (profile-skills-gap, interview fallback) -> QA-003 Playwright smoke CI -> PERF-001 measure/split.
- Required regression tests: new pytest cases, Playwright core flows, bundle/perf budget.
- Acceptance criteria: regressions covered; E2E smoke in CI; perf baseline recorded.
- Exit criteria: tests pass in CI and perf budget documented.
- Current status: NOT STARTED.

## Stage 8 - Documentation and production readiness
- Objective: Make docs/release status trustworthy.
- Related issue IDs: DOC-001, DOC-002, DOC-003, GIT-001, GIT-002, OPS-001, OPS-002
- Priority: P2/P3
- Dependencies: GitHub/Vercel access (OPS-001), team decisions (GIT-001/002).
- Affected modules: README/MEMORY/PHASE/docs index, .gitignore, branch management, CI/deploy records.
- Recommended implementation order: DOC-001/003 updates -> DOC-002 index historical reports -> OPS-002 gitignore cleanup -> OPS-001 CI/deploy confirmation -> GIT-001/002 triage.
- Required regression tests/docs checks: command examples verified; links valid; CI/deploy evidence captured.
- Acceptance criteria: canonical docs match HEAD; stale reports indexed; deploy/CI status evidenced.
- Exit criteria: docs accurate and release evidence recorded.
- Current status: NOT STARTED.

## Cross-stage dependencies
- Stage 3 depends on product decision for degraded interview behavior before API/UI change.
- Stage 2 depends on Postgres/prod access for DB-002/DB-004.
- Stage 5/6 depends on chosen env contract.
- Stage 8 OPS-001 depends on remote CI/deploy access.
