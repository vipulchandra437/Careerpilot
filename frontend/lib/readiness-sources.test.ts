import { describe, expect, it } from "vitest";
import {
  computeDashboardReadiness,
  computeReadiness,
  readinessExplanation,
} from "./readiness";
import {
  finishedInterviewSessions,
  interviewAssessment,
  readinessFromSources,
  readinessStatus,
  resumeAssessment,
  type FeatureProgressLike,
  type InterviewSessionLike,
} from "./readiness-sources";

const interviewSession = (overallScore: number | null, ended = true): InterviewSessionLike => ({
  endedAt: ended ? new Date("2026-01-01T10:00:00Z") : null,
  overallScore,
});

const resumeRow = (score: number, featureKey = "resume-analysis"): FeatureProgressLike => ({
  featureKey,
  score,
});

const summaryFor = (
  sessions: InterviewSessionLike[] | null,
  rows: FeatureProgressLike[] | null
) => readinessFromSources(interviewAssessment(sessions), resumeAssessment(rows));

describe("shared readiness source extraction", () => {
  it("1. interview 8 and resume 80", () => {
    const { readiness } = summaryFor([interviewSession(8)], [resumeRow(80)]);
    expect(readiness.score).toBe(80);
    expect(readiness.coverage).toBe("both");
    expect(readiness.assessment).toBe("complete");
  });

  it("2. interview 10 and resume 0", () => {
    expect(summaryFor([interviewSession(10)], [resumeRow(0)]).readiness.score).toBe(60);
  });

  it("3. interview 0 and resume 100", () => {
    expect(summaryFor([interviewSession(0)], [resumeRow(100)]).readiness.score).toBe(40);
  });

  it("4. interview only", () => {
    const summary = summaryFor([interviewSession(6)], []);
    expect(summary.readiness.score).toBe(60);
    expect(summary.readiness.coverage).toBe("interview");
    expect(summary.readiness.assessment).toBe("partial");
    expect(summary.sources.resume.state).toBe("missing");
  });

  it("5. resume only", () => {
    const summary = summaryFor([], [resumeRow(80)]);
    expect(summary.readiness.score).toBe(80);
    expect(summary.readiness.coverage).toBe("resume");
    expect(summary.readiness.assessment).toBe("partial");
    expect(summary.sources.interview.state).toBe("missing");
  });

  it("6. both missing", () => {
    const summary = summaryFor([], []);
    expect(summary.readiness.coverage).toBe("none");
    expect(summary.readiness.assessment).toBe("not_assessed");
    expect(summary.readiness.score).toBe(0); // numeric fallback only
    expect(readinessStatus(summary.sources)).toBe("not_assessed");
  });

  it("7. both unavailable", () => {
    const summary = summaryFor(null, null);
    expect(summary.sources.interview.state).toBe("unavailable");
    expect(summary.sources.resume.state).toBe("unavailable");
    expect(summary.readiness.assessment).toBe("not_assessed");
    expect(readinessStatus(summary.sources)).toBe("unavailable");
  });

  it("8. interview available, resume unavailable keeps the interview", () => {
    const summary = summaryFor([interviewSession(8)], null);
    expect(summary.readiness.score).toBe(80);
    expect(summary.readiness.coverage).toBe("interview");
    expect(readinessStatus(summary.sources)).toBe("partial");
  });

  it("9. resume available, interview unavailable keeps the resume", () => {
    const summary = summaryFor(null, [resumeRow(70)]);
    expect(summary.readiness.score).toBe(70);
    expect(summary.readiness.coverage).toBe("resume");
    expect(readinessStatus(summary.sources)).toBe("partial");
  });

  it("10. genuine zeros are assessments, not missing", () => {
    const interviewZero = summaryFor([interviewSession(0)], []);
    expect(interviewZero.readiness.score).toBe(0);
    expect(interviewZero.readiness.coverage).toBe("interview");
    const resumeZero = summaryFor([], [resumeRow(0)]);
    expect(resumeZero.readiness.score).toBe(0);
    expect(resumeZero.readiness.coverage).toBe("resume");
    const bothZero = summaryFor([interviewSession(0)], [resumeRow(0)]);
    expect(bothZero.readiness.assessment).toBe("complete");
  });

  it("11. invalid numerical input is missing, never zero", () => {
    const summary = summaryFor(
      [interviewSession(Number.NaN), interviewSession(Number.POSITIVE_INFINITY)],
      [{ featureKey: "resume-analysis", score: Number.NaN }]
    );
    expect(summary.readiness.coverage).toBe("none");
    expect(summary.readiness.assessment).toBe("not_assessed");
    expect(summary.sources.interview.state).toBe("missing");
    expect(summary.sources.resume.state).toBe("missing");
  });

  it("12. multiple completed interviews use the documented mean", () => {
    const summary = summaryFor([interviewSession(8), interviewSession(6)], []);
    expect(summary.sources.interview.score).toBeCloseTo(7);
    expect(summary.readiness.score).toBe(70);
    expect(summary.sources.interview.detail).toContain("2 completed");
  });

  it("13. incomplete interviews are excluded", () => {
    const summary = summaryFor([interviewSession(10, false), interviewSession(4, true)], []);
    expect(summary.sources.interview.score).toBe(4);
  });

  it("14. resume-builder completion is excluded", () => {
    const summary = summaryFor([], [resumeRow(100, "resume-builder")]);
    expect(summary.sources.resume.state).toBe("missing");
    expect(summary.readiness.coverage).toBe("none");
  });

  it("15. empty resume data is missing, not a zero score", () => {
    const summary = summaryFor([], []);
    expect(summary.sources.resume.state).toBe("missing");
    expect(summary.sources.resume.score).toBeNull();
  });

  it("16. score units are explicit per source", () => {
    const summary = summaryFor([interviewSession(8)], [resumeRow(80)]);
    expect(summary.sources.interview.score).toBe(8); // 0-10
    expect(summary.sources.resume.score).toBe(80); // 0-100
    expect(summary.readiness.score).toBe(80); // 0-100
  });

  it("17. the summary contract has the same keys in every state", () => {
    for (const summary of [summaryFor([], []), summaryFor(null, null), summaryFor([interviewSession(8)], [])]) {
      expect(Object.keys(summary)).toEqual(["readiness", "sources"]);
      expect(Object.keys(summary.sources)).toEqual(["interview", "resume"]);
      for (const source of [summary.sources.interview, summary.sources.resume]) {
        expect(Object.keys(source).sort()).toEqual(["detail", "score", "state"]);
        expect(["available", "missing", "unavailable"]).toContain(source.state);
      }
      expect(["complete", "partial", "not_assessed"]).toContain(summary.readiness.assessment);
    }
  });

  it("18. dashboard and API inputs produce identical readiness", () => {
    // API: interview on the 0-10 contract. Dashboard: the same interview as 0-100.
    const api = computeReadiness({ interviewScore: 8, resumeScore: 70 });
    const dashboard = computeDashboardReadiness({ interviewScore: 80, resumeScore: 70 });
    expect(dashboard).toBe(api.score);
    const apiSummary = summaryFor([interviewSession(8)], [resumeRow(70)]);
    expect(apiSummary.readiness.score).toBe(dashboard);
  });

  it("19. the explanation matches the coverage", () => {
    expect(readinessExplanation({ coverage: "both" })).toContain("60%");
    expect(readinessExplanation({ coverage: "interview" })).toContain("mock interview only");
    expect(readinessExplanation({ coverage: "resume" })).toContain("resume analysis only");
    expect(readinessExplanation({ coverage: "none" })).toContain("Complete a resume analysis");
    expect(readinessExplanation({ coverage: "resume" })).not.toContain("60%");
  });

  it("20. finishedInterviewSessions ignores invalid rows", () => {
    const finished = finishedInterviewSessions([
      interviewSession(8),
      interviewSession(null),
      interviewSession(7, false),
    ]);
    expect(finished).toHaveLength(1);
  });
});
