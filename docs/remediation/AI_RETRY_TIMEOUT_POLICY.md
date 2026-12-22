# AI Retry/Timeout Policy (Batch 4A)

## Scope
- Backend: `backend/ai/orchestrator.py` (OpenRouter via OpenAI SDK)
- Frontend voice: `frontend/lib/llm.ts` (Groq/Gemini/OpenRouter direct fetch)

## Backend (owner: Orchestrator)
- SDK timeout configured: connect=`llm_connect_timeout_s` (default 5s), request=`llm_request_timeout_s` (default 20s), passed to `openai.OpenAI(timeout=...)` and per-request `timeout=min(request_timeout, remaining_budget)`.
- Total operation budget: `llm_total_budget_s` (default 35s, monotonic deadline). No retry when remaining budget is exhausted.
- SDK retries: `max_retries=0` (app owns retries). Real-SDK transport test proves no hidden multiplication.
- Max attempts: `llm_max_provider_attempts` default 2 (total attempts including first).
- Retryable: timeout/connection, HTTP 429, HTTP 500/502/503/504.
- Not retried: 400/invalid request, 401/403 auth, 402 insufficient credits/quota, unknown 4xx, cancellation.
- Retry-After: seconds or HTTP-date parsed. Valid delays are respected exactly (never shortened). Invalid/missing/negative-unparseable => bounded exponential backoff (0.5s exponential, cap 4s + <=0.25s jitter, total delay cap 10s). Past HTTP-date => treated as 0 (already elapsed). Valid delay exceeding `llm_retry_after_max_s` (default 60s) or remaining total budget => retry declined (fail fast, no sleep).
- Cancellation: `asyncio.CancelledError` propagates immediately.

## Frontend voice (owner: callInterviewLLM)
- Per-provider timeout: 12s (AbortSignal timeout) capped by remaining total budget.
- Total provider-chain budget: 30s.
- No same-provider retry; on 429 may wait a bounded Retry-After (<=30s, only if budget remains) then move to next provider.
- Cancellation: caller AbortSignal aborts and propagates.
- All providers unavailable: throws `No interview LLM provider is available`; route falls back to question bank/rule-based evaluation.

## Not changed
- No live AI calls. No billing/quota product changes. Daily limit remains check-then-call (RB-04).
