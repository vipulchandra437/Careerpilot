# Unified AI Evaluation Report (batch4b3-sqlite-reconcile-run1)

- Generated: 2026-12-23T09:53:12.839814+00:00
- Execution: 45 PASS / 0 FAIL / 0 BLOCKED / 0 NOT_EXECUTED
- Acceptance: 37 VERIFIED / 8 PARTIAL / 0 UNVERIFIED / 0 FAILED
- Backend tests: 124/124 passed (skipped=0, failed=0)
- Frontend tests: 16/16 passed (skipped=0, failed=0)

| Case | Feature | Execution | Acceptance | Notes |
|---|---|---|---|---|
| E01 | resume | PASS | PARTIAL | does not prove live provider quality |
| E02 | resume | PASS | VERIFIED |  |
| E03 | resume | PASS | PARTIAL | parameterized subcases |
| E04 | profile | PASS | VERIFIED |  |
| E05 | gap | PASS | VERIFIED |  |
| E06 | gap | PASS | VERIFIED |  |
| E07 | roadmap | PASS | VERIFIED |  |
| E08 | roadmap | PASS | VERIFIED |  |
| E09 | roadmap | PASS | VERIFIED |  |
| E10 | mentor | PASS | VERIFIED |  |
| E11 | mentor | PASS | VERIFIED |  |
| E12 | interview-text | PASS | VERIFIED |  |
| E13 | interview-text | PASS | VERIFIED |  |
| E14 | interview-text | PASS | PARTIAL | feedback source/fallback indicator not stored in schema (Batch 3C) |
| E15 | interview-voice | PASS | PARTIAL | browser/mic not tested |
| E16 | interview-voice | PASS | PARTIAL | no duplicate-finish stress test; browser not tested |
| E17 | ai-reliability | PASS | PARTIAL | live provider timeout/latency not exercised offline (mocked boundary) |
| E18 | ai-reliability | PASS | PARTIAL | quota-exhaustion messaging is not uniform across features: mentor returns 429, while opening-question/gap/roadmap/resume paths use deterministic fallbacks without an AI-skip label; no live provider 429 response exercised offline |
| E19 | ai-usage | PASS | VERIFIED |  |
| E20 | ai-usage | PASS | PARTIAL | caller persistence/duplicate prevention/cross-runtime voice accounting incomplete |
| R01 | Backend provider success | PASS | VERIFIED |  |
| R02 | Backend timeout | PASS | VERIFIED |  |
| R03 | Backend timeout | PASS | VERIFIED |  |
| R04 | Backend deadline | PASS | VERIFIED |  |
| R05 | Backend retry | PASS | VERIFIED |  |
| R06 | Backend retry | PASS | VERIFIED |  |
| R07 | Backend classification | PASS | VERIFIED |  |
| R08 | Backend classification | PASS | VERIFIED |  |
| R09 | Backend classification | PASS | VERIFIED |  |
| R10 | Backend rate limit | PASS | VERIFIED |  |
| R11 | Backend rate limit | PASS | VERIFIED |  |
| R12 | Backend rate limit | PASS | VERIFIED |  |
| R13 | Backend rate limit | PASS | VERIFIED |  |
| R14 | Backend rate limit | PASS | VERIFIED |  |
| R15 | Backend transient | PASS | VERIFIED |  |
| R16 | Backend transient | PASS | VERIFIED |  |
| R17 | Backend malformed | PASS | VERIFIED |  |
| R18 | Backend malformed | PASS | VERIFIED |  |
| R19 | Backend cancellation | PASS | VERIFIED |  |
| R20 | SDK retry ownership | PASS | VERIFIED |  |
| R21 | Frontend deadline | PASS | VERIFIED |  |
| R22 | Frontend recovery | PASS | VERIFIED |  |
| R23 | Frontend exhaustion | PASS | VERIFIED |  |
| R24 | Feature preservation | PASS | VERIFIED |  |
| R25 | Feature preservation | PASS | VERIFIED |  |

