# CI Repair Report (local, not committed/pushed)

## Run
- Failed run: https://github.com/vipulchandra437/Careerpilot/actions/runs/51009729086
- Commit: c2fb56e4370f68667481f8fb7c85307311f92dca (main)

## Original 3 failures
1. **Backend job / Dependency audit**: `pip-audit -r backend/requirements.txt` failed (python-jose 3.5.0 PYSEC-2026-4298; ecdsa 0.19.2 PYSEC-2026-1325 duplicated; Pillow 13.0.0 CVE-2026-137940).
2. **Frontend job / Production dependency audit**: `npm audit --omit=dev --audit-level=high` failed (deepmerge-ts <8.0.0 GHSA-ggr8-5vv4-36mx high; effect <=3.22.0 GHSA-7589-6fvf-x4pw high; semver 7.0.0-7.8.5 GHSA-rfgr-cjwv-66j6 moderate; prisma/@prisma/config chain).
3. **db-migrations / Verify schema and revision**: `AssertionError: problems` from inline CI script asserting orphan tables `problems` and `submissions`.

## DB CI root cause
CI asserted `['users','profile_snapshots','gap_reports','roadmap_milestones','interview_sessions','problems','submissions']`. `problems`/`submissions` are orphan models (`backend/models/problem.py`) not registered in `backend/models/__init__.py` and not in `Base.metadata` (confirmed by `backend/tests/test_dsa_schema_registration.py`). Authoritative DSA schema is Challenge-based: `challenges`, `challenge_attempts`, `challenge_progress`, `user_problem_progress`, `bookmarks`, `daily_challenges`.

## DB CI correction
- Replaced inline CI schema assertion with shared read-only script `scripts/verify_db_schema.py`.
- Correct authoritative required tables include Challenge-based DSA tables (`challenges`, `challenge_attempts`, `challenge_progress`, `user_problem_progress`, `daily_challenges`) and core tables; no `problems`/`submissions`.
- Script checks dynamic Alembic head, required tables, required columns (`profile_snapshots.profile_data`, `roadmaps.status`, `users.token_version/is_active`), PKs, required FKs, required indexes.
- CI keeps fresh migration, idempotent `alembic upgrade head`, genuine legacy 019->head upgrade with data preservation checks, and now also runs shared verifier after legacy upgrade.

## PostgreSQL runtime verification
- Previous temp runtime missing; recreated portable PostgreSQL 16.8 (EDB Windows x64 binaries) in temp `C:\Users\ranav\AppData\Local\Temp\careerpilot-pg-runtime` (localhost-only 127.0.0.1:55432, temp creds in temp file). Download source: https://get.enterprisedb.com/postgresql/postgresql-16.8-1-windows-x64-binaries.zip. SHA256: `46903BB56BB0A40A81768703FA7420F0690095685DA040BED2C584B900A1124C`.
- Real disposable PG execution completed locally (fresh + legacy + idempotency + shared verifier). Runtime stopped after verification.

## Local CI-equivalent verdict
- Backend: ruff PASS; pip check PASS; pytest collect 376; pytest -q 376 passed x2 (2 warnings); coverage 85.25%. `pip-audit -r backend/requirements.txt` still FAILS on Pillow only (no upstream patched release; see dependency report).
- Frontend: lint PASS; typecheck PASS; test 133 PASS; build PASS; typecheck PASS; `npm audit --omit=dev --audit-level=high` PASS (0 vulnerabilities).
- DB CI corrected flow (disposable local PG): fresh upgrade head PASS; shared schema verifier PASS (dynamic head, Challenge-based DSA tables, required cols/PK/FK/indexes); idempotent upgrade PASS; legacy 019->head upgrade PASS with data preserved; shared verifier after legacy PASS. Prisma prod schema migrate deploy to disposable PG PASS.
- AI evaluation: `python tests/evaluation/run_ai_evaluation.py --run-id final-ci-repair` PASS (20/20, 41 backend tests, 13 frontend tests).
- Tracker validator PASS. `git diff --check` PASS.

## Remaining remote CI verification status
- No new commit pushed; no remote CI run triggered/verified. Remote CI success NOT claimed.

## Files modified
- `.github/workflows/ci.yml`
- `scripts/verify_db_schema.py` (new)
- `backend/requirements.txt`
- `backend/auth.py`
- `backend/tests/test_auth_hardening.py`
- `frontend/package.json`
- `frontend/package-lock.json`
- docs reports (this file + dependency report + progress note)


## Additional fixes found during final verification
- Corrected CI legacy smoke insert to match real 019 schema (`password_hash`/required user columns; `profile_snapshots` no `raw_text`, requires `computed_at`).
- Corrected shared schema verifier expectations to match real PG schema (actual FK/index names present in migrations; removed incorrect assumed FKs/indexes).
- Restored 2 negative startup lifespan integration tests (prod rejects unmigrated DB, staging rejects outdated revision) using real disposable PG; both PASS.
- Added cross-runtime PyJWT<->Next.js jose interop test (7 PASS).


## Remote CI evidence (run 51023201492)
- Workflow run: https://github.com/vipulchandra437/Careerpilot/actions/runs/51023201492 (commit f99175f context)
- Database migrations job: PASS (remote).
- Frontend dependency audit: PASS (remote).
- Frontend tests: FAIL (Linux) due to hardcoded Windows `prisma.cmd` in `frontend/lib/interview/voice-turn.eval.test.ts` (122 passed, 11 skipped).
- Backend dependency audit: FAIL due to upstream Pillow CVE-2026-137940 (13.1.0 not on PyPI).
- Cross-platform fix applied locally (this working tree): prisma invocation now uses `process.execPath` + Prisma JS CLI entrypoint; temp-DB guard added; no `--accept-data-loss`.
- Production database verification remains separate (no prod DB access).
