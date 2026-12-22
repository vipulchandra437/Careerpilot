# Batch 3E Contract Discovery

## Backend orchestrator (ackend/ai/orchestrator.py)
- Single call path: orchestrator.call_llm(feature,prompt,user_id,...) -> OpenAI SDK chat.completions.create via syncio.to_thread.
- No app-level retry loop; no explicit timeout; no Retry-After handling. Errors propagate.
- Daily limit: counts LLMUsageLog rows for user for current UTC day (>= settings.llm_daily_call_limit, default 200) before call; raises HTTPException 429. Not atomic (commented).
- Cost: _estimate_cost_usd(model,tokens_in,tokens_out) from settings.llm_pricing per 1M tokens, rounded 6 dp; unknown model => 0.0.
- Usage logging: orchestrator returns usage/cost; callers persist LLMUsageLog (so failed calls/fallbacks usually not logged).

## LLMUsageLog (ackend/models/llm_usage.py)
- fields: user_id, feature, model, tokens_in, tokens_out, cost_usd (Numeric 10,6), created_at UTC.

## Frontend voice LLM (rontend/lib/llm.ts)
- Sequential provider chain: GROQ -> GEMINI -> OPENROUTER (if keys present).
- 12s timeout (AbortSignal.timeout(12000)), max_tokens default 200/800. On non-ok/empty/exception continues to next provider; throws "No interview LLM provider is available" when exhausted.
- No app-level retry per provider, no usage/cost/daily-limit accounting.

## Cross-runtime
- Backend and frontend voice use different providers/clients/policies; no shared usage accounting.
