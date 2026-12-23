# AI Usage Accounting Policy (Batch 4C)

## Five distinct concepts (never conflate)

| # | Concept | Where it is recorded |
|---|---|---|
| 1 | **Logical quota admission** | `llm_daily_usage.request_count` (one per `call_llm` invocation, atomic before dispatch) |
| 2 | **Provider dispatch attempt** | `llm_usage_log.attempt_index` (1-based; internal retries do not reserve extra quota) |
| 3 | **Provider usage / estimated charge** | `llm_usage_log.tokens_in/out`, `cost_usd`, `usage_status`, `cost_status` |
| 4 | **Replayed / duplicate operation** | `operation_id` + `attempt_index` unique key (`uq_llm_usage_operation_attempt`) |
| 5 | **Deterministic fallback** | No provider call; a fallback question/report may still be produced, and no usage row is created for it |

## Preserved guarantees
- Default 200 admissions per user per UTC day (`llm_daily_call_limit`).
- Atomic reservation before provider dispatch; no dispatch after a quota rejection.
- No extra quota slot for internal provider retries (one `call_llm` = one slot).
- No refund for failed or cancelled admitted requests (conservative, documented).
- Independent user isolation (counter keyed by user + UTC date).

## Accounting statuses
- `usage_status`: `known` (provider returned usage metadata) or `unknown` (missing metadata; zero tokens are NOT claimed as real).
- `cost_status`: `estimated` (documented pricing), `unknown` (no documented price for the model, or usage unknown), `zero_known` (provider usage known to be zero).
- Legacy rows keep NULL statuses. They are **ambiguous**, not zero: aggregates exclude them and count them separately (`legacy_calls`).

## Operation identity
- `call_llm` mints one `operation_id` per logical invocation and returns it with the successful attempt index.
- Callers persist through `backend/services/usage.record_usage`, which is idempotent per `(operation_id, attempt_index)` and enforces user ownership.
- Distinct intentional requests get distinct operation ids.
- Cross-runtime voice turns get an operation id from `POST /api/ai/quota/admit`; usage is recorded through `POST /api/ai/usage/record` with backend-computed cost.

## Quota seeding
When the day's counter row is absent, it is seeded from `llm_usage_log` counting **distinct logical operations** (`COUNT(DISTINCT COALESCE(operation_id, 'legacy:' || id))`). Attempt-level rows for one operation count once; historical rows without an operation id count individually.

## Corrective challenge retry (policy discrepancy - owner decision required)
Challenge generation may invoke `call_llm` twice for one user action (one primary + one corrective retry). Under the current policy this consumes **two admissions**. This is recorded behavior, not changed here. Proposed policy (needs owner approval): treat the corrective retry as one logical operation with one admission by passing an admission token across both attempts. Until approved, tests assert the current two-admission behavior (U08).

## Known limits
- Failed/cancelled voice attempts leave an admission without a usage row (conservative, same as backend).
- Provider-billed cost reconciliation is not implemented; cost is estimated from the documented pricing table.
- Voice provider models (Groq/Gemini/OpenRouter free) may not be in the pricing table, so their cost status is `unknown`.

## Trust boundary (Batch 4C targeted closure, A7/A8)
- `POST /api/ai/quota/admit` returns the id of a durable `llm_operation_admissions` row (user, purpose=voice_interview, UTC day), not a random id.
- `POST /api/ai/usage/record` requires BOTH the user JWT and the server-to-server `X-Internal-Auth` secret (`INTERNAL_API_SECRET`; never exposed to the browser), accepts only an existing admission owned by that user for the current UTC day, and finalizes it once (`consumed_at`).
- Replay contract: exact replay returns the stored record; conflicting replay returns 409; concurrent duplicates finalize once. Responses return stored values; cost is computed server-side.
