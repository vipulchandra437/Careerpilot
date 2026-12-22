# Stage 4.1 Report - Business Logic & Integration (Local)

## Gaps addressed
- Roadmap failure version consistency: added regression tests proving failed regeneration bumps version and successful retry preserves matching-action progress.
- Coding practice -> roadmap milestone integration: added service-level mocked-sandbox tests (failed submit no completion, passed submit marks linked milestone done, unrelated challenge no effect).
- Career target consistency: mapped dual-source behavior (FastAPI TargetRoleProfile UUIDs vs Next.js Prisma TargetPreference static role IDs). No unsafe merge.
- Profile stale-data: confirmed profile_data merge behavior via existing Stage 2.1 tests; no automatic paid AI refresh added.
- Mentor retry: confirmed save-before-LLM + same-message dedupe via Stage 3.1 tests.
- Readiness: confirmed formula/weights unchanged; existing readiness tests pass.

## Fixes/tests added
- `backend/tests/test_roadmap_failure_version.py` (3)
- `backend/tests/test_practice_roadmap_integration.py` (3)
- `frontend/lib/roadmap-polling.ts` + `frontend/lib/roadmap-polling.test.ts` (10) [Stage 4]
- `backend/tests/test_student_journey.py` (2) [Stage 4]

## Evidence
- Ruff PASS
- Backend 276 passed, 1 warning (empty AI env)
- Coverage 80.24% (>=60%)
- Frontend 37 passed, lint PASS, typecheck/build PASS

## Limitations
- No browser E2E, no live sandbox/external integrations, no prod DB.
- ARCH-001 cross-DB target preference remains architectural (documented, not merged).
- Readiness/dashboard cross-surface (Next/Prisma vs FastAPI) not runtime-verified end-to-end.
