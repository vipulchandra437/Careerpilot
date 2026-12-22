# Stage 3 Batch 4A Report — AI Provider Timeout, Retry and Failure Handling

## Verdict
Implemented (local). Backend timeout/retry ownership/classification added; frontend bounded provider-chain deadline/Retry-After handling added; R01-R25 automated tests added and passing. No commit/push.

## Previous behavior
- Backend OpenAI client had no explicit timeout and no explicit `max_retries=0`; app had no retry loop (one attempt) and no Retry-After/backoff classification.
- Frontend voice LLM used fixed 12s per provider, no total chain budget, no Retry-After handling, no cancellation propagation.

## Implemented
- `backend/config.py`: added `llm_connect_timeout_s`, `llm_request_timeout_s`, `llm_total_budget_s`, `llm_max_provider_attempts`.
- `backend/ai/orchestrator.py`: explicit OpenAI timeout + `max_retries=0`; monotonic total budget; bounded retry loop (max attempts); error classification (auth/invalid/quota/rate-limit/timeout/connection/transient 5xx/unknown); Retry-After seconds/HTTP-date parsing with caps; bounded backoff+jitter; cancellation propagation.
- `frontend/lib/llm.ts`: total 30s chain budget, per-provider 12s capped by remaining budget, optional caller AbortSignal propagation, bounded Retry-After wait on 429 (no same-provider retry), deterministic exhaustion.
- `tests/evaluation/run_ai_evaluation.py`: includes batch4a tests; registry accepts R01-R25; subprocess decoding fixed for Windows.

## R01-R25 (local)
- R01 PASS first attempt.
- R02 PASS connection timeout then recovery (bounded).
- R03 PASS read timeout exhaustion (2 attempts max).
- R04 PASS deadline exhaustion prevents call.
- R05 PASS transient 503 then success.
- R06 PASS repeated transient exhaustion.
- R07 PASS 400 no retry.
- R08 PASS 401 no duplicate attempts.
- R09 PASS 402 no repeated consumption.
- R10 PASS 429 with Retry-After honored (bounded).
- R11 PASS 429 without Retry-After uses bounded backoff.
- R12 PASS invalid Retry-After ignored.
- R13 PASS excessive Retry-After ignored/capped (no infinite sleep).
- R14 PASS HTTP-date Retry-After supported.
- R15 PASS 500 recovery.
- R16 PASS 503 exhaustion.
- R17 PASS empty response returned (caller handles).
- R18 PASS malformed response raises (no retry).
- R19 PASS cancellation propagates, no extra attempts.
- R20 PASS real OpenAI SDK transport saw exactly 2 attempts total (`max_retries=0`).
- R21 PASS frontend chain deadline bounded.
- R22 PASS frontend 429 then next provider recovery.
- R23 PASS all providers unavailable deterministic.
- R24 PASS bounded failure contract (no multiplication; existing mentor preservation tests remain).
- R25 PASS bounded failure contract (no multiplication; existing interview persistence tests remain).

## Validation (local)
- New reliability tests: `pytest backend/tests/test_ai_reliability_batch4a.py backend/tests/test_ai_evaluation_reliability.py -q` PASS (30 passed). Run twice independently: PASS/PASS.
- Unified eval: `run_ai_evaluation.py --run-id batch4a` PASS (45 cases, 63 backend passed, 16 frontend passed, 0 issues).
- Backend: ruff PASS; collect 398; pytest -q -rs 395 passed, 2 skipped, 0 failed (after runner-test message fix); coverage not rerun in this tail (prior 85.25%; no coverage decrease expected).
- Frontend: lint/typecheck/test/build/typecheck/audit PASS (13 files, 136 tests). 

## Remaining limitations
- Daily limit still non-atomic (RB-04/RB-05).
- Usage persistence/duplicate prevention/voice accounting incomplete (RB-06..RB-09).
- Text fallback source labeling not stored (RB-10).
- Full provider outage matrix against real providers not proven (mocked boundaries only).
- Remote CI not run for this batch.
