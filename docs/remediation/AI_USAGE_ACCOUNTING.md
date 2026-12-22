# AI Usage and Cost Accounting (Batch 3E)

## Actual behavior
- Backend orchestrator estimates cost with settings.llm_pricing (USD per 1M input/output tokens), rounded to 6 decimals. Unknown model returns 0.0.
- Token counts come from provider response usage.prompt_tokens/completion_tokens; missing usage -> 0/0.
- Orchestrator does not write LLMUsageLog; callers write it. Successful AI calls are logged by callers; deterministic fallbacks and pre-call limit rejections do not create provider-usage records.

## Controlled calculation example (test fixture only)
- Pricing fixture: input /1M, output /1M. 1000 in + 500 out => (1000/1_000_000*1)+(500/1_000_000*2)=0.002 USD. Verified by 	est_E20_cost_calculation_controlled_pricing_and_edge_cases.

## Limits
- Daily limit: per-user LLMUsageLog row count for UTC day, default 200 (settings.llm_daily_call_limit). Enforced before provider call.
- No frontend voice usage/cost accounting or daily limit.

## Limitations/gaps
- Check-then-call limit is not atomic (race possible).
- No provider-billed-cost reconciliation.
- No retry accounting beyond caller behavior; no duplicate-log guard in orchestrator.
- Frontend voice requests untracked in LLMUsageLog.
