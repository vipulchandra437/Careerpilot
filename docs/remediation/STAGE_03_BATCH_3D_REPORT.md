# Stage 3 Batch 3D Report (Voice Interview Runtime E15-E16)

## Scope
E15-E16 only (real Next.js route execution). No E17-E20. No live AI calls.

## Contract discovery
See docs/remediation/evidence/stage-03/batch-3d-contracts.md.
- Real route: rontend/app/api/interview/turn/route.ts POST start/turn/finish + GET report.
- Request contracts confirmed from route Zod schemas and VoiceInterview.tsx usage.
- Provider boundary: callInterviewLLM (@/lib/llm).
- Persistence: Prisma SQLite InterviewSession/InterviewAnswer/InterviewReport (disposable temp DB in tests).

## Previous HTTP 400 root causes
- Turn response field is 	ext (not question); harness read question as undefined and sent invalid next-turn payload -> 400 Invalid turn.
- Previous harness also mismatched schema expectations and lacked stable alias/db setup.
- Vitest alias config missing for @/ imports; prisma binary path wrong in initial harness.

## Fixes
- Harness: permanent Vitest config (rontend/vitest.config.ts) with @ alias; real disposable Prisma SQLite DB via prisma db push; real JWT auth; real route POST/GET execution.
- Application defect fixed: 
extQuestion() treated only thrown provider errors as fallback; empty provider text returned as empty question. Now empty/whitespace LLM text triggers bank fallback with degraded metadata.

## E15 results (real route)
PASS (2 independent runs, 11-test file includes E15A/B/C/D/E/F/G/H cases).
- Valid provider response: non-empty question text, no degraded.
- Provider unavailable / missing config / timeout / rate-limit simulation / empty provider output: degraded=true, bank source, non-empty fallback question, user-facing message.
- Recovery: later turn returned non-degraded provider question.

## E16 results (real route)
PASS.
- Valid AI evaluation: merged LLM report (llm: source), score preserved.
- Malformed/invalid provider output and provider unavailable: rule-based fallback, degraded=true, message present, bounded scores.
- Persistence: real Prisma DB stored answer/report/session end state; GET route reload returned persisted report.
- Ownership: different authenticated user cannot read report (401).

## Connected journey
PASS. Start -> degraded turn -> recovered turn -> finish with eval failure => rule-based report; 2 answers + 1 report persisted in real DB.

## UI contract
VoiceInterview.tsx consumes data.degraded/data.message and 
esult.degraded/
esult.message and displays degraded notices (source-inspected; no component render test added because no React test renderer is configured). Browser/mic verification remains Batch 5.

## Executions
- Eval file run 1: 11 passed
- Eval file run 2: 11 passed
- Frontend: lint PASS, typecheck PASS, npm test PASS (11 files/131 tests), build PASS, typecheck PASS
- Backend existing AI eval regressions: 33 passed

## Tracker
AI-002 remains PARTIALLY_RESOLVED. E17-E20 pending.
