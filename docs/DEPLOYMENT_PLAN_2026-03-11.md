# Deployment Plan - 2026-03-11

## Deployment Information
- **Deployment Window:** Ad-hoc (user-requested)
- **Expected Duration:** ~10-15 minutes
- **Risk Level:** Medium

## What's Being Deployed
- Roadmap/career options, auth/session hardening, resume analyzer redesign, security headers/rate limits, caching, DB/logging safeguards, tests/docs/scripts.

## Pre-Deployment Checklist
- [x] All tests passing (`248 passed, 1 warning`)
- [ ] Code reviewed (no formal PR approval)
- [x] DB migrations tested (startup ad-hoc migrations; app boots/tests pass)
- [x] Rollback plan ready (see DEPLOYMENT.md)

## Deployment Steps
1. Commit changes on `main`.
2. Push `main` to GitHub.
3. Deploy API/frontend to Vercel prod.
4. Run smoke/health checks.

## Rollback Plan
- Trigger: 5xx spike, auth failure, data corruption, critical workflow broken.
- Steps:
  1. Roll back to previous Vercel deployment.
  2. If schema incompatible, restore Neon PITR/backup and set `DATABASE_URL`.
  3. Re-run smoke checks.

## Verification Steps
1. `GET /api/health` returns 200.
2. `node scripts/e2e_smoke.mjs` passes.
3. Critical auth/gap/roadmap flows respond.

## Communication
- **Stakeholders Notified:** N/A (solo)
- **Status Updates:** N/A
- **Escalation Contact:** N/A

## Post-Deployment
- Monitor period: 24 hours (ops)
- Monitoring focus: errors, latency, DB, auth failures
