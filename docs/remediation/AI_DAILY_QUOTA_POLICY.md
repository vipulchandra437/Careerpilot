# AI Daily Quota Policy (Batch 4B)

## Policy (actual, preserved)
- Scope: backend LLM calls through `backend/ai/orchestrator.py` (`call_llm`).
- Limit: `settings.llm_daily_call_limit` (default 200) per user per UTC day.
- Unit: one logical backend AI request admission (one `call_llm` invocation). Internal provider retries do not reserve extra slots.
- Window: UTC calendar day (`[00:00:00, next day 00:00:00)` UTC).
- Enforcement point: before provider call. Reservation is committed before external provider wait.

## Atomic enforcement
- Table: `llm_daily_usage` (user_id, usage_date, request_count, updated_at), unique (user_id, usage_date).
- Admission: in a dedicated DB session/transaction: seed counter row from `llm_usage_log` when absent (preserves pre-migration/current-day usage), then atomic conditional increment (`UPDATE ... WHERE request_count < limit RETURNING request_count` / SQLite equivalent). Commit before provider call.
- Reject: if no row returned, raise HTTP 429 "Daily LLM limit reached. Please try again tomorrow." No provider call.

## Lifecycle
- Admitted before provider call: slot consumed (conservative). Provider timeout/failure/cancellation after admission does not refund (unknown provider-side consumption) to avoid oversubscription.
- Success: slot already consumed; caller logs `LLMUsageLog` as before.
- Retries: only inside `call_llm`; no extra reservation.
- Missing DB session/bind: defaults to sqlite dialect detection; real missing DB will fail loudly (no silent bypass).

## Migration
- Alembic `021_llm_daily_usage_quota` (additive). Seeds `llm_daily_usage` from existing `llm_usage_log` counts per user/day.

## Corrective challenge retry (Batch 4C note)
- Current behavior: challenge generation can invoke `call_llm` twice for one user action (one primary + one corrective retry), consuming two admissions. Recorded by test U08.
- Proposed policy (NOT applied, needs owner approval): one admission per logical challenge-generation action.
