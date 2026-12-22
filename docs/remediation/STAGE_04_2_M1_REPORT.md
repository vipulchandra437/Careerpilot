# Stage 4.2 Milestone 1 Report

## Scope
Backend contract correctness + regression tests for: career target resolver, progress summary, stale gap report detection. No frontend rewiring, no readiness weight changes, no Stage 5.

## API contracts (actual)

### GET /api/gap/roles
- Auth: current user required.
- Response: `[{id: uuid, name: str, slug: str}]` (backward-compatible; `slug` added).
- Slug is computed from name (`lower`, non-alnum -> `-`).

### GET /api/gap/roles/resolve?slug=<frontend-static-id-or-slug>
- Auth: current user required.
- Response (resolved): `{resolved:true, id, name, slug, requested_slug}`.
- Response (explicitly unmapped): `{resolved:false, reason:"no_backend_role", slug}` (200).
- Response (unknown): 404 `Target role not found`.
- Uses explicit alias map for known frontend IDs with name drift; falls back to normalized slug match. No fuzzy matching.

### GET /api/profile/progress-summary?target_role_id=<optional>
- Auth: current user required.
- Response:
  - `profile_completion`: 0-100 (6 resume sections present).
  - `gap`: `{id,target_role_id,target_role_name,created_at,gaps_count}` or null.
  - `roadmap`: `{id,status,total_milestones,completed_milestones,progress_percent}` or null.
  - `coding`: `{solved_count,attempt_count,unique_solved_challenges}`.
  - `interviews`: `{count,completed_count}`.
- Target-specific when `target_role_id` provided; else latest gap for snapshot.
- Global coding/interview stats remain global (not target-scoped).

### GET /api/gap/report?target_role_id=...
- Added backward-compatible fields: `stale: bool`, `stale_reason: string|null`.
- Stale when `snapshot.computed_at > report.created_at` (tz-normalized). Reason tells user to re-run analysis.

## Career target mapping matrix
| Frontend static ID | Frontend display name | Backend role name | Strategy | Result | Status |
|---|---|---|---|---|---|
| software-engineer | Software engineer | Software Engineer | explicit alias + slug | resolved | supported |
| frontend-developer | Frontend developer | Frontend Engineer | explicit alias | resolved | supported |
| backend-developer | Backend developer | Backend Engineer | explicit alias | resolved | supported |
| fullstack-developer | Full-stack developer | Full-Stack Engineer | explicit alias | resolved | supported |
| mobile-developer | Mobile app developer | Mobile App Developer | explicit alias | resolved | supported |
| android-developer | Android developer | Android Developer | direct slug | resolved | supported |
| ios-developer | iOS developer | iOS Developer | direct slug | resolved | supported |
| data-analyst | Data analyst | Data Analyst | direct slug | resolved | supported |
| data-scientist | Data scientist | Data Scientist | direct slug | resolved | supported |
| data-engineer | Data engineer | Data Engineer | direct slug | resolved | supported |
| ml-engineer | Machine learning engineer | ML Engineer | explicit alias | resolved | supported |
| ai-engineer | AI engineer | AI Engineer | direct slug | resolved | supported |
| mlops-engineer | MLOps engineer | MLOps Engineer | direct slug | resolved | supported |
| nlp-engineer | NLP engineer | NLP Engineer | direct slug | resolved | supported |
| computer-vision-engineer | Computer vision engineer | Computer Vision Engineer | direct slug | resolved | supported |
| devops-engineer | DevOps engineer | DevOps Engineer | direct slug | resolved | supported |
| cloud-engineer | Cloud engineer | Cloud Engineer | direct slug | resolved | supported |
| sre-engineer | Site reliability engineer | Site Reliability Engineer | explicit alias | resolved | supported |
| cybersecurity-analyst | Cybersecurity analyst | Cybersecurity Engineer | explicit alias | resolved | supported |
| blockchain-developer | Blockchain developer | Blockchain Developer | direct slug | resolved | supported |
| game-developer | Game developer | Game Developer | direct slug | resolved | supported |
| embedded-engineer | Embedded systems engineer | Embedded Systems Engineer | explicit alias | resolved | supported |
| qa-engineer | QA / test engineer | QA / Automation Engineer | explicit alias | resolved | supported |
| dba | Database administrator | Database Administrator | explicit alias | resolved | supported |
| ui-ux-designer | UI/UX designer | UI Engineer | explicit alias (nearest existing backend role) | resolved | supported (name mismatch noted) |
| product-manager | Product manager | (none) | explicit unmapped | resolved=false reason=no_backend_role | unresolved (explicit) |

Notes: `ui-ux-designer` maps to existing `UI Engineer` backend role (closest existing role; naming drift). `product-manager` has no backend role in seed_roles; resolver returns explicit no_backend_role. Custom admin-created roles resolve by normalized slug.

## Progress summary data sources
- Profile: `profile_snapshots` (latest by computed_at, user-scoped).
- Gap: `gap_reports` (by snapshot_id, optional target_role_id, latest created_at).
- Roadmap/milestones: `roadmaps` by gap_report_id; `roadmap_milestones` by roadmap_id.
- Coding: `user_problem_progress` (status=solved) and `challenge_attempts` (all) for user.
- Interviews: `interview_sessions` for user; completed_count counts status==completed.

## Stale-report lifecycle
- Fresh after analysis: report.created_at set on create; on re-analysis upsert now refreshes `created_at` to now (fix). 
- Profile update after analysis: snapshot.computed_at becomes > report.created_at => stale=true.
- Re-analysis (same target): upsert refreshes created_at => stale clears.
- Per target-role: each report row is (snapshot_id,target_role_id) and evaluated independently.

## Defects reproduced/fixed
1. **Stale flag never cleared after re-analysis (confirmed).** Root cause: `_upsert_report()` updated `gaps` but left `created_at` unchanged; API compared `snapshot.computed_at > report.created_at`, so profile change made report permanently stale even after re-analysis. Fix: set `report.created_at = datetime.now(timezone.utc)` on update and conflict-update paths (`backend/services/gap_engine.py`). Regression: `test_gap_report_staleness.py::test_reanalysis_clears_stale_state`.
2. **Stale comparison timezone fragility (preventive).** Root cause: naive/aware datetime comparison could misbehave across DBs. Fix: normalize tzinfo to UTC before compare (`backend/api/gap.py`).
3. **Progress summary missing integration fields (contract gap).** Root cause: endpoint returned minimal counts only. Fix: added `target_role_id` filter, `target_role_name`, and `unique_solved_challenges` (backward-compatible additions) (`backend/api/profile.py`).

## Added regression tests
- `backend/tests/test_target_role_resolution.py` (5 tests): roles list includes slug/backward compat; alias+normalization+duplicate consistency; unknown/unmapped/empty; no duplicates/custom role; full frontend static-ID mapping matrix.
- `backend/tests/test_progress_summary.py` (4 tests): new-student empty state; existing student exact counts (roadmap 50%, unique solved != attempts); target-specific selection + failed roadmap; repeated submission does not inflate unique solved.
- `backend/tests/test_gap_report_staleness.py` (5 tests): fresh not stale; profile update marks stale with reason; re-analysis clears stale; per-target independence; serialized fields present.

## Validation (fresh)
- Backend tests before (Stage 4.2 baseline): 276 passed, 1 warning.
- New tests: 14 passed.
- Backend tests after (full suite): 290 passed, 1 warning (`pytest -q`, empty AI env).
- Backend coverage: 81.62% (required >=60%).
- Ruff: All checks passed.
- Frontend typecheck: PASS (`tsc --noEmit`).
- Frontend lint: PASS.
- Frontend tests: 37 passed (6 files).
- Frontend build: PASS.
- Frontend typecheck (post-build): PASS.

## Remaining limitations / M2-M3 requirements
- ARCH-001 still partial: frontend still stores static Prisma target IDs; no end-to-end wiring to `/api/gap/roles/resolve` across gap/roadmap/practice/dashboard flows.
- Progress summary is backend-authoritative but dashboard/UI not fully rewired to consume it.
- Stale flag is returned by API but no frontend banner/action yet.
- `ui-ux-designer` mapping is nearest-role (UI Engineer) — product decision may be needed; explicit.
- No browser/cross-runtime E2E. No Postgres/CI runtime proof. No live AI/provider verification.
- Readiness score formula unchanged (60/40 interview/resume); no weight changes.

## Git status
Dirty pre-existing remediation worktree preserved; this milestone added code/tests/docs only. No commit/push.
