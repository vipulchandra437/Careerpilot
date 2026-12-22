# AI Failure Handling (Stage 3)

## Error classes (current practical)
- Provider/config/auth/quota: missing key, 401/403, 402/credits/quota.
- Transient: timeout/network/5xx/provider outage.
- Invalid output: malformed/empty JSON/invalid schema.
- Limit: per-user daily LLM limit (HTTP 429 from orchestrator).
- Unexpected app defect: do not mask; let surface/log.

## Policy
- **Interview start/follow-up:** preserve answer/session; use deterministic fallback question; no 502 for normal provider failure.
- **Interview feedback:** deterministic fallback (no 500 on LLM failure).
- **Resume parsing:** deterministic parser fallback.
- **Gap:** deterministic matching is source of truth; LLM optional.
- **Roadmap:** mark failed status/error; frontend shows retry; do not present failed empty roadmap as zero-gap success.
- **Mentor:** currently returns error; needs future degraded UX.

## Retries/timeouts
- Existing orchestrator call is single request via OpenAI client (`asyncio.to_thread`); no app-level retry loop added.
- Daily limit checked before call.
- Future work: explicit timeout classification and bounded retries for transient errors only.

## Usage accounting
- LLMUsageLog written on successful LLM responses by feature services.
- Deterministic fallbacks do not call orchestrator and do not log LLM usage.
- Missing-key deterministic paths skip call.

## Frontend states
- Interview answer: continue with fallback question; response includes `degraded` and message.
- Roadmap: failed status shows error + regenerate.

## Batch 3D Voice Runtime Note
- Voice turn route now treats empty/whitespace LLM question text as provider failure and falls back to deterministic question bank with degraded metadata (fix in `frontend/app/api/interview/turn/route.ts`).
- Finish route already falls back to rule-based report on LLM/parse failure; Batch 3D verified persistence + degraded messaging via real route execution.

## Batch 3E Reliability Note
- Backend orchestrator: no app-level retry/backoff; provider errors propagate to callers (callers apply fallbacks). Daily limit raises 429 before provider call.
- Frontend llm.ts: 12s timeout per provider request; sequential provider fallback on non-ok/empty/exception; throws when all fail. No usage accounting.
- Gaps: non-atomic daily-limit check, no Retry-After handling, frontend voice usage untracked.

## Batch 4A Addendum
- Backend orchestrator now owns bounded retry policy (max attempts default 2), explicit SDK timeout (`connect/request`) and total monotonic budget.
- SDK `max_retries=0` prevents hidden retry multiplication (R20 real-SDK transport evidence).
- Error classification: retry transient timeout/connection/429/500/502/503/504; no retry for 400/401/403/402/cancel/unknown 4xx.
- Retry-After: seconds or HTTP-date accepted; missing/invalid/negative/>300s ignored; delay > remaining budget => no retry.
- Frontend voice LLM: 30s total chain budget, 12s/provider cap within remaining budget, bounded Retry-After wait on 429 then next provider; caller abort propagates.
- Remaining: atomic daily limit, usage persistence/voice accounting, source labeling, real-provider outage proof.
