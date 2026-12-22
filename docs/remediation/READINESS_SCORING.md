# Readiness Scoring (Stage 4)

## Current implementation (Stage 4.2 M4.1, authoritative)

Source of truth: `frontend/lib/readiness.ts` (formula) and
`frontend/lib/readiness-sources.ts` (input extraction, used by both the dashboard server
action and the readiness API route).

### Formula (weights unchanged: interview 60%, resume 40%)

- Interview input contract: **0-10**. Resume input contract: **0-100**. Output: **0-100**.
- Both assessments: `round(0.60 * interview * 10 + 0.40 * resume)`, coverage `both`,
  assessment `complete`.
- Interview only: `round(interview * 10)`, coverage `interview`, assessment `partial`.
- Resume only: `round(resume)`, coverage `resume`, assessment `partial`.
- Neither: numeric fallback `0`, coverage `none`, assessment `not_assessed`.
- A genuine `0` is a valid assessment and keeps its coverage.
- Non-finite or non-numeric values are missing, never `0`.
- `computeDashboardReadiness()` remains as a compatibility wrapper that converts a 0-100
  interview input to the 0-10 contract and delegates; there is no second formula.

### Source ownership

- **Resume assessment:** the stored resume-analysis score, Prisma
  `FeatureProgress.featureKey = "resume-analysis"` (written by the resume analyzer with the
  analysis overall score, 0-100).
  Excluded: resume-builder completion, profile completion, resume section counts, empty
  resume data.
- **Interview assessment:** mean of completed mock-interview sessions with a finite overall
  score (0-10). Incomplete sessions (`endedAt` null) and invalid scores are excluded.
  The mean is the documented aggregation (the dashboard's existing behaviour); the readiness
  API previously used only the latest session and now uses the same mean.

### Source availability states

| State | Meaning | Effect |
|---|---|---|
| `available` | A valid evaluation exists (including 0) | Used in the score |
| `missing` | Source read succeeded, no valid evaluation | Not used; coverage reflects it |
| `unavailable` | Source could not be read (technical failure) | Not used; never shown as "never assessed" |

`readinessStatus` (API): `ok` (both available), `partial` (one unavailable or one missing),
`unavailable` (both unavailable), `not_assessed` (both missing).

### API contract (`GET /api/readiness`)

Stable shape in every data condition:

```
{
  readiness: { score, interviewWeight, resumeWeight, interviewComponent,
               resumeComponent, coverage, assessment },
  readinessStatus: "ok" | "partial" | "unavailable" | "not_assessed",
  sources: { interview: { state, score, detail }, resume: { state, score, detail } },
  interviewScore10: number | null,    // 0-10 mean
  interviewScore100: number | null,   // 0-100 display
  resumeScore100: number | null,      // 0-100
  latestSessionId: string | null,
  progress: object | null            // FastAPI progress summary metadata (preserved)
}
```

The old branch-only `interviewScore` (0-10, latest session) and `resumeScore`
(section-count heuristic) fields are replaced by the explicit-unit fields above. The only
in-repo consumer (`frontend/app/(dashboard)/interview/[sessionId]/page.tsx`) reads
`readiness` and handles its absence. Authentication failures still return 401.

## Historical note (superseded - do not treat as current)

The earlier Stage 4 inspection described a seven-component readiness formula:
profile completeness 25%, skill match 20%, roadmap progress 15%, coding consistency 10%,
coding performance 10%, interview performance 10%, communication 10%.

**That is not the current implementation.** No such seven-component calculation exists in
`frontend/lib/readiness.ts`. It is preserved here only as historical audit context. A future
product improvement could add more components, but that would be a new documented decision.

## Verification (M4.1)

- `frontend/lib/readiness.test.ts` - 19 tests (all eleven mandatory numerical cases, decimals,
  clamping, malformed input, wrapper).
- `frontend/lib/readiness-sources.test.ts` - 20 tests (source states, partial assessments,
  genuine zeros, invalid input, multiple/incomplete interviews, resume-builder exclusion,
  units, stable contract keys, dashboard/API equivalence, coverage explanations).
- Frontend suite: 116 passed (10 files); typecheck, lint and production build pass.

## Limitations

- No browser/cross-runtime end-to-end verification.
- The interview score scale (0-10) is the producer contract from the interview report schema,
  not a database constraint.
- Resume analysis is only available after the resume analyzer has run once for the user.
- The voice (Prisma) and text (FastAPI) interview systems remain separate; readiness uses the
  voice sessions as before.
