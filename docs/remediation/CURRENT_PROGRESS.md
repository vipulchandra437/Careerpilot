# Current Progress (Remediation)

- Project: CareerPilot
- Current branch: `main`
- Baseline commit: `1b1646c`
- Current remediation stage: **Stage 3 Batch 4C (AI usage persistence, cost accounting, idempotency, voice/cross-runtime quota) complete locally; Batch 4D not started**

## Stage 4.2 M6 Batch A (PAUSED)
- Auth lifecycle browser smoke previously passed in isolated runtime. Evidence: `docs/remediation/evidence/m6-auth/auth-smoke.json`, `docs/remediation/evidence/m6-batch-a/*`.
- Reusable local e2e scripts: `scripts/e2e/start-local.ps1`, `scripts/e2e/stop-local.ps1`, `scripts/e2e/README.md`.

## Stage 2 Batch 1 (this session)
- Project identity verified (D:\major project, vipulchandra437/Careerpilot, main).
- Test-count discrepancy root cause: `pytest --collect-only -q` now collects **313 tests** (includes new startup+migration tests). Prior "300 passed" was before those tests existed in the full-suite run; startup tests were also run separately. No tests deleted/renamed/disabled.
- Startup guard hardened (`backend/main.py`): prod/staging verifies Alembic revision against dynamic script heads; detects missing/empty/outdated/unknown revision and missing critical tables/columns (incl. `profile_snapshots.profile_data`); actionable diagnostics; no schema mutation. Dev auto-create preserved; `DB_AUTO_CREATE` override supported. Tests: 12 passed (`backend/tests/test_startup_schema_ownership.py`).
- Genuine pre-020 fixture: upgraded to 019, removed `profile_data` to assert genuine absence, inserted synthetic user/profile/resume_data, upgraded to head -> head revision, `profile_data` added, data preserved, NULL safe; reran upgrade head (idempotent). Test: 1 passed (`backend/tests/test_migration_020_profile_data.py`).
- Read-only checker fixed (`scripts/verify_prod_db_readonly.py`): actual schema names, missing/empty/outdated/unknown revision detection, missing table/column detection, exit codes 0/1/2, no mutation. Verified on disposable local DBs only.
- Tracker reconciled: original 28 IDs preserved, no dupes/missing/extra, statuses normalized (OPEN/PARTIALLY_RESOLVED/VERIFIED_RESOLVED/UNVERIFIED), counts sum 28. Validator: `scripts/validate_remediation_tracker.py` PASS (OPEN=10, UNVERIFIED=7, VERIFIED_RESOLVED=4, PARTIALLY_RESOLVED=7).

## Validation (fresh this session)
- Ruff: PASS
- Pytest collect-only: 313 tests
- Pytest: 313 passed, 1 warning
- Coverage: 83.01% (required 60%) 
- Tracker validator: PASS
- Read-only checker disposable cases: PASS

## Open / blocked
- DB-002 (fresh Postgres migration not verified): blocked locally (docker/psql/pg_ctl absent).
- DB-004 (prod DB alembic stamp/state unverified): no prod access.
- Stage 3/4 remain paused. No Stage 5.


## Stage 2 Batch 2 (this session)
- Portable PostgreSQL 16.8 (EDB Windows binaries, temp runtime, 127.0.0.1:55432) used for disposable verification; server stopped after run, temp files preserved.
- Fresh PG migration (PG01-PG15): PASS (15/15) on disposable DB. Evidence: docs/remediation/evidence/stage-02/postgresql/pg_fresh_results.json
- Legacy PG migration (LEG01-LEG15): PASS on genuine pre-020 fixture (profile_data removed at 019 in disposable DB, data inserted, upgraded to head, data preserved, idempotent). Evidence: docs/remediation/evidence/stage-02/postgresql/pg_legacy_results.json
- Prisma Postgres (PR01-PR15): PASS on disposable DB (validate, migrate deploy, CRUD/relations/rollback, repeat deploy, status up-to-date).
- Lifespan integration tests added (2) + startup schema tests (12) + migration 020 test (1).
- DB-002 moved to VERIFIED_RESOLVED (local Postgres fresh migration verified). DB-001 remains PARTIALLY_RESOLVED (remote CI/prod pending).
- Full validation: ruff PASS; collect-only 315; pytest 315 passed, 2 warnings, 83.00% coverage; frontend lint/typecheck/test/build PASS; tracker validator PASS.


## Stage 3 Batch 3A (this session)
- Contract discovery recorded: docs/remediation/evidence/stage-03/batch-3a-contracts.md
- Permanent eval tests: backend/tests/test_ai_evaluation_resume_profile.py (8 tests, 4 scenarios E01-E04 incl. 5 malformed cases).
- E01-E04 PASS in two independent runs (8 passed each).
- Provider boundary mocked (orchestrator.call_llm); no live AI calls, no .env changes.
- Fixed my Batch 2 lint issues in backend/tests/test_startup_lifespan_integration.py (ruff clean).
- Validation: profile_data_integrity 9 passed; profile_merge 6 passed; ruff PASS; collect-only 323; pytest -q 323 passed; coverage 323 passed, 83.35%.
- AI-002 remains PARTIALLY_RESOLVED. E05-E20 pending.


## Stage 3 Batch 3B (this session)
- Contracts: docs/remediation/evidence/stage-03/batch-3b-contracts.md
- Permanent eval tests: backend/tests/test_ai_evaluation_gap_roadmap.py (9 tests, E05-E09 + E08b failure-marker case).
- E05-E09 PASS in two independent runs (9 passed each); combined 3A+3B 17 passed.
- Provider boundary mocked (gap_engine/roadmap orchestrator.call_llm); no live AI calls.
- Validation: related regressions 17 passed; ruff PASS; collect-only 332; pytest -q 332 passed, 2 warnings; coverage 84.14%; tracker validator PASS.
- AI-002 remains PARTIALLY_RESOLVED. E10-E20 pending.


## Stage 3 Batch 3C (this session)
- Contracts: docs/remediation/evidence/stage-03/batch-3c-contracts.md
- Permanent eval tests: backend/tests/test_ai_evaluation_mentor_interviews.py (16 tests incl. E10-E14 cases + connected journey).
- E10-E14 PASS in two independent runs (16 passed each); combined 3A+3B+3C 33 passed.
- App defect fixed: clean_question() empty-after-strip fence case now triggers deterministic fallback (backend/services/interviews.py).
- Validation: mentor/interview/journey regressions 24 passed; ruff PASS; collect-only 348; pytest -q 348 passed, 2 warnings; coverage 84.97%; tracker validator PASS.
- AI-002 remains PARTIALLY_RESOLVED. E15-E20 pending.


## Stage 3 Batch 3D (this session)
- Contracts: docs/remediation/evidence/stage-03/batch-3d-contracts.md
- Permanent frontend eval tests: frontend/lib/interview/voice-turn.eval.test.ts (11 tests, real Next.js route + real Prisma SQLite temp DB + mocked LLM boundary).
- E15/E16 PASS in two independent runs (11 passed each). Browser/mic not run (Batch 5).
- App defect fixed: frontend/app/api/interview/turn/route.ts nextQuestion() now treats empty/whitespace LLM text as fallback (degraded bank question).
- Vitest config added: frontend/vitest.config.ts (@ alias, node env).
- Validation: frontend lint/typecheck/test(11 files,131)/build/typecheck PASS; backend 33 AI eval tests PASS; tracker validator PASS.
- AI-002 remains PARTIALLY_RESOLVED. E17-E20 pending.


## Stage 3 Batch 3E (this session)
- Contracts: docs/remediation/evidence/stage-03/batch-3e-contracts.md
- Permanent tests: backend/tests/test_ai_evaluation_reliability.py (8 tests), frontend/lib/llm-reliability.test.ts (2 tests).
- E17-E20 PASS in two independent backend runs (8 passed each); frontend llm reliability 2 passed; prior 33 backend AI evals + 11 voice evals pass.
- No app-level retry/backoff in orchestrator/frontend llm; daily limit is UTC count pre-call (not atomic). Frontend voice usage/cost untracked.
- Validation: ruff PASS; collect-only 356; pytest -q 356 passed, 2 warnings; coverage 85.25%; frontend lint/typecheck/test(133)/build/typecheck PASS; tracker PASS.
- AI-002 remains PARTIALLY_RESOLVED.


## Stage 3 Batch 3F (this session)
- Unified runner: `.\.venv\Scripts\python.exe tests/evaluation/run_ai_evaluation.py` (registry: `tests/evaluation/ai_evaluation_registry.json`).
- Two independent runs: run1/run2 both 20/20 execution PASS; 11 VERIFIED / 9 PARTIAL / 0 UNVERIFIED / 0 FAILED; backend 41 passed, frontend 13 passed.
- Runner regression tests: 11 passed (`tests/evaluation/test_run_ai_evaluation.py`).
- Backlog created: `docs/remediation/AI_RELIABILITY_BACKLOG.md` (RB-01..RB-12).
- AI-002 remains PARTIALLY_RESOLVED.


## CI Repair (local, uncommitted)
- Investigated GitHub Actions run 51009729086 (commit c2fb56e). Not committed/pushed.
- Fixed DB CI root cause: replaced inline schema check (wrong orphan `problems`/`submissions`) with `scripts/verify_db_schema.py` asserting authoritative Challenge-based DSA tables + head/PK/FK/index/column checks. Workflow keeps fresh/legacy/idempotent steps.
- Backend audit: replaced python-jose/ecdsa with PyJWT (auth unchanged, tests pass). Pillow 13.0.0 CVE-2026-137940 remains (no upstream fix; transitive via reportlab) -> pip-audit still fails on that single finding.
- Frontend audit: npm overrides for deepmerge-ts/effect/semver fixed prod audit to 0 vulns; Prisma 6.19.3 retained.
- Local validation: ruff PASS, pip check PASS, pytest 367 PASS, backend coverage 85.25%, frontend lint/typecheck/test(133)/build/typecheck PASS, npm audit prod PASS, AI eval runner 20/20 PASS, tracker PASS.
- Blockers: no local disposable Postgres runtime (temp runtime missing, no docker/psql) so corrected DB verification not executed against real PG; remote CI not rerun (no push).

## Stage 3 Batch 4A (local)
- Implemented RB-01/RB-02/RB-03: backend explicit OpenAI timeout + SDK `max_retries=0` + app-owned bounded retries/classification/Retry-After; frontend voice total chain budget + bounded Retry-After/cancellation handling.
- New permanent tests: `backend/tests/test_ai_reliability_batch4a.py` (R01-R20,R24,R25), `frontend/lib/llm-batch4a.test.ts` (R21-R23).
- Unified eval `--run-id batch4a`: 45 cases, 63 backend + 16 frontend PASS, 0 issues.
- New reliability tests run twice independently: PASS.
- Full backend `pytest -q -rs`: 395 passed, 2 skipped (disposable PG runtime unavailable), 0 failed. Ruff PASS.
- Frontend lint/typecheck/test/build/audit: PASS (136 tests, 0 vulns).
- Remaining blockers: RB-04..RB-11, Pillow upstream CVE, remote CI confirmation for latest push.

## Batch 4A Final Correction (local)
- Fixed Retry-After: valid server delays respected exactly (no min(delay,10) cap); values >300s no longer misclassified as missing; past HTTP-date treated as 0; invalid/negative/malformed use bounded backoff; excessive valid delay (>max_wait or >remaining budget) declines retry.
- Timeout enforcement hardened: `AsyncOpenAI` + `asyncio.wait_for` enforces caller-visible total deadline during active request; cancellation propagates without abandoned-thread retry multiplication; SDK per-request timeout retained.
- Fresh validation: collect 417; pytest -ra 415 passed/2 skipped/0 failed; coverage 85.93% (404 passed,2 skipped); ruff PASS; unified eval batch4a-correction PASS (45 cases, 63 backend/16 frontend); pip-audit FAIL only Pillow CVE-2026-137940.
- Skips: 2x startup_lifespan_integration PG disposable-runtime not available.

## Stage 3 Batch 4B (local)
- Implemented RB-04 atomic daily quota reservation (`llm_daily_usage` counter + Alembic 021, seed from llm_usage_log). Reservation committed before provider call; internal retries do not consume extra slots.
- RB-05 partial: real Postgres contention tests Q04/Q05/Q19 passed 3x on disposable local Postgres (127.0.0.1:55432). SQLite Q01-Q19 passed.
- Startup PG negative tests passed while disposable PG was running.
- Full pytest -ra: 434 passed, 5 skipped, 0 failed (PG-runtime-dependent tests skipped after PG stopped). Ruff PASS. Tracker PASS.
- Remaining: Q20 process-worker proof, full Q01-Q20 on PG, migration fresh/existing PG scripted proof, frontend voice accounting (Batch 4C).


## Stage 3 Batch 4B-1 (warning-fix closure, local verification 2026-12-23)
- HEAD at verification: `035e081` (Batch 4B-1 warning-fix commit pushed on user request). Worktree contained only untracked audit folders.
- Reviewed committed fix (`035e081`): quota SQL date/datetime params bound safely for PG (`Date`/`DateTime(tz)` bindparams) and SQLite (ISO string params + `date()`/`datetime()` comparisons) to remove Python 3.12 sqlite3 adapter deprecation warnings; added `backend/tests/test_ai_quota_warning_regressions.py`.
- Targeted quota regressions: `pytest backend/tests/test_ai_quota_warning_regressions.py backend/tests/test_ai_quota_concurrency.py backend/tests/test_ai_quota_concurrency_pg.py -ra` -> 29 passed, 3 skipped, 0 warnings (3 PG-runtime skips).
- Ruff: PASS.
- Second independent full backend suite: `pytest -ra` -> 444 passed, 5 skipped, 2 warnings, 0 failed (285.90s). Skips: 5 disposable-PG-runtime tests. Warnings: 2 third-party deprecations only (anyio BlockingPortal alias via starlette testclient; FastAPI HTTP_422_UNPROCESSABLE_ENTITY deprecation) - zero quota-related warnings.
- Coverage: `pytest backend/tests/ --cov=backend --cov-report=term-missing --cov-fail-under=60 -q` -> 433 passed, 5 skipped, 2 warnings, 85.96% total (>=60%). (backend/tests scope; full root collection is 449.)
- Unified offline AI evaluation: `python tests/evaluation/run_ai_evaluation.py --run-id batch4b-warning-fix` -> 45 cases, execution 45 PASS / 0 FAIL / 0 BLOCKED / 0 NOT EXECUTED; acceptance 34 VERIFIED / 11 PARTIAL / 0 UNVERIFIED / 0 FAILED; backend 82 passed, frontend 16 passed, issues 0. Evidence: `docs/remediation/evidence/stage-03/unified/batch4b-warning-fix-report.json|.md`.
- Remaining blockers: RB-05 full PG Q01-Q20 + Q20 process-worker + M01-M20 evidence; RB-06..RB-12; Pillow CVE-2026-137940 blocks pip-audit; remote CI/deploy verification; DB-004 prod read-only check.

## Stage 3 Batch 4B-2 (RB-05 PostgreSQL + migration verification, local, 2026-12-23)
- Full PostgreSQL Q01-Q20 matrix: 3 runs x 21 tests PASS (0 failed); Q20 uses 4 independent OS processes with their own engines/connections (distinct PIDs; 5 admitted, 7 rejected at limit 5, provider calls 5).
- M01-M20 migration matrix: 20/20 PASS (SQLite + PostgreSQL; fresh, genuine legacy at 020 with table absent, backfill counts, UTC boundary, constraints/indexes, repeat upgrade, downgrade/re-upgrade, offline DDL, read-only schema check, runtime integration).
- Defect found + fixed (B4B2-D01): PG quota seed could raise pkey UniqueViolation under multi-process concurrency; now `ON CONFLICT DO NOTHING`; Q20 is the regression proof.
- Regression: full backend with PG available 487 passed/0 skipped/2 warnings; coverage 87.38% (prev 85.96%); ruff PASS; unified offline eval batch4b2-run1 + batch4b2-run2 each 45/45 execution PASS, 34 VERIFIED/11 PARTIAL, 0 issues.
- Evidence: `docs/remediation/evidence/stage-03/batch-4b2-results.json`; report `docs/remediation/STAGE_03_BATCH_4B2_REPORT.md`.
- Remaining: RB-06..RB-12, 11 acceptance-partial eval cases, Pillow CVE pip-audit block, remote CI verification, DB-004 prod read-only check.

## Batch 4B-3 (authenticated AI quota integration + SQLite locking + regression, local, 2026-12-23)
- Feature quota matrix (F01-F12 applicable cells): `backend/tests/test_batch4b3_feature_quota.py` 15 tests PASS across mentor chat, interview start/answer, gap analysis, roadmap async job and resume analysis; deterministic fallback paths preserved and recorded as PARTIAL where unlabeled.
- SQLite locking (M3): `backend/tests/test_batch4b3_sqlite_locking.py` 3 tests PASS (bounded lock failure with no provider dispatch, recovery, 20-way concurrent no over-admission x3, rollback).
- Defects fixed: interview start/answer held SQLite write transactions during LLM calls (quota admission silently skipped) -> question/answer committed before the call; mentor quota exhaustion returned misleading 502 -> now direct 429.
- PostgreSQL: Q01-Q20 21 tests PASS (Q20 independent OS processes) and M01-M20 20 tests PASS. Harness A2 made portable via `backend/tests/_pg_runtime.py` (env-driven psql/host/port/user/password; `CAREERPILOT_REQUIRE_PG=1` fails instead of skipping).
- CI: `.github/workflows/ci.yml` split into `backend-tests` (Postgres service) and `backend-audit` (pip-audit); frontend and db-migrations unchanged.
- Dependency recheck: pip-audit still reports Pillow 13.0.0 CVE-2026-137940 with no fix version; PyPI latest is 13.0.0 -> no upgrade possible, no suppression. Owner approval needed when a fixed release exists.
- Full regression: backend with PG 505 passed / 0 skipped / 0 failed / 2 third-party warnings; coverage 87.88% (prev 87.38%); frontend lint/typecheck/136 tests/build PASS; unified eval batch4b3-final-run1 and -run2 each 45/45 execution PASS, 37 VERIFIED / 8 PARTIAL, 0 issues.
- Blocked: browser smoke (no wired browser session), remote CI (not pushed), DB-004 prod check.
- Evidence: `docs/remediation/evidence/stage-03/batch-4b3-results.json`; report `docs/remediation/STAGE_03_BATCH_4B3_REPORT.md`.

## Batch 4B-3 closure (local, 2026-12-23)
- Feature quota integration completed for resume parsing, challenge generation and interview feedback + shared F01 auth invariant (22 feature tests PASS).
- Interview transaction safety: concurrent-answer duplicate order indexes (B4B3-D04) fixed with a session row lock; 6 tx tests PASS. Challenge quota exhaustion now 429 (B4B3-D05).
- Browser verification PARTIAL: authenticated flow + persistence observed; degraded notice not rendered (open finding) and no session resume after reload.
- Regression: 518 backend tests passed with PG (505 baseline), coverage 88.25% (87.88% baseline), frontend 136 tests PASS, unified eval x2 45/45 execution PASS (37 VERIFIED / 8 PARTIAL).
- Still open: F12 notice rendering, service-level challenge retry accounting (4C), RB-06..RB-12, Pillow CVE, remote CI, DB-004.
- Evidence: docs/remediation/evidence/stage-03/batch-4b3-closure-results.json.

## Batch 4B-3 final browser and CI repair (2026-12-23)
- Browser: degraded notice root cause was a stale cached dev bundle (not app logic); verified visible notice in-browser. Session restoration implemented and verified (no duplicate session, no quota use on reload).
- CI: 4/9 failures root-caused and fixed (local .env key assumption in gap/resume/mentor tests); 5 quota failures not reproducible locally and BLOCKED without CI logs. Cross-runtime JWT tests: 7/7 pass locally; CI now installs Node + jose.
- Regression: 518 backend tests with PG, 88.26% coverage, frontend 140 tests + build PASS, unified eval x2 45/45 execution (37 VERIFIED / 8 PARTIAL).
- Evidence: docs/remediation/evidence/stage-03/batch-4b3-repair-results.json.

## Batch 4B-3 SQLite CI reconciliation (2026-12-23)
- Root cause (confirmed mechanism): the SQLite quota fixtures used in-memory SQLite with StaticPool, sharing ONE connection across concurrent sessions; uncommitted writes were visible across sessions and one session's rollback discarded another's. Under CI scheduling this collapsed admission to 1 (expected limit). Production uses independent pooled connections - no production defect.
- Proof: `docs/remediation/evidence/stage-03/batch-4b3-sqlite-staticpool-proof.txt` (before: no isolation; after: file-backed NullPool isolates correctly).
- Fix: `sqlite_env` fixtures now use disposable file-backed SQLite with NullPool and timeout=30 in `test_ai_quota_concurrency.py` and `test_ai_quota_warning_regressions.py`. Assertions, expected counts and request concurrency unchanged.
- Q05/Q07/Q09/Q19/W08: 5 passed in each of 5 repeats. SQLite quota (19) + warning regressions (10) + PostgreSQL matrix (21) + cross-runtime auth (7): 57 passed.
- The four previously repaired CI-only tests: 4 passed under the no-API-key CI simulation.
- Final backend regression: 519 passed, 0 skipped, 0 failed, 2 third-party warnings. Unified eval batch4b3-sqlite-reconcile-run1/-run2: 45/45 execution PASS, 37 VERIFIED / 8 PARTIAL, 124 backend + 16 frontend, 0 issues.
- Evidence: `docs/remediation/evidence/stage-03/batch-4b3-sqlite-ci-reconciliation.json`.


## Stage 3 Batch 4C (usage accounting/idempotency/voice quota, local, 2026-12-23)
- RB-06/RB-07/RB-08/RB-09 implemented: operation/attempt identity, idempotent usage persistence, explicit usage/cost statuses, server-computed voice cost, shared backend/voice daily admission. Migration `022_llm_usage_accounting` additive (fresh SQLite + genuine legacy PostgreSQL + repeat upgrade PASS).
- Defects fixed: no duplicate protection, unknown-as-zero, attempt-inflated quota seeding, unaccounted voice path. Evidence: U01-U20 + V01-V09 + `frontend/lib/llm-quota.test.ts`.
- Policy discrepancy: corrective challenge retry currently consumes 2 admissions (U08); proposed one-admission policy needs owner approval. Q15 is not replay idempotency (A4 reconciled).
- Regression: backend with PG 544 passed/0 skipped/0 failed (3 warnings, none quota-related); coverage 88.70% (prev 88.26%); ruff PASS; frontend lint/typecheck/146 tests/build PASS; unified eval batch4c-final-run1/-run2 45/45 execution PASS, 38 VERIFIED / 7 PARTIAL (E20 VERIFIED), 0 issues.
- Remaining: corrective-retry policy approval, voice cost unknown for unpriced provider models, Pillow CVE audit, DB-004, remote CI verification.
- Evidence: `docs/remediation/evidence/stage-03/batch-4c-results.json`; report `docs/remediation/STAGE_03_BATCH_4C_REPORT.md`; policy `docs/remediation/AI_USAGE_ACCOUNTING_POLICY.md`.

## Batch 4C targeted closure - trust boundary (2026-12-23)
- A7/A8 fixed: operation ids are durable admissions bound to user/purpose/UTC day; recording requires the server-to-server internal secret in addition to the user JWT; caller metadata is validated and cost is server-computed; responses return stored records.
- New `llm_operation_admissions` table (migration 023) and `llm_usage_log.provider`; exact replay idempotent, conflicting replay 409, cross-user/unknown/expired-purpose admissions rejected.
- Fail-closed voice admission: no dispatch on 429, backend error, missing backend URL, malformed admission response or missing auth.
- Regression: backend with PG 552 passed/0 skipped/0 failed (2 third-party warnings); coverage 88.62% (-0.08 explained by new partially exercised branches); ruff PASS; frontend lint/typecheck/147 tests/build PASS; unified eval batch4c-closure-run1/-run2 45/45 execution PASS, 38 VERIFIED / 7 PARTIAL, 0 issues.
- Corrective-retry quota policy unchanged (2 admissions) pending owner approval. Evidence: `docs/remediation/evidence/stage-03/batch-4c-closure-results.json`.

## Attempt-level accounting and recovery (Batch 4C final)
- Every actually dispatched provider attempt is now traceable under one logical operation id with an explicit outcome (`success`, `retryable_failure`, `non_retryable_failure`, `timeout`, `cancelled`, `malformed`). Failed attempts record unknown usage/cost (no fabricated charge); admission rejection and deterministic fallback record nothing.
- One quota admission per `call_llm` invocation is unchanged; the corrective challenge-retry policy stays at two admissions pending owner approval.
- Recovery: the record endpoint keeps `consumed_at` and the usage insert in one transaction, so a persistence failure leaves the admission unconsumed and retryable; `record_usage` re-raises unrelated integrity errors; the voice runtime retries recording once; accounting failures are logged.
- Verified: backend with PG 558 passed/0 skipped/0 failed (2 third-party warnings); coverage 88.76% (prev 88.62%); ruff PASS; frontend lint/typecheck/148 tests/build PASS; unified eval batch4c-attempt-run1/-run2 45/45 execution PASS, 38 VERIFIED / 7 PARTIAL, 0 issues. Migration `024_llm_attempt_outcome` verified fresh/legacy SQLite + genuine legacy PG.
- Evidence: `docs/remediation/evidence/stage-03/batch-4c-attempt-results.json`.
