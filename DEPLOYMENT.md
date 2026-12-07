# Deployment Checklist

## Pre-deploy
- [x] Tests pass: `python -m pytest backend/tests -q`
- [x] Frontend build passes: `cd frontend && npm run build`
- [x] Env vars set in Vercel (API + frontend)
- [ ] PR reviewed/approved (required when team process is used)

## Deploy
- Push to `main` (Vercel auto-deploys) or run:
  - `vercel --prod --yes` (API)
  - `vercel --prod --yes --project careerpilot --scope <team>` (frontend)

## DB migrations
- Current: startup creates tables + small ad-hoc column migrations.
- Preferred: Alembic migration reviewed/tested before deploy; run before/with release.

## Verify
- `GET /api/health` returns 200
- Run `node scripts/e2e_smoke.mjs`
- Check Vercel deployment logs for errors

## Rollback
- Revert to previous Vercel deployment in dashboard/CLI.
- If schema changed incompatibly: restore DB PITR/backup first (see `DB_OPERATIONS.md`).
- Re-run smoke checks after rollback.

## Release process (ops)
- Schedule window, notify stakeholders, brief team, record release owner/on-call.
