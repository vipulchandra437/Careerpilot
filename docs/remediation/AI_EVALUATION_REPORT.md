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
