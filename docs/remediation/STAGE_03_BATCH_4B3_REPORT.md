# Stage 3 Batch 4B-3 Report — Authenticated AI Quota Integration and Reliability

- Date: 2026-12-23
- Project: CareerPilot (`D:\major project`, `vipulchandra437/Careerpilot`, `main`)
- HEAD at start: `254cadf` (Batch 4B-2 pushed)
- Scope: Batch 4B-3 only. Batch 4C not started.
- Environment: Windows/PowerShell, project venv, disposable PostgreSQL 16.8 on `127.0.0.1` only, mocked AI provider, no production access, no paid AI calls, no secrets printed.

## Audit sources accessible

The ChatGPT Library documents (`CareerPilot_Audit.md`, `CareerPilot_Roadmap.md`, `CareerPilot_Phase_Tracker.md`) are **not accessible in OpenCode**. This report uses the repository audit and remediation documents plus the audit findings embedded in the Batch 4B-3 prompt (A1, A2, A4, A5).

## Summary

| Item | Result |
|---|---|
| Quota policy checks | PASS except two documented PARTIALs (uniform 429 messaging, AI-skip labels) |
| Authenticated feature matrix | 6 features exercised at HTTP level; 15 tests PASS |
| SQLite locking | PASS (3 tests; contention repeated 3x) |
| PostgreSQL Q01-Q20 | PASS (21 tests, 46.89s) |
| Q20 independent OS processes | PASS (4 processes, distinct PIDs) |
| M01-M20 migration matrix | PASS (20 tests, 104.50s) |
| Defects found and fixed | 3 (B4B3-D01, D02, D03) |
| Full backend suite with PG | 505 passed, 0 skipped, 0 failed, 2 warnings |
| Coverage | 87.88% (Batch 4B-2: 87.38%) |
| Frontend | lint PASS, typecheck PASS, 136 tests PASS, build PASS |
| Unified offline AI evaluation | 45/45 execution PASS twice; 37 VERIFIED / 8 PARTIAL |
| Browser smoke | BLOCKED (no wired browser session) |
| Remote CI | NOT VERIFIED (not pushed/triggered) |

## Quota policy verification

Policy (`docs/remediation/AI_DAILY_QUOTA_POLICY.md`) vs implementation:

| Check | Result | Evidence |
|---|---|---|
| Daily limit default 200 | PASS | `backend/config.py llm_daily_call_limit=200` |
| Per-user isolation | PASS | Q07; F09 mentor |
| UTC calendar-day reset | PASS | Q10; M13 |
| Atomic reservation before provider dispatch | PASS | Q04/Q05/Q19/Q20; F02 features |
| One admission per logical invocation | PASS | Q14/Q15 |
| Internal retries do not reserve extra slots | PASS | Q14 |
| Failed/cancelled admitted calls keep the reservation | PASS | Q11/Q12/Q13 (conservative policy) |
| Exhausted quota prevents provider dispatch | PASS | Q02/Q03/Q06; every F04 case had provider calls = 0 |
| Unauthenticated requests consume no quota | PASS | F01 mentor (auth dependency runs before service) |
| Direct HTTP 429 | PARTIAL | Mentor returns 429 after this batch; opening-question/gap/roadmap/resume use deterministic fallbacks (200) |
| Retry-After behavior | PASS | Batch 4A tests (valid honored, malformed bounded, excessive declined) |
| Accurate error/fallback messages | PARTIAL | Mentor fixed; fallback paths have no "AI unavailable" label |

## Feature integration matrix (F01-F12)

Call sites enumerated: interviews (opening, follow-up, feedback), resume analysis, roadmap, gap engine, resume parsing, coding challenge generation, mentor chat, plus the frontend voice LLM chain (outside the backend quota; RB-08/RB-12, Batch 4C/5).

F03/F05/F07/F08/F10 are proven once at the orchestrator level by Q01-Q20 instead of being duplicated per feature. F12 (frontend presentation) was not exercised in a browser.

| Feature | F01 | F02 | F04 | F06 | F09 | F11 | Status |
|---|---|---|---|---|---|---|---|
| Mentor chat | PASS | PASS | PASS (429 after fix) | Q-level | PASS | PASS (message saved) | PARTIAL (F12 not driven) |
| Interview start | auth dep | PASS | PARTIAL (fallback question, 200, unlabeled) | Q-level | Q07 | Q11 | PARTIAL |
| Interview answer | auth dep | PASS | PASS (degraded=true, answer saved) | PASS (answer saved) | Q07 | PASS | PARTIAL (F12) |
| Gap analysis | auth dep | PASS | PARTIAL (deterministic report, 200, unlabeled) | Q-level | Q07 | Q11 | PARTIAL |
| Roadmap (async job) | auth dep | PASS (final state ready) | PASS (final state failed with 429 text) | Q-level | Q07 | intent | PARTIAL (F12) |
| Resume analysis | auth dep | PASS | PARTIAL (fallback analysis, 200, unlabeled) | Q-level | Q07 | Q11 | PARTIAL |
| Resume parsing | NOT EXERCISED this batch (guarded; regex fallback) | | | | | | PARTIAL |
| Coding challenge generation | NOT EXERCISED this batch (guarded; bank fallback) | | | | | | PARTIAL |
| Interview feedback | NOT EXERCISED this batch (deterministic fallback exists) | | | | | | PARTIAL |
| Voice interview | NOT_APPLICABLE to backend quota (frontend chain) | | | | | | Batch 4C/5 |

Test file: `backend/tests/test_batch4b3_feature_quota.py` (15 tests).

## SQLite locking and concurrency (M3)

`backend/tests/test_batch4b3_sqlite_locking.py` on disposable file-backed SQLite:

| Case | Result |
|---|---|
| L01 write-lock contention: bounded failure (<10s with timeout=1), no provider call, no quota increment; recovery after release | PASS, repeated 3x |
| L02 20 concurrent reservations, limit 5 -> exactly 5 admitted, 15 rejected, 0 other errors | PASS, repeated 3x |
| L03 caller rollback after committed reservation does not leak/duplicate | PASS |

## Defects found and fixed (M7)

| ID | Defect | Root cause | Fix | Regression |
|---|---|---|---|---|
| B4B3-D01 | Interview start silently skipped the AI call on SQLite (quota reservation hit "database is locked") | Session row flushed before the opening-question LLM call, holding the SQLite write lock | Generate the question before writing the session row | `test_F02_interview_start_consumes_one_slot` |
| B4B3-D02 | Interview answer follow-up skipped quota admission on SQLite (answer still saved) | Student turn flushed but not committed before the LLM call | Commit the answer before the LLM call | `test_F02_interview_answer_consumes_one_slot` |
| B4B3-D03 | Mentor quota exhaustion reported as 502 "Mentor is busy" | Quota `HTTPException(429)` swallowed by the generic handler | Re-raise `HTTPException` before the generic mapping | `test_F04_F11_mentor_quota_exhausted_preserves_user_message` |

The PostgreSQL primary-key race (B4B2-D01) fixed in Batch 4B-2 is re-proven by Q20.

## PostgreSQL and migration regression (M4)

- `test_ai_quota_concurrency_pg.py`: **21 passed** (Q01-Q20; Q20 uses 4 independent OS processes).
- `test_batch4b2_migration_matrix.py`: **20 passed** (M01-M20; fresh/legacy, absence-before-upgrade, backfill, UTC boundaries, constraints/indexes, repeat upgrade, downgrade/re-upgrade, offline DDL, read-only schema check, runtime integration).
- A2 portability fixed: shared `backend/tests/_pg_runtime.py` supports `CAREERPILOT_PSQL`, `CAREERPILOT_PG_HOST/PORT/USER/PASSWORD`, falls back to `psql` on PATH, keeps the Windows temp-runtime defaults, and `CAREERPILOT_REQUIRE_PG=1` fails instead of skipping. Updated in the quota, migration and startup-lifespan harnesses.

## CI and dependency audit (M5)

- `.github/workflows/ci.yml` now splits:
  - `backend-tests`: Postgres 16 service, `CAREERPILOT_REQUIRE_PG=1`, full pytest + coverage (required PG cases cannot silently skip).
  - `backend-audit`: `pip-audit` as its own job, so a dependency failure does not hide test evidence. Both remain mandatory for release.
- Fresh `pip-audit`: **1 vulnerability — pillow 13.0.0, CVE-2026-137940, no fix version listed**. PyPI's latest Pillow is also 13.0.0, so no upgrade is possible today.
- Proposed fix (needs owner approval): upgrade Pillow to the first release that fixes the advisory once published (transitive via reportlab). No suppression or ignore was added.
- Remote run 51266070587 was not independently inspected (no remote log access); the local recheck is consistent with an audit-job failure on the unfixed advisory.

## Partial evaluation reconciliation (M6)

| Case | Before | After | Reason |
|---|---|---|---|
| E17 | PARTIAL | PARTIAL | Timeout/retry/deadline/cancellation/SDK-retry assertions now exist; live provider timeout not exercised offline |
| E18 | PARTIAL | PARTIAL | Retry-After/classification proven; quota messaging not uniform; no live 429 |
| E19 | PARTIAL | VERIFIED | Check-then-call race fixed; Q01-Q19 mapped as evidence |
| R24 | PARTIAL | VERIFIED | Feature-level mentor persistence on quota exhaustion mapped |
| R25 | PARTIAL | VERIFIED | Feature-level interview answer persistence on provider failure mapped |

Carried forward: E20 → 4C, E14 → 4D, E15/E16 → 5, E01/E03 → 6.
A4: Q15 covers one invocation only — true replay idempotency is **not** claimed and goes to Batch 4C.
A5: unknown cost/missing usage can appear as zero — carried to Batch 4C.

## Full regression (M8)

| Check | Result |
|---|---|
| Backend `pytest -ra` with PG | **505 passed, 0 skipped, 0 failed, 2 warnings** (313.55s) |
| Backend coverage | **87.88%** (494 passed) vs 87.38% in 4B-2 |
| Ruff `backend/` | PASS |
| Frontend lint / typecheck | PASS / PASS |
| Frontend tests | 136 passed (13 files) |
| Frontend build | PASS |
| Browser smoke | BLOCKED (no wired browser session; wiring needs file changes and consent) |
| Unified eval `batch4b3-final-run1` | 45/45 execution PASS; 37 VERIFIED / 8 PARTIAL; 116 backend + 16 frontend; 0 issues |
| Unified eval `batch4b3-final-run2` | 45/45 execution PASS; 37 VERIFIED / 8 PARTIAL; 116 backend + 16 frontend; 0 issues |

Warnings are the same two third-party deprecations (starlette/anyio `BlockingPortal`; FastAPI `HTTP_422_UNPROCESSABLE_ENTITY`). Zero quota-related warnings. No skips with PostgreSQL available.

Pre-existing lint debt noted: `tests/evaluation/test_run_ai_evaluation.py` fails ruff when explicitly included, but it is outside the project's standard `ruff check backend/` scope and was not modified.

## Files changed

- `backend/services/interviews.py` (B4B3-D01/D02)
- `backend/api/mentor.py` (B4B3-D03)
- `backend/tests/_pg_runtime.py` (new, portable runtime)
- `backend/tests/test_ai_quota_concurrency_pg.py`, `backend/tests/test_batch4b2_migration_matrix.py`, `backend/tests/test_startup_lifespan_integration.py` (portable harness)
- `backend/tests/test_batch4b3_feature_quota.py` (new)
- `backend/tests/test_batch4b3_sqlite_locking.py` (new)
- `tests/evaluation/run_ai_evaluation.py`, `tests/evaluation/ai_evaluation_registry.py` registry JSON (M6 mapping)
- `.github/workflows/ci.yml` (split jobs, PG service)
- `docs/remediation/evidence/stage-03/batch-4b3-results.json`
- `docs/remediation/evidence/stage-03/unified/batch4b3-final-run1*`, `batch4b3-final-run2*`
- `docs/remediation/CURRENT_PROGRESS.md`, `docs/remediation/AI_RELIABILITY_BACKLOG.md`, `docs/remediation/REMEDIATION_TRACKER.md`, this report

## Remaining blockers

- RB-06..RB-12 (usage persistence/idempotency, unknown cost, voice accounting, feedback labeling, voice browser E2E).
- 8 eval cases remain acceptance-PARTIAL.
- Pillow CVE-2026-137940 blocks pip-audit closure.
- Remote CI/deploy not verified.
- DB-004 production read-only check blocked.
- Browser smoke blocked.

## Verdict

**PASS** for the local Batch 4B-3 scope. CI acceptance is **not established** (nothing pushed/triggered). A local PASS does not establish production readiness.

## Readiness for Batch 4C

Ready to start Batch 4C on owner go-ahead. Batch 4C was not started.

## Changes needed in the external audit / roadmap / phase tracker files

- `CareerPilot_Audit.md`: A1 (Pillow advisory) remains open with no upstream fix; A2 (Windows-only PG harness) is resolved by the portable `_pg_runtime.py`; A4 (Q15 not replay idempotency) and A5 (unknown cost as zero) are confirmed and carried to Batch 4C.
- `CareerPilot_Roadmap.md`: mark Batch 4B-2 and 4B-3 complete locally, Batch 4B overall complete locally, and 4C as next (usage/cost/idempotency/voice accounting).
- `CareerPilot_Phase_Tracker.md`: Stage 3 is not complete yet; remaining items are RB-06..RB-12, 8 partial eval cases, dependency audit, remote CI and prod DB verification.

## Batch 4B-3 closure (2026-12-23)

- Feature integration completed for resume parsing, challenge generation and interview feedback, plus a shared F01 auth invariant across 6 AI endpoints: `backend/tests/test_batch4b3_feature_quota.py` now has 22 tests, all PASS.
- Interview transaction safety: `backend/tests/test_batch4b3_interview_tx.py` (6 tests) PASS. Confirmed defect B4B3-D04 (concurrent answers produced duplicate order indexes) fixed with a session row/write lock; duplicate identical answers are recorded as non-idempotent (A4 -> Batch 4C).
- Challenge quota exhaustion now returns a direct 429 (B4B3-D05) instead of a misleading 502.
- Authenticated browser verification (local disposable stack, browser MCP): signup, interview start, answer send, transcript persistence observed. PARTIAL: the amber degraded notice did not render even though the API returned `degraded=true` + message (root cause not established), and the interview is not resumable after reload.
- E17/E18 retained PARTIAL with narrowed, accurate limitations; E19/R24/R25 remain VERIFIED; future assignments (E20/4C, E14/4D, E15-E16/5, E01/E03/6) preserved.
- Regression: backend with PG 518 passed / 0 skipped / 0 failed / 2 third-party warnings; coverage 88.25% (prev 87.88%); frontend lint/typecheck/136 tests PASS (build unchanged); unified eval batch4b3-closure-run1 and -run2 each 45/45 execution PASS, 37 VERIFIED / 8 PARTIAL, 0 issues.
- Evidence: `docs/remediation/evidence/stage-03/batch-4b3-closure-results.json`.

## Batch 4B-3 final browser and CI repair (2026-12-23)

- Browser root cause: the amber degraded notice was missing because the browser ran a stale cached frontend module; after a cache-bypassing reload the notice renders when quota is exhausted (verified in an authenticated browser session). Extracted `degradedNotice` helper + 4 Vitest tests; opening-question fallback is now labeled by the backend (`degraded` + message) and shown by the UI.
- Session restoration: the mock-interview page now resumes the newest in-progress session on mount (read-only). Browser reload restored the saved question, answer and follow-up in order; session count, turn count and quota counter were unchanged (no duplicate session, no quota use).
- CI failures: 4 of 9 reproduced and fixed (gap_engine, 2x resume_ai, student_journey mentor) - tests assumed a local .env API key; fixed by patching the key in tests plus an accurate "message was saved" mentor message. The 5 quota failures (Q05/Q07/Q09/Q19/W08) did not reproduce in 5 local repeats (SQLite or PostgreSQL); GitHub requires sign-in for logs, so their exact cause is BLOCKED and no speculative change was made.
- Cross-runtime auth: all 7 tests pass locally (5 jose cases were the CI skips); CI backend job now installs Node 20 + jose so they cannot silently skip.
- Regression: backend with PG 518 passed (baseline 518); coverage 88.26% (88.25%); ruff PASS; frontend lint/typecheck PASS, 140 tests PASS, build PASS; unified eval batch4b3-repair-run1/-run2 each 45/45 execution PASS, 37 VERIFIED / 8 PARTIAL.
- Evidence: `docs/remediation/evidence/stage-03/batch-4b3-repair-results.json`.
