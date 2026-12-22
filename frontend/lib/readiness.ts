// Hire readiness from two assessments: interview 60% and resume 40% (PRD §4).
//
// Units are fixed by source contract, never inferred from a number:
//   interviewScore: 0-10  (mock-interview overall score; 8 means 8/10, not 8/100)
//   resumeScore:    0-100 (resume analysis overall score)
// Output:           0-100.
//
// Missing data policy (single source of truth for API, dashboard and card):
//   both present -> weighted score, coverage "both", assessment "complete"
//   one present  -> that assessment alone, coverage <name>, assessment "partial"
//   none present -> score 0 with coverage "none" and assessment "not_assessed"; the
//                   numeric 0 is a backward-compatible fallback, never a performance claim.
// A genuine 0 is different from missing: 0 is a valid assessment and keeps its coverage.

export type ReadinessCoverage = "both" | "interview" | "resume" | "none";
export type ReadinessAssessment = "complete" | "partial" | "not_assessed";

export const INTERVIEW_MAX = 10;
export const PERCENT_MAX = 100;
export const INTERVIEW_WEIGHT = 0.6;
export const RESUME_WEIGHT = 0.4;

export interface ReadinessInput {
  /** Mock interview overall score on the documented 0-10 scale. */
  interviewScore?: number | null;
  /** Resume analysis overall score on the documented 0-100 scale. */
  resumeScore?: number | null;
}

export interface ReadinessResult {
  /** 0-100. Meaningful only together with `coverage`/`assessment`. */
  score: number;
  interviewWeight: number;
  resumeWeight: number;
  interviewComponent: number;
  resumeComponent: number;
  coverage: ReadinessCoverage;
  assessment: ReadinessAssessment;
}

/** Clamp a finite number into [0, max]; anything else is missing (null), never 0. */
export function normalizeScore(value: unknown, max: number): number | null {
  if (typeof value !== "number" || !Number.isFinite(value)) return null;
  return Math.min(max, Math.max(0, value));
}

export function computeReadiness(input: ReadinessInput): ReadinessResult {
  const interview = normalizeScore(input.interviewScore, INTERVIEW_MAX);
  const resume = normalizeScore(input.resumeScore, PERCENT_MAX);
  const interview100 = interview === null ? null : interview * 10;
  const resume100 = resume;

  let score = 0;
  let coverage: ReadinessCoverage = "none";
  let interviewComponent = 0;
  let resumeComponent = 0;
  if (interview100 !== null && resume100 !== null) {
    coverage = "both";
    interviewComponent = Math.round(INTERVIEW_WEIGHT * interview100);
    resumeComponent = Math.round(RESUME_WEIGHT * resume100);
    score = Math.round(INTERVIEW_WEIGHT * interview100 + RESUME_WEIGHT * resume100);
  } else if (interview100 !== null) {
    coverage = "interview";
    interviewComponent = Math.round(interview100);
    score = Math.round(interview100);
  } else if (resume100 !== null) {
    coverage = "resume";
    resumeComponent = Math.round(resume100);
    score = Math.round(resume100);
  }
  const assessment: ReadinessAssessment =
    coverage === "both" ? "complete" : coverage === "none" ? "not_assessed" : "partial";

  return {
    score,
    interviewWeight: INTERVIEW_WEIGHT,
    resumeWeight: RESUME_WEIGHT,
    interviewComponent,
    resumeComponent,
    coverage,
    assessment,
  };
}

/**
 * Backward-compatible dashboard wrapper. Inputs are 0-100 (the dashboard's display
 * scale); it converts the interview score to the 0-10 contract and delegates to
 * `computeReadiness`, so no second formula exists.
 */
export function computeDashboardReadiness(input: {
  resumeScore?: number | null;
  interviewScore?: number | null;
}): number {
  const interview100 = normalizeScore(input.interviewScore, PERCENT_MAX);
  return computeReadiness({
    interviewScore: interview100 === null ? null : interview100 / 10,
    resumeScore: input.resumeScore,
  }).score;
}

/** User-facing explanation that matches the coverage actually used (no fixed 60/40 claim). */
export function readinessExplanation(result: Pick<ReadinessResult, "coverage">): string {
  switch (result.coverage) {
    case "both":
      return "Resume is 40% and mock interview is 60%.";
    case "resume":
      return "Based on your resume analysis only. Complete a mock interview for a full assessment.";
    case "interview":
      return "Based on your mock interview only. Analyze your resume for a full assessment.";
    default:
      return "Complete a resume analysis or mock interview to get a readiness score.";
  }
}
