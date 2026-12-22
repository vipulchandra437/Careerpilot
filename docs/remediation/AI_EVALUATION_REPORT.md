# AI Evaluation Report (Stage 3, synthetic/mocked)

## Scope
Deterministic/mocked verification only. No live provider calls.

## Scenarios
| Scenario | Expected | Actual | Result |
|---|---|---|---|
| Interview start, provider down | Session starts with deterministic question | Pass (`test_start_session_falls_back_when_llm_unavailable`) | PASS |
| Interview answer, provider down | Answer preserved, deterministic follow-up, degraded=true | Pass (`test_failed_follow_up_preserves_student_turn_and_uses_fallback`) | PASS |
| Manual profile skills -> gap analysis | Manual skills considered, not reported missing | Pass (`test_manual_skills_used_by_gap_analysis`) | PASS |
| Roadmap generation failure status | UI shows failure/retry, not zero-gap success | Code fix in roadmap page (no UI e2e) | PARTIAL |
| Resume parsing LLM invalid/missing key | Deterministic parser path | Existing tests | PASS (existing) |

## Limitations
- No live OpenRouter/Groq/Gemini quality evaluation.
- No browser E2E for degraded interview/roadmap banners.
- Mentor/voice degraded behavior unverified.

## Batch 3B (E05-E09)
- E05-E09 executed with real runtime assertions (gap endpoint/service, roadmap service/background wrapper, milestone PATCH). Two independent runs: 9 passed each; combined with 3A: 17 passed.
- Evidence: docs/remediation/evidence/stage-03/batch-3b-results.json, STAGE_03_BATCH_3B_REPORT.md, batch-3b-contracts.md.
- Provider failures covered: unavailable/malformed/empty/missing credentials/fallback and unexpected background failure marker.
- E10-E20 remain pending.

## Batch 3C (E10-E14)
- E10-E14 executed with real runtime assertions (mentor endpoints/service, interview endpoints/service). Two independent runs: 16 passed each; combined 3A+3B+3C: 33 passed.
- Evidence: docs/remediation/evidence/stage-03/batch-3c-results.json, STAGE_03_BATCH_3C_REPORT.md, batch-3c-contracts.md.
- Confirmed: message/answer preservation on provider failure, retry dedupe, deterministic interview start/follow-up/feedback fallback, no fabricated assistant/evaluation on failure.
- App defect fixed: clean_question() empty-after-fence handling (interview start fallback).
- E15-E20 remain pending.

## Batch 3D (E15-E16)
- Real Next.js voice route executed (POST start/turn/finish, GET report) with real Prisma SQLite temp DB and mocked LLM boundary. Two independent runs: 11 passed.
- E15: provider unavailable/missing config/timeout/rate-limit/empty response -> degraded bank fallback; recovery returned provider question.
- E16: malformed/unavailable eval -> rule-based degraded report persisted and reloadable; valid AI eval preserved.
- Evidence: docs/remediation/evidence/stage-03/batch-3d-results.json, STAGE_03_BATCH_3D_REPORT.md, batch-3d-contracts.md.

## Batch 3E (E17-E20)
- E17-E20 executed against real orchestrator/frontend LLM logic with mocked provider/DB boundaries. Backend reliability suite: 8 passed twice. Frontend llm reliability: 2 passed. Prior AI evals still green (33 backend, 11 voice).
- Evidence: docs/remediation/evidence/stage-03/batch-3e-results.json, STAGE_03_BATCH_3E_REPORT.md, AI_USAGE_ACCOUNTING.md.
- Limitations: no app retry/backoff/Retry-After, non-atomic daily limit, frontend voice usage untracked.


## Batch 3F Unified Reconciliation
- Unified runner: `tests/evaluation/run_ai_evaluation.py` (registry-driven, JUnit evidence, JSON+MD reports).
- Run 1 (`run1`): 20/20 execution PASS, 11 VERIFIED / 9 PARTIAL / 0 UNVERIFIED / 0 FAILED; backend 41 passed, frontend 13 passed.
- Run 2 (`run2`): identical summary.
- Runner regression tests: `tests/evaluation/test_run_ai_evaluation.py` (11 passed).
- Historical note: pre-Batch-3A `tests/evaluation/run_ai_evaluation.py` was a broken/static harness; preserved as replaced by this registry-driven runner.
- AI-002 remains PARTIALLY_RESOLVED due acceptance gaps (timeouts/retry policy, atomic/concurrent limits, usage persistence consistency, voice accounting, feedback source labeling, edge-case/browser evidence).
