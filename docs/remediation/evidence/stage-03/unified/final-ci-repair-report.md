# Unified AI Evaluation Report (final-ci-repair)

- Generated: 2026-12-22T09:29:17.482631+00:00
- Execution: 20 PASS / 0 FAIL / 0 BLOCKED / 0 NOT_EXECUTED
- Acceptance: 11 VERIFIED / 9 PARTIAL / 0 UNVERIFIED / 0 FAILED
- Backend tests: 41/41 passed (skipped=0, failed=0)
- Frontend tests: 13/13 passed (skipped=0, failed=0)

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

