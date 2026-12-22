# M6 Auth Recovery Report

## Status
COMPLETED (for the observed registration/session-redirect defect in isolated runtime)

## Original symptoms
- Browser smoke: signup submit remained on `/signup`.
- After login, navigation to `/dashboard` redirected to `/login`.
- After login, navigation to `/profile` redirected to `/login`.
- `/career-target` loaded during same workflow.

## Root cause
- **Session redirect (dashboard/profile -> login): TEST ENVIRONMENT DEFECT.** Frontend server action `frontend/app/actions/dashboard.ts` verifies FastAPI JWT using `process.env.JWT_SECRET_KEY`. The isolated frontend process was started without `JWT_SECRET_KEY` (backend had it). `getDashboardData()` returned auth failure, so `DashboardView` redirected to `/login`.
- **Signup staying on /signup (first smoke): TEST HARNESS DEFECT.** First script navigated to `/register` (wrong route; actual route `/signup`) and used wrong confirm-password selector. Corrected script registered successfully.
- **Second attempt failure:** TEST OPERATOR/ENV DEFECT. Backend was accidentally stopped during cleanup before rerun; proxied auth requests failed.

No application auth code defect was confirmed.

## Fix applied
- No application security/auth logic weakened or changed.
- Fixed isolated runtime launch config: restarted frontend with `JWT_SECRET_KEY` matching backend test secret (not printed). Corrected Playwright smoke script route/selectors.

## Browser verification (isolated local runtime)
Runtime: backend `http://127.0.0.1:8010` (health 200), frontend `http://127.0.0.1:3010` (200), disposable SQLite backend+Prisma DBs, Playwright + system Chrome headless.

Auth smoke (`docs/remediation/evidence/m6-auth/auth-smoke.json`):
- Registration: PASS (navigated to /dashboard)
- Login: PASS
- Dashboard: PASS (content rendered)
- Profile: PASS (content rendered)
- Dashboard refresh/navigation: PASS
- Profile refresh/navigation: PASS

## Files modified
- `docs/remediation/M6_AUTH_RECOVERY_REPORT.md` (new)
- `docs/remediation/CURRENT_PROGRESS.md` (updated)
- `docs/remediation/evidence/m6_journey_results.json` (updated counts for reverified steps)
- `docs/remediation/evidence/m6-auth/*` (new sanitized evidence)

No application source files changed for auth bypass/fix.

## Remaining limitations
- Full 70-step journey not completed.
- Logout/re-login/protected-route-after-logout/invalid-credentials/expiry not fully browser-verified in this run (only basic register/login/dashboard/profile/refresh).
- Responsive viewports not run.
- Signup/profile edit persistence flows not fully browser-exercised.
