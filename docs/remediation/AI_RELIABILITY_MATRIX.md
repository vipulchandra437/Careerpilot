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
