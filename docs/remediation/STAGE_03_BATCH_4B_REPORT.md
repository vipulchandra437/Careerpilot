# Stage 3 Batch 4B Report — Atomic Daily AI Usage Limits and PostgreSQL Concurrency

## Verdict
Implemented locally (RB-04/RB-05 core). Atomic DB-backed quota reservation added; sqlite concurrency/logic suite passes; real PostgreSQL contention tests pass 3x. No commit/push.

## Existing quota policy (discovered)
- `Orchestrator.call_llm` counted `llm_usage_log` rows for current UTC day in a separate session, then compared to `settings.llm_daily_call_limit` (default 200). Not atomic (check-then-call). Count source was logged usage rows (callers log after response). Internal retries did not create extra log rows.

## Original concurrency defect
- Two+ concurrent requests could both observe count < limit and both proceed to provider call, oversubscribing quota. Reproduced by design (check-then-call) and guarded by new contention tests (Q04/Q05/Q19 show exact admission counts under concurrency).

## Atomic enforcement architecture
- New `llm_daily_usage` counter table (unique user_id+usage_date).
- `_reserve_daily_quota()` in `backend/ai/orchestrator.py`: seeds missing row from existing `llm_usage_log` day count (`INSERT ... ON CONFLICT DO NOTHING` / SQLite `INSERT OR IGNORE`), then atomic conditional increment (`UPDATE ... WHERE request_count < limit RETURNING`). Runs in its own session and commits before provider call. No lock held during provider call.

## Application changes
- `backend/ai/orchestrator.py`: atomic reservation; removed non-atomic count check; bind detection made compatible with fake sessions.
- `backend/models/llm_usage.py`: added `LLMDailyUsage`.
- `backend/models/__init__.py`: export `LLMDailyUsage`.
- `alembic/versions/021_llm_daily_usage_quota.py`: additive migration + seed from llm_usage_log.
- `scripts/verify_db_schema.py`: includes llm_daily_usage table/columns/indexes.
- `backend/tests/test_audit_fixes.py`: fake session updated to new reservation contract (same assertions: 429 before OpenAI call).

## Migration/data preservation
- 021 creates `llm_daily_usage` if missing and seeds from existing `llm_usage_log` grouped by user/day (UTC). Existing llm_usage_log rows preserved. Offline-DDL safe.

## Reservation lifecycle
- Reserve before provider call (committed). Success/failure/timeout/cancellation after admission: slot remains consumed (conservative; no oversubscription). Internal retries do not reserve extra slots.

## Tests (local)
- SQLite: `backend/tests/test_ai_quota_concurrency.py` Q01-Q19 PASS.
- Real Postgres (disposable local runtime, started/stopped): `backend/tests/test_ai_quota_concurrency_pg.py` Q04/Q05/Q19 PASS, run 3 independent times (3 passed each run).
- Startup PG negative tests executed while PG running: 4 passed.
- Existing audit/migration regressions fixed.

## Remaining limitations
- Q20 true separate-process worker proof not implemented as a dedicated test (PG concurrency proven via independent sessions/transactions; equivalent process proof still needed for strongest claim).
- Full Q01-Q20 matrix executed on SQLite; only Q04/Q05/Q19 executed on real Postgres.
- Migration fresh/existing PG upgrade not fully scripted in this batch beyond existing migration/startup tests.
- Frontend voice accounting remains Batch 4C.
- Reservation is conservative (no refund on unknown provider consumption).
