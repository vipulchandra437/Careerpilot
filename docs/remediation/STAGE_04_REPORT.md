# Stage 4 Report - Core Functionality and Business Logic (Local)

## Scope (completed locally)
Investigated Stage 4 assigned issues (LOGIC-001, QA-002, API-002) and key cross-feature workflows: profile->gap->roadmap->challenge progress linkage, roadmap regeneration/polling, mentor context persistence, dashboard/readiness surfaces (code review).

## Original issues
- **LOGIC-001 (PARTIALLY_RESOLVED):** Roadmap first-gen 500 from prior audit not reproduced. Existing `test_roadmap_generate_api.py` passes; manual code-path review found no confirmed 500 in supported flow. Added polling hardening and version-bump on failed generation marker.
- **QA-002 (PARTIALLY_RESOLVED):** Added regression tests (mentor failure/retry dedupe, roadmap polling decision, synthetic journey). Existing tests preserved.
- **API-002 (UNVERIFIED):** Admin/external integrations (admin_*, GitHub/LinkedIn/file storage/sandbox live) not re-verified; no staging creds/live services used.

## Root causes / defects fixed
1. **Roadmap polling old-ready false completion** (Stage 3.1 follow-up): polling accepted same-version ready snapshot. Fixed by extracting `roadmapPollDecision()` and only accepting new-version terminal results.
2. **Roadmap regeneration failure invisible to poller**: `mark_generation_failed()` did not bump version; poller would wait until timeout. Fixed by bumping version when marking an existing roadmap failed.
3. **Mentor user message lost on provider failure** (Stage 3.1): fixed earlier - user message committed before LLM call; retry dedupe; API/UI messaging.

## Not reproduced / no evidence
- LOGIC-001 first-gen 500: not reproduced in tests/code review. Status remains PARTIALLY_RESOLVED.
- API-002 external integrations: UNVERIFIED (no creds).

## Business logic checks (evidence)
- **Profile/manual skills -> gap:** Stage 2.1 tests pass (`test_profile_data_integrity.py` includes gap analysis uses manual skills).
- **Roadmap generation:** deterministic fallback path exists; existing roadmap generate/eval tests pass; failure marker now version-bumped.
- **Roadmap milestone/challenge link:** code review confirms submit marks linked milestone done only on passed submission with owned/matching milestone; run endpoint does not mark done.
- **Mentor:** user message persisted on failure and retry deduped (tests).
- **Readiness:** frontend formula documented in `docs/remediation/READINESS_SCORING.md` (existing implementation, not changed).

## Regression tests added
- `frontend/lib/roadmap-polling.ts` (pure decision function, used by page)
- `frontend/lib/roadmap-polling.test.ts` (10 tests)
- `backend/tests/test_mentor.py` (3 tests)
- `backend/tests/test_student_journey.py` (2 tests)

## Validation
- Backend Ruff: PASS
- Backend tests (credential-absent): 270 passed, 1 warning
- Backend coverage: 80.24% (>=60%, 270 passed)
- Frontend tests: 37 passed (6 files) including roadmap polling tests
- Frontend lint: PASS
- Frontend typecheck before/after build: PASS
- Frontend build: PASS

## Limitations
- No live sandbox/Judge0/Piston, no live GitHub/LinkedIn/admin staging, no live AI providers.
- No browser E2E. Dashboard/readiness are partly frontend-computed (Next/Prisma surface) and not fully end-to-end verified against FastAPI data.
- API-002 remains unverified.
