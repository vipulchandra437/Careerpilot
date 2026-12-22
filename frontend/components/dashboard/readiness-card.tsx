import Link from "next/link";
import { Pill } from "@/components/ui";
import { readinessExplanation } from "@/lib/readiness";

type SourceState = "available" | "missing" | "unavailable";

export function ReadinessCard({
  score,
  resumeScore,
  interviewScore,
  coverage,
  assessment,
  sources,
}: {
  score: number;
  resumeScore: number | null;
  interviewScore: number | null;
  coverage?: "both" | "interview" | "resume" | "none";
  assessment?: "complete" | "partial" | "not_assessed";
  sources?: {
    interview: { state: SourceState; detail?: string };
    resume: { state: SourceState; detail?: string };
  };
}) {
  const interviewState: SourceState =
    sources?.interview.state ?? (interviewScore === null ? "missing" : "available");
  const resumeState: SourceState =
    sources?.resume.state ?? (resumeScore === null ? "missing" : "available");
  const anyUnavailable = interviewState === "unavailable" || resumeState === "unavailable";
  const bothUnavailable = interviewState === "unavailable" && resumeState === "unavailable";
  const notAssessed = assessment === "not_assessed" || coverage === "none";
  // "Not assessed" is only claimed when both sources were actually consulted.
  const showEmpty = notAssessed && !anyUnavailable;
  const status = bothUnavailable
    ? "Temporarily unavailable"
    : showEmpty
      ? "Not assessed"
      : score >= 80
        ? "Strong"
        : score >= 50
          ? "Building"
          : "Getting started";
  const tone = bothUnavailable || showEmpty ? "slate" : score >= 80 ? "green" : score >= 50 ? "amber" : "slate";
  const note = bothUnavailable
    ? "We could not load your resume analysis or interview history right now. Please try again in a moment."
    : anyUnavailable
      ? "Part of your assessment data is temporarily unavailable. The score uses only the available assessments."
      : readinessExplanation({ coverage: coverage ?? "none" });
  const display = (state: SourceState, value: number | null, suffix: string) =>
    state === "unavailable" ? "Unavailable" : value === null ? "Not assessed" : `${value}${suffix}`;

  return (
    <section className="card motion-reduce:animate-none p-5" aria-labelledby="readiness-heading">
      <div className="flex items-start justify-between gap-3">
        <h2 id="readiness-heading" className="text-sm font-semibold text-muted">
          Job readiness
        </h2>
        <Pill tone={tone}>{status}</Pill>
      </div>
      <p className="mt-4 text-4xl font-bold tracking-tight text-ink">
        {showEmpty || bothUnavailable ? "—" : score}
        {!showEmpty && !bothUnavailable && (
          <span className="ml-1 text-base font-medium text-muted">/100</span>
        )}
      </p>
      <p className="mt-3 text-xs text-muted">{note}</p>
      <p className="mt-1 text-xs text-muted">
        Resume {display(resumeState, resumeScore, "/100")} · Interview{" "}
        {display(interviewState, interviewScore, "/100")}
      </p>
      {(resumeState === "missing" || interviewState === "missing") && (
        <p className="mt-2 text-xs text-muted">
          {resumeState === "missing" && (
            <Link className="underline hover:text-ink" href="/resume-analyzer">
              Analyze your resume
            </Link>
          )}
          {resumeState === "missing" && interviewState === "missing" && " · "}
          {interviewState === "missing" && (
            <Link className="underline hover:text-ink" href="/mock-interview">
              Take a mock interview
            </Link>
          )}
        </p>
      )}
    </section>
  );
}
