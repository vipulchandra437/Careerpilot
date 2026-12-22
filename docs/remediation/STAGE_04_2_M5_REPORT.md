# Stage 4.2 Milestone 5 Report

## Status
PARTIAL (core freshness UI + contracts + regression tests implemented locally; browser/cross-runtime journey not executed).

## M4 consistency check
- No conflict markers (`git diff --check` clean aside CRLF warning). Dirty worktree preserved.
- Readiness naming consistent (`readinessAssessment` / `assessment`), no `assessmentStatus` in code.
- `readiness-sources.ts` is present AND used by both `frontend/app/actions/dashboard.ts` and `frontend/app/api/readiness/route.ts`; tests exist (`lib/readiness-sources.test.ts`, 20 tests). No competing source-extraction implementation.
- `computeReadiness()` remains single calculator; dashboard wrapper delegates.

## Backend freshness contract
- `GET /api/gap/report?target_role_id=`: returns `stale`, `stale_reason` (verified).
- `GET /api/profile/progress-summary`: now also returns gap `stale`, `stale_reason` (backward-compatible addition) plus roadmap `created_at`/`gap_report_id`.
- Missing report => gap null / 404 (unchanged). Failed requests remain HTTP errors.

## Timestamp semantics
- `GapReport.created_at` is refreshed on successful re-analysis (last-analysis time). Semantic overload vs original creation time (no schema change).
- `ProfileSnapshot.computed_at` bumped on profile evidence updates.
- Roadmap `created_at` refreshed on successful generation (`run_roadmap_generation`/upsert path) to represent last successful generation time; not refreshed on failed generation marker.
- Stale comparison normalizes naive timestamps to UTC.

## Frontend implementation
- `frontend/lib/analysis-freshness.ts`: typed freshness evaluation (`getGapFreshness`, `getRoadmapFreshness`, `roadmapUpdateGuidance`).
- `frontend/components/analysis-freshness-notice.tsx`: reusable notice with explicit action.
- Gap report page: stale notice + explicit "Update analysis" action; keeps previous report visible; no auto AI call.
- Roadmap page: stale-gap => update gap analysis first; fresh-gap but roadmap older than gap => regenerate roadmap action; unknown metadata => conservative notice.
- Dashboard: shows stale notice for selected-target stale gap from progress-summary; links to gap report.

## Roadmap dependency
- Detected via roadmap.created_at vs gap.created_at and gap_report_id linkage when available.
- Conservative when timestamps/linkage unknown.
- Failed regeneration preserves previous milestones/progress (service behavior + test).

## New/updated regression tests
- Backend: added 6 staleness tests in `test_gap_report_staleness.py` (resume replacement real endpoint w/ mocked parser, repeated analysis no duplicate, tz-aware/naive/mixed, failed reanalysis preserves previous+stale, deterministic fallback clears stale, cosmetic timestamp-contract case) + 1 progress-summary freshness contract test + 2 journey/roadmap tests in `test_analysis_refresh_journey.py`.
- Frontend: updated `lib/analysis-freshness.test.ts` (9 tests) for stale/fresh/unknown/invalid/missing + roadmap dependency cases.

## Validation (fresh)
- Backend ruff: PASS
- Backend targeted: 21 passed (staleness/progress-summary/roadmap failure/journey)
- Backend full: 299 passed, 4 warnings
- Backend coverage: 82.31% (required 60%)
- Frontend tests: 120 passed (10 files)
- Frontend lint: PASS
- Frontend typecheck: PASS (before and after build)
- Frontend build: PASS

## Remaining limitations
- No browser E2E / cross-runtime 25-step scripted UI journey.
- `created_at` semantic overload for gap/roadmap (no dedicated last_analyzed_at/generated_at columns/migration).
- Cosmetic profile edits still mark stale under timestamp contract (conservative).
- Roadmap freshness can be unknown for legacy records without reliable timestamps.
- DB-001/002/004, API-002, live AI/provider verification remain external/unverified.
