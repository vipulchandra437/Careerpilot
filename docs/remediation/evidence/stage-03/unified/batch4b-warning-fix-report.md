# Unified AI Evaluation Report (batch4b-warning-fix)

- Generated: 2026-12-23T05:28:07.824297+00:00
- Execution: 45 PASS / 0 FAIL / 0 BLOCKED / 0 NOT_EXECUTED
- Acceptance: 34 VERIFIED / 11 PARTIAL / 0 UNVERIFIED / 0 FAILED
- Backend tests: 82/82 passed (skipped=0, failed=0)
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
| E17 | ai-reliability | PASS | PARTIAL | no explicit backend timeout config; SDK retry interaction unproven; real timeout not proven |
| E18 | ai-reliability | PASS | PARTIAL | no Retry-After parsing/backoff; quota exhaustion policy incomplete; partial by design; shared provider-error contract with E17 family (separate mapping) |
| E19 | ai-usage | PASS | PARTIAL | check-then-call not atomic; no concurrent race proof; failed/fallback accounting policy partial |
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
| R24 | Feature preservation | PASS | PARTIAL | Service-level persistence asserted by existing interview/mentor tests; this case asserts bounded orchestrator failure contract. |
| R25 | Feature preservation | PASS | PARTIAL | Service-level persistence asserted by existing interview/mentor tests; this case asserts bounded orchestrator failure contract. |

