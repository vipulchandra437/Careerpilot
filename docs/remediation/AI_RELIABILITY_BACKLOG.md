# AI Reliability Backlog (Post Stage 3 Batch 3F)

Source: Stage 3 evaluation/reliability batches (E01-E20). These are follow-up reliability/policy gaps, not new original audit IDs.

## RB-01 Backend explicit timeout configuration
- Status: IMPLEMENTED (Batch 4A, local; mocked boundary tests + real SDK transport test)
- Related original audit issue: AI-002 (reliability)
- Severity: High
- Affected: `backend/ai/orchestrator.py` (`_get_client`, `call_llm`)
- Observed: OpenAI client created with no explicit timeout; request can depend on SDK/default network behavior.
- Expected: bounded per-request timeout configured and documented.
- User impact: stuck/slow AI calls can degrade UX and worker/request responsiveness.
- Existing evidence: `backend/tests/test_ai_evaluation_reliability.py` (E17) shows no app retry loop; no timeout config assertion.
- Missing verification: real bounded-timeout behavior against provider latency.
- Minimal correction: set explicit client timeout (and total operation budget where appropriate) via config.
- Acceptance: configured timeout enforced; timeout mapped to safe fallback/error; tests prove bounded behavior.

## RB-02 SDK retry behavior / retry multiplication
- Status: IMPLEMENTED (Batch 4A, local; SDK max_retries=0, app-owned bounded retries)
- Related: AI-002
- Severity: High
- Affected: `backend/ai/orchestrator.py` OpenAI client.
- Observed: app has no retry loop; SDK default retry behavior not explicitly controlled/documented.
- Expected: intentional retry policy (or max_retries=0) with documented interaction.
- User impact: accidental duplicate calls/cost or unexpected latency.
- Evidence: E17 tests show single app attempt; SDK internals not observed.
- Missing verification: SDK retry count under 429/5xx.
- Minimal correction: set `max_retries` explicitly; document policy.
- Acceptance: total attempts bounded and tested.

## RB-03 Retry/backoff classification and Retry-After handling
- Status: IMPLEMENTED (Batch 4A, local; bounded classification/backoff/Retry-After)
- Related: AI-002
- Severity: High
- Affected: `backend/ai/orchestrator.py`, `frontend/lib/llm.ts`
- Observed: no Retry-After parsing/backoff; 429 treated as immediate failure/next-provider.
- Expected: safe bounded handling for 429/503 with Retry-After cap and no infinite sleep.
- User impact: avoidable failures during transient throttling; or worse unbounded waits if added badly.
- Evidence: E18 limited tests.
- Missing verification: Retry-After valid/invalid/large, quota exhaustion.
- Minimal correction: classify transient vs permanent errors; bounded backoff/jitter; cap Retry-After.
- Acceptance: bounded retry tests pass; no unbounded wait.

## RB-04 Atomic daily usage limit enforcement
- Status: IMPLEMENTED (Batch 4B, local) — atomic DB reservation in `llm_daily_usage`; sqlite Q01-Q19 + PG Q04/Q05/Q19 contention proof. Batch 4B-2 fixed a PG seed primary-key race (`ON CONFLICT DO NOTHING`). Batch 4B-3 fixed two SQLite lock-ordering defects in interview start/answer and made mentor quota exhaustion a direct 429.
- Related: AI-002
- Severity: High
- Affected: `backend/ai/orchestrator.py` (`call_llm` daily limit check)
- Observed: check-then-call count is not atomic.
- Expected: atomic enforcement for hard limits under concurrency.
- User impact: concurrent requests can exceed limit/cost budget.
- Evidence: E19 sequential tests pass; code comment notes race.
- Missing verification: concurrent Postgres-backed test.
- Minimal correction: transaction/row lock or atomic counter strategy.
- Acceptance: concurrent requests cannot exceed configured hard limit.

## RB-05 PostgreSQL concurrency verification for usage limits
- Status: VERIFIED (Batch 4B-2, local) — full PostgreSQL Q01-Q20 matrix passed 3x on the disposable local runtime, including Q20 with 4 independent OS processes/engines/connections; M01-M20 migration matrix passed on SQLite + PostgreSQL (fresh, genuine legacy 020, absence-before-upgrade, UTC backfill, constraints/indexes, repeat upgrade, downgrade/re-upgrade, offline DDL, read-only schema check, runtime integration). Evidence: `docs/remediation/evidence/stage-03/batch-4b2-results.json`. Q20 exposed a real PG seed race (primary-key UniqueViolation under multi-process concurrency) in `backend/ai/orchestrator.py`; fixed with `ON CONFLICT DO NOTHING` and covered by Q20 as regression proof.
- Related: AI-002
- Severity: Medium
- Affected: test/evidence only (`backend/tests`, remediation evidence)
- Observed: SQLite tests prove logic, not production concurrency semantics.
- Expected: disposable local Postgres concurrency proof.
- Minimal correction: run concurrent E19 scenario on temp Postgres.
- Acceptance: documented pass/fail evidence on Postgres.

## RB-06 Token usage persistence and duplicate prevention
- Status: IMPLEMENTED (Batch 4C, local) - operation_id/attempt_index unique key, idempotent record_usage, replay + concurrent duplicate tests.
- Related: AI-002
- Severity: High
- Affected: `backend/ai/orchestrator.py`, callers logging `LLMUsageLog`
- Observed: orchestrator returns usage but does not persist; callers persist; no duplicate guard/idempotency key.
- Expected: consistent persistence policy, no double-counting on retries/failures.
- User impact: inaccurate cost/limits.
- Evidence: E20 unit/orchestrator tests.
- Missing verification: caller persistence across real features/retries/failures.
- Minimal correction: centralize usage recording with explicit status/idempotency.
- Acceptance: one record per actual provider attempt/charge as policy defines.

## RB-07 Unknown pricing and missing usage metadata representation
- Status: IMPLEMENTED (Batch 4C, local) - usage_status/cost_status columns; unknown != zero; legacy rows stay ambiguous.
- Related: AI-002
- Severity: Medium
- Affected: `backend/ai/orchestrator.py`, `backend/models/llm_usage.py`
- Observed: unknown model/missing usage becomes 0.0/0 tokens.
- Expected: honest "unknown/unbilled/estimated" representation where possible.
- User impact: under-reported cost.
- Evidence: E20.
- Minimal correction: nullable cost/tokens or status field; keep 0 only when truly zero.
- Acceptance: unknown != fabricated zero unless policy explicitly states estimate.

## RB-08 Voice provider usage accounting
- Status: IMPLEMENTED (Batch 4C, local) - backend admit/record endpoints; voice route admits before dispatch and records usage. Physical mic/browser lifecycle remains Batch 5.
- Related: AI-002
- Severity: High
- Affected: `frontend/lib/llm.ts`, voice turn route
- Observed: frontend voice calls untracked in LLMUsageLog/daily limit.
- Expected: documented policy; either account or explicitly exempt with controls.
- User impact: quota/cost bypass.
- Evidence: Batch 3E contracts/report.
- Missing verification: end-to-end accounting.
- Minimal correction: route voice calls through accounted backend/service or log equivalent usage.
- Acceptance: voice usage visible/enforced per policy.

## RB-09 Cross-runtime quota consistency
- Status: IMPLEMENTED (Batch 4C, local) - voice and backend share llm_daily_usage (V08). Policy doc: AI_USAGE_ACCOUNTING_POLICY.md.
- Related: AI-002
- Severity: Medium
- Affected: backend orchestrator + frontend voice LLM
- Observed: different providers/limits/timeouts.
- Expected: consistent policy and user-facing limits.
- Minimal correction: shared policy config/documentation; enforce at boundary.
- Acceptance: same user cannot bypass limits via voice runtime.

## RB-10 Text interview feedback source labeling
- Related: AI-002 (quality/observability)
- Severity: Low
- Affected: `backend/services/interviews.py`, feedback model/API
- Observed: deterministic fallback not labeled in stored feedback.
- Expected: source indicator (ai/deterministic_fallback).
- Evidence: Batch 3C.
- Minimal correction: add field or metadata in response/storage (migration-safe).
- Acceptance: fallback responses/records clearly labeled.

## RB-11 Missing voice evaluation edge cases
- Related: AI-002
- Severity: Medium
- Affected: `frontend/app/api/interview/turn/route.ts`, tests
- Observed: missing explicit tests for invalid field types/partial eval payload/duplicate finish/no-valid-answers ownership cases.
- Expected: coverage for malformed/partial/duplicate-finish edge cases.
- Minimal correction: extend `voice-turn.eval.test.ts`.
- Acceptance: cases pass with real route+DB assertions.

## RB-12 Frontend LLM Retry-After/timeout policy clarity
- Related: AI-002
- Severity: Low
- Affected: `frontend/lib/llm.ts`
- Observed: fixed 12s timeout, no Retry-After; no per-provider retry.
- Expected: documented/intentional behavior.
- Acceptance: tests/documentation align with policy.
