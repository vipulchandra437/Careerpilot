# Stage 3 Batch 3E Report (E17-E20 Reliability/Usage/Cost)

## Scope
E17-E20 runtime verification with mocked providers/DB. No live AI calls. No Batch 3F.

## Architecture (actual)
- Backend: `backend/ai/orchestrator.py` single app attempt per call (no app retry loop), no explicit timeout/Retry-After. Daily limit is per-user UTC-day LLMUsageLog count (default 200), checked before call (not atomic). Cost estimated from settings pricing per 1M tokens (unknown=>0.0). Callers log usage.
- Frontend: `frontend/lib/llm.ts` sequential provider chain with 12s timeout per request, continue-on-failure, no retry per provider, no usage/cost/limit accounting.

## Results
- E17 PASS (mocked): one app attempt per call observed; timeout/HTTP 400/401/402/429/500/503 propagate; empty content returns ""; malformed response raises. Frontend chain moves to next provider and fails cleanly when exhausted.
- E18 PASS (mocked): 429/401/402/503 handled as propagated/provider-chain failures; no infinite retry observed. Limitation: no Retry-After parsing/backoff.
- E19 PASS (mocked DB): daily limit blocks before provider call; per-user isolation; UTC previous-day usage ignored. Limitation: check-then-call not atomic (concurrency race not proven fixed).
- E20 PASS: cost formula verified (controlled fixture 1000/500 @1/2 per 1M = 0.002 USD), zero/input-only/output-only/large/unknown/missing-usage cases handled safely.

## Cross-runtime consistency
Inconsistent by design today: backend has daily-limit/cost estimation/logging-by-callers; frontend voice has no usage/cost/limit accounting.

## Executions
- Reliability suite run 1: 8 passed
- Reliability suite run 2: 8 passed
- Previous backend AI evals: 33 passed
- Voice eval: 11 passed
- Frontend llm reliability: 2 passed
- Backend: ruff PASS; collect-only 356; pytest -q 356 passed, 2 warnings; coverage 85.25%
- Frontend: lint PASS; typecheck PASS; test 133 passed; build PASS; typecheck PASS
- Tracker validator PASS; git diff --check PASS

## Defects
- No new product defect fixed in Batch 3E. Limitations documented (no retry/backoff, non-atomic limit, frontend untracked usage).

## Tracker
AI-002 remains PARTIALLY_RESOLVED.
