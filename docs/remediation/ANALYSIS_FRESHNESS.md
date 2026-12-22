# Analysis Freshness

## Profile evidence ownership
- Profile evidence lives in `ProfileSnapshot` (`resume_data`, `github_data`, `linkedin_data`, `profile_data`) and merged by `backend/services/profile_merge.py`.
- `ProfileSnapshot.computed_at` is bumped on profile-evidence-changing save/upload endpoints.

## Gap report freshness rules
- Authoritative stale check (backend): `ProfileSnapshot.computed_at > GapReport.created_at` (timestamps normalized to UTC when tzinfo missing).
- `GET /api/gap/report?target_role_id=...` returns `stale` (bool) and `stale_reason`.
- `GET /api/profile/progress-summary` returns gap `stale`/`stale_reason` for dashboard consumers.
- Missing report => no gap object (not stale/fresh).
- Successful re-analysis updates `GapReport.created_at` and clears stale.
- Genuine analysis failure (no replacement produced) preserves previous report and stale state.
- Stale is per `(snapshot_id, target_role_id)`; re-analyzing role A does not clear role B.

## Timestamp semantics
- `GapReport.created_at`: acts as **last successful analysis time** (updated on re-analysis). Original creation time is not stored separately (semantic overload; documented limitation).
- `ProfileSnapshot.computed_at`: last profile evidence update time used by freshness comparison.
- `Roadmap.created_at`: acts as **last successful generation time** for in-place regenerations (refreshed on successful generation; not on failure marker). Original creation time not stored separately.
- TZ handling: naive timestamps treated as UTC for comparison; aware timestamps compared directly.

## Roadmap dependency / freshness
- Dependency: Profile evidence -> Gap analysis -> Roadmap generation.
- Roadmap is outdated relative to gap when gap is fresh but roadmap was generated before current gap analysis (`roadmap.created_at < gap.created_at`) or roadmap points to a different gap report id.
- If gap is stale, user must update gap analysis first, then regenerate roadmap if needed.
- If timestamps/linkage unavailable, frontend shows conservative "freshness could not be confirmed" (does not claim current).
- Failed roadmap regeneration preserves previous milestones/progress and does not clear stale indicators.

## Notification behavior
- Gap report page: non-blocking stale notice + explicit "Update analysis" action; previous report remains visible.
- Roadmap page: shows update-gap or regenerate-roadmap guidance based on dependency state; no auto regeneration.
- Dashboard: shows stale notice when selected-target progress summary reports stale gap; links to gap report. Readiness score is not marked stale by gap staleness.

## Failure recovery
- Failed re-analysis: previous report remains, stale remains, retry available.
- Failed roadmap regeneration: previous roadmap/progress remains, retry available.
- Unavailable freshness metadata is not shown as fresh.
