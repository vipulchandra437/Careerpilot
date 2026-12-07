# Rollback Procedure

## When to Rollback
- Health checks fail / 5xx spike after deploy
- Auth/data corruption/critical workflow regression

## Pre-Rollback
- [ ] Alert team
- [ ] Notify stakeholders
- [ ] Assess impact
- [ ] Get approval

## Rollback Steps
1. Promote previous READY Vercel deployment (frontend/API as needed).
2. If DB migration incompatible, restore Neon backup/PITR to new branch and point `DATABASE_URL`.
3. Re-run health + smoke checks.

## Post-Rollback Verification
- [ ] Application running
- [ ] Data integrity verified
- [ ] Backups consistent

## Post-Rollback Communication
- [ ] Update status
- [ ] Notify stakeholders
- [ ] Schedule investigation

## Investigation
- [ ] Root cause analysis
- [ ] Timeline of events
- [ ] Lessons learned
