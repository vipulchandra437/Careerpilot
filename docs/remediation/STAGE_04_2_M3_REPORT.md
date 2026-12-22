# Stage 4.2 Milestone 3 Report

## Status
PARTIAL (local implementation + automated tests; no browser E2E/cross-runtime live run).

## Previous dashboard implementation
- `getDashboardData` used Prisma only (`FeatureProgress`, `InterviewSession`, `TargetPreference`) and static feature catalog.
- Roadmap/coding/profile cards reflected manual FeatureProgress rows or defaults, not authoritative FastAPI progress summary.
- Career target label was shown (M2) but no target-specific backend progress was used.

## Confirmed data inconsistencies (before)
- Roadmap card could stay planned even when backend milestones completed (no progress-summary wiring).
- Coding card had no real attempts/unique-solved data from FastAPI.
- Profile-analysis used stored FeatureProgress, not backend profile completion.
- No target-specific progress-summary query.

## Exact application changes
- Added `frontend/lib/dashboard-progress.ts`: typed `ProgressSummary`, `normalizeProgressSummary`, `fetchProgressSummary` (auth-aware, best-effort), and pure `applyProgressSummaryToFeatures` transformer.
- Updated `frontend/app/actions/dashboard.ts` to:
  - resolve saved frontend target to backend role UUID via backend resolver endpoint (server-side, no hardcoded UUID);
  - fetch `/api/profile/progress-summary?target_role_id=...` (role-specific) when resolvable;
  - for unsupported/unknown target, fetch global summary but do **not** show other-role roadmap progress as current target;
  - enrich roadmap/coding/profile-analysis cards from progress summary;
  - keep readiness weights/logic unchanged (`computeDashboardReadiness` still used as before);
  - keep Prisma voice-interview source for mock interviewer/readiness (no incompatible merge).

## Progress-summary integration
- Dashboard server action now calls FastAPI progress-summary with bearer token. Role-specific when target resolves. Best-effort; partial failure falls back.

## Target-specific data behavior
- Supported resolved target: role-specific summary requested.
- No saved target: global summary.
- Unsupported/unknown target: global summary allowed for user-global stats; roadmap card shows explicit unsupported notice and no unrelated roadmap progress.
- Resolver unavailable: no role ID; global summary best-effort.

## Refresh behavior
- Dashboard reload re-fetches server action (includes progress summary). No polling/infinite loops added.
- Existing request stale-guard in client (`active` flag) preserved.

## Empty and partial failure behavior
- Missing summary => fallback to existing FeatureProgress/zeros.
- Invalid/401/network => typed adapter states; dashboard remains usable.
- Unsupported target => explicit roadmap hint; no fake progress.

## Automated regression tests
- `frontend/lib/dashboard-progress.test.ts` (16 tests): normalize invalid/partial, apply cases for new student, profile completion, null summary fallback, zero-gap no fake completion, 4/2=50%, full roadmap, failed, generating, 5 attempts/2 unique solved, repeated submissions not inflated, no attempts, zero denominators, unsupported target hides other-role roadmap, reload reflects updated progress, fetch unavailable/auth/invalid.

## Validation (fresh)
- Backend ruff: PASS
- Backend targeted: 12 passed (`test_progress_summary.py`, `test_target_role_resolution.py`, `test_practice_roadmap_integration.py`)
- Backend full + coverage: 290 passed, 1 warning, 81.61% (>=60)
- Frontend typecheck: PASS
- Frontend lint: PASS
- Frontend tests: 77 passed (8 files)
- Frontend build: PASS
- Frontend typecheck post-build: PASS

## Outstanding limitations
- No browser E2E / cross-runtime live app verification.
- Dashboard action duplicates some transform logic inline (helper also exists) — minor drift risk; both equivalent.
- Voice (Prisma) and text (FastAPI) interview systems remain separate; dashboard uses voice source for existing readiness/card.
- No new dashboard UI sections for attempt/solved breakdown beyond coding card hint; no streak/date inventions.
- Readiness formula inconsistency remains for M4.
