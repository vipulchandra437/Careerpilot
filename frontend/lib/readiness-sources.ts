// Shared readiness input extraction. The API route and the dashboard action both
// use these functions so equivalent stored data always produces the same readiness.
//
// Source ownership (documented in docs/remediation/READINESS_SCORING.md):
// - Interview assessment: completed mock-interview sessions (overall score, 0-10).
// - Resume assessment: the stored resume ANALYSIS score (FeatureProgress
//   "resume-analysis", 0-100). Resume-builder completion and profile completion are
//   NOT resume quality assessments and are excluded.

import { computeReadiness, type ReadinessResult } from "./readiness";

export type AssessmentDataState = "available" | "missing" | "unavailable";

export const RESUME_ASSESSMENT_FEATURE = "resume-analysis";

export interface InterviewSessionLike {
  endedAt: Date | null;
  overallScore: number | null;
}

export interface FeatureProgressLike {
  featureKey: string;
  score: number;
  status?: string;
}

export interface AssessmentSource {
  state: AssessmentDataState;
  /** Interview: 0-10. Resume: 0-100. Null unless `state` is "available". */
  score: number | null;
  /** Short non-sensitive explanation for the UI. */
  detail: string;
}

export interface ReadinessSummary {
  readiness: ReadinessResult;
  sources: { interview: AssessmentSource; resume: AssessmentSource };
}

/** `sessions === null` means the source could not be read (do not treat it as "none"). */
export function finishedInterviewSessions(
  sessions: readonly InterviewSessionLike[]
): InterviewSessionLike[] {
  return sessions.filter(
    (session) =>
      session.endedAt !== null &&
      typeof session.overallScore === "number" &&
      Number.isFinite(session.overallScore)
  );
}

export function interviewAssessment(
  sessions: readonly InterviewSessionLike[] | null
): AssessmentSource {
  if (sessions === null) {
    return { state: "unavailable", score: null, detail: "Interview history could not be loaded." };
  }
  const finished = finishedInterviewSessions(sessions);
  if (finished.length === 0) {
    return { state: "missing", score: null, detail: "No completed mock interview yet." };
  }
  const mean =
    finished.reduce((total, session) => total + (session.overallScore as number), 0) /
    finished.length;
  return {
    state: "available",
    score: Math.min(10, Math.max(0, mean)),
    detail: `Based on ${finished.length} completed mock interview${finished.length === 1 ? "" : "s"}.`,
  };
}

/** `rows === null` means the source could not be read (do not treat it as "none"). */
export function resumeAssessment(
  rows: readonly FeatureProgressLike[] | null
): AssessmentSource {
  if (rows === null) {
    return { state: "unavailable", score: null, detail: "Resume analysis could not be loaded." };
  }
  const row = rows.find((item) => item.featureKey === RESUME_ASSESSMENT_FEATURE);
  if (!row || typeof row.score !== "number" || !Number.isFinite(row.score)) {
    return { state: "missing", score: null, detail: "No resume analysis yet." };
  }
  return {
    state: "available",
    score: Math.min(100, Math.max(0, row.score)),
    detail: "Based on your latest resume analysis.",
  };
}

export function readinessFromSources(
  interview: AssessmentSource,
  resume: AssessmentSource
): ReadinessSummary {
  const readiness = computeReadiness({
    interviewScore: interview.state === "available" ? interview.score : null,
    resumeScore: resume.state === "available" ? resume.score : null,
  });
  return { readiness, sources: { interview, resume } };
}

export type ReadinessStatus = "ok" | "partial" | "unavailable" | "not_assessed";

/** Overall availability, derived from the two source states (never from the score). */
export function readinessStatus(sources: {
  interview: AssessmentSource;
  resume: AssessmentSource;
}): ReadinessStatus {
  const states = [sources.interview.state, sources.resume.state];
  if (states.every((state) => state === "unavailable")) return "unavailable";
  if (states.includes("unavailable")) return "partial";
  if (states.every((state) => state === "missing")) return "not_assessed";
  return states.every((state) => state === "available") ? "ok" : "partial";
}
