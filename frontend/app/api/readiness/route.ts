import { NextResponse } from "next/server";
import { AuthError, requireUser } from "@/lib/interview/auth";
import { prisma } from "@/lib/interview/db";
import {
  interviewAssessment,
  readinessFromSources,
  readinessStatus,
  resumeAssessment,
} from "@/lib/readiness-sources";

// Same base URL the Next.js proxy uses (next.config.js); the token stays the
// caller's Bearer token so FastAPI scopes the snapshot to the signed-in user.
const backendUrl = (process.env.BACKEND_API_URL || "http://localhost:8000").replace(/\/$/, "");

async function fetchProgressSummary(
  authHeader: string | null
): Promise<Record<string, unknown> | null> {
  if (!authHeader) return null;
  try {
    const res = await fetch(`${backendUrl}/api/profile/progress-summary`, {
      headers: { Authorization: authHeader },
      cache: "no-store",
    });
    if (!res.ok) return null;
    return (await res.json()) as Record<string, unknown>;
  } catch {
    return null;
  }
}

export async function GET(request: Request) {
  try {
    const userId = await requireUser(request);
    const authHeader = request.headers.get("authorization");
    const progress = await fetchProgressSummary(authHeader);
    // Each source is read separately: a failed query is "unavailable", never "missing",
    // and one failure does not discard the other valid assessment.
    const [sessions, rows] = await Promise.all([
      prisma.interviewSession
        .findMany({
          where: { userId },
          select: { id: true, endedAt: true, overallScore: true },
          orderBy: { endedAt: "desc" },
        })
        .catch(() => null),
      prisma.featureProgress
        .findMany({ where: { userId }, select: { featureKey: true, score: true } })
        .catch(() => null),
    ]);
    const summary = readinessFromSources(interviewAssessment(sessions), resumeAssessment(rows));
    return NextResponse.json({
      readiness: summary.readiness,
      readinessStatus: readinessStatus(summary.sources),
      sources: summary.sources,
      // Explicit units; the old branch-only interviewScore/resumeScore fields are replaced.
      interviewScore10: summary.sources.interview.score,
      interviewScore100:
        summary.sources.interview.state === "available"
          ? Math.round((summary.sources.interview.score ?? 0) * 10)
          : null,
      resumeScore100: summary.sources.resume.score,
      latestSessionId: sessions?.find((session) => session.endedAt !== null)?.id ?? null,
      progress,
    });
  } catch (error) {
    const status = error instanceof AuthError ? 401 : 500;
    return NextResponse.json(
      { error: error instanceof AuthError ? error.message : "Server error" },
      { status }
    );
  }
}
