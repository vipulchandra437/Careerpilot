# Stage 4.2 Milestone 2 Report

## Status
PARTIAL (local implementation + automated tests; no browser E2E).

## ARCH-001 problem
Frontend saved career target as Prisma static IDs (`backend-developer` etc.) while FastAPI gap/roadmap used `TargetRoleProfile` UUIDs/names. No frontend resolver wiring.

## Implemented
- Shared resolver: `frontend/lib/target-resolution.ts`
  - `resolveFrontendTarget(frontendRoleId)` -> typed result (`resolved|no_preference|unsupported|unknown_role|auth_required|unavailable|invalid_response`).
  - `loadResolvedSavedTarget()` loads Prisma preference then resolves.
  - Guards: UUID validation, explicit unsupported for `product-manager` (backend no role) and `ui-ux-designer` (semantic mismatch; no silent UI Engineer substitution), 401/404/network/invalid JSON handling, AbortSignal passthrough.
- Gap report (`frontend/app/(dashboard)/gap-report/page.tsx`): loads saved preference, resolves to backend UUID, preselects when no `?role=` param; shows notice for unsupported/unknown saved target.
- Roadmap (`frontend/app/(dashboard)/roadmap/page.tsx`): same saved-preference preselect; preserves existing polling/generation flow; shows notice.
- Dashboard: action returns `careerTarget {roleId,title}` from Prisma; feature grid shows selected target label.
- Mock interview/resume analyzer: preselect resolved saved backend role if user has not chosen (non-forced).
- Career target wizard unchanged except existing save/load preserved.

## Persistence / exploration
- Prisma TargetPreference remains saved preference source.
- Resolver is read-only (no writes). Manual exploration does not overwrite saved preference.
- URL `?role=` (backend UUID) takes precedence on gap/roadmap pages.

## Unsupported role handling
- `product-manager`: explicit unsupported (no backend role). Saved preference preserved; gap/roadmap show notice.
- `ui-ux-designer`: treated unsupported for exact backend analysis to avoid silently presenting UI Engineer requirements as equivalent. Saved preference preserved.
- Unknown slug/404/network/auth: explicit states; no silent fallback to unrelated role.

## Tests
- `frontend/lib/target-resolution.test.ts` (20 tests) covering resolve mappings, saved preference, no pref, unsupported, unknown, resolved=false, network failure, invalid JSON, missing UUID, auth expiry, abort, rapid/stale response handling, retry, save-failure-preserves-state (loader), historical independence, no overwrite, no silent substitution.

## Validation (fresh)
- Backend ruff: PASS
- Backend target/progress/stale tests: 14 passed
- Backend full suite: 290 passed, 1 warning
- Frontend typecheck: PASS
- Frontend lint: PASS
- Frontend tests: 57 passed (7 files)
- Frontend build: PASS
- Frontend typecheck after build: PASS

## Limitations
- No browser E2E/cross-runtime verification.
- Gap/roadmap preselect depends on client-side load; no server-side route guard.
- Practice page relies on URL targetRoleId from roadmap (no resolver lookup added there).
- Mentor chat not wired to target resolver.
- `ui-ux-designer` and `product-manager` unsupported for exact backend analysis by design.
- ARCH-001 remains partially resolved until full frontend synchronization + E2E evidence.
