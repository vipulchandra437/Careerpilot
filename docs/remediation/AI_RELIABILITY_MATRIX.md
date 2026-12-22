# AI Reliability Matrix (Stage 3)

| Feature | Provider | Success | Failure types handled | Fallback | User message | Persistence | Retry | Usage accounting | Test evidence | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| Mock interview start | OpenRouter backend | LLM opener | provider exception/quota/config | deterministic opening question | none (normal start) | session+turn saved | client retry possible | no usage logged on fallback | `test_start_session_falls_back_when_llm_unavailable` | Verified (mocked) |
| Mock interview answer/follow-up | OpenRouter backend | LLM follow-up | provider exception/quota/config | deterministic follow-up question | "AI feedback is temporarily unavailable..." | student answer + fallback turn saved | continue interview | no LLM usage logged on fallback | `test_failed_follow_up_preserves_student_turn_and_uses_fallback` | Verified (mocked) |
| Interview feedback | OpenRouter backend | LLM structured feedback | LLM parse/failure | deterministic feedback | none (feedback returned) | feedback saved | regenerate endpoint | usage logged only on LLM path | existing feedback tests | Partially verified |
| Resume parsing | OpenRouter backend | AI parsed JSON | LLM failure/invalid | deterministic parser | existing error handling | parsed data saved | re-upload | no fabricated skills | existing resume tests | Partially verified |
| Gap analysis | OpenRouter backend | deterministic+LLM reasoning | LLM failure/missing key | deterministic pass only | n/a | report saved | rerun | usage only on LLM call | existing gap tests | Partially verified |
| Roadmap generation | OpenRouter backend | LLM milestones | generation failure | fallback/error marker | frontend shows failed state + retry | status/error persisted | regenerate | usage only on LLM path | frontend code fix; backend tests existing | Partially verified |
| Mentor chat | OpenRouter backend | LLM response | provider failure | none (error) | error surfaced | conversation preserved by existing design | user retry | only successful calls | not added | Unverified/needs work |
| Voice interview | Groq/Gemini/OpenRouter frontend | LLM response | provider failure | limited | varies | session dependent | retry | n/a | not added | Unverified |

## Batch 3B Addendum
| Case | Area | Result | Evidence |
|---|---|---|---|
| E05 | Gap deterministic fallback (provider unavailable) | PASS (2 runs) | test_ai_evaluation_gap_roadmap.py::test_E05_gap_analysis_deterministic_fallback_provider_unavailable |
| E06 | Zero-gap analysis / distinguishable roadmap | PASS (2 runs) | test_ai_evaluation_gap_roadmap.py::test_E06_zero_gap_analysis_and_distinguishable_zero_gap_roadmap |
| E07 | Roadmap generation success | PASS (2 runs) | test_ai_evaluation_gap_roadmap.py::test_E07_successful_roadmap_generation_persists_milestones |
| E08 | Roadmap provider failures + failed terminal marker | PASS (2 runs) | test_E08_roadmap_provider_failures_use_deterministic_fallback + test_E08b_background_generation_unexpected_failure_marks_failed_terminal_state |
| E09 | Regeneration failure preserves progress; success carries matching | PASS (2 runs) | test_ai_evaluation_gap_roadmap.py::test_E09_roadmap_regeneration_failure_preserves_progress_and_success_carries_matching |

## Batch 3C Addendum
| Case | Area | Result | Evidence |
|---|---|---|---|
| E10 | Mentor provider unavailable/missing config | PASS (2 runs) | test_ai_evaluation_mentor_interviews.py::test_E10_mentor_provider_unavailable_preserves_user_message / E10b |
| E11 | Mentor retry + duplicate prevention | PASS (2 runs) | test_ai_evaluation_mentor_interviews.py::test_E11_mentor_retry_and_duplicate_prevention |
| E12 | Interview start without provider (fallback) | PASS (2 runs) | test_ai_evaluation_mentor_interviews.py::test_E12_interview_start_without_provider_uses_deterministic_fallback[...] |
| E13 | Interview follow-up failure preserves answer/degrades | PASS (2 runs) | test_ai_evaluation_mentor_interviews.py::test_E13_interview_followup_failure_preserves_answer_and_degrades |
| E14 | Interview evaluation deterministic fallback | PASS (2 runs) | test_ai_evaluation_mentor_interviews.py::test_E14_* |

## Batch 3D Addendum
| Case | Area | Result | Evidence |
|---|---|---|---|
| E15 | Voice question generation fallback/recovery (real route) | PASS (2 runs) | frontend/lib/interview/voice-turn.eval.test.ts (E15A/B/C/D/E/F/G/H) |
| E16 | Voice evaluation fallback/persistence/ownership (real route) | PASS (2 runs) | frontend/lib/interview/voice-turn.eval.test.ts (E16A/B/D/E/F/H + ownership + persistence) |

## Batch 3E Addendum
| Case | Area | Result | Evidence |
|---|---|---|---|
| E17 | Timeout/provider-error propagation/no app retry loop | PASS (2 runs) | backend/tests/test_ai_evaluation_reliability.py (E17A/B/C/E/F/G/H/I/J/K/L), frontend/lib/llm-reliability.test.ts |
| E18 | Rate-limit/quota handling (bounded) | PASS (2 runs, limited scope) | E17F_G_H_I_J + frontend llm-reliability (429 chain); no Retry-After/backoff in code |
| E19 | Daily usage limit enforcement (UTC/per-user) | PASS (2 runs) | test_E19_daily_usage_limit_enforced_before_provider_call, test_E19G_daily_reset_boundary_uses_utc_day |
| E20 | Token/cost accounting | PASS (2 runs) | test_E20_cost_calculation_controlled_pricing_and_edge_cases, test_E20_orchestrator_returns_token_usage_and_cost_no_fabrication |


## Batch 3F Unified Reconciliation
Authoritative execution source: `tests/evaluation/run_ai_evaluation.py` + `tests/evaluation/ai_evaluation_registry.json`.
Evidence: `docs/remediation/evidence/stage-03/unified/run1-report.json`, `run2-report.json` (identical summaries).

| Case | Execution (run1/run2) | Acceptance | Notes |
|---|---|---|---|
| E01 | PASS/PASS | PARTIAL | Real route/service test; live-provider quality not proven |
| E02 | PASS/PASS | PARTIAL | Fallback safe; provider outage matrix limited |
| E03 | PASS/PASS | VERIFIED | Malformed/empty/wrong-shape handled |
| E04 | PASS/PASS | VERIFIED | Manual skills persist/merge |
| E05 | PASS/PASS | VERIFIED | Deterministic fallback works |
| E06 | PASS/PASS | VERIFIED | Zero-gap distinguishable |
| E07 | PASS/PASS | VERIFIED | Generation persists milestones |
| E08 | PASS/PASS | VERIFIED | Provider failures/background failure handled |
| E09 | PASS/PASS | VERIFIED | Regeneration preserves progress/carries match |
| E10 | PASS/PASS | VERIFIED | User message preserved; safe error |
| E11 | PASS/PASS | VERIFIED | Retry dedupe works |
| E12 | PASS/PASS | VERIFIED | Deterministic opening fallback |
| E13 | PASS/PASS | VERIFIED | Answer preserved; degraded follow-up |
| E14 | PASS/PASS | PARTIAL | Fallback safe but feedback source not stored/labeled |
| E15 | PASS/PASS | PARTIAL | Real route+DB fallback/recovery; browser/mic untested |
| E16 | PASS/PASS | PARTIAL | Real route+DB rule-based fallback; duplicate-finish/edge cases limited |
| E17 | PASS/PASS | PARTIAL | No app retry loop observed; backend timeout/SDK retry unproven |
| E18 | PASS/PASS | PARTIAL | Bounded 429/4xx handling observed; no Retry-After/backoff |
| E19 | PASS/PASS | PARTIAL | Sequential UTC/per-user limit enforced; non-atomic race unproven |
| E20 | PASS/PASS | PARTIAL | Cost formula/metadata handling safe; caller persistence/voice accounting incomplete |

## Batch 4A Addendum
| Case | Area | Result | Evidence |
|---|---|---|---|
| R01-R20 | Backend timeout/retry/classification/Retry-After/SDK ownership | PASS (2 runs for batch4a suite) | backend/tests/test_ai_reliability_batch4a.py |
| R21-R23 | Frontend provider-chain deadline/recovery/exhaustion | PASS | frontend/lib/llm-batch4a.test.ts |
| R24-R25 | Bounded failure contract for mentor/interview calls | PASS | backend/tests/test_ai_reliability_batch4a.py (plus existing feature tests) |

E17/E18 acceptance: improved by explicit timeout + bounded retry + Retry-After handling (mocked boundary evidence). Still PARTIAL overall for AI-002 (atomic limit, usage persistence, voice accounting, real-provider outage proof remain).
