# Career Target Resolution (Stage 4.2)

## Authoritative sources
- **Saved user preference (UI):** Prisma `TargetPreference` (`roleId` = frontend static ID, `companyTypes`, `companyIds`). Persisted via `frontend/app/actions/target.ts`.
- **Backend role authority:** FastAPI `TargetRoleProfile` UUID/id + name + required_skills. Used by gap/roadmap/challenges.
- **Resolution layer:** `frontend/lib/target-resolution.ts` resolves static frontend role ID -> backend role via `GET /api/gap/roles/resolve?slug=...`.

## Resolution process
1. Load saved preference from Prisma (server action).
2. Resolve frontend static `roleId` with backend resolver (Bearer token).
3. If resolved, use backend UUID for gap/roadmap/resume-analyzer/interview preselection.
4. If unsupported/unknown/unavailable/auth required, keep saved preference and show explicit UI notice; do not substitute another role.

## Static frontend IDs -> backend
- 24 IDs resolve to matching backend roles (explicit alias or normalized slug).
- `product-manager`: no backend role (explicit unresolved).
- `ui-ux-designer`: backend alias exists to `UI Engineer` but frontend treats as unsupported for exact backend analysis (semantic mismatch; no silent substitution).

## Behavior
- Saving preference stores static frontend ID only.
- Loading saved preference resolves backend UUID when needed.
- Manual exploration/preselection does not overwrite saved preference.
- Gap/roadmap pages preselect resolved saved role when no explicit `?role=` URL param is present.
- Mock interview/resume analyzer preselect resolved saved role only if user has not selected one.
- Dashboard shows saved target label from Prisma/static catalog.

## Remaining
- No browser E2E proof.
- Practice/mentor/other surfaces may still need deeper context wiring.
- Product Manager / UI-UX Designer remain unsupported for exact backend gap/roadmap analysis (by design).
