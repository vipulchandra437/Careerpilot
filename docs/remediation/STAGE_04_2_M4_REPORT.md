# Stage 4.2 Milestone 4 Report

## Status
PARTIAL (local implementation + tests green; no browser/cross-runtime E2E).

## Original readiness inconsistency
- `computeDashboardReadiness` (dashboard) treated missing group as 0 (`0.4*resume + 0.6*interview` with missing=0) => resume-only 80 became 32.
- `computeReadiness` (readiness API) treated missing group as "use available only" => resume-only 80 became 80.
- Dashboard action also fabricated missing as 0 by using mean([])=0 for missing resume/interview.

## Final readiness formula (unchanged weights)
- Both present: `round(0.60*interview100 + 0.40*resume100)`; coverage=both, assessment=complete.
- Interview only: `round(interview100)`; coverage=interview, assessment=partial.
- Resume only: `round(resume100)`; coverage=resume, assessment=partial.
- None: score 0 fallback, coverage=none, assessment=not_assessed (not a performance claim).
- Genuine 0 remains a valid assessed value (coverage preserved).

## Single authoritative calculator
- `frontend/lib/readiness.ts` `computeReadiness()` is authoritative (normalizeScore; explicit units; assessment/coverage).
- `computeDashboardReadiness()` is a compatibility wrapper that converts 0-100 interview input to 0-10 and delegates.
- Dashboard action and readiness API both use `computeReadiness()`.

## Before/after numerical comparison
| Case | Before dashboard | Before API | After (both) |
|---|---:|---:|---:|
| Interview 8/10, Resume 70 | 76 | 76 | 76 (both/complete) |
| Resume 80 only | 32 | 80 | 80 (resume/partial) |
| Interview 6/10 only | 36 | 60 | 60 (interview/partial) |
| Neither | 0 | 0 | 0 (none/not_assessed) |
| Interview 0, Resume 0 | 0 | 0 | 0 (both/complete, genuine zero) |

## Missing data / partial assessment
- Dashboard action passes `null` for missing (not 0). 
- Readiness API returns `readinessStatus:"unavailable"` and `readiness:null` when profile snapshot backend is unavailable (does not fake missing resume).
- Readiness card shows "Not assessed" / partial notes.

## Dashboard/API consistency
- Same calculator/policy used. Dashboard converts 0-100 interview to 0-10 contract before calling computeReadiness.
- No inline readiness formula remains in dashboard action.

## Duplicated transformation logic removed
- Dashboard action now uses `applyProgressSummaryToFeatures()` from `frontend/lib/dashboard-progress.ts` (tested helper) instead of inline roadmap/coding/profile transform.

## Coding performance metric corrections
- Removed misleading `unique solved / attempts * 100` percentage.
- Coding card now shows accurate counts: `X unique challenge(s) solved (Y attempt(s) total)`; score left 0 (no invented denominator/accuracy). Status reflects activity.

## Existing test expectations updated
- `frontend/lib/readiness.test.ts`: updated dashboard missing-group cases from 28/48 to 70/80 to match M4 "available-only" policy; added mandatory M4 cases and assessment/coverage assertions. (Old behavior was the inconsistency being fixed.)
- `frontend/lib/dashboard-progress.test.ts`: updated coding metric expectations (no misleading % score; count text).

## Validation (fresh)
- Backend ruff: PASS
- Backend tests: 290 passed, 1 warning (`pytest -q`)
- Frontend lint: PASS
- Frontend typecheck: PASS
- Frontend tests: 87 passed (8 files)
- Frontend build: PASS
- Frontend typecheck post-build: PASS
- Targeted readiness+dashboard tests: 39 passed

## Remaining limitations
- Readiness API "unavailable" shape is a small contract change (readiness null) when profile backend unavailable; consumers should handle.
- No browser E2E.
- Coding card score is 0 by design (counts shown); no completion denominator.
- Voice/text interview systems still separate.
- Progress-summary backend does not expose successful-attempt count; only unique solved + attempts.

## M4.1 reconciliation update (2026-12-21)

An independent read-only audit found integration defects in the M4 work; they were verified and
resolved:

| Finding | Before | Correction | Evidence | Status |
|---|---|---|---|---|
| Orphaned shared extraction | `readiness-sources.ts` imported by nothing | Both the dashboard action and the API route now use it | imports in `dashboard.ts` and `route.ts` | RESOLVED |
| Resume heuristic in API | Section-count of resume snapshot | Stored `resume-analysis` score only | `resumeAssessment` | RESOLVED |
| Resume-builder in dashboard | Averaged with resume-analysis | Excluded | `resumeAssessment` reads one feature key | RESOLVED |
| Interview aggregation | API latest session, dashboard mean | Mean on both surfaces | `interviewAssessment` | RESOLVED |
| Unavailable discarded a valid source | API returned `readiness: null` | Readiness always computed from available sources | `readinessFromSources` | RESOLVED |
| Missing vs unavailable collapsed | Both became null/empty | Separate source states and UI text | `readiness-sources.test.ts` cases 6-9 | RESOLVED |
| Empty resume data = 0 | Section count 0/6 => 0 | Empty data is `missing` | case 15 | RESOLVED |
| Unstable API shape | Branch-only fields | One documented shape with explicit units | route contract in READINESS_SCORING.md | RESOLVED |
| Stale seven-component doc | Presented as current | Marked historical | READINESS_SCORING.md | RESOLVED |
| Fixed 60/40 text on interview page | Always shown | Coverage-aware text | `interview/[sessionId]/page.tsx` | RESOLVED |
| Identity isolation test | Not automated | Reported: both surfaces scope every query by the JWT subject; no automated Prisma-isolation test | code review | UNVERIFIED (automated) |

Final validation: frontend 116 tests passed, typecheck/lint/build/post-build typecheck PASS.
Backend has one pre-existing test failure and two pre-existing ruff findings in another
session's files (not introduced by M4.1).
