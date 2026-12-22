# Cross-Feature Data Flow (Stage 4.1)

| Feature | Source of truth | API/service | DB | Downstream | Sync/refresh | Evidence |
|---|---|---|---|---|---|---|
| Manual profile | ProfileSnapshot.profile_data (manual keys) + resume_data compat | PUT /api/profile/personal, profile_merge | FastAPI DB | gap, roadmap, mentor, dashboard | Recompute merge on read; gap/roadmap require rerun | test_profile_data_integrity.py |
| Target role (gap/roadmap) | TargetRoleProfile UUID selected per request | /api/gap/* /api/roadmap/* | FastAPI DB | gap reports, roadmaps | report keyed by snapshot+target_role | code review + journey test |
| Target preference (Next) | Prisma TargetPreference.roleId (static id) | server action save/getTargetPreference | Prisma/Next DB | career-target UI | separate from FastAPI UUIDs | code review (ARCH-001) |
| Gap report | GapReport per snapshot+target_role | POST/GET /api/gap | FastAPI DB | roadmap generation | stale after profile change until rerun (no auto AI) | code review |
| Roadmap | Roadmap+RoadmapMilestone per gap_report | /api/roadmap/* | FastAPI DB | dashboard/progress | regenerate bumps version; failure bumps version marker | roadmap tests |
| Challenge completion | ChallengeAttempt + UserProblemProgress | /api/challenges/* submit | FastAPI DB | roadmap milestone (linked), stats | passed submit marks linked milestone done | test_practice_roadmap_integration.py |
| Mentor context | ProfileSnapshot/Roadmap/GapReport read on message | /api/mentor/messages | FastAPI DB | mentor replies | reads latest on send | code review + mentor tests |
| Readiness (Next) | resume = Prisma FeatureProgress `resume-analysis` (0-100); interview = mean of completed Prisma InterviewSession scores (0-10) | `frontend/lib/readiness-sources.ts` + `/api/readiness` (Next) | Prisma + FastAPI progress metadata | dashboard | computed on request; one calculator `computeReadiness` | `readiness.test.ts`, `readiness-sources.test.ts` |


## Stage 4.2 M1 updates

- **Target resolution (backend):** `/api/gap/roles` exposes `slug`; `/api/gap/roles/resolve?slug=` maps frontend static IDs to FastAPI `TargetRoleProfile` UUID/name via explicit alias map + normalized slug. `product-manager` explicitly unresolved (no backend role). `ui-ux-designer` maps to nearest existing `UI Engineer` role.
- **Progress summary:** `/api/profile/progress-summary` supports optional `target_role_id`; returns `target_role_name` and `coding.unique_solved_challenges` (backward-compatible). Data sources: profile snapshot, gap_reports, roadmaps/roadmap_milestones, user_problem_progress, challenge_attempts, interview_sessions.
- **Stale gap report:** `/api/gap/report` returns `stale`/`stale_reason` (tz-safe compare of snapshot.computed_at vs report.created_at). Gap re-analysis now refreshes `report.created_at` so stale clears after re-run.
- **Still split:** frontend Prisma `TargetPreference` remains UI source; backend role UUID remains analysis source. Frontend wiring to resolver is M2 work.


## Stage 4.2 M3 updates
- Dashboard (`getDashboardData` server action) now fetches FastAPI `/api/profile/progress-summary` best-effort.
- If saved frontend target resolves to backend role UUID, summary is requested with `target_role_id` (target-specific). If unsupported/unknown, dashboard requests global summary but does not display other-role roadmap progress as current target.
- Enriched from progress summary: profile completion, roadmap milestones/status, coding unique solved/attempt counts.
- Still separate: Prisma voice interview sessions remain source for mock-interviewer score/readiness; FastAPI text interviews not merged.
- Readiness formula unchanged (computeDashboardReadiness 60/40).
