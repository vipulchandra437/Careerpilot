# Stage 3 Batch 4B-2 Report — RB-05 PostgreSQL concurrency + migration verification

- Date: 2026-12-23
- Project: CareerPilot (`D:\major project`, `vipulchandra437/Careerpilot`, `main`)
- HEAD at start: `2c3d4ed` (Batch 4B-1 closure evidence on top of `035e081`)
- Scope: Batch 4B-2 only. Batch 4B-3/Batch 4C not started.
- Environment: disposable local PostgreSQL 16.8 runtime, bound to `127.0.0.1` only; isolated per-test databases; synthetic users; mocked AI provider; no production access; no paid AI calls.

## Summary

| Item | Result |
|---|---|
| PostgreSQL Q01-Q20 matrix | PASS, 3 runs (21 tests each, 0 failed) |
| Q20 independent OS processes | PASS (4 processes, distinct PIDs, own engines/connections) |
| M01-M20 migration matrix | PASS (20/20) |
| Quota over-admission | none observed |
| Migration data loss | none observed |
| New quota-related warnings | 0 (only 2 pre-existing third-party deprecations) |
| Full backend suite with PostgreSQL available | 487 passed, 0 skipped, 2 warnings |
| Coverage | 87.38% (baseline 85.96%, +1.42) |
| Ruff | PASS |
| Unified offline AI evaluation (2 runs) | 45/45 execution PASS each; 34 VERIFIED / 11 PARTIAL |

## Defect found and fixed (B4B2-D01)

- **Symptom:** Q20 failed with `asyncpg.exceptions.UniqueViolationError` on `llm_daily_usage_pkey` ("Key (id) already exists") when several OS processes reserved quota at the same time.
- **Root cause:** the PostgreSQL seed used `INSERT ... ON CONFLICT (user_id, usage_date) DO NOTHING` with a deterministic row id. When another transaction had committed the same row, the conflict was on the primary key (a non-arbiter index), which `ON CONFLICT` did not cover, so PostgreSQL raised instead of ignoring it.
- **Fix:** `ON CONFLICT DO NOTHING` for the PostgreSQL seed (same intent: insert the day's row only if absent; covers any unique conflict).
- **Regression proof:** `backend/tests/test_ai_quota_concurrency_pg.py::test_PG_Q20_independent_os_process_workers` failed before the fix and passes after it (3 runs).

## Q01-Q20 PostgreSQL (full matrix)

The authoritative scenario bodies from `backend/tests/test_ai_quota_concurrency.py` are reused on real PostgreSQL via a fixture override, so the same assertions run on both engines. Q20 adds genuinely independent OS processes.

| Case | Scenario | Result |
|---|---|---|
| Q01 | New student below limit | PASS |
| Q02 | Exactly at daily limit | PASS |
| Q03 | Already above limit | PASS |
| Q04 | 1 remaining slot, 10 concurrent | PASS (exactly 1 admitted) |
| Q05 | 5 remaining slots, 20 concurrent | PASS (exactly 5 admitted) |
| Q06 | Zero remaining slots, concurrent | PASS |
| Q07 | Two independent students | PASS |
| Q08 | Multiple features share quota | PASS |
| Q09 | Concurrent requests, no counter row | PASS |
| Q10 | UTC midnight reset | PASS |
| Q11 | Provider failure after admission | PASS (no refund) |
| Q12 | Provider timeout after admission | PASS |
| Q13 | Cancellation after admission | PASS |
| Q14 | Internal retries consume one slot | PASS |
| Q15 | Single admission per call | PASS |
| Q16 | Caller rollback does not oversubscribe | PASS |
| Q17 | Pre-existing usage preserved | PASS |
| Q18 | Restart persistence | PASS |
| Q19 | 50 concurrent | PASS (exactly 5 admitted) |
| Q20 | Independent OS process workers | PASS |

Run results (full PG file, repeated for concurrency stability):
- Run 1: 21 passed in 112.77s (exit 0)
- Run 2: 21 passed in 117.21s (exit 0)
- Run 3: 21 passed in 118.05s (exit 0)

(The file collects 21 tests because it keeps both the original PG Q04 body and the reused Q04 body under different names.)

## Q20 independent worker evidence

- 4 separate OS processes (distinct PIDs), each with its own SQLAlchemy engine and database connections.
- 3 `call_llm` attempts per worker, shared start barrier, daily limit 5.
- Total admitted: 5; rejected with 429: 7; provider calls: 5; final `llm_daily_usage.request_count`: 5.
- Repeated 3 times: PASS each time.
- Implemented with `backend/tests/_quota_pg_worker.py`.

## M01-M20 migration matrix

Case IDs were defined by this batch (no earlier M-matrix existed). Implemented in `backend/tests/test_batch4b2_migration_matrix.py`.

| Case | Verification | Result |
|---|---|---|
| M01 | Fresh SQLite upgrade reaches head with `llm_daily_usage` | PASS |
| M02 | Fresh SQLite quota PK/unique/indexes | PASS |
| M03 | Fresh SQLite repeat upgrade no-op | PASS |
| M04 | Legacy SQLite at 020: quota table genuinely absent | PASS |
| M05 | Legacy SQLite 020->021 backfills UTC days, keeps log rows | PASS |
| M06 | Legacy SQLite repeat upgrade no duplicates | PASS |
| M07 | Fresh PostgreSQL upgrade reaches head | PASS |
| M08 | Fresh PostgreSQL quota PK/unique/indexes | PASS |
| M09 | Fresh PostgreSQL repeat upgrade no-op | PASS |
| M10 | Legacy PostgreSQL at 020: quota table genuinely absent | PASS |
| M11 | Legacy PostgreSQL 020->021 creates table at head | PASS |
| M12 | Legacy PostgreSQL backfill counts match `llm_usage_log` | PASS |
| M13 | Legacy PostgreSQL UTC day boundary grouping | PASS |
| M14 | Legacy PostgreSQL existing user/profile/usage rows intact | PASS |
| M15 | Legacy PostgreSQL repeat upgrade no duplicates | PASS |
| M16 | PostgreSQL downgrade 021->020 drops table; re-upgrade restores backfill | PASS |
| M17 | PostgreSQL unique (user_id, usage_date) rejects duplicates | PASS |
| M18 | Offline PostgreSQL DDL includes quota table/indexes | PASS |
| M19 | Read-only schema verification accepts migrated PostgreSQL at head | PASS |
| M20 | Runtime reservation consumes migrated backfill then rejects at limit | PASS |

Total: 20 passed in 247.81s.

Legacy authenticity note: `001_initial` builds from current metadata, so a genuine pre-021 fixture is made by upgrading to `020_profile_data_column` and dropping `llm_daily_usage`. Each legacy test asserts the table is absent before the 021 upgrade.

## Regression verification

- `pytest -ra` with PostgreSQL available: **487 passed, 0 skipped, 2 warnings** in 376.76s. The 5 previously skipped PG tests ran and passed.
- Warnings (unchanged, third-party only): starlette/anyio `BlockingPortal` alias deprecation; FastAPI `HTTP_422_UNPROCESSABLE_ENTITY` deprecation. Zero quota-related warnings.
- Coverage: **87.38%** (`pytest backend/tests/ --cov=backend --cov-report=term-missing --cov-fail-under=60 -q` -> 476 passed), up from 85.96%.
- Ruff: PASS.
- Unified offline AI evaluation:
  - `batch4b2-run1`: 45 cases, execution 45 PASS / 0 FAIL / 0 BLOCKED / 0 NOT EXECUTED; acceptance 34 VERIFIED / 11 PARTIAL / 0 UNVERIFIED / 0 FAILED; backend 82 passed, frontend 16 passed, 0 issues.
  - `batch4b2-run2`: identical results.

## Files changed

- `backend/ai/orchestrator.py` (PG seed `ON CONFLICT DO NOTHING`)
- `backend/tests/test_ai_quota_concurrency.py` (typed Date bind in `_count_quota`)
- `backend/tests/test_ai_quota_concurrency_pg.py` (typed Date bind; Q01-Q19 reuse on PG; Q20)
- `backend/tests/_quota_pg_worker.py` (new, Q20 subprocess worker)
- `backend/tests/test_batch4b2_migration_matrix.py` (new, M01-M20)
- `docs/remediation/evidence/stage-03/batch-4b2-results.json` (new evidence)
- `docs/remediation/evidence/stage-03/unified/batch4b2-run1*`, `batch4b2-run2*` (eval evidence)
- `docs/remediation/CURRENT_PROGRESS.md`, `docs/remediation/AI_RELIABILITY_BACKLOG.md`, this report

## Remaining blockers

- RB-06..RB-12 (usage persistence/idempotency, unknown cost, voice accounting, source labeling, voice browser E2E).
- 11 evaluation cases remain acceptance-PARTIAL (execution passes).
- Pillow CVE-2026-137940 blocks pip-audit closure.
- Remote CI/deploy not verified for latest commits.
- DB-004 production read-only verification not possible without authorized access.

## Verdict

**PASS** for Batch 4B-2 scope (RB-05 PostgreSQL concurrency + M01-M20 migration verification).

## Readiness for Batch 4B-3

Ready to proceed to Batch 4B-3 (daily quota policies, authenticated feature integration, SQLite locking behavior, full regression), pending owner go-ahead. Batch 4B-3/4C were not started.
